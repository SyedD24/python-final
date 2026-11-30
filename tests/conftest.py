import pytest

from database.repository import Repository


@pytest.fixture()
def repo(tmp_path):
    """A repository backed by a throw-away SQLite file."""
    return Repository(f"sqlite:///{tmp_path / 'test.db'}")


@pytest.fixture()
def deck(repo):
    return repo.create_deck("Test Deck")
