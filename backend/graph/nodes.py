import anthropic
from anthropic.types import ToolParam
from backend.config import ANTHROPIC_API_KEY
from backend.tools import tmdb, watchmode
from backend.graph.state import MovieNightState

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

EXTRACT_TOOL_NAME = "extract_constraints"
RANK_TOOL_NAME = "recommend_movie"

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
   not loosened, do not mention that filter's didn't need to be loosened.

If none of the candidates plausibly fit the mood requirement, say so honestly
rather than forcing a pick."""

RANK_TOOL: ToolParam = {
    "name": RANK_TOOL_NAME,
    "description": "Select the best-matching movie from the shortlist and explain the choice.",
    "input_schema": {
        "type": "object",
        "properties": {
            "recommended_title": {
                "type": ["string", "null"],
                "description": (
                    "The chosen movie's title, copied EXACTLY as it appears in the "
                    "shortlist. Null if nothing in the shortlist is a reasonable fit."
                ),
            },
            "explanation": {
                "type": "string",
                "description": (
                    "2-3 sentences on why this fits (or why nothing fits, if declining). "
                    "Mention any filters that were loosened. The title, poster, and "
                    "overview are already shown to the user separately — don't just "
                    "restate them, focus on the reasoning."
                ),
            },
        },
        "required": ["recommended_title", "explanation"],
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
                "max_runtime": {
                    "type": ["integer", "null"],
                    "description": "Maximum runtime in minutes, or null if not specified.",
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
            "required": ["genres", "max_runtime", "min_rating", "mood"],
        },
    }


def parse_constraints_node(state: MovieNightState) -> dict:
    """LLM node: turn the free-text query into structured search constraints."""
    genre_map = tmdb.get_genre_map()
    tool = _build_extract_tool(list(genre_map.keys()))

    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=500,
        tools=[tool],
        tool_choice={"type": "tool", "name": EXTRACT_TOOL_NAME},
        messages=[{"role": "user", "content": state["user_query"]}],
    )

    tool_use_block = next(b for b in response.content if b.type == "tool_use")
    extracted: dict = tool_use_block.input

    genre_ids = [genre_map[name] for name in extracted["genres"] if name in genre_map]

    constraints = {
        "genre_ids": genre_ids,
        "max_runtime": extracted["max_runtime"],
        "min_rating": extracted["min_rating"],
        "mood": extracted["mood"],
    }

    return {"constraints": constraints, "search_attempts": 0, "broaden_log": [], "tmdb_page_depth": 1, "available": []}


def search_tmdb_node(state: MovieNightState) -> dict:
    """Query TMDB given user's constraints"""
    c = state["constraints"]
    page = state["tmdb_page_depth"]

    raw_results, total_pages = tmdb.discover_movies_page(
        genre_ids=c["genre_ids"],
        max_runtime=c["max_runtime"],
        min_rating=c["min_rating"],
        page=page,
    )

    candidates = []
    # Re-verify runtime as TMDB has known issue with this constraint on the discover end
    for movie in raw_results:
        if c["max_runtime"]:
            details = tmdb.get_movie_details(movie["id"])
            if details.get("runtime", 0) > c["max_runtime"]:
                continue
        candidates.append(movie)

    return {"candidates": candidates, "tmdb_total_pages": total_pages}


def check_availability_node(state: MovieNightState) -> dict:
    """Check a page's candidates against Watchmode API, then add any matches
    to the running total found so far."""
    user_services = {s.lower() for s in state.get("user_services", [])}
    newly_available = []
    for movie in state["candidates"]:
        watchmode_id = watchmode.tmdb_to_watchmode_id(movie["id"])
        if watchmode_id is None:
            continue
        sources = watchmode.get_streaming_sources(watchmode_id)

        sources = [s for s in sources if s.get("type") == "sub"]

        if user_services:
            sources = [s for s in sources if s["name"].lower() in user_services]

        if not sources:
            continue
        newly_available.append({**movie, "sources": sources})
    return {"available": state.get("available", []) + newly_available}


def deepen_search_node(state: MovieNightState) -> dict:
    "Move to the next TMDB page to find movies matching the user's constraints"
    return {"tmdb_page_depth": state["tmdb_page_depth"] + 1}


def format_candidates_for_prompt(available: list[dict]) -> str:
    lines = []
    for m in available:
        services = sorted({s["name"] for s in m["sources"]})
        lines.append(
            f"- {m['title']} ({(m.get('release_date') or '????')[:4]}), "
            f"rating {m.get('vote_average', '?')}/10\n"
            f"  Overview: {m.get('overview', '')[:300]}\n"
            f"  Streaming on: {', '.join(services)}"
        )
    return "\n".join(lines)


def rank_and_explain_node(state: MovieNightState) -> dict:
    available = state["available"]

    if not available:
        return {
            "recommended_title": None,
            "recommendation": (
                "I couldn't find anything streaming in your regions that matches "
                "your criteria, even after loosening the search. Try a broader request."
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

    response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=300,
        system=RANK_SYSTEM_PROMPT,
        tools=[RANK_TOOL],
        tool_choice={"type": "tool", "name": RANK_TOOL_NAME},
        messages=[{"role": "user", "content": user_message}],
    )

    block = next(b for b in response.content if b.type == "tool_use")
    return {
        "recommended_title": block.input["recommended_title"],
        "recommendation": block.input["explanation"],
    }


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
