import pytest
from backend.graph.nodes import rank_and_explain_node
from backend.eval.judge import judge_recommendation
from backend.eval.recommendation_test_cases import TEST_CASES


@pytest.mark.live
@pytest.mark.parametrize("case", TEST_CASES, ids=[c.name for c in TEST_CASES])
def test_recommendation_quality(case):
    state = {
        "user_query": case.query,
        "constraints": {"mood": case.mood},
        "broaden_log": case.broaden_log,
        "available": case.candidates,
    }
    result = rank_and_explain_node(state)
    recommendation = result["recommendation"]

    verdict = judge_recommendation(
        query=case.query,
        constraints=state["constraints"],
        broaden_log=case.broaden_log,
        available=case.candidates,
        recommendation_text=recommendation,
    )

    assert verdict["grounded"], f"Not grounded: {verdict['reasoning']}\n\n{recommendation}"

    assert verdict["mood_appropriately_handled"] == case.expect_mood_handled, (
        f"mood handling mismatch: {verdict['reasoning']}\n\n{recommendation}"
    )

    assert verdict["broaden_disclosed"] == case.expect_broaden_disclosed, (
        f"broaden disclosure mismatch: {verdict['reasoning']}\n\n{recommendation}"
    )

    made_pick = verdict["recommended_title"] is not None
    assert made_pick == case.expect_pick, (
        f"pick expectation mismatch (expected pick={case.expect_pick}): "
        f"{verdict['reasoning']}\n\n{recommendation}"
    )
