"""SM-2 spaced repetition scheduler.

The scheduler is a *pure function*: it receives the current scheduling state of a
card plus a recall rating and returns a new state. It never touches the
database or the user interface, which makes it simple to unit test.

Reference: P. A. Wozniak, "Optimization of learning" (1990) - the SM-2 algorithm.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

MIN_EASE_FACTOR = 1.3
DEFAULT_EASE_FACTOR = 2.5
PASSING_QUALITY = 3


@dataclass(frozen=True)
class SchedulerState:
    """Scheduling data stored on every card."""

    ease_factor: float = DEFAULT_EASE_FACTOR
    repetitions: int = 0
    interval: int = 0  # days until the next review


def _round_half_up(value: float) -> int:
    """Round to whole days (Python's round() uses banker's rounding)."""
    return int(math.floor(value + 0.5))


def update_ease_factor(ease_factor: float, quality: int) -> float:
    """Apply the SM-2 ease factor formula and enforce the 1.3 floor."""
    delta = 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)
    return max(MIN_EASE_FACTOR, ease_factor + delta)


def sm2(state: SchedulerState, quality: int) -> SchedulerState:
    """Return the new scheduling state after a review rated ``quality`` (0-5)."""
    if isinstance(quality, bool) or not isinstance(quality, int):
        raise TypeError("quality must be an integer between 0 and 5")
    if not 0 <= quality <= 5:
        raise ValueError("quality must be between 0 and 5")

    new_ease = update_ease_factor(state.ease_factor, quality)

    if quality < PASSING_QUALITY:  # failed recall: start the card over
        return SchedulerState(ease_factor=new_ease, repetitions=0, interval=1)

    repetitions = state.repetitions + 1
    if repetitions == 1:
        interval = 1
    elif repetitions == 2:
        interval = 6
    else:
        interval = _round_half_up(state.interval * state.ease_factor)
    return SchedulerState(ease_factor=new_ease, repetitions=repetitions, interval=interval)


def next_review_date(today: date, interval: int) -> date:
    """Date on which a card with ``interval`` days should next appear."""
    return today + timedelta(days=interval)
