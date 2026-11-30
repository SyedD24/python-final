"""Dashboard page: interactive Plotly charts built from the review history."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

from core import stats
from database.repository import Repository


def render(repo: Repository) -> None:
    st.title("Progress dashboard")
    reviews = repo.reviews_dataframe()
    cards = repo.cards_dataframe()
    if reviews.empty:
        st.info("Complete some reviews and your progress charts will appear here.")
        return

    f1, f2 = st.columns(2)
    deck = f1.selectbox("Deck", ["All decks", *sorted(reviews["deck"].unique())])
    span = f2.selectbox(
        "Date range", ["Last 14 days", "Last 30 days", "Last 90 days", "All time"], index=1
    )
    if deck != "All decks":
        reviews = reviews[reviews["deck"] == deck]
        cards = cards[cards["deck"] == deck]
    if span != "All time":
        start = date.today() - timedelta(days=int(span.split()[1]))
        reviews = reviews[pd.to_datetime(reviews["reviewed_at"]).dt.date >= start]

    m1, m2, m3 = st.columns(3)
    m1.metric("Reviews", len(reviews))
    m2.metric("Retention rate", f"{stats.retention_rate(reviews):.0%}")
    m3.metric("Study streak", f"{stats.study_streak(repo.reviews_dataframe())} days")

    left, right = st.columns(2)
    per_day = stats.reviews_per_day(reviews)
    left.plotly_chart(
        px.bar(per_day, x="day", y="reviews", title="Reviews per day"), width="stretch"
    )
    daily = reviews.assign(day=pd.to_datetime(reviews["reviewed_at"]).dt.date)
    retention = (
        daily.groupby("day")["quality"]
        .apply(lambda q: (q >= 3).mean())
        .reset_index(name="retention")
    )
    right.plotly_chart(
        px.line(
            retention,
            x="day",
            y="retention",
            markers=True,
            title="Daily retention rate",
            range_y=[0, 1],
        ),
        width="stretch",
    )

    left, right = st.columns(2)
    counts = stats.maturity_counts(cards)
    left.plotly_chart(
        px.pie(
            names=list(counts), values=list(counts.values()), hole=0.45, title="Cards by maturity"
        ),
        width="stretch",
    )
    weak = stats.weakest(reviews, by="tag")
    if weak.empty:
        right.info("Not enough reviews per tag yet.")
    else:
        right.plotly_chart(
            px.bar(
                weak, x="retention", y="tag", orientation="h", range_x=[0, 1], title="Weakest tags"
            ),
            width="stretch",
        )
    st.subheader("Weakest decks")
    st.dataframe(stats.weakest(reviews, by="deck"), hide_index=True, width="stretch")
