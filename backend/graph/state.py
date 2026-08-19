from typing import TypedDict


class MovieNightState(TypedDict):
    user_query: str
    user_services: list[str]   # List of streaming services the user is subscribed to
    constraints: dict          # genre_ids, max_runtime, min_rating, mood
    tmdb_page_depth: int
    tmdb_total_pages: int
    search_attempts: int
    broaden_log: list[str]
    candidates: list[dict]
    available: list[dict]
    recommended_title: str | None
    recommendation: str