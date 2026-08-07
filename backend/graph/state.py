from typing import TypedDict


class MovieNightState(TypedDict):
    user_query: str
    user_services: list[str]   # List of streaming services the user is subscribed to
    constraints: dict          # genre_ids, max_runtime, min_rating, mood
    search_attempts: int
    broaden_log: list[str]
    candidates: list[dict]
    available: list[dict]
    recommendation: str