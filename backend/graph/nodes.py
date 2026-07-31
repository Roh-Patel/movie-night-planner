import anthropic
from anthropic.types import ToolParam
from backend.config import ANTHROPIC_API_KEY
from backend.tools.tmdb import get_genre_map
from backend.graph.state import MovieNightState

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

EXTRACT_TOOL_NAME = "extract_constraints"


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