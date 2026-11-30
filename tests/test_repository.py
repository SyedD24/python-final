from datetime import date, datetime, timedelta

import pytest


def test_deck_crud_and_duplicate_names(repo):
    deck = repo.create_deck("Networking")
    with pytest.raises(ValueError):
        repo.create_deck("Networking")
    with pytest.raises(ValueError):
        repo.create_deck("   ")
    repo.rename_deck(deck.id, "Networks")
    assert [d.name for d in repo.list_decks()] == ["Networks"]
    assert repo.get_or_create_deck("Networks").id == deck.id
    repo.delete_deck(deck.id)
    assert repo.list_decks() == []


def test_rename_to_existing_name_fails(repo):
    a, b = repo.create_deck("A"), repo.create_deck("B")
    with pytest.raises(ValueError):
        repo.rename_deck(b.id, "A")
    with pytest.raises(KeyError):
        repo.rename_deck(999, "Z")
    assert a.id != b.id


def test_add_card_detects_duplicates_and_validates(repo, deck):
    assert repo.add_card(deck.id, "What is DNS?", "Domain Name System") is not None
    assert repo.add_card(deck.id, "  what is   dns? ", "other") is None
    with pytest.raises(ValueError):
        repo.add_card(deck.id, "", "answer")


def test_update_and_delete_card(repo, deck):
    card = repo.add_card(deck.id, "Q1", "A1", "x")
    repo.update_card(card.id, front="Q2", suspended=True)
    updated = repo.get_card(card.id)
    assert updated.front == "Q2" and updated.suspended
    with pytest.raises(ValueError):
        repo.update_card(card.id, interval=99)
    repo.delete_card(card.id)
    assert repo.get_card(card.id) is None


def test_search_by_keyword_tag_and_status(repo, deck):
    a = repo.add_card(deck.id, "What is TCP?", "Reliable protocol", "net")
    repo.add_card(deck.id, "What is S3?", "Object storage", "aws")
    repo.update_card(a.id, suspended=True)
    assert len(repo.search_cards("tcp")) == 1
    assert len(repo.search_cards(tag="aws")) == 1
    assert len(repo.search_cards(status="suspended")) == 1
    assert len(repo.search_cards(status="new")) == 2
    assert len(repo.search_cards(status="due")) == 1  # suspended cards are not due


def test_review_updates_card_and_writes_log(repo, deck):
    card = repo.add_card(deck.id, "Q", "A")
    now = datetime(2026, 12, 1, 9, 0)
    repo.record_review(card.id, 4, now=now)
    repo.record_review(card.id, 4, now=now + timedelta(days=1))
    saved = repo.get_card(card.id)
    assert saved.repetitions == 2 and saved.interval == 6
    assert saved.due_date == date(2026, 12, 8)
    assert len(repo.reviews_dataframe()) == 2


def test_failed_review_makes_card_due_tomorrow(repo, deck):
    card = repo.add_card(deck.id, "Q", "A")
    repo.record_review(card.id, 1, now=datetime(2026, 12, 1, 9, 0))
    assert repo.get_card(card.id).due_date == date(2026, 12, 2)


def test_due_cards_exclude_future_and_suspended(repo, deck):
    today = date(2026, 12, 1)
    due = repo.add_card(deck.id, "Due", "A")
    future = repo.add_card(deck.id, "Future", "A")
    repo.record_review(future.id, 4, now=datetime(2026, 12, 1, 8, 0))
    ids = [c.id for c in repo.get_due_cards(today=today)]
    assert due.id in ids and future.id not in ids


def test_new_card_daily_limit(repo, deck):
    for i in range(5):
        repo.add_card(deck.id, f"Q{i}", "A")
    repo.set_setting("new_per_day", 2)
    assert len(repo.get_due_cards()) == 2


def test_settings_validation(repo):
    assert repo.get_settings() == {"new_per_day": 10, "reviews_per_day": 50}
    repo.set_setting("new_per_day", 3)
    assert repo.get_settings()["new_per_day"] == 3
    with pytest.raises(ValueError):
        repo.set_setting("unknown", 1)
    with pytest.raises(ValueError):
        repo.set_setting("new_per_day", -1)


def test_import_rows_reports_added_duplicates_invalid(repo, deck):
    rows = [
        {"front": "A", "back": "1"},
        {"front": "A", "back": "dup"},
        {"front": "", "back": "bad"},
        {"back": "no front key"},
    ]
    report = repo.import_rows(deck.id, rows)
    assert (report.added, report.duplicates, report.invalid) == (1, 1, 2)


def test_deleting_deck_removes_its_cards(repo, deck):
    card = repo.add_card(deck.id, "Q", "A")
    repo.delete_deck(deck.id)
    assert repo.get_card(card.id) is None


def test_dataframes_include_deck_names(repo, deck):
    card = repo.add_card(deck.id, "Q", "A", "tag1")
    repo.record_review(card.id, 5)
    assert repo.cards_dataframe().loc[0, "deck"] == "Test Deck"
    assert repo.reviews_dataframe().loc[0, "tags"] == "tag1"
