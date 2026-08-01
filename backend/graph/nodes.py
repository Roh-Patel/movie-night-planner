import anthropic
from anthropic.types import ToolParam
from backend.config import ANTHROPIC_API_KEY
from backend.tools.tmdb import get_genre_map
from backend.graph.state import MovieNightState

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

EXTRACT_TOOL_NAME = "extract_constraints"

RANK_SYSTEM_PROMPT = """You are a movie recommendation assistant for a "movie night" app.

You'll be given the user's original request and a shortlist of movies already
confirmed to match the user's genre, runtime, and rating filters, and confirmed
to be streaming somewhere the user can access.

Your job:
1. Pick the single best match, paying special attention to any mood/tone
   requirement the user stated. This was NOT used to filter the shortlist
   mechanically, so judge it yourself from each overview.
2. Write a short (2-3 sentence) recommendation explaining why it fits, and
   name the streaming service(s) it's available on.
   Don't compare it to the other shortlisted movies.

If none of the candidates plausibly fit the mood requirement, say so honestly
rather than forcing a pick."""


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
    genre_map = get_genre_map()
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

    return {"constraints": constraints, "search_attempts": 0}


from backend.tools import tmdb, watchmode


def search_tmdb_node(state: MovieNightState) -> dict:
    """Tool-call node: query TMDB using the constraints already extracted."""
    c = state["constraints"]
    candidates = tmdb.discover_movies(
        genre_ids=c["genre_ids"],
        max_runtime=c["max_runtime"],
        min_rating=c["min_rating"],
    )
    return {"candidates": candidates[:10]}


def check_availability_node(state: MovieNightState) -> dict:
    """Tool-call node: resolve each candidate's Watchmode id and check regional sources."""
    available = []
    for movie in state["candidates"]:
        watchmode_id = watchmode.tmdb_to_watchmode_id(movie["id"])
        if watchmode_id is None:
            continue
        sources = watchmode.get_streaming_sources(watchmode_id)
        if not sources:
            continue
        available.append({**movie, "sources": sources})
    return {"available": available}


def _format_candidates_for_prompt(available: list[dict]) -> str:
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
    """LLM node: pick the best candidate and write the final recommendation."""
    available = state["available"]

    if not available:
        return {
            "recommendation": (
                "I couldn't find anything streaming in your regions that matches "
                "all your criteria. Try loosening the runtime or rating requirement."
            )
        }

    mood = state["constraints"].get("mood")
    user_message = (
        f"Original request: {state['user_query']}\n"
        f"Mood/tone requirement: {mood or 'none stated'}\n\n"
        f"Shortlist:\n{_format_candidates_for_prompt(available)}"
    )

    response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=300,
        system=RANK_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    text_block = next(b for b in response.content if b.type == "text")
    return {"recommendation": text_block.text}
