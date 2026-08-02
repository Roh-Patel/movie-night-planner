from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.graph.build import build_graph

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


class MovieResult(BaseModel):
    title: str
    year: str | None = None
    rating: float | None = None
    overview: str
    services: list[str]


class RecommendResponse(BaseModel):
    recommendation: str
    constraints: dict
    broaden_log: list[str]
    candidates: list[MovieResult]


@app.post("/recommend", response_model=RecommendResponse)
def recommend(payload: RecommendRequest):
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        result = graph.invoke({"user_query": payload.query})
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Upstream API error: {e}")

    candidates = [
        MovieResult(
            title=m["title"],
            year=(m.get("release_date") or "????")[:4],
            rating=m.get("vote_average"),
            overview=m.get("overview", ""),
            services=sorted({s["name"] for s in m["sources"]}),
        )
        for m in result.get("available", [])
    ]

    return RecommendResponse(
        recommendation=result["recommendation"],
        constraints=result["constraints"],
        broaden_log=result.get("broaden_log", []),
        candidates=candidates,
    )


@app.get("/health")
def health():
    return {"status": "ok"}