"""Smart Study Assistant - Streamlit entry point.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import os

import streamlit as st

from database.repository import Repository
from ui import dashboard, decks, generate, home, review, settings

DB_PATH = os.environ.get("SSA_DB_PATH", "study_assistant.db")

PAGES = {
    "Home": home.render,
    "Decks": decks.render,
    "Generate": generate.render,
    "Review": review.render,
    "Dashboard": dashboard.render,
    "Settings": settings.render,
}


@st.cache_resource
def get_repository() -> Repository:
    """One repository (and database engine) shared by every page and rerun."""
    return Repository(f"sqlite:///{DB_PATH}")


def main() -> None:
    st.set_page_config(page_title="Smart Study Assistant", page_icon=":brain:", layout="wide")
    repo = get_repository()
    st.sidebar.title("Smart Study Assistant")
    page = st.sidebar.radio("Navigate", list(PAGES), key="page")
    st.sidebar.caption(f"{repo.count_due()} cards due today")
    PAGES[page](repo)


main()
