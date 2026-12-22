import pytest
from backend.graph.nodes import parse_constraints_node
from backend.tools.tmdb import get_genre_map
from backend.eval.constraint_test_cases import TEST_CASES, ConstraintTestCase


@pytest.fixture(scope="module")
def genre_id_to_name():
    return {v: k for k, v in get_genre_map().items()}


@pytest.mark.live
@pytest.mark.parametrize("case", TEST_CASES, ids=[c.query for c in TEST_CASES])
def test_constraint_extraction(case: ConstraintTestCase, genre_id_to_name):
    result = parse_constraints_node({"user_query": case.query})
    c = result["constraints"]

    extracted_genres = {
        genre_id_to_name[gid] for gid in c["genre_ids"] if gid in genre_id_to_name
    }

    assert extracted_genres == case.expected_genres, (
        f"genres: expected {case.expected_genres}, got {extracted_genres}"
    )
    if len(case.expected_genres) > 1:  # AND vs. OR is meaningless for a single genre
        assert c["match_any_genre"] == case.expects_any_genre
    assert c["max_runtime"] == case.expected_max_runtime, (
        f"max_runtime: expected {case.expected_max_runtime}, got {c['max_runtime']}"
    )
    assert c["min_rating"] == case.expected_min_rating, (
        f"min_rating: expected {case.expected_min_rating}, got {c['min_rating']}"
    )

    mood_present = c["mood"] is not None
    assert mood_present == case.expects_mood, (
        f"mood presence: expected {case.expects_mood}, got {mood_present} (value: {c['mood']!r})"
    )