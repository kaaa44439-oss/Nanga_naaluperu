from datetime import date

from spaced_repetition import calculate_sm2
from streak import calculate_streak

TODAY = date(2026, 12, 30)


def test_first_and_second_review_intervals():
    assert calculate_sm2(4, 0, 0, 2.5)[:2] == (1, 1)
    assert calculate_sm2(4, 1, 1, 2.5)[:2] == (2, 6)


def test_failed_recall_resets_progress():
    assert calculate_sm2(2, 5, 30, 2.5)[:2] == (0, 1)


def test_ease_factor_never_below_minimum():
    assert calculate_sm2(0, 0, 0, 1.3)[2] == 1.3


def test_streak_rules():
    assert calculate_streak(None, 0, TODAY) == 1
    assert calculate_streak(TODAY, 4, TODAY) == 4
    assert calculate_streak(date(2026, 12, 29), 4, TODAY) == 5
    assert calculate_streak(date(2026, 12, 27), 4, TODAY) == 1
