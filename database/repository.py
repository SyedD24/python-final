"""Repository: all database access lives here (CRUD, review queue, history)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from core.scheduler import SchedulerState, next_review_date, sm2
from database.models import Base, Card, Deck, ReviewLog, Setting, front_hash

DEFAULT_SETTINGS = {"new_per_day": "10", "reviews_per_day": "50"}
STATUSES = ("all", "due", "new", "suspended")


@dataclass
class ImportReport:
    """Counts returned after importing cards."""

    added: int = 0
    duplicates: int = 0
    invalid: int = 0


class Repository:
    """Thin data-access layer around a SQLAlchemy session factory."""

    def __init__(self, url: str = "sqlite:///study_assistant.db") -> None:
        self.engine = create_engine(url, future=True)
        Base.metadata.create_all(self.engine)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    def session(self) -> Session:
        return self._sessions()

    # ------------------------------------------------------------- decks
    def create_deck(self, name: str) -> Deck:
        name = name.strip()
        if not name:
            raise ValueError("Deck name cannot be empty")
        with self.session() as s:
            if s.scalar(select(Deck).where(Deck.name == name)):
                raise ValueError(f"A deck named '{name}' already exists")
            deck = Deck(name=name)
            s.add(deck)
            s.commit()
            return deck

    def get_or_create_deck(self, name: str) -> Deck:
        with self.session() as s:
            deck = s.scalar(select(Deck).where(Deck.name == name.strip()))
        return deck or self.create_deck(name)

    def rename_deck(self, deck_id: int, new_name: str) -> None:
        new_name = new_name.strip()
        if not new_name:
            raise ValueError("Deck name cannot be empty")
        with self.session() as s:
            deck = s.get(Deck, deck_id)
            if deck is None:
                raise KeyError(deck_id)
            clash = s.scalar(select(Deck).where(Deck.name == new_name, Deck.id != deck_id))
            if clash:
                raise ValueError(f"A deck named '{new_name}' already exists")
            deck.name = new_name
            s.commit()

    def delete_deck(self, deck_id: int) -> None:
        with self.session() as s:
            deck = s.get(Deck, deck_id)
            if deck is not None:
                s.delete(deck)
                s.commit()

    def list_decks(self) -> list[Deck]:
        with self.session() as s:
            return list(s.scalars(select(Deck).order_by(Deck.name)))

    # ------------------------------------------------------------ cards
    def add_card(
        self, deck_id: int, front: str, back: str, tags: str = "", card_type: str = "qa"
    ) -> Card | None:
        """Add a card. Returns None if the front already exists in the deck."""
        front, back = front.strip(), back.strip()
        if not front or not back:
            raise ValueError("Both the front and the back of a card are required")
        digest = front_hash(front)
        with self.session() as s:
            exists = s.scalar(
                select(Card.id).where(Card.deck_id == deck_id, Card.front_hash == digest)
            )
            if exists:
                return None
            card = Card(
                deck_id=deck_id,
                front=front,
                back=back,
                tags=tags.strip(),
                card_type=card_type,
                front_hash=digest,
                due_date=date.today(),
            )
            s.add(card)
            s.commit()
            return card

    def update_card(self, card_id: int, **fields: object) -> None:
        allowed = {"front", "back", "tags", "suspended", "deck_id"}
        with self.session() as s:
            card = s.get(Card, card_id)
            if card is None:
                raise KeyError(card_id)
            for key, value in fields.items():
                if key not in allowed:
                    raise ValueError(f"Cannot update field '{key}'")
                setattr(card, key, value)
            if "front" in fields:
                card.front_hash = front_hash(card.front)
            s.commit()

    def delete_card(self, card_id: int) -> None:
        with self.session() as s:
            card = s.get(Card, card_id)
            if card is not None:
                s.delete(card)
                s.commit()

    def get_card(self, card_id: int) -> Card | None:
        with self.session() as s:
            return s.get(Card, card_id)

    def search_cards(
        self,
        query: str = "",
        deck_id: int | None = None,
        tag: str = "",
        status: str = "all",
        today: date | None = None,
    ) -> list[Card]:
        """Find cards by keyword, deck, tag, or status (all/due/new/suspended)."""
        today = today or date.today()
        stmt = select(Card).order_by(Card.id)
        if deck_id is not None:
            stmt = stmt.where(Card.deck_id == deck_id)
        if query:
            like = f"%{query.lower()}%"
            stmt = stmt.where(func.lower(Card.front).like(like) | func.lower(Card.back).like(like))
        if tag:
            stmt = stmt.where(func.lower(Card.tags).like(f"%{tag.lower()}%"))
        if status == "due":
            stmt = stmt.where(Card.due_date <= today, Card.suspended.is_(False))
        elif status == "new":
            stmt = stmt.where(Card.last_reviewed.is_(None))
        elif status == "suspended":
            stmt = stmt.where(Card.suspended.is_(True))
        with self.session() as s:
            return list(s.scalars(stmt))

    def import_rows(self, deck_id: int, rows: list[dict]) -> ImportReport:
        report = ImportReport()
        for row in rows:
            try:
                card = self.add_card(
                    deck_id,
                    row["front"],
                    row["back"],
                    row.get("tags", ""),
                    row.get("card_type", "qa") or "qa",
                )
            except (KeyError, ValueError):
                report.invalid += 1
                continue
            if card is None:
                report.duplicates += 1
            else:
                report.added += 1
        return report

    # --------------------------------------------------------- settings
    def get_settings(self) -> dict[str, int]:
        with self.session() as s:
            stored = {r.key: r.value for r in s.scalars(select(Setting))}
        merged = {**DEFAULT_SETTINGS, **stored}
        return {key: int(value) for key, value in merged.items()}

    def set_setting(self, key: str, value: int) -> None:
        if key not in DEFAULT_SETTINGS:
            raise ValueError(f"Unknown setting '{key}'")
        if value < 0:
            raise ValueError("Daily limits cannot be negative")
        with self.session() as s:
            row = s.get(Setting, key)
            if row is None:
                s.add(Setting(key=key, value=str(value)))
            else:
                row.value = str(value)
            s.commit()

    # ----------------------------------------------------------- review
    def _done_today(self, s: Session, today: date) -> tuple[int, int]:
        """Return (reviews done today, new cards introduced today)."""
        start = datetime.combine(today, datetime.min.time())
        reviews = s.scalar(select(func.count(ReviewLog.id)).where(ReviewLog.reviewed_at >= start))
        firsts = s.execute(
            select(ReviewLog.card_id, func.min(ReviewLog.reviewed_at)).group_by(ReviewLog.card_id)
        ).all()
        new_today = sum(1 for _, first in firsts if first >= start)
        return reviews or 0, new_today

    def get_due_cards(self, deck_id: int | None = None, today: date | None = None) -> list[Card]:
        """Cards due today, respecting the daily limits from the Settings page."""
        today = today or date.today()
        limits = self.get_settings()
        stmt = select(Card).where(Card.due_date <= today, Card.suspended.is_(False))
        if deck_id is not None:
            stmt = stmt.where(Card.deck_id == deck_id)
        stmt = stmt.order_by(Card.due_date, Card.id)
        with self.session() as s:
            due = list(s.scalars(stmt))
            reviews_done, new_done = self._done_today(s, today)
        review_cap = max(0, limits["reviews_per_day"] - reviews_done)
        new_cap = max(0, limits["new_per_day"] - new_done)
        old = [c for c in due if c.last_reviewed is not None][:review_cap]
        new = [c for c in due if c.last_reviewed is None][:new_cap]
        return old + new

    def record_review(
        self, card_id: int, quality: int, now: datetime | None = None
    ) -> SchedulerState:
        """Apply SM-2 to a card, save the new state, and log the review."""
        now = now or datetime.now()
        with self.session() as s:
            card = s.get(Card, card_id)
            if card is None:
                raise KeyError(card_id)
            state = sm2(SchedulerState(card.ease_factor, card.repetitions, card.interval), quality)
            card.ease_factor = state.ease_factor
            card.repetitions = state.repetitions
            card.interval = state.interval
            card.due_date = next_review_date(now.date(), state.interval)
            card.last_reviewed = now
            s.add(
                ReviewLog(
                    card_id=card.id,
                    reviewed_at=now,
                    quality=quality,
                    interval_after=state.interval,
                    ease_after=state.ease_factor,
                )
            )
            s.commit()
            return state

    # ---------------------------------------------------------- reports
    def cards_dataframe(self) -> pd.DataFrame:
        """All cards joined with their deck name, as a DataFrame."""
        with self.session() as s:
            rows = s.execute(
                select(
                    Card.id,
                    Deck.name.label("deck"),
                    Card.tags,
                    Card.interval,
                    Card.last_reviewed,
                    Card.due_date,
                    Card.suspended,
                ).join(Deck, Deck.id == Card.deck_id)
            ).all()
        return pd.DataFrame(
            rows,
            columns=[
                "card_id",
                "deck",
                "tags",
                "interval",
                "last_reviewed",
                "due_date",
                "suspended",
            ],
        )

    def reviews_dataframe(self) -> pd.DataFrame:
        """Full review history joined with deck and tags."""
        with self.session() as s:
            rows = s.execute(
                select(
                    ReviewLog.id,
                    ReviewLog.card_id,
                    ReviewLog.reviewed_at,
                    ReviewLog.quality,
                    Deck.name.label("deck"),
                    Card.tags,
                )
                .join(Card, Card.id == ReviewLog.card_id)
                .join(Deck, Deck.id == Card.deck_id)
            ).all()
        return pd.DataFrame(
            rows, columns=["review_id", "card_id", "reviewed_at", "quality", "deck", "tags"]
        )

    def count_due(self, today: date | None = None) -> int:
        return len(self.get_due_cards(today=today))
