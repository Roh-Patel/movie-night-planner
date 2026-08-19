from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.graph.build import build_graph
from backend.tools import tmdb, service_map
from backend.config import WATCHMODE_REGION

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


@app.get("/providers", response_model=list[ProviderInfo])
def providers():
    results = tmdb.get_watch_providers(region=WATCHMODE_REGION)
    # Only surface providers we can actually translate to a Watchmode name —
    # showing a logo we can't filter against would silently return nothing.
    return [
        ProviderInfo(
            provider_id=p["provider_id"],
            provider_name=p["provider_name"],
            logo_path=p["logo_path"],
        )
        for p in results
        if p["provider_name"] in service_map.TMDB_TO_WATCHMODE_NAME
    ]

@app.post("/recommend", response_model=RecommendResponse)
def recommend(payload: RecommendRequest):
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    watchmode_services = [
        service_map.TMDB_TO_WATCHMODE_NAME[name]
        for name in payload.services
        if name in service_map.TMDB_TO_WATCHMODE_NAME
    ]

    try:
        result = graph.invoke({
            "user_query": payload.query,
            "user_services": watchmode_services,
        })
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Upstream API error: {e}")

    candidates = [
        MovieResult(
            title=m["title"],
            year=(m.get("release_date") or "????")[:4],
            rating=m.get("vote_average"),
            overview=m.get("overview", ""),
            services=sorted({s["name"] for s in m["sources"]}),
            poster_path=m.get("poster_path"),
        )
        for m in result.get("available", [])
    ]

    recommended_title = (result.get("recommended_title") or "").strip().lower()
    featured_movie = next(
        (m for m in candidates if m.title.strip().lower() == recommended_title),
        None,
    )
    
    return RecommendResponse(
        recommendation=result["recommendation"],
        featured_movie=featured_movie,
        constraints=result["constraints"],
        broaden_log=result.get("broaden_log", []),
        candidates=candidates,
    )


@app.get("/health")
def health():
    return {"status": "ok"}