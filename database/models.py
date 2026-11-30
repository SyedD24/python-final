"""SQLAlchemy ORM models: Deck, Card, ReviewLog and Setting."""

from __future__ import annotations

import hashlib
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from core.scheduler import DEFAULT_EASE_FACTOR


class Base(DeclarativeBase):
    """Base class for all models."""


def front_hash(front: str) -> str:
    """Stable hash of the card front, used to detect duplicates."""
    normalised = " ".join(front.lower().split())
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


class Deck(Base):
    """A named collection of cards."""

    __tablename__ = "decks"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    cards: Mapped[list["Card"]] = relationship(back_populates="deck", cascade="all, delete-orphan")


class Card(Base):
    """One flashcard together with its SM-2 scheduling state."""

    __tablename__ = "cards"
    __table_args__ = (UniqueConstraint("deck_id", "front_hash", name="uq_deck_front"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id"))
    front: Mapped[str] = mapped_column(Text)
    back: Mapped[str] = mapped_column(Text)
    tags: Mapped[str] = mapped_column(String(255), default="")  # comma separated
    card_type: Mapped[str] = mapped_column(String(10), default="qa")  # qa | cloze
    front_hash: Mapped[str] = mapped_column(String(64))
    # SM-2 scheduling fields
    ease_factor: Mapped[float] = mapped_column(Float, default=DEFAULT_EASE_FACTOR)
    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    interval: Mapped[int] = mapped_column(Integer, default=0)
    due_date: Mapped[date] = mapped_column(Date, default=date.today)
    last_reviewed: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    suspended: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    deck: Mapped[Deck] = relationship(back_populates="cards")
    reviews: Mapped[list["ReviewLog"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )

    @property
    def tag_list(self) -> list[str]:
        return [t.strip() for t in self.tags.split(",") if t.strip()]


class ReviewLog(Base):
    """One row per review: when, the 0-5 rating, and the resulting schedule."""

    __tablename__ = "review_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"))
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    quality: Mapped[int] = mapped_column(Integer)
    interval_after: Mapped[int] = mapped_column(Integer)
    ease_after: Mapped[float] = mapped_column(Float)

    card: Mapped[Card] = relationship(back_populates="reviews")


class Setting(Base):
    """Key/value user settings (daily limits)."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(String(255))
