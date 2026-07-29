import httpx
from backend.config import TMDB_READ_ACCESS_TOKEN

TMDB_BASE = "https://api.themoviedb.org/3"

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
