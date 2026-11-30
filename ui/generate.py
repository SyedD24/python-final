"""Generate page: notes in, suggested flashcards out (accept / edit / reject)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core import io_utils
from core.generator import generate_cards, load_nlp
from database.repository import Repository


@st.cache_resource(show_spinner="Loading language model...")
def _warm_model():
    return load_nlp()


def render(repo: Repository) -> None:
    st.title("Generate flashcards")
    st.caption(
        "Paste or upload notes, click Generate, then accept, edit or reject each suggestion."
    )
    _warm_model()

    upload = st.file_uploader("Upload notes (.txt or .md)", type=["txt", "md"])
    default = io_utils.decode_upload(upload.getvalue()) if upload else ""
    notes = st.text_area("Study notes", value=default, height=220, key=f"notes_{bool(upload)}")
    c1, c2 = st.columns(2)
    limit = c1.slider("Maximum suggestions", 5, 60, 30)
    deck_name = c2.text_input("Save accepted cards to deck", "My First Deck")

    if st.button("Generate", type="primary"):
        suggestions = generate_cards(notes, max_cards=limit)
        st.session_state["suggestions"] = pd.DataFrame(
            [
                {
                    "Accept": True,
                    "Type": s.card_type,
                    "Front": s.front,
                    "Back": s.back,
                    "Confidence": s.confidence,
                }
                for s in suggestions
            ]
        )
        if not suggestions:
            st.warning("No flashcards could be generated from that text.")

    table = st.session_state.get("suggestions")
    if table is None or table.empty:
        return
    st.subheader(f"{len(table)} suggested cards")
    edited = st.data_editor(
        table,
        hide_index=True,
        width="stretch",
        disabled=["Type", "Confidence"],
        column_config={
            "Accept": st.column_config.CheckboxColumn(width="small"),
            "Confidence": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f"),
        },
        key="suggestion_editor",
    )
    accepted = edited[edited["Accept"]]
    if st.button(f"Add {len(accepted)} accepted cards to '{deck_name}'"):
        deck = repo.get_or_create_deck(deck_name)
        rows = [
            {"front": r.Front, "back": r.Back, "card_type": r.Type, "tags": "generated"}
            for r in accepted.itertuples()
        ]
        report = repo.import_rows(deck.id, rows)
        st.success(f"Added {report.added} cards ({report.duplicates} duplicates skipped).")
        st.session_state.pop("suggestions", None)
