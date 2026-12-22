from typing import TypedDict


class MovieNightState(TypedDict):
    user_query: str
    user_services: list[str]   # List of streaming services the user is subscribed to
    provider_ids: list[int]    # TMDB ids of those same services
    constraints: dict          # genre_ids, match_any_genre, max_runtime, min_rating, mood
    tmdb_page_depth: int
    tmdb_total_pages: int
    search_attempts: int
    broaden_log: list[str]
    checked_ids: list[int]     # TMDB ids already looked up, so no movie is processed twice
    candidates: list[dict]
    available: list[dict]
    recommended_movie: dict | None
    recommendation: str