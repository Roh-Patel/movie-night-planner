from backend.graph.build import route_after_check
from backend.graph.nodes import broaden_constraints_node, deepen_search_node


def _state(**overrides):
    """Build a minimal state dict with sensible defaults, overridden per test."""
    base = {
        "available": [],
        "tmdb_page_depth": 1,
        "tmdb_total_pages": 10,
        "search_attempts": 0,
        "constraints": {"genre_ids": [35]},
    }
    base.update(overrides)
    return base


def test_routes_to_rank_when_enough_available():
    state = _state(available=[{}, {}, {}])
    assert route_after_check(state) == "rank"


def test_routes_to_deepen_when_pages_remain():
    state = _state(available=[{}], tmdb_page_depth=1, tmdb_total_pages=10)
    assert route_after_check(state) == "deepen"


def test_routes_to_broaden_once_pages_hit_cap():
    state = _state(available=[{}], tmdb_page_depth=4, tmdb_total_pages=10, search_attempts=0)
    assert route_after_check(state) == "broaden"


def test_routes_to_broaden_when_tmdb_has_no_more_pages():
    # only 2 pages exist total, we're on page 2 — can't deepen further
    # even though we haven't hit the page-4 cap
    state = _state(available=[{}], tmdb_page_depth=2, tmdb_total_pages=2, search_attempts=0)
    assert route_after_check(state) == "broaden"


def test_routes_to_rank_when_fully_exhausted():
    state = _state(available=[], tmdb_page_depth=4, tmdb_total_pages=10, search_attempts=2)
    assert route_after_check(state) == "rank"


def test_routes_to_rank_when_nothing_left_to_broaden():
    state = _state(tmdb_page_depth=4, constraints={"genre_ids": [], "max_runtime": None, "min_rating": None})
    assert route_after_check(state) == "rank"


def test_broaden_drops_rating_first():
    state = _state(constraints={"min_rating": 8.0, "max_runtime": 90, "genre_ids": [35]})
    result = broaden_constraints_node(state)
    assert result["constraints"]["min_rating"] is None
    assert result["constraints"]["max_runtime"] == 90  # untouched — rating was dropped, not this
    assert "rating" in result["broaden_log"][0]


def test_broaden_extends_runtime_when_rating_already_gone():
    state = _state(constraints={"min_rating": None, "max_runtime": 90, "genre_ids": [35]})
    result = broaden_constraints_node(state)
    assert result["constraints"]["max_runtime"] == 120
    assert result["constraints"]["genre_ids"] == [35]  # untouched


def test_broaden_drops_genre_last():
    state = _state(constraints={"min_rating": None, "max_runtime": None, "genre_ids": [35]})
    result = broaden_constraints_node(state)
    assert result["constraints"]["genre_ids"] == []


def test_broaden_resets_page_depth():
    state = _state(constraints={"min_rating": 8.0, "max_runtime": None, "genre_ids": []}, tmdb_page_depth=3)
    result = broaden_constraints_node(state)
    assert result["tmdb_page_depth"] == 1


def test_deepen_increments_page():
    state = _state(tmdb_page_depth=2)
    result = deepen_search_node(state)
    assert result["tmdb_page_depth"] == 3