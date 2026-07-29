import httpx
from backend.config import WATCHMODE_API_KEY, WATCHMODE_REGIONS

WATCHMODE_BASE = "https://api.watchmode.com/v1"


def tmdb_to_watchmode_id(tmdb_id: int) -> int | None:
    """Map a TMDB movie id to a Watchmode title id. Returns None if no match."""
    resp = httpx.get(
        f"{WATCHMODE_BASE}/search/",
        params={
            "apiKey": WATCHMODE_API_KEY,
            "search_field": "tmdb_movie_id",
            "search_value": tmdb_id,
        },
    )
    resp.raise_for_status()
    results = resp.json().get("title_results", [])
    return results[0]["id"] if results else None


def get_streaming_sources(watchmode_id: int, regions: str = WATCHMODE_REGIONS) -> list[dict]:
    """Fetch streaming sources for a Watchmode title id across one or more regions.

    Each returned source dict includes a 'region' field, so results from
    multiple regions come back in a single flat list — not grouped per region.
    """
    resp = httpx.get(
        f"{WATCHMODE_BASE}/title/{watchmode_id}/sources/",
        params={
            "apiKey": WATCHMODE_API_KEY,
            "regions": regions,
        },
    )
    resp.raise_for_status()
    return resp.json()
