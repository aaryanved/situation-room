import pytest

from situation_room.features import (
    classify_economy,
    classify_numbers,
    classify_pattern,
    classify_pressure,
    mismatch_message,
)


@pytest.mark.parametrize(
    ("round_number", "ours", "theirs", "expected"),
    [
        (1, 0, 0, "pistol"),
        (13, 25000, 25000, "pistol"),
        (4, 4000, 22000, "eco"),
        (4, 12000, 22000, "force"),
        (4, 23000, 22000, "full"),
        (4, 23000, 4000, "anti-eco"),
        (6, None, 4000, "unknown"),
    ],
)
def test_economy_bands(round_number, ours, theirs, expected):
    assert classify_economy(round_number, ours, theirs) == expected


def test_pressure_and_numbers():
    assert classify_pressure(0, 0) == "calm"
    assert classify_pressure(6, 6) == "close"
    assert classify_pressure(9, 3) == "calm"
    assert classify_pressure(2, 10) == "must-win"
    assert classify_pressure(0, 12) == "must-win"
    assert classify_numbers(0) == "even"
    assert classify_numbers(-1) == "man-down"
    assert classify_numbers(2) == "man-up"


def test_pattern_and_side_guard():
    assert classify_pattern("defense", "B", "Mid") == "b-retake"
    assert classify_pattern("attack", "A", None) == "a-hit"
    assert classify_pattern("attack", None, "Mid") == "mid"
    assert classify_pattern("defense", None, "A") == "other"
    assert mismatch_message("attack", "b-retake")
    assert mismatch_message("defense", "a-hit")
    assert mismatch_message("defense", "b-retake") is None
