from datetime import date, datetime

import pandas as pd

from core import stats


def frame(rows):
    return pd.DataFrame(rows, columns=["reviewed_at", "quality", "deck", "tags"])


REVIEWS = frame(
    [
        (datetime(2026, 12, 1, 9), 5, "A", "x"),
        (datetime(2026, 12, 1, 10), 4, "A", "x,y"),
        (datetime(2026, 12, 2, 9), 4, "B", "y"),
        (datetime(2026, 12, 3, 9), 1, "B", "y"),
    ]
)


def test_reviews_per_day_counts():
    out = stats.reviews_per_day(REVIEWS)
    assert out["reviews"].tolist() == [2, 1, 1]


def test_retention_rate():
    assert stats.retention_rate(REVIEWS) == 0.75
    assert stats.retention_rate(REVIEWS.iloc[0:0]) == 0.0


def test_study_streak_counts_consecutive_days():
    assert stats.study_streak(REVIEWS, today=date(2026, 12, 3)) == 3
    assert stats.study_streak(REVIEWS, today=date(2026, 12, 4)) == 3  # studied yesterday
    assert stats.study_streak(REVIEWS, today=date(2026, 12, 9)) == 0
    assert stats.study_streak(REVIEWS.iloc[0:0]) == 0


def test_maturity_counts():
    cards = pd.DataFrame(
        {
            "last_reviewed": [None, datetime(2026, 12, 1), datetime(2026, 12, 1)],
            "interval": [0, 6, 30],
        }
    )
    assert stats.maturity_counts(cards) == {"New": 1, "Learning": 1, "Mature": 1}
    assert stats.maturity_counts(cards.iloc[0:0]) == {"New": 0, "Learning": 0, "Mature": 0}


def test_weakest_decks_and_tags():
    decks = stats.weakest(REVIEWS, by="deck", min_reviews=2)
    assert decks.iloc[0]["deck"] == "B"
    tags = stats.weakest(REVIEWS, by="tag", min_reviews=2)
    assert set(tags["tag"]) == {"x", "y"}
    assert stats.weakest(REVIEWS.iloc[0:0]).empty
