"""Create demo decks and a simulated 30-day review history (for screenshots/demos).

Usage:  python scripts/seed_demo_data.py [--db study_assistant.db]

Cards are generated from the files in sample_notes/ by the real generator. The
review history is *simulated* (random ratings with a fixed seed) and replayed
through the real SM-2 scheduler, so the dashboard has data to show.
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.generator import generate_cards  # noqa: E402
from database.repository import Repository  # noqa: E402

DECKS = {
    "Cloud Computing": ("cloud_computing.md", "cloud"),
    "Networking": ("networking.md", "networking"),
}
RECALL_CHANCE = {"qa": 0.88, "cloze": 0.68}  # fill-in-the-blank cards are harder
DAYS = 30
NEW_PER_DAY = 5


def build_decks(repo: Repository) -> None:
    for deck_name, (filename, topic) in DECKS.items():
        deck = repo.get_or_create_deck(deck_name)
        text = (ROOT / "sample_notes" / filename).read_text(encoding="utf-8")
        for card in generate_cards(text):
            kind = "definition" if card.card_type == "qa" else "cloze"
            repo.add_card(deck.id, card.front, card.back, f"{topic},{kind}", card.card_type)


def pick_quality(rng: random.Random, card_type: str) -> int:
    if rng.random() < RECALL_CHANCE[card_type]:
        return rng.choices([3, 4, 5], weights=[2, 4, 3])[0]
    return rng.choice([0, 1, 2])


def simulate_history(repo: Repository, seed: int = 229) -> int:
    rng = random.Random(seed)
    reviews = 0
    for offset in range(DAYS, 0, -1):
        day = date.today() - timedelta(days=offset)
        if offset in (21, 20, 12):  # a few missed study days
            continue
        old = [c for c in repo.search_cards(status="due", today=day) if c.last_reviewed is not None]
        new = repo.search_cards(status="new")[:NEW_PER_DAY]
        for card in old + new:
            when = datetime.combine(day, datetime.min.time()) + timedelta(
                hours=18, minutes=rng.randint(0, 120)
            )
            repo.record_review(card.id, pick_quality(rng, card.card_type), now=when)
            reviews += 1
    return reviews


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="study_assistant.db")
    args = parser.parse_args()
    repo = Repository(f"sqlite:///{args.db}")
    if repo.list_decks():
        sys.exit("Database already has decks; use a new --db path to seed demo data.")
    build_decks(repo)
    total = simulate_history(repo)
    decks, cards = len(repo.list_decks()), len(repo.search_cards())
    print(f"Created {decks} decks, {cards} cards, {total} reviews.")


if __name__ == "__main__":
    main()
