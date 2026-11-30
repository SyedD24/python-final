"""Dashboard statistics computed with pandas (no UI or database code here)."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

PASSING = 3
MATURE_INTERVAL = 21  # days; Anki uses the same convention for "mature" cards


def reviews_per_day(reviews: pd.DataFrame) -> pd.DataFrame:
    if reviews.empty:
        return pd.DataFrame(columns=["day", "reviews"])
    days = pd.to_datetime(reviews["reviewed_at"]).dt.date
    out = days.value_counts().sort_index().rename_axis("day").reset_index(name="reviews")
    return out


def retention_rate(reviews: pd.DataFrame) -> float:
    """Share of reviews rated 3 or higher (0.0 when there are no reviews)."""
    if reviews.empty:
        return 0.0
    return float((reviews["quality"] >= PASSING).mean())


def study_streak(reviews: pd.DataFrame, today: date | None = None) -> int:
    """Consecutive days (ending today or yesterday) with at least one review."""
    if reviews.empty:
        return 0
    today = today or date.today()
    studied = set(pd.to_datetime(reviews["reviewed_at"]).dt.date)
    day = today if today in studied else today - timedelta(days=1)
    streak = 0
    while day in studied:
        streak += 1
        day -= timedelta(days=1)
    return streak


def maturity_counts(cards: pd.DataFrame) -> dict[str, int]:
    """Count cards as new (never reviewed), learning (<21 day interval) or mature."""
    if cards.empty:
        return {"New": 0, "Learning": 0, "Mature": 0}
    new = int(cards["last_reviewed"].isna().sum())
    reviewed = cards[cards["last_reviewed"].notna()]
    mature = int((reviewed["interval"] >= MATURE_INTERVAL).sum())
    return {"New": new, "Learning": len(reviewed) - mature, "Mature": mature}


def weakest(
    reviews: pd.DataFrame, by: str = "deck", min_reviews: int = 3, top: int = 5
) -> pd.DataFrame:
    """Decks or tags with the lowest retention. ``by`` is 'deck' or 'tag'."""
    if reviews.empty:
        return pd.DataFrame(columns=[by, "retention", "reviews"])
    frame = reviews.copy()
    if by == "tag":
        frame["tag"] = frame["tags"].fillna("").str.split(",")
        frame = frame.explode("tag")
        frame["tag"] = frame["tag"].str.strip()
        frame = frame[frame["tag"] != ""]
    grouped = (
        frame.assign(passed=frame["quality"] >= PASSING)
        .groupby(by)
        .agg(retention=("passed", "mean"), reviews=("passed", "size"))
        .reset_index()
    )
    grouped = grouped[grouped["reviews"] >= min_reviews]
    return grouped.sort_values(["retention", "reviews"]).head(top).reset_index(drop=True)
