"""Settings page: daily limits for new cards and reviews."""

from __future__ import annotations

import streamlit as st

from database.repository import Repository


def render(repo: Repository) -> None:
    st.title("Settings")
    current = repo.get_settings()
    with st.form("limits"):
        new_per_day = st.number_input("New cards per day", 0, 500, current["new_per_day"])
        reviews_per_day = st.number_input(
            "Maximum reviews per day", 0, 2000, current["reviews_per_day"]
        )
        if st.form_submit_button("Save settings"):
            repo.set_setting("new_per_day", int(new_per_day))
            repo.set_setting("reviews_per_day", int(reviews_per_day))
            st.success("Settings saved.")
    st.caption(f"{repo.count_due()} cards are due today with these limits.")
