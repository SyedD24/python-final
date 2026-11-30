"""Review page: show due cards, reveal the answer, record a 0-5 quality rating."""

from __future__ import annotations

import streamlit as st

from core.scheduler import SchedulerState, sm2
from database.repository import Repository

RATING_LABELS = {
    0: "0 - Blackout",
    1: "1 - Wrong",
    2: "2 - Almost",
    3: "3 - Hard",
    4: "4 - Good",
    5: "5 - Perfect",
}


def _start(repo: Repository, deck_id: int | None) -> None:
    queue = [c.id for c in repo.get_due_cards(deck_id)]
    st.session_state.update(queue=queue, position=0, revealed=False, session_ratings=[])


def _rate(repo: Repository, card_id: int, quality: int) -> None:
    repo.record_review(card_id, quality)  # database is only written here
    st.session_state["session_ratings"].append(quality)
    st.session_state["position"] += 1
    st.session_state["revealed"] = False


def _summary() -> None:
    ratings = st.session_state["session_ratings"]
    st.success("Session complete!")
    if ratings:
        passed = sum(r >= 3 for r in ratings)
        st.metric("Cards reviewed", len(ratings))
        st.metric("Recalled correctly (3+)", f"{passed / len(ratings):.0%}")


def render(repo: Repository) -> None:
    st.title("Review")
    decks = {"All decks": None, **{d.name: d.id for d in repo.list_decks()}}
    choice = st.selectbox("Deck", list(decks))
    if st.button("Start session", type="primary") or "queue" not in st.session_state:
        _start(repo, decks[choice])

    queue, pos = st.session_state["queue"], st.session_state["position"]
    if not queue:
        st.info("No cards are due. Great work - come back tomorrow!")
        return
    if pos >= len(queue):
        _summary()
        return

    card = repo.get_card(queue[pos])
    st.progress(pos / len(queue), text=f"Card {pos + 1} of {len(queue)}")
    with st.container(border=True):
        st.caption(f"{card.card_type.upper()}  |  {card.tags or 'no tags'}")
        st.subheader(card.front)
        if st.session_state["revealed"]:
            st.divider()
            st.markdown(f"**Answer:** {card.back}")

    if not st.session_state["revealed"]:
        if st.button("Show Answer"):
            st.session_state["revealed"] = True
            st.rerun()
        return

    state = SchedulerState(card.ease_factor, card.repetitions, card.interval)
    st.write("How well did you remember?")
    cols = st.columns(6)
    for quality, col in zip(range(6), cols):
        preview = sm2(state, quality).interval  # the pure scheduler gives a free preview
        clicked = col.button(RATING_LABELS[quality], key=f"rate_{quality}", width="stretch")
        col.caption(f"next review in {preview} day{'s' if preview != 1 else ''}")
        if clicked:
            _rate(repo, card.id, quality)
            st.rerun()
