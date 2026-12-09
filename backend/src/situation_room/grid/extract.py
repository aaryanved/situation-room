"""Pull the fields Situation Room uses out of a GRID event.

The feed nests kill and ability positions under `state.game.position`.
Players inside a full `seriesState` carry `position` on the player object.
Weapon names usually arrive as keys of `stateDelta.round.weaponKills` or
`stateDelta.game.weaponKills` (item ids such as `vandal`). Ability ids are
`target.id` on `player-used-ability`. None of these events name a bomb site.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from situation_room.geometry import canon_site


def _num(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def read_position(state: object) -> tuple[float, float] | None:
    if not isinstance(state, dict):
        return None
    containers = [state]
    game = state.get("game")
    if isinstance(game, dict):
        containers.append(game)
    for container in containers:
        pos = container.get("position")
        if isinstance(pos, dict):
            x = _num(pos.get("x"))
            y = _num(pos.get("y"))
            if x is not None and y is not None:
                return x, y
    return None


def normalise_side(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if text in {"attacker", "attack", "atk"}:
        return "attack"
    if text in {"defender", "defense", "defence", "def"}:
        return "defense"
    return None


def read_weapon(actor: dict) -> str | None:
    delta = actor.get("stateDelta")
    if isinstance(delta, dict):
        for scope in ("round", "game"):
            node = delta.get(scope)
            if isinstance(node, dict):
                kills = node.get("weaponKills")
                if isinstance(kills, dict) and kills:
                    return str(next(iter(kills.keys())))
    state = actor.get("state")
    if isinstance(state, dict):
        weapon = state.get("weapon")
        if isinstance(weapon, dict) and weapon.get("name"):
            return str(weapon["name"])
        if isinstance(weapon, str) and weapon:
            return weapon
    return None


def read_first_kill(actor: dict) -> bool:
    delta = actor.get("stateDelta")
    if not isinstance(delta, dict):
        return False
    rnd = delta.get("round")
    if isinstance(rnd, dict) and rnd.get("firstKill") is True:
        return True
    return False


def read_win_type(actor: dict) -> str | None:
    delta = actor.get("stateDelta")
    if not isinstance(delta, dict):
        return None
    rnd = delta.get("round")
    if isinstance(rnd, dict) and isinstance(rnd.get("winType"), str):
        return rnd["winType"]
    return None


def read_round_number(event: dict) -> int | None:
    actor = event.get("actor") if isinstance(event.get("actor"), dict) else {}
    delta = actor.get("stateDelta") if isinstance(actor, dict) else None
    if isinstance(delta, dict):
        segments = delta.get("segments")
        if isinstance(segments, list) and segments and isinstance(segments[0], dict):
            seq = segments[0].get("sequenceNumber")
            if isinstance(seq, int):
                return seq
    target = event.get("target") if isinstance(event.get("target"), dict) else {}
    state = target.get("state") if isinstance(target, dict) else None
    if isinstance(state, dict) and isinstance(state.get("sequenceNumber"), int):
        return state["sequenceNumber"]
    return None


def inventory_ids(player: dict) -> list[str]:
    inventory = player.get("inventory")
    items: list = []
    if isinstance(inventory, dict):
        raw = inventory.get("items")
        if isinstance(raw, list):
            items = raw
    elif isinstance(inventory, list):
        items = inventory
    found = []
    for item in items:
        if isinstance(item, str):
            found.append(item.lower())
        elif isinstance(item, dict):
            token = item.get("id") or item.get("name") or ""
            if token:
                found.append(str(token).lower())
    return found


def has_operator(player: dict) -> bool:
    return any(item == "operator" or item.endswith("/operator") for item in inventory_ids(player))


def character_of(player: dict) -> tuple[str | None, str | None]:
    character = player.get("character")
    if isinstance(character, dict):
        cid = character.get("id")
        name = character.get("name")
        return (str(cid) if cid is not None else None, str(name) if name else None)
    if isinstance(character, str) and character:
        return character, None
    return None, None


def explicit_plant_site(event: dict) -> str | None:
    """Forward-compatible site read. The 2026 starter feed does not set one."""
    nodes: list[dict] = []
    for key in ("target", "actor"):
        node = event.get(key)
        if isinstance(node, dict):
            nodes.append(node)
            state = node.get("state")
            if isinstance(state, dict):
                nodes.append(state)
    for node in nodes:
        for field in ("site", "bombSite", "callout"):
            site = canon_site(node.get(field))
            if site:
                return site
        if node.get("type") in {"bombSite", "site"}:
            site = canon_site(node.get("id")) or canon_site(node.get("name"))
            if site:
                return site
    return None


def game_from_series_state(event: dict, game_id: str) -> dict | None:
    state = event.get("seriesState")
    if not isinstance(state, dict):
        return None
    games = state.get("games")
    if not isinstance(games, list):
        return None
    matched = [game for game in games if isinstance(game, dict) and str(game.get("id")) == str(game_id)]
    if matched:
        return matched[0]
    dict_games = [game for game in games if isinstance(game, dict)]
    if len(dict_games) == 1:
        only = dict_games[0]
        if only.get("id") is None or str(only.get("id")) == str(game_id):
            return only
    return None


def note_valid(event: dict, current: bool | None) -> bool | None:
    state = event.get("seriesState")
    if isinstance(state, dict) and isinstance(state.get("valid"), bool):
        return state["valid"]
    return current


@dataclass(frozen=True)
class Aim:
    x: float
    y: float
    ax: float | None
    ay: float | None
    slot: str | None
    ability: str | None
    quality: str | None
    in_grid: bool
    player_id: str | None
    game_id: str | None


def _unit_xy(view: object) -> tuple[float | None, float | None]:
    if not isinstance(view, dict):
        return None, None
    vx = _num(view.get("x"))
    vy = _num(view.get("y"))
    if vx is None or vy is None:
        return None, None
    mag = math.hypot(vx, vy)
    if mag < 1e-6:
        return None, None
    return vx / mag, vy / mag


def _frame_position(frame: object) -> tuple[float, float] | None:
    if not isinstance(frame, dict):
        return None
    return read_position(frame)


def pick_supplement_frame(row: dict) -> tuple[dict | None, str | None]:
    """Choose the position record for one supplement line.

    `gap_exceeded` must not use `interpolated`. `missing_both` has no position.
    Every other quality prefers `interpolated`, which is the documented cast-time estimate.
    """
    quality = row.get("quality") if isinstance(row.get("quality"), str) else None
    if quality == "missing_both":
        return None, quality
    if quality == "gap_exceeded":
        frames = [row.get("frame_before"), row.get("frame_after")]
        usable = [frame for frame in frames if isinstance(frame, dict) and _frame_position(frame)]
        if not usable:
            return None, quality
        frame = min(usable, key=lambda item: abs(_num(item.get("offset_ms")) or 1e9))
        return frame, quality
    interpolated = row.get("interpolated")
    if isinstance(interpolated, dict) and _frame_position(interpolated):
        return interpolated, quality
    for key in ("frame_before", "frame_after"):
        frame = row.get(key)
        if isinstance(frame, dict) and _frame_position(frame):
            return frame, quality
    return None, quality


def parse_supplement(row: dict) -> tuple[str | None, Aim | None]:
    event_id = row.get("grid_event_id")
    event_key = str(event_id) if isinstance(event_id, str) and event_id else None
    frame, quality = pick_supplement_frame(row)
    if frame is None:
        return event_key, None
    pos = _frame_position(frame)
    if pos is None:
        return event_key, None
    ax, ay = _unit_xy(frame.get("view"))
    in_grid = row.get("in_grid")
    if in_grid is None:
        in_grid = event_key is not None
    aim = Aim(
        x=pos[0],
        y=pos[1],
        ax=ax,
        ay=ay,
        slot=row.get("slot") if isinstance(row.get("slot"), str) else None,
        ability=row.get("ability") if isinstance(row.get("ability"), str) else None,
        quality=quality,
        in_grid=bool(in_grid),
        player_id=str(row["player_id"]) if row.get("player_id") is not None else None,
        game_id=str(row["game_id"]) if row.get("game_id") is not None else None,
    )
    return event_key, aim


def load_aims(rows: list[dict]) -> dict[str, Aim]:
    aims: dict[str, Aim] = {}
    for row in rows:
        event_id, aim = parse_supplement(row)
        if event_id and aim is not None and aim.in_grid:
            aims[event_id] = aim
    return aims
