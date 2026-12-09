"""Fold a GRID series into rounds.

Full states are merged by id. A partial state never deletes a player who is
simply absent from that event. `series-!started-game` drops the named game.
A session whose final `seriesState.valid` is false is dropped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from situation_room.features import (
    classify_economy,
    classify_numbers,
    classify_pattern,
    classify_pressure,
)
from situation_room.geometry import Bounds, diagram_for, label_point
from situation_room.grid.extract import (
    Aim,
    character_of,
    explicit_plant_site,
    game_from_series_state,
    has_operator,
    inventory_ids,
    normalise_side,
    note_valid,
    read_first_kill,
    read_position,
    read_round_number,
    read_weapon,
    read_win_type,
)


def _parse_time(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    text = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


@dataclass
class PlayerSnap:
    player_id: str
    team_id: str
    name: str = ""
    agent_id: str | None = None
    agent_name: str | None = None
    loadout_value: int | None = None
    money: int | None = None
    alive: bool | None = None
    has_operator: bool = False
    x: float | None = None
    y: float | None = None


@dataclass
class KillMark:
    killer_id: str
    victim_id: str
    killer_x: float
    killer_y: float
    victim_x: float
    victim_y: float
    weapon: str | None
    first: bool
    t_ms: int | None


@dataclass
class AbilityMark:
    player_id: str
    ability: str | None
    slot: str | None
    x: float
    y: float
    ax: float | None
    ay: float | None
    quality: str | None
    in_grid: bool
    t_ms: int | None


@dataclass
class PlantMark:
    player_id: str
    x: float
    y: float
    alive: dict[str, bool]
    site_explicit: str | None


@dataclass
class RoundBuild:
    game_id: str
    series_id: str
    map_name: str
    round_number: int
    bounds: Bounds
    attack_team_id: str
    defense_team_id: str
    score: dict[str, int]
    team_names: dict[str, str]
    players: dict[str, PlayerSnap] = field(default_factory=dict)
    kills: list[KillMark] = field(default_factory=list)
    abilities: list[AbilityMark] = field(default_factory=list)
    plant: PlantMark | None = None
    winner_team_id: str | None = None
    win_type: str | None = None
    started_at: datetime | None = None
    live_at: datetime | None = None


@dataclass
class Moment:
    kind: str
    team_id: str | None
    player_id: str | None
    player_name: str | None
    agent_name: str | None
    x: float
    y: float
    aim_x: float | None
    aim_y: float | None
    ability: str | None
    slot: str | None
    weapon: str | None
    quality: str | None
    in_grid: bool
    t_ms: int | None
    victim_team_id: str | None
    victim_player_id: str | None
    victim_name: str | None
    victim_x: float | None = None
    victim_y: float | None = None


@dataclass
class FeatureRow:
    team_id: str
    opponent_id: str
    side: str
    economy: str
    numbers: str
    man_diff: int
    pressure: str
    score_for: int
    score_against: int
    pattern: str
    won: bool | None
    loadout_for: int | None
    loadout_against: int | None
    pistol: bool
    plant_site: str | None


@dataclass
class RoundRecord:
    round_id: str
    game_id: str
    series_id: str
    map_name: str
    round_number: int
    scheduled_start: str
    event_name: str
    attack_team_id: str
    defense_team_id: str
    winner_team_id: str | None
    win_type: str | None
    plant_site: str | None
    plant_x: float | None
    plant_y: float | None
    site_source: str | None
    bounds: Bounds
    schematic_aligned: bool
    team_names: dict[str, str]
    players: list[PlayerSnap]
    features: list[FeatureRow]
    moments: list[Moment]


def _bounds_of(game: dict) -> tuple[str, Bounds] | None:
    raw_map = game.get("map")
    if not isinstance(raw_map, dict):
        return None
    name = raw_map.get("name")
    bounds = raw_map.get("bounds")
    if not isinstance(name, str) or not isinstance(bounds, dict):
        return None
    low = bounds.get("min") if isinstance(bounds.get("min"), dict) else {}
    high = bounds.get("max") if isinstance(bounds.get("max"), dict) else {}
    try:
        parsed = Bounds(float(low["x"]), float(low["y"]), float(high["x"]), float(high["y"]))
    except (KeyError, TypeError, ValueError):
        return None
    return name, parsed


def _apply_player(players: dict[str, PlayerSnap], team_id: str, raw: dict) -> None:
    if raw.get("id") is None:
        return
    pid = str(raw["id"])
    snap = players.get(pid)
    if snap is None:
        snap = PlayerSnap(player_id=pid, team_id=team_id)
        players[pid] = snap
    else:
        snap.team_id = team_id
    if isinstance(raw.get("name"), str):
        snap.name = raw["name"]
    agent_id, agent_name = character_of(raw)
    if agent_id:
        snap.agent_id = agent_id
    if agent_name:
        snap.agent_name = agent_name
    if isinstance(raw.get("loadoutValue"), (int, float)) and not isinstance(raw.get("loadoutValue"), bool):
        snap.loadout_value = int(raw["loadoutValue"])
    if isinstance(raw.get("money"), (int, float)) and not isinstance(raw.get("money"), bool):
        snap.money = int(raw["money"])
    if isinstance(raw.get("alive"), bool):
        snap.alive = raw["alive"]
    if "inventory" in raw:
        snap.has_operator = has_operator(raw)
        _ = inventory_ids(raw)
    pos = read_position(raw)
    if pos:
        snap.x, snap.y = pos


def _merge_game_players(rnd: RoundBuild, game: dict) -> None:
    teams = game.get("teams")
    if not isinstance(teams, list):
        return
    for team in teams:
        if not isinstance(team, dict) or team.get("id") is None:
            continue
        tid = str(team["id"])
        if isinstance(team.get("name"), str):
            rnd.team_names[tid] = team["name"]
        players = team.get("players")
        if not isinstance(players, list):
            continue
        for raw in players:
            if isinstance(raw, dict):
                _apply_player(rnd.players, tid, raw)


def _team_rows(rnd: RoundBuild, game: dict) -> None:
    """Sides and round-start score. Missing teams are left alone."""
    teams = game.get("teams")
    if not isinstance(teams, list):
        return
    for team in teams:
        if not isinstance(team, dict) or team.get("id") is None:
            continue
        tid = str(team["id"])
        if isinstance(team.get("name"), str):
            rnd.team_names[tid] = team["name"]
        side = normalise_side(team.get("side"))
        if side == "attack":
            rnd.attack_team_id = tid
        elif side == "defense":
            rnd.defense_team_id = tid
        if isinstance(team.get("score"), int):
            rnd.score[tid] = team["score"]
        players = team.get("players")
        if isinstance(players, list):
            for raw in players:
                if isinstance(raw, dict):
                    _apply_player(rnd.players, tid, raw)


def _elapsed(rnd: RoundBuild, occurred: str | None) -> int | None:
    moment = _parse_time(occurred)
    base = rnd.live_at or rnd.started_at
    if moment is None or base is None:
        return None
    return int((moment - base).total_seconds() * 1000)


def _open_round(event: dict, series_id: str, occurred: str | None, fallback_number: int) -> RoundBuild | None:
    actor = event.get("actor") if isinstance(event.get("actor"), dict) else {}
    state = actor.get("state") if isinstance(actor.get("state"), dict) else None
    game_id = None
    if isinstance(state, dict) and state.get("id") is not None:
        game_id = str(state["id"])
    elif actor.get("id") is not None:
        game_id = str(actor["id"])
    if game_id is None:
        return None
    parsed = _bounds_of(state) if isinstance(state, dict) else None
    if parsed is None:
        from_series = game_from_series_state(event, game_id)
        parsed = _bounds_of(from_series) if from_series else None
        if isinstance(from_series, dict) and state is None:
            state = from_series
    if parsed is None or not isinstance(state, dict):
        return None
    map_name, bounds = parsed
    number = read_round_number(event) or fallback_number
    rnd = RoundBuild(
        game_id=game_id,
        series_id=series_id,
        map_name=map_name,
        round_number=number,
        bounds=bounds,
        attack_team_id="",
        defense_team_id="",
        score={},
        team_names={},
        started_at=_parse_time(occurred),
    )
    _team_rows(rnd, state)
    series_game = game_from_series_state(event, game_id)
    if series_game is not None:
        _team_rows(rnd, series_game)
    if not rnd.attack_team_id or not rnd.defense_team_id:
        return None
    return rnd


def _loadout_sum(rnd: RoundBuild, team_id: str) -> int | None:
    players = [player for player in rnd.players.values() if player.team_id == team_id]
    if not players:
        return None
    values = [player.loadout_value for player in players]
    if any(value is None for value in values):
        return None
    return int(sum(value or 0 for value in values))


def _man_diff(rnd: RoundBuild, team_id: str, opponent_id: str) -> int:
    if rnd.plant is None or not rnd.plant.alive:
        return 0
    ours = 0
    theirs = 0
    for pid, alive in rnd.plant.alive.items():
        if not alive:
            continue
        player = rnd.players.get(pid)
        if player is None:
            continue
        if player.team_id == team_id:
            ours += 1
        elif player.team_id == opponent_id:
            theirs += 1
    return ours - theirs


def _opening_region(rnd: RoundBuild, diagram) -> str | None:
    if not rnd.kills:
        return None
    firsts = [kill for kill in rnd.kills if kill.first]
    kill = firsts[0] if firsts else rnd.kills[0]
    return label_point(kill.victim_x, kill.victim_y, rnd.bounds, diagram)


def _finish(rnd: RoundBuild, scheduled_start: str, event_name: str, names: dict[str, str]) -> RoundRecord | None:
    if not rnd.attack_team_id or not rnd.defense_team_id:
        return None
    for player in rnd.players.values():
        if not player.agent_name and player.agent_id and player.agent_id in names:
            player.agent_name = names[player.agent_id]
        if not player.agent_name:
            player.agent_name = player.agent_id or "Unknown"
    diagram = diagram_for(rnd.map_name, rnd.bounds)
    plant_site = None
    site_source = None
    if rnd.plant is not None:
        if rnd.plant.site_explicit:
            plant_site = rnd.plant.site_explicit
            site_source = "event"
        else:
            plant_site = label_point(rnd.plant.x, rnd.plant.y, rnd.bounds, diagram)
            if plant_site in {"A", "B"}:
                site_source = diagram.source if diagram else None
            else:
                plant_site = None
                site_source = None
    opening = _opening_region(rnd, diagram)
    features: list[FeatureRow] = []
    pairs = (
        (rnd.attack_team_id, rnd.defense_team_id, "attack"),
        (rnd.defense_team_id, rnd.attack_team_id, "defense"),
    )
    for team_id, opponent_id, side in pairs:
        loadout_for = _loadout_sum(rnd, team_id)
        loadout_against = _loadout_sum(rnd, opponent_id)
        economy = classify_economy(rnd.round_number, loadout_for, loadout_against)
        man_diff = _man_diff(rnd, team_id, opponent_id)
        score_for = int(rnd.score.get(team_id, 0))
        score_against = int(rnd.score.get(opponent_id, 0))
        won: bool | None
        if rnd.winner_team_id is None:
            won = None
        else:
            won = rnd.winner_team_id == team_id
        features.append(
            FeatureRow(
                team_id=team_id,
                opponent_id=opponent_id,
                side=side,
                economy=economy,
                numbers=classify_numbers(man_diff),
                man_diff=man_diff,
                pressure=classify_pressure(score_for, score_against),
                score_for=score_for,
                score_against=score_against,
                pattern=classify_pattern(side, plant_site, opening),
                won=won,
                loadout_for=loadout_for,
                loadout_against=loadout_against,
                pistol=economy == "pistol",
                plant_site=plant_site,
            )
        )
    moments: list[Moment] = []
    for kill in rnd.kills:
        killer = rnd.players.get(kill.killer_id)
        victim = rnd.players.get(kill.victim_id)
        moments.append(
            Moment(
                kind="kill",
                team_id=killer.team_id if killer else None,
                player_id=kill.killer_id,
                player_name=killer.name if killer else None,
                agent_name=killer.agent_name if killer else None,
                x=kill.killer_x,
                y=kill.killer_y,
                aim_x=None,
                aim_y=None,
                ability=None,
                slot=None,
                weapon=kill.weapon,
                quality=None,
                in_grid=True,
                t_ms=kill.t_ms,
                victim_team_id=victim.team_id if victim else None,
                victim_player_id=kill.victim_id,
                victim_name=victim.name if victim else None,
                victim_x=kill.victim_x,
                victim_y=kill.victim_y,
            )
        )
    for cast in rnd.abilities:
        player = rnd.players.get(cast.player_id)
        moments.append(
            Moment(
                kind="ability",
                team_id=player.team_id if player else None,
                player_id=cast.player_id,
                player_name=player.name if player else None,
                agent_name=player.agent_name if player else None,
                x=cast.x,
                y=cast.y,
                aim_x=cast.ax,
                aim_y=cast.ay,
                ability=cast.ability,
                slot=cast.slot,
                weapon=None,
                quality=cast.quality,
                in_grid=cast.in_grid,
                t_ms=cast.t_ms,
                victim_team_id=None,
                victim_player_id=None,
                victim_name=None,
            )
        )
    if rnd.plant is not None:
        planter = rnd.players.get(rnd.plant.player_id)
        moments.append(
            Moment(
                kind="plant",
                team_id=planter.team_id if planter else rnd.attack_team_id,
                player_id=rnd.plant.player_id,
                player_name=planter.name if planter else None,
                agent_name=planter.agent_name if planter else None,
                x=rnd.plant.x,
                y=rnd.plant.y,
                aim_x=None,
                aim_y=None,
                ability=None,
                slot=None,
                weapon=None,
                quality=None,
                in_grid=True,
                t_ms=None,
                victim_team_id=None,
                victim_player_id=None,
                victim_name=None,
            )
        )
    return RoundRecord(
        round_id=f"{rnd.game_id}:r{rnd.round_number}",
        game_id=rnd.game_id,
        series_id=rnd.series_id,
        map_name=rnd.map_name,
        round_number=rnd.round_number,
        scheduled_start=scheduled_start,
        event_name=event_name,
        attack_team_id=rnd.attack_team_id,
        defense_team_id=rnd.defense_team_id,
        winner_team_id=rnd.winner_team_id,
        win_type=rnd.win_type,
        plant_site=plant_site,
        plant_x=rnd.plant.x if rnd.plant else None,
        plant_y=rnd.plant.y if rnd.plant else None,
        site_source=site_source,
        bounds=rnd.bounds,
        schematic_aligned=diagram is not None,
        team_names=dict(rnd.team_names),
        players=list(rnd.players.values()),
        features=features,
        moments=moments,
    )


def fold_series(
    envelopes: list[dict],
    aims: dict[str, Aim],
    *,
    series_id: str,
    scheduled_start: str,
    event_name: str,
    character_names: dict[str, str] | None = None,
) -> list[RoundRecord]:
    names = character_names or {}
    kept: list[RoundBuild] = []
    session: list[RoundBuild] = []
    rolled: set[str] = set()
    session_valid: bool | None = None
    current: RoundBuild | None = None
    seen_numbers: dict[str, int] = {}

    def flush() -> None:
        nonlocal session, session_valid, current
        if session_valid is not False:
            kept.extend(rnd for rnd in session if rnd.game_id not in rolled)
        session = []
        session_valid = None
        current = None

    for envelope in envelopes:
        occurred = envelope.get("occurredAt") if isinstance(envelope.get("occurredAt"), str) else None
        events = envelope.get("events")
        if not isinstance(events, list):
            continue
        for event in events:
            if not isinstance(event, dict):
                continue
            etype = event.get("type")
            if not isinstance(etype, str):
                continue
            actor = event.get("actor") if isinstance(event.get("actor"), dict) else {}
            target = event.get("target") if isinstance(event.get("target"), dict) else {}
            session_valid = note_valid(event, session_valid)
            if etype in {"grid-started-feed"} or etype.endswith("-started-feed"):
                flush()
                continue
            if etype in {"grid-ended-feed"} or etype.endswith("-ended-feed"):
                session_valid = note_valid(event, session_valid)
                flush()
                continue
            if "!started-game" in etype:
                gid = target.get("id") or actor.get("id")
                if gid is not None:
                    rolled.add(str(gid))
                if current is not None and current.game_id in rolled:
                    current = None
                continue
            if etype == "game-started-round":
                fallback = seen_numbers.get(str(actor.get("id") or ""), 0) + 1
                opened = _open_round(event, series_id, occurred, fallback)
                if opened is None:
                    current = None
                    continue
                seen_numbers[opened.game_id] = opened.round_number
                current = opened
                session.append(opened)
                continue
            if current is None or current.game_id in rolled:
                continue
            if etype == "round-ended-freezetime":
                current.live_at = _parse_time(occurred) or current.live_at
                game = game_from_series_state(event, current.game_id)
                if game is not None:
                    _merge_game_players(current, game)
                continue
            if etype == "player-killed-player":
                killer_state = actor.get("state") if isinstance(actor.get("state"), dict) else {}
                victim_state = target.get("state") if isinstance(target.get("state"), dict) else {}
                kp = read_position(killer_state)
                vp = read_position(victim_state)
                if kp is None or vp is None or actor.get("id") is None or target.get("id") is None:
                    continue
                current.kills.append(
                    KillMark(
                        killer_id=str(actor["id"]),
                        victim_id=str(target["id"]),
                        killer_x=kp[0],
                        killer_y=kp[1],
                        victim_x=vp[0],
                        victim_y=vp[1],
                        weapon=read_weapon(actor),
                        first=read_first_kill(actor),
                        t_ms=_elapsed(current, occurred),
                    )
                )
                continue
            if etype == "player-completed-plantBomb":
                pos = read_position(actor.get("state") if isinstance(actor.get("state"), dict) else {})
                if pos is None or actor.get("id") is None:
                    continue
                game = game_from_series_state(event, current.game_id)
                if game is not None:
                    _merge_game_players(current, game)
                alive = {
                    pid: bool(player.alive)
                    for pid, player in current.players.items()
                    if player.alive is not None
                }
                current.plant = PlantMark(
                    player_id=str(actor["id"]),
                    x=pos[0],
                    y=pos[1],
                    alive=alive,
                    site_explicit=explicit_plant_site(event),
                )
                continue
            if etype == "player-used-ability":
                if actor.get("id") is None:
                    continue
                event_id = event.get("id")
                aim = aims.get(str(event_id)) if event_id is not None else None
                pos = (aim.x, aim.y) if aim is not None else read_position(
                    actor.get("state") if isinstance(actor.get("state"), dict) else {}
                )
                if pos is None:
                    continue
                ability = aim.ability if aim and aim.ability else (str(target["id"]) if target.get("id") is not None else None)
                slot = aim.slot if aim and aim.slot else None
                if slot is None and isinstance(target.get("state"), dict) and isinstance(target["state"].get("slot"), str):
                    slot = target["state"]["slot"]
                current.abilities.append(
                    AbilityMark(
                        player_id=str(actor["id"]),
                        ability=ability,
                        slot=slot,
                        x=pos[0],
                        y=pos[1],
                        ax=aim.ax if aim else None,
                        ay=aim.ay if aim else None,
                        quality=aim.quality if aim else None,
                        in_grid=True if aim is None else aim.in_grid,
                        t_ms=_elapsed(current, occurred),
                    )
                )
                continue
            if etype == "team-won-round":
                if actor.get("id") is not None:
                    current.winner_team_id = str(actor["id"])
                win_type = read_win_type(actor)
                if win_type:
                    current.win_type = win_type
                continue

    flush()
    if not any(kill.first for rnd in kept for kill in rnd.kills):
        pass
    for rnd in kept:
        if rnd.kills and not any(kill.first for kill in rnd.kills):
            earliest = min(rnd.kills, key=lambda kill: kill.t_ms if kill.t_ms is not None else 0)
            earliest.first = True
    records: list[RoundRecord] = []
    for rnd in kept:
        record = _finish(rnd, scheduled_start, event_name, names)
        if record is not None:
            records.append(record)
    return records
