import time

import httpx
from backend.config import WATCHMODE_API_KEY, WATCHMODE_REGION

# The key goes in a header, never a query param: httpx puts the full URL in its
# error messages, so a key in the URL would leak into logs and responses.
client = httpx.Client(
    base_url="https://api.watchmode.com/v1",
    headers={"X-API-Key": WATCHMODE_API_KEY},
    timeout=15,
)

# Availability changes slowly, while Watchmode's quota and rate limit are tight
CACHE_SECONDS = 24 * 60 * 60
_cache: dict[tuple[int, str], tuple[float, list[dict]]] = {}

MAX_RATE_LIMIT_WAIT = 60


def _get_with_retry(path: str, params: dict) -> httpx.Response:
    """GET, waiting out the rate limit once if we hit it."""
    resp = client.get(path, params=params)
    if resp.status_code == 429:
        retry_after = resp.headers.get("Retry-After", "")
        wait = int(retry_after) if retry_after.isdigit() else MAX_RATE_LIMIT_WAIT
        time.sleep(min(wait, MAX_RATE_LIMIT_WAIT))
        resp = client.get(path, params=params)
    return resp


def get_streaming_sources(tmdb_id: int, regions: str = WATCHMODE_REGION) -> list[dict]:
    """Fetch streaming sources for a TMDB movie id across one or more regions.

    Watchmode accepts "movie-<tmdb id>" in place of its own title id, which
    saves a separate id lookup. Returns [] if Watchmode doesn't know the title.

    Each returned source dict includes a 'region' field, so results from
    multiple regions come back in a single flat list — not grouped per region.
    """
    cached = _cache.get((tmdb_id, regions))
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]

    resp = _get_with_retry(f"/title/movie-{tmdb_id}/sources/", {"regions": regions})
    if resp.status_code == 404:
        sources = []
    else:
        resp.raise_for_status()
        sources = resp.json()

    _cache[(tmdb_id, regions)] = (time.monotonic(), sources)
    return sources
