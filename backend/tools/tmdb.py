import httpx
from backend.config import TMDB_READ_ACCESS_TOKEN

TMDB_BASE = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w92"

HEADERS = {
    "Authorization": f"Bearer {TMDB_READ_ACCESS_TOKEN}",
    "accept": "application/json",
}

def search_movie(title: str) -> list[dict]:
    """Search TMDB for movies matching a title string."""
    resp = httpx.get(
        f"{TMDB_BASE}/search/movie",
        headers=HEADERS,
        params={"query": title},
    )
    resp.raise_for_status()
    return resp.json()["results"]


def get_movie_details(tmdb_id: int) -> dict:
    """Fetch full details for a single TMDB movie id."""
    resp = httpx.get(f"{TMDB_BASE}/movie/{tmdb_id}", headers=HEADERS)
    resp.raise_for_status()
    return resp.json()


_genre_cache: dict[str, int] | None = None

def get_genre_map() -> dict[str, int]:
    """Fetch TMDB's movie genre list once and cache it as {name: id}."""
    global _genre_cache
    if _genre_cache is None:
        resp = httpx.get(f"{TMDB_BASE}/genre/movie/list", headers=HEADERS)
        resp.raise_for_status()
        _genre_cache = {g["name"]: g["id"] for g in resp.json()["genres"]}

    return _genre_cache


def discover_movies_page(
    genre_ids: list[int],
    max_runtime: int | None,
    min_rating: float | None,
    page: int,
) -> tuple[list[dict], int]:
    """Fetch one page of TMDB discover results. Returns (results, total_pages) #
    so the caller knows when TMDB itself has run out of pages."""

    params = {"sort_by": "popularity.desc", "page": page}

    if genre_ids:
        params["with_genres"] = ",".join(str(g) for g in genre_ids)
    if max_runtime:
        params["with_runtime.lte"] = max_runtime
    if min_rating:
        params["vote_average.gte"] = min_rating
        params["vote_count.gte"] = 50  # avoid a 10/10 average from 3 obscure votes

    resp = httpx.get(f"{TMDB_BASE}/discover/movie", headers=HEADERS, params=params)
    resp.raise_for_status()
    data = resp.json()
    return data["results"], data.get("total_pages", 1)


def get_watch_providers(region: str) -> list[dict]:
    """Fetch TMDB's movie watch providers for a region, ordered by prominence."""
    resp = httpx.get(
        f"{TMDB_BASE}/watch/providers/movie",
        headers=HEADERS,
        params={"watch_region": region},
    )
    resp.raise_for_status()
    results = resp.json()["results"]
    results.sort(key=lambda p: p.get("display_priorities", {}).get(region, 999))
    return results
