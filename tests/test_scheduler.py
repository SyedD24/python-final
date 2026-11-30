from datetime import date

import pytest

from core.scheduler import SchedulerState, next_review_date, sm2, update_ease_factor


def run(qualities):
    state, history = SchedulerState(), []
    for q in qualities:
        state = sm2(state, q)
        history.append(state)
    return history


def test_first_two_successes_use_fixed_intervals():
    history = run([4, 4])
    assert [s.interval for s in history] == [1, 6]
    assert [s.repetitions for s in history] == [1, 2]


def test_third_success_multiplies_previous_interval_by_ease_factor():
    history = run([4, 4, 4])
    assert history[2].interval == 15  # 6 days * 2.5


def test_hand_calculated_perfect_sequence():
    history = run([5, 5, 5, 5])
    assert [s.interval for s in history] == [1, 6, 16, 45]
    assert history[-1].ease_factor == pytest.approx(2.9)


def test_failed_recall_resets_repetitions_and_interval():
    state = SchedulerState(ease_factor=2.5, repetitions=5, interval=40)
    result = sm2(state, 2)
    assert result.repetitions == 0 and result.interval == 1


@pytest.mark.parametrize(
    "quality, expected",
    [(5, 2.6), (4, 2.5), (3, 2.36), (2, 2.18), (1, 1.96), (0, 1.7)],
)
def test_ease_factor_changes_follow_sm2_formula(quality, expected):
    assert update_ease_factor(2.5, quality) == pytest.approx(expected)


def test_ease_factor_never_drops_below_floor():
    state = SchedulerState()
    for _ in range(20):
        state = sm2(state, 0)
    assert state.ease_factor == pytest.approx(1.3)


@pytest.mark.parametrize("bad", [-1, 6, 100])
def test_out_of_range_quality_is_rejected(bad):
    with pytest.raises(ValueError):
        sm2(SchedulerState(), bad)


@pytest.mark.parametrize("bad", [3.5, "4", None, True])
def test_non_integer_quality_is_rejected(bad):
    with pytest.raises(TypeError):
        sm2(SchedulerState(), bad)


def test_scheduler_does_not_mutate_input_state():
    state = SchedulerState()
    sm2(state, 5)
    assert state == SchedulerState()


def test_next_review_date():
    assert next_review_date(date(2026, 12, 1), 6) == date(2026, 12, 7)
