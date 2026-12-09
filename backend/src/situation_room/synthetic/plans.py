"""Scripted rounds for the sample dataset.

Importing this module checks that the script is a legal set of regulation games
and that the two demo slices have the sizes the UI promises: 23 anti-eco
Ascent B retakes, and 3 thin pistol rounds. The ingester is what actually
labels rounds; these asserts only lock the script.
"""

from __future__ import annotations

from dataclasses import dataclass

from situation_room.features import classify_numbers, classify_pressure

NW_ID = "syn-team-northwind"
NW_NAME = "Northwind"


@dataclass(frozen=True)
class RoundPlan:
    side: str
    economy: str
    man_diff: int
    pattern: str
    nw_wins: bool
    operator: bool = False


@dataclass(frozen=True)
class GamePlan:
    series_id: str
    game_id: str
    map_name: str
    opponent_id: str
    opponent_name: str
    scheduled_start: str
    start_side: str
    rounds: tuple[RoundPlan, ...]
    rollback_decoy: bool = False


def _flip(side: str) -> str:
    return "defense" if side == "attack" else "attack"


def _validate(start_side: str, rounds: list[RoundPlan]) -> None:
    score_for = 0
    score_against = 0
    for index, plan in enumerate(rounds, start=1):
        if max(score_for, score_against) >= 13:
            raise AssertionError(f"round {index} played after the game ended")
        expected = start_side if index <= 12 else _flip(start_side)
        if plan.side != expected:
            raise AssertionError(f"round {index} side {plan.side} != {expected}")
        if (index in (1, 13)) != (plan.economy == "pistol"):
            raise AssertionError(f"round {index} economy {plan.economy} breaks the pistol rule")
        if plan.pattern in {"a-hit", "b-hit"} and plan.side != "attack":
            raise AssertionError(f"round {index} hit on defense")
        if plan.pattern in {"a-retake", "b-retake"} and plan.side != "defense":
            raise AssertionError(f"round {index} retake on attack")
        if plan.nw_wins:
            score_for += 1
        else:
            score_against += 1
    if max(score_for, score_against) < 13:
        raise AssertionError(f"game ended {score_for}-{score_against}")


def _first_half_attack(wins: int) -> list[RoundPlan]:
    losses = 12 - wins
    loss_at = set(range(12 - losses, 12))
    plans = []
    for index in range(12):
        win = index not in loss_at
        if index == 0:
            plans.append(RoundPlan("attack", "pistol", 0, "mid", win, False))
        else:
            pattern = "a-hit" if index % 2 == 0 else "b-hit"
            operator = index % 4 == 0
            plans.append(RoundPlan("attack", "full", 0, pattern, win, operator))
    if sum(plan.nw_wins for plan in plans) != wins:
        raise AssertionError("attack half win count drifted")
    return plans


def _retake_second(results: str, mans: list[int]) -> list[RoundPlan]:
    if len(results) != len(mans):
        raise AssertionError("retake script length")
    plans = [RoundPlan("defense", "pistol", 0, "mid", False, False)]
    for result, man in zip(results, mans, strict=True):
        plans.append(RoundPlan("defense", "anti-eco", man, "b-retake", result == "W", man == 0))
    return plans


def _must_win_game() -> list[RoundPlan]:
    first: list[RoundPlan] = []
    for index in range(12):
        if index == 0:
            first.append(RoundPlan("defense", "pistol", 0, "mid", False, False))
        elif index in {3, 7}:
            first.append(RoundPlan("defense", "force", 0, "a-retake", True, False))
        else:
            first.append(RoundPlan("defense", "eco", 0, "other", False, False))
    second = [
        RoundPlan("attack", "pistol", -1, "a-hit", False, False),
        RoundPlan("attack", "eco", 0, "b-hit", False, False),
        RoundPlan("attack", "force", 0, "other", False, False),
    ]
    rounds = first + second
    _validate("defense", rounds)
    return rounds


def _retake_game(first_wins: int, results: str, mans: list[int]) -> list[RoundPlan]:
    rounds = _first_half_attack(first_wins) + _retake_second(results, mans)
    _validate("attack", rounds)
    return rounds


def _bind_game() -> list[RoundPlan]:
    plans: list[RoundPlan] = []
    for index in range(12):
        if index == 0:
            plans.append(RoundPlan("attack", "pistol", 0, "mid", True, False))
        else:
            man = 1 if index % 3 == 0 else 0
            plans.append(RoundPlan("attack", "full", man, "a-hit", True, index % 4 == 0))
    plans.append(RoundPlan("defense", "pistol", 0, "mid", True, False))
    _validate("attack", plans)
    return plans


def _game(
    series_id: str,
    game_id: str,
    map_name: str,
    opponent_id: str,
    opponent_name: str,
    scheduled_start: str,
    start_side: str,
    rounds: list[RoundPlan],
    rollback_decoy: bool = False,
) -> GamePlan:
    return GamePlan(
        series_id=series_id,
        game_id=game_id,
        map_name=map_name,
        opponent_id=opponent_id,
        opponent_name=opponent_name,
        scheduled_start=scheduled_start,
        start_side=start_side,
        rounds=tuple(rounds),
        rollback_decoy=rollback_decoy,
    )


def build_games() -> tuple[GamePlan, ...]:
    games = (
        _game(
            "syn-5001",
            "syn-g-5001",
            "Ascent",
            "syn-team-lantern",
            "Lantern",
            "2026-02-06T18:00:00Z",
            "attack",
            _retake_game(9, "WWWLW", [0, 0, 1, 0, -1]),
            rollback_decoy=True,
        ),
        _game(
            "syn-5002",
            "syn-g-5002",
            "Ascent",
            "syn-team-kiln",
            "Kiln",
            "2026-02-13T18:00:00Z",
            "attack",
            _retake_game(10, "WWLLW", [0, 0, 0, -1, 1]),
        ),
        _game(
            "syn-5003",
            "syn-g-5003",
            "Ascent",
            "syn-team-paper",
            "Paper Club",
            "2026-02-20T18:00:00Z",
            "attack",
            _retake_game(10, "WLWLW", [0, -1, 0, 1, 0]),
        ),
        _game(
            "syn-5004",
            "syn-g-5004",
            "Ascent",
            "syn-team-finch",
            "Red Finch",
            "2026-02-27T18:00:00Z",
            "attack",
            _retake_game(11, "WLLLW", [0, 0, -1, 0, 0]),
        ),
        _game(
            "syn-5005",
            "syn-g-5005",
            "Ascent",
            "syn-team-glass",
            "Glass Harbor",
            "2026-03-06T18:00:00Z",
            "attack",
            _retake_game(11, "WLW", [-1, 0, 0]),
        ),
        _game(
            "syn-5006",
            "syn-g-5006",
            "Ascent",
            "syn-team-lantern",
            "Lantern",
            "2026-03-13T18:00:00Z",
            "defense",
            _must_win_game(),
        ),
        _game(
            "syn-5007",
            "syn-g-5007",
            "Ascent",
            "syn-team-kiln",
            "Kiln",
            "2026-03-20T18:00:00Z",
            "defense",
            _must_win_game(),
        ),
        _game(
            "syn-5008",
            "syn-g-5008",
            "Ascent",
            "syn-team-paper",
            "Paper Club",
            "2026-03-27T18:00:00Z",
            "defense",
            _must_win_game(),
        ),
        _game(
            "syn-5009",
            "syn-g-5009",
            "Bind",
            "syn-team-finch",
            "Red Finch",
            "2026-04-03T18:00:00Z",
            "attack",
            _bind_game(),
        ),
        _game(
            "syn-5010",
            "syn-g-5010",
            "Bind",
            "syn-team-glass",
            "Glass Harbor",
            "2026-04-10T18:00:00Z",
            "attack",
            _bind_game(),
        ),
    )
    _assert_demo(games)
    return games


def _walk(game: GamePlan):
    score_for = 0
    score_against = 0
    for number, plan in enumerate(game.rounds, start=1):
        yield number, plan, score_for, score_against
        if plan.nw_wins:
            score_for += 1
        else:
            score_against += 1


def _assert_demo(games: tuple[GamePlan, ...]) -> None:
    retakes = []
    thin = []
    bind_hits = []
    for game in games:
        for number, plan, score_for, score_against in _walk(game):
            if (
                game.map_name == "Ascent"
                and plan.side == "defense"
                and plan.economy == "anti-eco"
                and plan.pattern == "b-retake"
            ):
                retakes.append(plan)
            pressure = classify_pressure(score_for, score_against)
            numbers = classify_numbers(plan.man_diff)
            if (
                game.map_name == "Ascent"
                and plan.side == "attack"
                and plan.economy == "pistol"
                and numbers == "man-down"
                and pressure == "must-win"
                and plan.pattern == "a-hit"
            ):
                thin.append(plan)
            if game.map_name == "Bind" and plan.side == "attack" and plan.economy == "full" and plan.pattern == "a-hit":
                bind_hits.append(plan)
    if len(retakes) != 23:
        raise AssertionError(f"expected 23 anti-eco B retakes, found {len(retakes)}")
    if sum(plan.nw_wins for plan in retakes) != 14:
        raise AssertionError("expected 14 retake wins")
    if len(thin) != 3:
        raise AssertionError(f"expected 3 thin pistol rounds, found {len(thin)}")
    if len(bind_hits) != 22:
        raise AssertionError(f"expected 22 Bind full A hits, found {len(bind_hits)}")
    man_down = [plan for plan in retakes if plan.man_diff <= -1]
    if len(man_down) != 5:
        raise AssertionError(f"expected 5 man-down retakes, found {len(man_down)}")


GAMES = build_games()
