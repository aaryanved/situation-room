import json
from pathlib import Path

import pytest

from situation_room.geometry import Bounds
from situation_room.grid.extract import parse_supplement
from situation_room.grid.fold import fold_series
from situation_room.grid.read import iter_jsonl, safe_join


ASCENT = {
    "name": "Ascent",
    "bounds": {"min": {"x": 0, "y": 0}, "max": {"x": 10000, "y": 10000}},
}


def _player(pid, name, loadout, alive=True):
    return {
        "id": pid,
        "name": name,
        "alive": alive,
        "money": 0,
        "loadoutValue": loadout,
        "character": {"id": pid, "name": name},
        "inventory": {"items": [{"id": "vandal", "type": "weapon"}]},
        "position": {"x": 1000, "y": 1000},
    }


def _game(gid, teams):
    return {"id": gid, "map": ASCENT, "teams": teams}


def _team(tid, name, side, score, players):
    return {"id": tid, "name": name, "side": side, "score": score, "players": players}


def _envelope(seq, events, when="2026-01-01T00:00:00.000Z"):
    return {"occurredAt": when, "seriesId": "s", "sequenceNumber": seq, "events": events}


def _round_start(gid, number, teams, when="2026-01-01T00:00:10.000Z"):
    state = _game(gid, teams)
    return _envelope(
        number,
        [
            {
                "id": f"start-{gid}-{number}",
                "type": "game-started-round",
                "actor": {
                    "type": "game",
                    "id": gid,
                    "state": state,
                    "stateDelta": {"segments": [{"sequenceNumber": number}]},
                },
                "target": {"type": "round", "id": f"{gid}-r{number}", "state": {"sequenceNumber": number}},
                "includesFullState": True,
                "seriesState": {"id": "s", "valid": True, "games": [state]},
            }
        ],
        when,
    )


def _freeze(gid, teams):
    state = _game(gid, teams)
    return _envelope(
        50,
        [
            {
                "id": "freeze",
                "type": "round-ended-freezetime",
                "actor": {"type": "round", "id": "r"},
                "target": {"type": "freezetime", "id": "f"},
                "seriesState": {"id": "s", "valid": True, "games": [state]},
            }
        ],
        "2026-01-01T00:00:30.000Z",
    )


def _won(team_id):
    return _envelope(
        80,
        [
            {
                "id": "win",
                "type": "team-won-round",
                "actor": {"type": "team", "id": team_id, "stateDelta": {"round": {"winType": "opponentEliminated"}}},
                "target": {"type": "round", "id": "r"},
            }
        ],
        "2026-01-01T00:01:20.000Z",
    )


def _edges(valid):
    start = _envelope(1, [{"id": "gs", "type": "grid-started-feed", "actor": {"type": "grid", "id": "f"}, "target": {"type": "feed", "id": "s"}, "seriesState": {"id": "s"}}])
    end = _envelope(
        99,
        [
            {
                "id": "ge",
                "type": "grid-ended-feed",
                "actor": {"type": "grid", "id": "f"},
                "target": {"type": "feed", "id": "s"},
                "seriesState": {"id": "s", "valid": valid, "games": []},
            }
        ],
        "2026-01-01T00:02:00.000Z",
    )
    return start, end


def _teams(load_a=4300, load_b=4300):
    attack = _team("atk", "Attack", "attacker", 0, [_player("a1", "Alpha", load_a), _player("a2", "Ally", load_a)])
    defense = _team("def", "Defense", "defender", 0, [_player("d1", "Delta", load_b), _player("d2", "Drew", load_b)])
    return [attack, defense]


def test_partial_freeze_does_not_drop_players():
    teams = _teams()
    partial = [
        _team("atk", "Attack", "attacker", 0, [_player("a1", "Alpha", 9000)]),
        _team("def", "Defense", "defender", 0, [_player("d1", "Delta", 100)]),
    ]
    start, end = _edges(True)
    records = fold_series(
        [start, _round_start("g", 4, teams), _freeze("g", partial), _won("atk"), end],
        {},
        series_id="s",
        scheduled_start="2026-01-01T00:00:00Z",
        event_name="test",
    )
    assert len(records) == 1
    attack_players = [player for player in records[0].players if player.team_id == "atk"]
    assert {player.player_id for player in attack_players} == {"a1", "a2"}
    by_id = {player.player_id: player.loadout_value for player in attack_players}
    assert by_id["a1"] == 9000
    assert by_id["a2"] == 4300


def test_rollback_and_invalid_session():
    teams = _teams()
    start, end = _edges(True)
    bad_round = _round_start("g-bad", 4, teams, "2026-01-01T00:00:10.000Z")
    good_round = _round_start("g-good", 4, teams, "2026-01-01T00:00:40.000Z")
    rollback = _envelope(
        30,
        [
            {
                "id": "rb",
                "type": "series-!started-game",
                "actor": {"type": "series", "id": "s"},
                "target": {"type": "game", "id": "g-bad"},
            }
        ],
        "2026-01-01T00:00:20.000Z",
    )
    records = fold_series(
        [start, bad_round, rollback, good_round, _won("atk"), end],
        {},
        series_id="s",
        scheduled_start="2026-01-01T00:00:00Z",
        event_name="test",
    )
    assert [record.game_id for record in records] == ["g-good"]

    invalid_end = _edges(False)[1]
    dropped = fold_series(
        [start, good_round, _won("atk"), invalid_end],
        {},
        series_id="s",
        scheduled_start="2026-01-01T00:00:00Z",
        event_name="test",
    )
    assert dropped == []


def test_explicit_site_beats_geometry_and_kill_weapon_comes_from_state_delta():
    teams = _teams(load_a=4700, load_b=800)
    # Five players would cross the team bands; two players at these loadouts stay eco/force.
    start, end = _edges(True)
    kill = _envelope(
        60,
        [
            {
                "id": "k1",
                "type": "player-killed-player",
                "actor": {
                    "type": "player",
                    "id": "a1",
                    "state": {"game": {"position": {"x": 7000, "y": 7500}}},
                    "stateDelta": {"round": {"firstKill": True, "weaponKills": {"vandal": 1}}},
                },
                "target": {
                    "type": "player",
                    "id": "d1",
                    "state": {"game": {"position": {"x": 2000, "y": 2000}}},
                },
            }
        ],
        "2026-01-01T00:00:40.000Z",
    )
    plant = _envelope(
        70,
        [
            {
                "id": "p1",
                "type": "player-completed-plantBomb",
                "actor": {
                    "type": "player",
                    "id": "a1",
                    "state": {"game": {"position": {"x": 2100, "y": 2200}}},
                },
                "target": {"type": "plantBomb", "id": "spike", "state": {"site": "B"}},
                "seriesState": {"id": "s", "valid": True, "games": [_game("g", _teams())]},
            }
        ],
        "2026-01-01T00:00:50.000Z",
    )
    records = fold_series(
        [start, _round_start("g", 4, teams), kill, plant, _won("def"), end],
        {},
        series_id="s",
        scheduled_start="2026-01-01T00:00:00Z",
        event_name="test",
    )
    record = records[0]
    assert record.plant_site == "B"
    assert record.site_source == "event"
    attack = next(feature for feature in record.features if feature.side == "attack")
    assert attack.pattern == "b-hit"
    kill_moment = next(moment for moment in record.moments if moment.kind == "kill")
    assert kill_moment.weapon == "vandal"
    assert kill_moment.victim_x == pytest.approx(2000)


def test_plant_alive_snapshot_ignores_kills_after_the_plant(monkeypatch):
    import situation_room.grid.fold as fold

    teams = _teams()
    dead_teams = _teams()
    dead_teams[1]["players"][0]["alive"] = False
    dead_state = {"id": "s", "valid": True, "games": [_game("g", dead_teams)]}
    start, end = _edges(True)
    plant = _envelope(
        60,
        [{
            "id": "p1",
            "type": "player-completed-plantBomb",
            "actor": {"type": "player", "id": "a1", "state": {"game": {"position": {"x": 2100, "y": 2200}}}},
            "target": {"type": "plantBomb", "id": "spike", "state": {"site": "B"}},
            "seriesState": {"id": "s", "valid": True, "games": [_game("g", teams)]},
        }],
        "2026-01-01T00:00:40.000Z",
    )
    kill = _envelope(
        70,
        [{
            "id": "k1",
            "type": "player-killed-player",
            "actor": {"type": "player", "id": "a1", "state": {"game": {"position": {"x": 7000, "y": 7500}}}},
            "target": {"type": "player", "id": "d1", "state": {"alive": False, "game": {"position": {"x": 2000, "y": 2000}}}},
            "seriesState": dead_state,
        }],
        "2026-01-01T00:00:50.000Z",
    )
    won = _won("atk")
    won["events"][0]["seriesState"] = dead_state
    snapshots = []
    finish = fold._finish

    def capture_snapshot(rnd, *args):
        snapshots.append(dict(rnd.plant.alive))
        return finish(rnd, *args)

    monkeypatch.setattr(fold, "_finish", capture_snapshot)
    records = fold_series(
        [start, _round_start("g", 4, teams), plant, kill, won, end],
        {},
        series_id="s",
        scheduled_start="2026-01-01T00:00:00Z",
        event_name="test",
    )
    assert len(records) == 1
    assert snapshots[0]["d1"] is True
    assert next(feature for feature in records[0].features if feature.side == "attack").man_diff == 0
    assert next(moment for moment in records[0].moments if moment.kind == "kill").victim_player_id == "d1"


def test_gap_exceeded_uses_the_nearer_frame_and_missing_both_has_no_position():
    near, aim = parse_supplement(
        {
            "grid_event_id": "e1",
            "in_grid": True,
            "quality": "gap_exceeded",
            "ability": "toxic-screen",
            "slot": "ABILITY_2",
            "player_id": "p",
            "frame_before": {"offset_ms": -40, "position": {"x": 10, "y": 20}, "view": {"x": 1, "y": 0, "z": 0}},
            "frame_after": {"offset_ms": 900, "position": {"x": 9999, "y": 9999}, "view": {"x": 0, "y": 1, "z": 0}},
            "interpolated": {"position": {"x": 5000, "y": 5000}, "view": {"x": 0, "y": 1, "z": 0}},
        }
    )
    assert near == "e1"
    assert aim is not None
    assert (aim.x, aim.y) == (10, 20)
    assert aim.ax == pytest.approx(1)

    _, empty = parse_supplement({"grid_event_id": "e2", "in_grid": True, "quality": "missing_both"})
    assert empty is None

    _, skipped = parse_supplement(
        {
            "grid_event_id": None,
            "in_grid": False,
            "quality": "ok",
            "interpolated": {"position": {"x": 1, "y": 2}, "view": {"x": 0, "y": 1, "z": 0}},
        }
    )
    assert skipped is not None
    assert skipped.in_grid is False


def test_zst_roundtrip_and_path_guard(tmp_path: Path):
    import zstandard

    payload = json.dumps({"seriesId": "1", "events": []}) + "\n"
    target = tmp_path / "events_1_grid.jsonl.zst"
    target.write_bytes(zstandard.ZstdCompressor().compress(payload.encode()))
    rows = list(iter_jsonl(target))
    assert rows == [{"seriesId": "1", "events": []}]
    with pytest.raises(ValueError):
        safe_join(tmp_path, "../outside.jsonl")
    with pytest.raises(ValueError):
        safe_join(tmp_path, "/etc/passwd")


def test_geometry_helper_is_used_for_bounds():
    assert Bounds(0, 0, 10, 10).matches(Bounds(0, 0, 10, 10))
    assert not Bounds(0, 0, 10, 10).matches(Bounds(0, 0, 14, 10))
