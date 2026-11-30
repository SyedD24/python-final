"""Smoke test: every Streamlit page renders without raising an exception."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.generator import generate_cards
from database.repository import Repository

NOTES = "Cloud computing is the on-demand delivery of IT resources over the internet."
APP_FILE = str(Path(__file__).resolve().parent.parent / "app.py")
PAGES = ["Home", "Decks", "Generate", "Review", "Dashboard", "Settings"]


def test_every_page_renders(tmp_path, monkeypatch):
    db_path = tmp_path / "smoke.db"
    repo = Repository(f"sqlite:///{db_path}")
    deck = repo.create_deck("Smoke")
    for card in generate_cards(NOTES):
        repo.add_card(deck.id, card.front, card.back, "demo", card.card_type)
    repo.record_review(repo.search_cards()[0].id, 4)

    monkeypatch.setenv("SSA_DB_PATH", str(db_path))
    app = AppTest.from_file(APP_FILE, default_timeout=60).run()
    assert not app.exception
    for page in PAGES:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, f"{page} page raised {app.exception}"
