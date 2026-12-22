import logging

import anthropic
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.graph.build import build_graph
from backend.graph.nodes import LLMResponseError
from backend.tools import tmdb, service_map
from backend.config import WATCHMODE_REGION

logger = logging.getLogger(__name__)

UPSTREAM_ERRORS = (httpx.HTTPError, anthropic.APIError, LLMResponseError)


def upstream_failure(error: Exception) -> HTTPException:
    """Log the current exception and build a response that reveals none of it."""
    logger.exception("Upstream API call failed")
    if isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 429:
        return HTTPException(
            status_code=503,
            detail="Too many searches in a short time. Please wait a minute and try again.",
        )
    return HTTPException(
        status_code=502,
        detail="A movie data or AI service isn't responding properly. Please try again shortly.",
    )


app = FastAPI(title="Movie Night Planner")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501"],
    allow_methods=["*"],
    allow_headers=["*"],
)

graph = build_graph()


class RecommendRequest(BaseModel):
    query: str
    services: list[str] = []


class MovieResult(BaseModel):
    id: int
    title: str
    year: str | None = None
    rating: float | None = None
    overview: str
    services: list[str]
    poster_path: str | None = None


class RecommendResponse(BaseModel):
    recommendation: str
    featured_movie: MovieResult | None
    constraints: dict
    broaden_log: list[str]
    candidates: list[MovieResult]

class ProviderInfo(BaseModel):
    provider_id: int
    provider_name: str
    logo_path: str


def to_movie_result(m: dict) -> MovieResult:
    return MovieResult(
        id=m["id"],
        title=m["title"],
        year=(m.get("release_date") or "")[:4] or None,
        rating=m.get("vote_average"),
        overview=m.get("overview") or "",
        services=sorted({s["name"] for s in m["sources"]}),
        poster_path=m.get("poster_path"),
    )


@app.get("/providers", response_model=list[ProviderInfo])
def providers():
    try:
        results = tmdb.get_watch_providers(region=WATCHMODE_REGION)
    except UPSTREAM_ERRORS as e:
        raise upstream_failure(e) from None
    # Only surface providers we can actually translate to a Watchmode name —
    # showing a logo we can't filter against would silently return nothing.
    return [
        ProviderInfo(
            provider_id=p["provider_id"],
            provider_name=p["provider_name"],
            logo_path=p["logo_path"],
        )
        for p in results
        if p["provider_name"] in service_map.TMDB_TO_WATCHMODE_NAME and p.get("logo_path")
    ]


@app.post("/recommend", response_model=RecommendResponse)
def recommend(payload: RecommendRequest):
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    watchmode_services = service_map.to_watchmode_names(payload.services)
    if payload.services and not watchmode_services:
        # An empty list means "any service", so don't let unknown names become one.
        raise HTTPException(status_code=400, detail="None of those streaming services are supported")

    try:
        provider_ids = [
            p["provider_id"]
            for p in (tmdb.get_watch_providers(region=WATCHMODE_REGION) if watchmode_services else [])
            if p["provider_name"] in payload.services
            and p["provider_name"] in service_map.TMDB_TO_WATCHMODE_NAME
        ]
        result = graph.invoke({
            "user_query": payload.query,
            "user_services": watchmode_services,
            "provider_ids": provider_ids,
        })
    except UPSTREAM_ERRORS as e:
        raise upstream_failure(e) from None

    recommended = result["recommended_movie"]
    return RecommendResponse(
        recommendation=result["recommendation"],
        featured_movie=to_movie_result(recommended) if recommended else None,
        constraints=result["constraints"],
        broaden_log=result["broaden_log"],
        candidates=[to_movie_result(m) for m in result["available"]],
    )


@app.get("/health")
def health():
    return {"status": "ok"}