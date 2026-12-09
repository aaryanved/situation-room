import math

import pytest

from situation_room.wilson import confidence, narrative, wilson


def test_wilson_matches_hand_computed_snapshots():
    low, high, width = wilson(14, 23)
    assert low == pytest.approx(0.4078517960374599)
    assert high == pytest.approx(0.7784262201761787)
    assert width == pytest.approx(0.37057442413871877)

    low, high, width = wilson(2, 3)
    assert low == pytest.approx(0.2076549551264879)
    assert high == pytest.approx(0.9385096847238394)
    assert width == pytest.approx(0.7308547295973515)

    low, high, _ = wilson(50, 100)
    assert low == pytest.approx(0.40382982859014716)
    assert high == pytest.approx(0.5961701714098528)


def test_wilson_stays_inside_the_unit_interval_and_covers_the_point():
    for n in range(1, 30):
        for k in range(n + 1):
            low, high, width = wilson(k, n)
            phat = k / n
            assert 0.0 <= low <= high <= 1.0
            assert low - 1e-12 <= phat <= high + 1e-12
            assert width == pytest.approx(high - low)


def test_wilson_empty_and_invalid():
    assert wilson(0, 0) is None
    with pytest.raises(ValueError):
        wilson(4, 3)


def test_confidence_badge_rules():
    assert confidence(0, None) == "weak"
    assert confidence(3, wilson(2, 3)[2]) == "weak"
    assert confidence(5, wilson(0, 5)[2]) == "weak"
    assert confidence(23, wilson(14, 23)[2]) == "solid"
    assert confidence(20, wilson(10, 20)[2]) == "solid"
    assert confidence(8, wilson(8, 8)[2]) == "limited"
    assert confidence(12, 0.2) == "limited"


def test_narrative_names_the_sample_and_the_warning():
    low, high, _ = wilson(14, 23)
    text = narrative("Retake conversion", 14, 23, low, high, "solid")
    assert "14 of 23" in text
    assert "not a guarantee" in text
    thin = narrative("Post-plant win rate", 0, 3, *wilson(0, 3)[:2], "weak")
    assert "too small to trust" in thin
    assert math.isfinite(wilson(0, 3)[2])
