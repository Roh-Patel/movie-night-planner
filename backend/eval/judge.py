import anthropic
from anthropic.types import ToolParam
from backend.config import ANTHROPIC_API_KEY
from backend.graph.nodes import format_candidates_for_prompt

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

JUDGE_TOOL_NAME = "judge_recommendation"

JUDGE_TOOL: ToolParam = {
    "name": JUDGE_TOOL_NAME,
    "description": "Evaluate a movie recommendation response against the shortlist and constraints it was generated from.",
    "input_schema": {
        "type": "object",
        "properties": {
            "recommended_title": {
                "type": ["string", "null"],
                "description": "The movie title the recommendation endorses, or null if it declines to pick one.",
            },
            "grounded": {
                "type": "boolean",
                "description": "True only if every movie and streaming service mentioned actually appears in the provided shortlist — no invented titles or services.",
            },
            "mood_appropriately_handled": {
                "type": "boolean",
                "description": (
                    "True if: (a) a mood/tone requirement was stated and the pick genuinely "
                    "fits it based on its overview, or (b) a mood requirement was stated and "
                    "none of the candidates fit it and the response honestly says so instead "
                    "of forcing a pick, or (c) no mood requirement was stated at all."
                ),
            },
            "broaden_disclosed": {
                "type": "boolean",
                "description": "True if the search was never broadened, or it was broadened and the response clearly mentions filters were relaxed.",
            },
            "reasoning": {
                "type": "string",
                "description": "One or two sentences explaining the verdicts above.",
            },
        },
        "required": [
            "recommended_title", "grounded", "mood_appropriately_handled",
            "broaden_disclosed", "reasoning",
        ],
    },
}


def judge_recommendation(
    query: str, constraints: dict, broaden_log: list[str],
    available: list[dict], recommendation_text: str,
) -> dict:
    prompt = (
        f"Original user request: {query}\n"
        f"Constraints used: {constraints}\n"
        f"Broaden log: {broaden_log or 'none'}\n\n"
        f"Shortlist shown to the recommender:\n{format_candidates_for_prompt(available)}\n\n"
        f"Recommendation produced:\n{recommendation_text}\n\n"
        "Evaluate this recommendation against the rubric."
    )
    response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=400,
        tools=[JUDGE_TOOL],
        tool_choice={"type": "tool", "name": JUDGE_TOOL_NAME},
        messages=[{"role": "user", "content": prompt}],
    )
    block = next(b for b in response.content if b.type == "tool_use")
    return block.input
