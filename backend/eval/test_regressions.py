"""Offline regression tests: every external API is stubbed, so these are free and deterministic."""
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.graph import nodes
from backend.graph.build import build_graph
from backend.tools import service_map, tmdb, watchmode


REAL_GET_SOURCES = watchmode.get_streaming_sources


def movie(movie_id: int, **overrides) -> dict:
    return {
        "id": movie_id, "title": f"Movie {movie_id}", "overview": "An overview.",
        "vote_average": 7.0, "release_date": "2020-01-01", **overrides,
    }


@pytest.fixture
def world(monkeypatch):
    """A fake outside world; tests tweak its attributes, then run the agent."""
    w = SimpleNamespace(
        constraints={"genres": [], "match_any_genre": False, "max_runtime": None,
                     "min_rating": None, "mood": None},
        pages=[[movie(1), movie(2), movie(3)]],
        sources={}, runtimes={}, pick=1,
        discover_calls=[], source_lookups=[],
    )

    def create(**kwargs):
        if kwargs["tool_choice"]["name"] == nodes.EXTRACT_TOOL_NAME:
            tool_input = w.constraints
        else:
            tool_input = {"recommended_number": w.pick, "explanation": "Because."}
        return SimpleNamespace(
            content=[SimpleNamespace(type="tool_use", input=tool_input)], stop_reason="tool_use",
        )

    def discover(page, **kwargs):
        w.discover_calls.append({"page": page, **kwargs})
        return w.pages[page - 1], len(w.pages)

    def sources(tmdb_id):
        w.source_lookups.append(tmdb_id)
        return w.sources.get(tmdb_id, [])

    monkeypatch.setattr(nodes, "client", SimpleNamespace(messages=SimpleNamespace(create=create)))
    monkeypatch.setattr(tmdb, "get_genre_map", lambda: {"Comedy": 35, "Action": 28})
    monkeypatch.setattr(tmdb, "discover_movies_page", discover)
    monkeypatch.setattr(tmdb, "get_movie_details", lambda i: {"runtime": w.runtimes.get(i)})
    monkeypatch.setattr(tmdb, "get_watch_providers", lambda region: [
        {"provider_id": 8, "provider_name": "Netflix", "logo_path": "/n.png"},
        {"provider_id": 38, "provider_name": "BBC iPlayer", "logo_path": "/b.png"},
    ])
    monkeypatch.setattr(watchmode, "get_streaming_sources", sources)
    return w


@pytest.fixture(autouse=True)
def no_waiting_or_caching(monkeypatch):
    waits = []
    monkeypatch.setattr(watchmode, "_cache", {})
    monkeypatch.setattr(watchmode.time, "sleep", waits.append)
    return waits


NETFLIX = [{"name": "Netflix", "type": "sub"}]
api = TestClient(main.app)


def run_graph():
    return build_graph().invoke({"user_query": "anything", "user_services": []})


def test_broadening_never_counts_the_same_movie_twice(world):
    world.constraints["min_rating"] = 8.0
    world.sources = {1: NETFLIX}
    result = run_graph()
    assert result["search_attempts"] == 1
    assert [m["id"] for m in result["available"]] == [1]
    assert sorted(world.source_lookups) == [1, 2, 3]  # each looked up once, across both searches


def test_does_not_repeat_the_search_when_nothing_can_be_loosened(world):
    result = run_graph()
    assert len(world.discover_calls) == 1
    assert "loosening" not in result["recommendation"]


def test_unknown_runtime_is_skipped_not_fatal(world):
    world.constraints["max_runtime"] = 100
    world.runtimes = {1: None, 2: 0, 3: 95}
    world.sources = {1: NETFLIX, 2: NETFLIX, 3: NETFLIX}
    assert [m["id"] for m in run_graph()["available"]] == [3]


def test_free_sources_count_but_rentals_do_not(world):
    world.sources = {
        1: [{"name": "BBC iPlayer", "type": "free"}],
        2: [{"name": "Amazon", "type": "rent"}],
    }
    assert [m["id"] for m in run_graph()["available"]] == [1]


def test_selected_services_reach_both_apis(world):
    world.sources = {1: NETFLIX, 2: [{"name": "BBC iPlayer", "type": "free"}]}
    body = api.post("/recommend", json={"query": "x", "services": ["BBC iPlayer"]}).json()
    assert world.discover_calls[0]["provider_ids"] == [38]
    assert [m["id"] for m in body["candidates"]] == [2]


def test_unsupported_services_are_rejected_not_ignored(world):
    assert api.post("/recommend", json={"query": "x", "services": ["Nope"]}).status_code == 400


def test_featured_movie_is_the_picked_one_even_with_identical_titles(world):
    world.pages = [[movie(1, title="Dune"), movie(2, title="Dune", release_date="")]]
    world.sources = {1: NETFLIX, 2: NETFLIX}
    world.pick = 2
    featured = api.post("/recommend", json={"query": "x"}).json()["featured_movie"]
    assert featured["id"] == 2
    assert featured["year"] is None


@pytest.mark.parametrize("pick", [None, 0, 99])
def test_no_featured_movie_when_pick_is_null_or_out_of_range(world, pick):
    world.sources = {1: NETFLIX}
    world.pick = pick
    assert api.post("/recommend", json={"query": "x"}).json()["featured_movie"] is None


def test_itvx_matches_the_name_watchmode_uses_on_titles():
    assert "ITV Player" in service_map.to_watchmode_names(["ITVX"])


def _stub_http(monkeypatch, module, handler):
    """Swap a client's transport, keeping its real base URL and headers."""
    monkeypatch.setattr(module, "client", httpx.Client(
        base_url=module.client.base_url, headers=module.client.headers,
        transport=httpx.MockTransport(handler),
    ))


def test_upstream_errors_never_expose_the_api_key(world, monkeypatch, caplog):
    requests = []

    def rate_limited(request):
        requests.append(request)
        return httpx.Response(429)

    _stub_http(monkeypatch, watchmode, rate_limited)
    monkeypatch.setattr(main.graph, "invoke", lambda _: REAL_GET_SOURCES(1))
    response = api.post("/recommend", json={"query": "x"})

    key = watchmode.WATCHMODE_API_KEY
    assert response.status_code == 503
    assert requests[0].headers["X-API-Key"] == key
    for text in (str(requests[0].url), response.text, caplog.text):
        assert key not in text


def test_title_unknown_to_watchmode_has_no_sources(monkeypatch):
    _stub_http(monkeypatch, watchmode, lambda request: httpx.Response(404))
    assert watchmode.get_streaming_sources(1) == []


def test_rate_limit_is_waited_out_and_result_cached(monkeypatch, no_waiting_or_caching):
    responses = [httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=NETFLIX)]
    _stub_http(monkeypatch, watchmode, lambda request: responses.pop(0))
    assert watchmode.get_streaming_sources(1) == NETFLIX
    assert watchmode.get_streaming_sources(1) == NETFLIX  # no responses left: must be cached
    assert no_waiting_or_caching == [7]


@pytest.mark.parametrize("match_any, expected", [(True, "35|28"), (False, "35,28")])
def test_genres_are_joined_as_or_vs_and(monkeypatch, match_any, expected):
    seen = {}

    def handler(request):
        seen.update(request.url.params)
        return httpx.Response(200, json={"results": [], "total_pages": 1})

    _stub_http(monkeypatch, tmdb, handler)
    tmdb.discover_movies_page([35, 28], None, None, page=1, match_any_genre=match_any)
    assert seen["with_genres"] == expected
