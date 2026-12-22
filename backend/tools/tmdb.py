from functools import lru_cache

import httpx
from backend.config import TMDB_READ_ACCESS_TOKEN, WATCHMODE_REGION

client = httpx.Client(
    base_url="https://api.themoviedb.org/3",
    headers={
        "Authorization": f"Bearer {TMDB_READ_ACCESS_TOKEN}",
        "accept": "application/json",
    },
    timeout=15,
)


def _get(path: str, params: dict | None = None) -> dict:
    resp = client.get(path, params=params)
    resp.raise_for_status()
    return resp.json()


def get_movie_details(tmdb_id: int) -> dict:
    """Fetch full details for a single TMDB movie id."""
    return _get(f"/movie/{tmdb_id}")


@lru_cache
def get_genre_map() -> dict[str, int]:
    """Fetch TMDB's movie genre list once and cache it as {name: id}."""
    return {g["name"]: g["id"] for g in _get("/genre/movie/list")["genres"]}


def discover_movies_page(
    genre_ids: list[int],
    max_runtime: int | None,
    min_rating: float | None,
    page: int,
    match_any_genre: bool = False,
    provider_ids: list[int] | None = None,
) -> tuple[list[dict], int]:
    """Fetch one page of TMDB discover results. Returns (results, total_pages)
    so the caller knows when TMDB itself has run out of pages.

    Results are limited to titles TMDB believes are watchable in our region
    without renting or buying (on `provider_ids` if given), so that few
    Watchmode lookups are spent on titles the user can't stream."""

    params = {
        "sort_by": "popularity.desc",
        "page": page,
        "watch_region": WATCHMODE_REGION,
        "with_watch_monetization_types": "flatrate|free|ads",
    }

    # TMDB reads "," as AND and "|" as OR
    if genre_ids:
        params["with_genres"] = ("|" if match_any_genre else ",").join(map(str, genre_ids))
    if provider_ids:
        params["with_watch_providers"] = "|".join(map(str, provider_ids))
    if max_runtime:
        params["with_runtime.lte"] = max_runtime
    if min_rating:
        params["vote_average.gte"] = min_rating
        params["vote_count.gte"] = 50  # avoid a 10/10 average from 3 obscure votes

    data = _get("/discover/movie", params)
    return data["results"], data.get("total_pages", 1)


@lru_cache
def get_watch_providers(region: str) -> list[dict]:
    """Fetch TMDB's movie watch providers for a region, ordered by prominence."""
    results = _get("/watch/providers/movie", {"watch_region": region})["results"]
    return sorted(results, key=lambda p: p.get("display_priorities", {}).get(region, 999))
