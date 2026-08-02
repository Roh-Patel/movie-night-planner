from typing import TypedDict


class MovieNightState(TypedDict):
    user_query: str
    constraints: dict          # genre_ids, max_runtime, min_rating, mood
    search_attempts: int
    broaden_log: list[str]
    candidates: list[dict]
    available: list[dict]
    recommendation: str