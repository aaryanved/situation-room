"""Wilson score interval for a win rate, and the badge that sits on every view.

The badge is a product rule, not a statistics library default. It is documented
in DATA.md and covered by tests:

- weak: fewer than 8 rounds, or a 95% interval wider than 0.55
- solid: at least 20 rounds and a width of 0.42 or less
- limited: every other non-empty sample
"""

from __future__ import annotations

import math

Z_95 = 1.96

WEAK_N = 8
WEAK_WIDTH = 0.55
SOLID_N = 20
SOLID_WIDTH = 0.42


def wilson(successes: int, n: int, z: float = Z_95) -> tuple[float, float, float] | None:
    """Return (low, high, width) for a two-sided Wilson interval, clipped to [0, 1]."""
    if n <= 0:
        return None
    if successes < 0 or successes > n:
        raise ValueError(f"successes {successes} outside 0..{n}")
    phat = successes / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (phat + z2 / (2.0 * n)) / denom
    margin = z * math.sqrt(phat * (1.0 - phat) / n + z2 / (4.0 * n * n)) / denom
    low = max(0.0, centre - margin)
    high = min(1.0, centre + margin)
    return low, high, high - low


def confidence(n: int, width: float | None) -> str:
    if n <= 0 or width is None or n < WEAK_N or width > WEAK_WIDTH:
        return "weak"
    if n >= SOLID_N and width <= SOLID_WIDTH:
        return "solid"
    return "limited"


def headline_for(pattern: str) -> str:
    if pattern in {"a-retake", "b-retake"}:
        return "Retake conversion"
    if pattern in {"a-hit", "b-hit"}:
        return "Post-plant win rate"
    return "Round win rate"


def narrative(headline: str, wins: int, n: int, low: float | None, high: float | None, level: str) -> str:
    if n <= 0 or low is None or high is None:
        return "No rounds in the loaded data match this situation."
    rate = f"{wins / n * 100:.0f}%"
    interval = f"{low * 100:.0f}–{high * 100:.0f}%"
    lead = f"{wins} of {n} rounds were won ({rate}). The 95% Wilson interval on {headline.lower()} is {interval}."
    if level == "weak":
        return f"{lead} The sample is too small to trust."
    if level == "limited":
        return f"{lead} Treat it as a lean, and keep the interval on screen."
    return f"{lead} Solid enough to prep a tendency. It is not a guarantee."
