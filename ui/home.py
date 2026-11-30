"""Home page: a 'cards due today' summary."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core import stats
from database.repository import Repository


def render(repo: Repository) -> None:
    st.title("Welcome back")
    st.caption("Turn your notes into flashcards and review them at the right time.")

    due = repo.get_due_cards()
    cards = repo.cards_dataframe()
    reviews = repo.reviews_dataframe()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Cards due today", len(due))
    c2.metric("Total cards", len(cards))
    c3.metric("Decks", len(repo.list_decks()))
    c4.metric("Study streak", f"{stats.study_streak(reviews)} days")

    st.subheader("Due today by deck")
    if not due:
        st.info("Nothing is due right now. Generate new cards or come back tomorrow.")
        return
    deck_names = {d.id: d.name for d in repo.list_decks()}
    table = pd.Series([deck_names[c.deck_id] for c in due]).value_counts()
    st.dataframe(
        table.rename_axis("Deck").reset_index(name="Due"),
        hide_index=True,
        width="stretch",
    )
    st.write("Open **Review** in the sidebar to start a session.")
