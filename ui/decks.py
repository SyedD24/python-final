"""Decks page: deck management, card editing, search/filter, import and export."""

from __future__ import annotations

import streamlit as st

from core import io_utils
from database.repository import STATUSES, Repository


def _deck_picker(repo: Repository):
    decks = repo.list_decks()
    if not decks:
        st.info("Create your first deck below.")
        return None
    names = {d.name: d for d in decks}
    return names[st.selectbox("Deck", list(names), key="decks_deck")]


def _deck_forms(repo: Repository) -> None:
    with st.expander("Create, rename or delete a deck", expanded=not repo.list_decks()):
        with st.form("new_deck", clear_on_submit=True):
            name = st.text_input("New deck name")
            if st.form_submit_button("Create deck"):
                try:
                    repo.create_deck(name)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


def _card_forms(repo: Repository, deck) -> None:
    with st.expander("Add a card"):
        with st.form("add_card", clear_on_submit=True):
            front = st.text_area("Front")
            back = st.text_area("Back")
            tags = st.text_input("Tags (comma separated)")
            if st.form_submit_button("Add card"):
                try:
                    if repo.add_card(deck.id, front, back, tags) is None:
                        st.warning("That card already exists in this deck.")
                    else:
                        st.success("Card added.")
                        st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


def _cards_tab(repo: Repository, deck) -> None:
    left, mid, right = st.columns([3, 2, 2])
    query = left.text_input("Search cards", placeholder="keyword...")
    tag = mid.text_input("Tag filter")
    status = right.selectbox("Status", STATUSES)
    cards = repo.search_cards(query, deck.id, tag, status)
    st.caption(f"{len(cards)} card(s) found")
    for card in cards[:50]:
        label = f"{card.front[:90]}  [{card.card_type}]"
        with st.expander(label):
            with st.form(f"edit_{card.id}"):
                front = st.text_area("Front", card.front)
                back = st.text_area("Back", card.back)
                tags = st.text_input("Tags", card.tags)
                suspended = st.checkbox("Suspended", card.suspended)
                save, delete = st.columns(2)
                if save.form_submit_button("Save changes"):
                    repo.update_card(
                        card.id, front=front, back=back, tags=tags, suspended=suspended
                    )
                    st.rerun()
                if delete.form_submit_button("Delete card"):
                    repo.delete_card(card.id)
                    st.rerun()
            st.caption(
                f"Interval {card.interval} d | ease {card.ease_factor:.2f} | due {card.due_date}"
            )


def _import_export_tab(repo: Repository, deck) -> None:
    st.subheader("Export")
    cards = repo.search_cards(deck_id=deck.id)
    col1, col2 = st.columns(2)
    col1.download_button(
        "Download CSV",
        io_utils.export_csv(cards),
        f"{deck.name}.csv",
        "text/csv",
        disabled=not cards,
    )
    col2.download_button(
        "Download JSON",
        io_utils.export_json(cards),
        f"{deck.name}.json",
        "application/json",
        disabled=not cards,
    )
    st.subheader("Import")
    upload = st.file_uploader("CSV or JSON file", type=["csv", "json"])
    if upload and st.button("Import into this deck"):
        text = io_utils.decode_upload(upload.getvalue())
        parser = (
            io_utils.parse_json if upload.name.lower().endswith(".json") else io_utils.parse_csv
        )
        parsed = parser(text)
        report = repo.import_rows(deck.id, parsed.rows)
        st.success(
            f"Added {report.added} | duplicates skipped {report.duplicates} | "
            f"invalid rows skipped {len(parsed.errors) + report.invalid}"
        )
        for error in parsed.errors[:10]:
            st.warning(error)


def render(repo: Repository) -> None:
    st.title("Decks")
    _deck_forms(repo)
    deck = _deck_picker(repo)
    if deck is None:
        return
    with st.expander("Rename or delete this deck"):
        new_name = st.text_input("New name", deck.name, key=f"rename_{deck.id}")
        a, b = st.columns(2)
        if a.button("Rename"):
            try:
                repo.rename_deck(deck.id, new_name)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        if b.button("Delete deck and all its cards"):
            repo.delete_deck(deck.id)
            st.rerun()
    _card_forms(repo, deck)
    cards_tab, io_tab = st.tabs(["Cards", "Import / Export"])
    with cards_tab:
        _cards_tab(repo, deck)
    with io_tab:
        _import_export_tab(repo, deck)
