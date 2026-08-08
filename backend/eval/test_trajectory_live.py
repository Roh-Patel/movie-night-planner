import pytest
from backend.graph.build import build_graph

app = build_graph()


@pytest.mark.live
def test_easy_query_succeeds_without_looping():
    result = app.invoke({"user_query": "A movie", "user_services": []})
    assert result["recommendation"]
    assert result["search_attempts"] == 0
    assert result["tmdb_page_depth"] == 1


@pytest.mark.live
def test_deliberately_extreme_query_still_terminates():
    result = app.invoke({
        "user_query": "A musical under 20 minutes rated above 9.9",
        "user_services": [],
    })
    assert result["recommendation"]  # never crashes, always produces something
    assert result["search_attempts"] <= 2
    assert result["tmdb_page_depth"] <= 4


@pytest.mark.live
def test_impossible_service_selection_still_terminates():
    # user_services is never broadened, so this specifically checks that
    # exhausting both loops with zero availability still resolves cleanly
    # instead of hanging or crashing.
    result = app.invoke({"user_query": "A comedy", "user_services": ["NotARealService"]})
    assert result["recommendation"]
    assert result["search_attempts"] <= 2
    assert result["tmdb_page_depth"] <= 4