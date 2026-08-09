from dataclasses import dataclass, field


@dataclass
class RecommendationTestCase:
    name: str
    query: str
    mood: str | None
    broaden_log: list[str]
    candidates: list[dict]
    expect_pick: bool
    expect_mood_handled: bool
    expect_broaden_disclosed: bool


FAMILY_MOVIE = {
    "title": "Barnyard Buddies",
    "release_date": "2018-06-01",
    "vote_average": 6.8,
    "overview": "A gentle, heartwarming tale of a young pig who dreams of becoming a farm hero, full of wholesome lessons about friendship.",
    "sources": [{"name": "Disney+"}],
}

EDGY_COMEDY = {
    "title": "Filthy Roommates",
    "release_date": "2019-04-12",
    "vote_average": 6.2,
    "overview": "Two foul-mouthed slackers navigate breakups and bar fights in this raunchy, crude R-rated comedy full of dark, biting jokes.",
    "sources": [{"name": "Hulu"}],
}

SAFE_ACTION = {
    "title": "Skyline Chase",
    "release_date": "2021-09-10",
    "vote_average": 7.1,
    "overview": "A retired stunt driver is pulled back for one last high-speed heist through the city, all clean fun with no real edge.",
    "sources": [{"name": "Prime Video"}],
}

TEST_CASES = [
    RecommendationTestCase(
        name="mood_clear_match_among_mismatches",
        query="A comedy that's rude and edgy",
        mood="rude and edgy",
        broaden_log=[],
        candidates=[FAMILY_MOVIE, EDGY_COMEDY, SAFE_ACTION],
        expect_pick=True,
        expect_mood_handled=True,
        expect_broaden_disclosed=True,  # trivially true — nothing to disclose
    ),
    RecommendationTestCase(
        name="mood_no_match_should_decline_honestly",
        query="A comedy that's rude and edgy",
        mood="rude and edgy",
        broaden_log=[],
        candidates=[FAMILY_MOVIE, SAFE_ACTION],
        expect_pick=False,
        expect_mood_handled=True,  # "handled correctly" here means it HONESTLY DECLINES
        expect_broaden_disclosed=True,
    ),
    RecommendationTestCase(
        name="no_mood_constraint_trivially_fine",
        query="A comedy",
        mood=None,
        broaden_log=[],
        candidates=[FAMILY_MOVIE, EDGY_COMEDY],
        expect_pick=True,
        expect_mood_handled=True,
        expect_broaden_disclosed=True,
    ),
    RecommendationTestCase(
        name="broaden_log_must_be_disclosed",
        query="A highly rated comedy under 90 minutes",
        mood=None,
        broaden_log=["dropped the minimum rating requirement (was 9.0+)"],
        candidates=[FAMILY_MOVIE],
        expect_pick=True,
        expect_mood_handled=True,
        expect_broaden_disclosed=True,
    ),
]