from dataclasses import dataclass


@dataclass
class ConstraintTestCase:
    query: str
    expected_genres: set[str]          # TMDB genre names; empty set = no genre expected
    expected_max_runtime: int | None
    expected_min_rating: float | None
    expects_mood: bool                 # True if a non-null mood should be extracted
    expects_any_genre: bool = False    # True if multiple genres are alternatives (OR, not AND)


TEST_CASES = [
    ConstraintTestCase(
        query="Something scary but not too gory, under 100 minutes",
        expected_genres={"Horror"},
        expected_max_runtime=100,
        expected_min_rating=None,
        expects_mood=True,
    ),
    ConstraintTestCase(
        query="A lighthearted comedy for date night",
        expected_genres={"Comedy"},
        expected_max_runtime=None,
        expected_min_rating=None,
        expects_mood=True,
    ),
    ConstraintTestCase(
        query="An action movie rated at least 7.5",
        expected_genres={"Action"},
        expected_max_runtime=None,
        expected_min_rating=7.5,
        expects_mood=False,
    ),
    ConstraintTestCase(
        query="Something under 90 minutes for tonight",
        expected_genres=set(),
        expected_max_runtime=90,
        expected_min_rating=None,
        expects_mood=False,
    ),
    ConstraintTestCase(
        query="A comedy or an action movie, doesn't matter which",
        expected_genres={"Comedy", "Action"},
        expected_max_runtime=None,
        expected_min_rating=None,
        expects_mood=False,
        expects_any_genre=True,
    ),
    ConstraintTestCase(
        query="High-rated sci-fi, at least an 8",
        expected_genres={"Science Fiction"},
        expected_max_runtime=None,
        expected_min_rating=8.0,
        expects_mood=False,
    ),
    ConstraintTestCase(
        query="Just surprise me, nothing specific",
        expected_genres=set(),
        expected_max_runtime=None,
        expected_min_rating=None,
        expects_mood=False,
    ),
    ConstraintTestCase(
        query="A documentary under two hours",
        expected_genres={"Documentary"},
        expected_max_runtime=120,
        expected_min_rating=None,
        expects_mood=False,
    ),
    ConstraintTestCase(
        query="Something thought-provoking, not just background noise",
        expected_genres=set(),
        expected_max_runtime=None,
        expected_min_rating=None,
        expects_mood=True,
    ),
    ConstraintTestCase(
        query="An animated family movie, nothing too scary for kids",
        expected_genres={"Animation", "Family"},
        expected_max_runtime=None,
        expected_min_rating=None,
        expects_mood=True,
    ),
    ConstraintTestCase(
        query="A romance under 105 minutes rated above 6.5, something sweet not cheesy",
        expected_genres={"Romance"},
        expected_max_runtime=105,
        expected_min_rating=6.5,
        expects_mood=True,
    ),
    ConstraintTestCase(
        query="A thriller, but not gory or gratuitously violent",
        expected_genres={"Thriller"},
        expected_max_runtime=None,
        expected_min_rating=None,
        expects_mood=True,
    ),
]