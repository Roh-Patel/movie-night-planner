from concurrent.futures import ThreadPoolExecutor

import anthropic
from anthropic.types import ToolParam
from backend.config import ANTHROPIC_API_KEY
from backend.tools import tmdb, watchmode
from backend.graph.state import MovieNightState

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

EXTRACT_TOOL_NAME = "extract_constraints"
RANK_TOOL_NAME = "recommend_movie"

# Watchmode source types that cost the user nothing beyond what they already have
INCLUDED_SOURCE_TYPES = {"sub", "free"}

MAX_PARALLEL_REQUESTS = 5


class LLMResponseError(RuntimeError):
    """Claude replied without a usable tool call (e.g. a refusal or truncation)."""


def _call_tool(tool: ToolParam, **kwargs) -> dict:
    """Force a single tool call and return its input."""
    response = client.messages.create(
        tools=[tool], tool_choice={"type": "tool", "name": tool["name"]}, **kwargs
    )
    block = next((b for b in response.content if b.type == "tool_use"), None)
    if block is None or response.stop_reason in ("max_tokens", "refusal"):
        raise LLMResponseError(f"No usable tool call (stop_reason={response.stop_reason})")
    return block.input

RANK_SYSTEM_PROMPT = """You are a movie recommendation assistant for a "movie night" app.

You'll be given the user's original request and a shortlist of movies already
confirmed to be streaming somewhere the user can access. You'll also get a note
on whether the search filters had to be loosened to reach this shortlist.

Your job:
1. Pick the single best match, paying special attention to any mood/tone
   requirement the user stated — judge that yourself from each overview.
2. Write a short (2-3 sentence) recommendation, naming the streaming
   service(s) it's available on.
3. If filters were loosened, say so plainly and say what was relaxed — do
   NOT conclude the candidates "don't match the request" without explaining
   that the request had to be relaxed to find anything at all. If filters were
   not loosened, do not mention that filters didn't need to be loosened.

If none of the candidates plausibly fit the mood requirement, say so honestly
rather than forcing a pick."""

RANK_TOOL: ToolParam = {
    "name": RANK_TOOL_NAME,
    "description": "Select the best-matching movie from the shortlist and explain the choice.",
    "input_schema": {
        "type": "object",
        "properties": {
            "recommended_number": {
                "type": ["integer", "null"],
                "description": (
                    "The chosen movie's number in the shortlist. Null if nothing in "
                    "the shortlist is a reasonable fit."
                ),
            },
            "explanation": {
                "type": "string",
                "description": (
                    "2-3 sentences on why this fits (or why nothing fits, if declining). "
                    "Refer to movies by title, never by number. "
                    "Mention any filters that were loosened. The title, poster, and "
                    "overview are already shown to the user separately — don't just "
                    "restate them, focus on the reasoning."
                ),
            },
        },
        "required": ["recommended_number", "explanation"],
    },
}



def _build_extract_tool(genre_names: list[str]) -> ToolParam:
    return {
        "name": EXTRACT_TOOL_NAME,
        "description": "Extract structured movie search constraints from a natural language request.",
        "input_schema": {
            "type": "object",
            "properties": {
                "genres": {
                    "type": "array",
                    "items": {"type": "string", "enum": genre_names},
                    "description": "TMDB genre names matching the request. Empty list if none stated.",
                },
                "match_any_genre": {
                    "type": "boolean",
                    "description": (
                        "True only if the genres are alternatives and either would do, "
                        "e.g. 'a comedy or an action movie'. False if a movie should be "
                        "all of them at once, e.g. 'an action comedy'."
                    ),
                },
                "max_runtime": {
                    "type": ["integer", "null"],
                    "description": (
                        "Runtime limit in minutes, exactly the number the user stated. "
                        "Never subtract 1 for 'under'. Null if not specified."
                    ),
                },
                "min_rating": {
                    "type": ["number", "null"],
                    "description": "Minimum TMDB rating out of 10, or null if not specified.",
                },
                "mood": {
                    "type": ["string", "null"],
                    "description": (
                        "Tone/mood descriptors that genre, runtime, or rating can't capture, "
                        "e.g. 'lighthearted', 'not too dark', 'thought-provoking'. "
                        "Null if nothing like this was stated."
                    ),
                },
            },
            "required": ["genres", "match_any_genre", "max_runtime", "min_rating", "mood"],
        },
    }


def parse_constraints_node(state: MovieNightState) -> dict:
    """LLM node: turn the free-text query into structured search constraints."""
    genre_map = tmdb.get_genre_map()
    tool = _build_extract_tool(list(genre_map.keys()))

    extracted = _call_tool(
        tool,
        model="claude-haiku-5-5",
        max_tokens=500,
        messages=[{"role": "user", "content": state["user_query"]}],
    )

    genre_ids = [genre_map[name] for name in extracted["genres"] if name in genre_map]

    constraints = {
        "genre_ids": genre_ids,
        "match_any_genre": extracted.get("match_any_genre", False),
        "max_runtime": extracted["max_runtime"],
        "min_rating": extracted["min_rating"],
        "mood": extracted["mood"],
    }

    return {"constraints": constraints, "search_attempts": 0, "broaden_log": [], "tmdb_page_depth": 1, "available": [], "checked_ids": []}


def search_tmdb_node(state: MovieNightState) -> dict:
    """Query TMDB given user's constraints"""
    c = state["constraints"]
    page = state["tmdb_page_depth"]

    raw_results, total_pages = tmdb.discover_movies_page(
        genre_ids=c["genre_ids"],
        max_runtime=c["max_runtime"],
        min_rating=c["min_rating"],
        page=page,
        match_any_genre=c.get("match_any_genre", False),
        provider_ids=state.get("provider_ids"),
    )

    # Broadening restarts from page 1, so earlier movies come round again.
    already_checked = set(state["checked_ids"])
    candidates = list({m["id"]: m for m in raw_results if m["id"] not in already_checked}.values())

    # Re-verify runtime as TMDB has known issue with this constraint on the discover end.
    # TMDB reports an unknown runtime as 0 or null; those can't be verified, so skip them.
    if c["max_runtime"]:
        with ThreadPoolExecutor(MAX_PARALLEL_REQUESTS) as pool:
            details = list(pool.map(lambda m: tmdb.get_movie_details(m["id"]), candidates))
        candidates = [
            m for m, d in zip(candidates, details)
            if 0 < (d.get("runtime") or 0) <= c["max_runtime"]
        ]

    return {"candidates": candidates, "tmdb_total_pages": total_pages}


def check_availability_node(state: MovieNightState) -> dict:
    """Check a page's candidates against Watchmode API, then add any matches
    to the running total found so far."""
    user_services = {s.lower() for s in state.get("user_services", [])}
    candidates = state["candidates"]
    with ThreadPoolExecutor(MAX_PARALLEL_REQUESTS) as pool:
        all_sources = list(pool.map(lambda m: watchmode.get_streaming_sources(m["id"]), candidates))

    newly_available = []
    for movie, sources in zip(candidates, all_sources):
        sources = [s for s in sources if s.get("type") in INCLUDED_SOURCE_TYPES]

        if user_services:
            sources = [s for s in sources if s["name"].lower() in user_services]

        if not sources:
            continue
        newly_available.append({**movie, "sources": sources})
    return {
        "available": state["available"] + newly_available,
        "checked_ids": state["checked_ids"] + [m["id"] for m in candidates],
    }


def deepen_search_node(state: MovieNightState) -> dict:
    "Move to the next TMDB page to find movies matching the user's constraints"
    return {"tmdb_page_depth": state["tmdb_page_depth"] + 1}


def format_candidates_for_prompt(available: list[dict]) -> str:
    lines = []
    for number, m in enumerate(available, start=1):
        services = sorted({s["name"] for s in m["sources"]})
        lines.append(
            f"{number}. {m['title']} ({(m.get('release_date') or '????')[:4]}), "
            f"rating {m.get('vote_average', '?')}/10\n"
            f"  Overview: {m.get('overview', '')[:300]}\n"
            f"  Streaming on: {', '.join(services)}"
        )
    return "\n".join(lines)


def rank_and_explain_node(state: MovieNightState) -> dict:
    available = state["available"]

    if not available:
        return {
            "recommended_movie": None,
            "recommendation": (
                "I couldn't find anything streaming in your region that matches your criteria"
                + (", even after loosening the search" if state.get("broaden_log") else "")
                + ". Try a broader request or more streaming services."
            )
        }

    mood = state["constraints"].get("mood")
    broaden_log = state.get("broaden_log", [])
    context_note = (
        "Filters were loosened to reach this shortlist: "
        + "; ".join(broaden_log)
        + ". Be upfront about this."
        if broaden_log else "These candidates satisfy all of the user's original filters."
    )

    user_message = (
        f"Original request: {state['user_query']}\n"
        f"Mood/tone requirement: {mood or 'none stated'}\n"
        f"{context_note}\n\n"
        f"Shortlist:\n{format_candidates_for_prompt(available)}"
    )

    picked = _call_tool(
        RANK_TOOL,
        model="claude-sonnet-5",
        max_tokens=500,
        system=RANK_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    number = picked["recommended_number"]
    in_range = number is not None and 1 <= number <= len(available)
    return {
        "recommended_movie": available[number - 1] if in_range else None,
        "recommendation": picked["explanation"],
    }


def can_broaden(constraints: dict) -> bool:
    """Whether any constraint is left for broaden_constraints_node to loosen."""
    return any(constraints.get(k) for k in ("min_rating", "max_runtime", "genre_ids"))


def broaden_constraints_node(state: MovieNightState) -> dict:
    """Loosen the single most restrictive constraint before retrying search."""
    c = dict(state["constraints"])
    attempts = state["search_attempts"] + 1
    log = list(state.get("broaden_log", []))

    if c.get("min_rating"):
        log.append(f"dropped the minimum rating requirement (was {c['min_rating']}+)")
        c["min_rating"] = None
    elif c.get("max_runtime"):
        old = c["max_runtime"]
        c["max_runtime"] = old + 30
        log.append(f"extended the runtime cap from {old} to {c['max_runtime']} min")
    elif c.get("genre_ids"):
        log.append("dropped the genre filter")
        c["genre_ids"] = []

    return {"constraints": c, "search_attempts": attempts, "broaden_log": log, "tmdb_page_depth": 1}
