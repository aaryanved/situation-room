"""Round-situation labels.

Economy uses the team's summed `loadoutValue` at the end of freeze time.
Pistols (round 1 and round 13) win over the credit bands. Anti-eco means this
team is on a full buy and the opponent's loadout is still an eco.

Man advantage is alive allies minus alive opponents at the plant, or 0 when
the round never planted and the feed has no alive snapshot.

Score pressure uses the score before the round. "Must-win" is the opponent on
match point, or the opponent already at 10 rounds with a lead of 3 or more.
"""

from __future__ import annotations

ECO_MAX = 5000
FULL_MIN = 20000

ECONOMIES = ("pistol", "eco", "force", "anti-eco", "full")
NUMBERS = ("man-down", "even", "man-up")
PRESSURES = ("calm", "close", "must-win")
PATTERNS = ("a-hit", "b-hit", "a-retake", "b-retake", "mid")
SIDES = ("attack", "defense")


def classify_economy(round_number: int, loadout_for: int | None, loadout_against: int | None) -> str:
    if loadout_for is None or loadout_against is None:
        return "unknown"
    if round_number in (1, 13):
        return "pistol"
    self_full = loadout_for >= FULL_MIN
    opponent_eco = loadout_against < ECO_MAX
    if self_full and opponent_eco:
        return "anti-eco"
    if loadout_for < ECO_MAX:
        return "eco"
    if loadout_for < FULL_MIN:
        return "force"
    return "full"


def classify_numbers(man_diff: int) -> str:
    if man_diff <= -1:
        return "man-down"
    if man_diff >= 1:
        return "man-up"
    return "even"


def classify_pressure(score_for: int, score_against: int) -> str:
    diff = score_for - score_against
    played = score_for + score_against
    if score_against >= 12 or (score_against >= 10 and diff <= -2):
        return "must-win"
    if played < 8:
        return "calm"
    if abs(diff) <= 2:
        return "close"
    return "calm"


def classify_pattern(side: str, plant_site: str | None, opening_region: str | None) -> str:
    if plant_site == "A" and side == "attack":
        return "a-hit"
    if plant_site == "B" and side == "attack":
        return "b-hit"
    if plant_site == "A" and side == "defense":
        return "a-retake"
    if plant_site == "B" and side == "defense":
        return "b-retake"
    if opening_region == "Mid":
        return "mid"
    return "other"


def pattern_matches_side(side: str, pattern: str) -> bool:
    if pattern in {"any", "mid"}:
        return True
    if pattern in {"a-hit", "b-hit"}:
        return side == "attack"
    if pattern in {"a-retake", "b-retake"}:
        return side == "defense"
    return False


def mismatch_message(side: str, pattern: str) -> str | None:
    if pattern_matches_side(side, pattern):
        return None
    if pattern.endswith("retake"):
        return "Retakes are a defender situation. Switch side, or pick a hit."
    if pattern.endswith("hit"):
        return "Hits are an attacker situation. Switch side, or pick a retake."
    return "That pattern does not apply to this side."
