
from datetime import date

from streak import calculate_streak
from spaced_repetition import calculate_sm2


# -------------------------------
# QUIZ STREAK TESTS
# -------------------------------

def test_first_quiz_completion():
    result = calculate_streak(None, 0, date(2026, 12, 29))
    assert result == 1


def test_same_day_quiz_completion():
    result = calculate_streak(
        date(2026, 12, 29),
        5,
        date(2026, 12, 29)
    )
    assert result == 5


def test_consecutive_day_completion():
    result = calculate_streak(
        date(2026, 12, 28),
        5,
        date(2026, 12, 29)
    )
    assert result == 6


def test_missed_day_resets_streak():
    result = calculate_streak(
        date(2026, 12, 26),
        5,
        date(2026, 12, 29)
    )
    assert result == 1


# -------------------------------
# SM-2 SPACED REPETITION TESTS
# -------------------------------

def test_first_successful_review():
    repetitions, interval, ease_factor = calculate_sm2(
        4, 0, 0, 2.5
    )

    assert repetitions == 1
    assert interval == 1
    assert ease_factor == 2.5


def test_second_successful_review():
    repetitions, interval, ease_factor = calculate_sm2(
        4, 1, 1, 2.5
    )

    assert repetitions == 2
    assert interval == 6
    assert ease_factor == 2.5


def test_repeated_successful_review():
    repetitions, interval, ease_factor = calculate_sm2(
        4, 2, 6, 2.5
    )

    assert repetitions == 3
    assert interval == 15
    assert ease_factor == 2.5


def test_low_quality_review_resets_schedule():
    repetitions, interval, ease_factor = calculate_sm2(
        2, 3, 10, 2.5
    )

    assert repetitions == 0
    assert interval == 1


def test_ease_factor_minimum():
    repetitions, interval, ease_factor = calculate_sm2(
        0, 0, 0, 1.5
    )

    assert ease_factor == 1.3
