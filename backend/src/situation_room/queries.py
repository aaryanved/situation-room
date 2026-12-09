"""Read the situation view: cohort, Wilson badge, plot points, neighbours."""

from __future__ import annotations

import json
from pathlib import Path

from situation_room.features import (
    ECONOMIES,
    NUMBERS,
    PATTERNS,
    PRESSURES,
    SIDES,
    mismatch_message,
)
from situation_room.geometry import Bounds, diagram_for, normalise
from situation_room.match import distance, kmeans, nearest
from situation_room.paths import presets_path
from situation_room.store import connect, fetch_all, meta_dict
from situation_room.wilson import confidence, headline_for, narrative, wilson

FILTERS = {
    "side": list(SIDES),
    "economy": ["any", *ECONOMIES],
    "numbers": ["any", *NUMBERS],
    "pressure": ["any", *PRESSURES],
    "pattern": ["any", *PATTERNS],
}


def _presets() -> dict:
    return json.loads(presets_path().read_text(encoding="utf-8"))


def _open(db_path: Path):
    if not db_path.exists():
        raise FileNotFoundError(f"No database at {db_path}. Run situation-room ingest --sample.")
    return connect(db_path, read_only=True)


def provenance_view(meta: dict[str, str]) -> dict:
    return {
        "kind": meta.get("kind", "unknown"),
        "label": meta.get("label", ""),
        "tournament": meta.get("tournament") or None,
        "ingested_at": meta.get("ingested_at"),
        "series_count": int(meta.get("series_count") or 0),
        "round_count": int(meta.get("round_count") or 0),
        "synthetic": meta.get("kind") == "synthetic",
    }


def bootstrap(db_path: Path) -> dict:
    connection = _open(db_path)
    try:
        meta = meta_dict(connection)
        teams = fetch_all(
            connection,
            """
            SELECT t.team_id AS id, t.name AS name, count(*) AS rounds
            FROM teams t
            JOIN round_features rf ON rf.team_id = t.team_id
            GROUP BY 1, 2
            ORDER BY rounds DESC, name
            """,
        )
        maps = fetch_all(
            connection,
            """
            SELECT rf.team_id, rf.map_name AS name, count(*) AS rounds,
                   min(CASE WHEN g.schematic_aligned THEN 1 ELSE 0 END) AS schematic
            FROM round_features rf
            JOIN rounds r ON r.round_id = rf.round_id
            JOIN games g ON g.game_id = r.game_id
            GROUP BY 1, 2
            ORDER BY name
            """,
        )
    finally:
        connection.close()
    by_team: dict[str, list[dict]] = {}
    for row in maps:
        by_team.setdefault(row["team_id"], []).append(
            {"name": row["name"], "rounds": row["rounds"], "schematic": bool(row["schematic"])}
        )
    preset_doc = _presets()
    return {
        "provenance": provenance_view(meta),
        "teams": [
            {"id": team["id"], "name": team["name"], "rounds": team["rounds"], "maps": by_team.get(team["id"], [])}
            for team in teams
        ],
        "filters": FILTERS,
        "presets": preset_doc["presets"],
        "default_preset": preset_doc["default"],
    }


def _bounds_from(row: dict) -> Bounds:
    return Bounds(row["min_x"], row["min_y"], row["max_x"], row["max_y"])


def _norm_pair(x: float | None, y: float | None, bounds: Bounds) -> tuple[float | None, float | None]:
    if x is None or y is None:
        return None, None
    return normalise(x, y, bounds)


def _aim_delta(aim_x: float | None, aim_y: float | None, bounds: Bounds) -> tuple[float | None, float | None]:
    if aim_x is None or aim_y is None or bounds.width() == 0 or bounds.height() == 0:
        return None, None
    return aim_x / bounds.width(), aim_y / bounds.height()


def coverage(db_path: Path, team_id: str, map_name: str, side: str) -> dict:
    connection = _open(db_path)
    try:
        rows = fetch_all(
            connection,
            """
            SELECT economy, pattern, count(*) AS n
            FROM round_features
            WHERE team_id = ? AND map_name = ? AND side = ?
            GROUP BY 1, 2
            """,
            [team_id, map_name, side],
        )
        other = fetch_all(
            connection,
            """
            SELECT count(*) AS n FROM round_features
            WHERE team_id = ? AND map_name = ? AND side = ? AND pattern = 'other'
            """,
            [team_id, map_name, side],
        )
    finally:
        connection.close()
    found = {(row["economy"], row["pattern"]): row["n"] for row in rows}
    cells = []
    for economy in ECONOMIES:
        for pattern in PATTERNS:
            cells.append({"economy": economy, "pattern": pattern, "n": int(found.get((economy, pattern), 0))})
    return {"team_id": team_id, "map": map_name, "side": side, "cells": cells, "other": int(other[0]["n"])}


def situation(db_path: Path, query: dict) -> dict:
    required = ("team_id", "map", "side", "economy", "numbers", "pressure", "pattern")
    missing = [key for key in required if not query.get(key)]
    if missing:
        raise ValueError(f"Missing {', '.join(missing)}")
    for key, allowed in (
        ("side", FILTERS["side"]),
        ("economy", FILTERS["economy"]),
        ("numbers", FILTERS["numbers"]),
        ("pressure", FILTERS["pressure"]),
        ("pattern", FILTERS["pattern"]),
    ):
        if query[key] not in allowed:
            raise ValueError(f"Unknown {key}: {query[key]}")

    connection = _open(db_path)
    try:
        meta = meta_dict(connection)
        blocked = mismatch_message(query["side"], query["pattern"])
        pool = fetch_all(
            connection,
            """
            SELECT rf.*, t.name AS opponent_name
            FROM round_features rf
            LEFT JOIN teams t ON t.team_id = rf.opponent_id
            WHERE rf.team_id = ? AND rf.map_name = ? AND rf.side = ?
            """,
            [query["team_id"], query["map"], query["side"]],
        )
        games = fetch_all(
            connection,
            """
            SELECT DISTINCT g.*
            FROM games g
            JOIN rounds r ON r.game_id = g.game_id
            JOIN round_features rf ON rf.round_id = r.round_id
            WHERE rf.team_id = ? AND rf.map_name = ? AND rf.side = ?
            """,
            [query["team_id"], query["map"], query["side"]],
        )
        if blocked:
            diagram = _diagram_for_games(games)
            return _empty(meta, query, blocked, diagram, pool)

        cohort = [row for row in pool if _matches(row, query)]
        cohort_ids = {row["round_id"] for row in cohort}
        decisive = [row for row in cohort if row.get("won") is not None]
        wins = sum(1 for row in decisive if row["won"])
        n = len(decisive)
        interval = wilson(wins, n) if n else None
        low, high, width = interval if interval else (None, None, None)
        level = confidence(n, width)
        headline = headline_for(query["pattern"])
        agents = _agents(connection, cohort_ids, query["team_id"])
        moments = _moments(connection, cohort_ids)
        players = _players(connection, cohort_ids, query["team_id"])
        operator_kills = _operator_kills(moments, query["team_id"])
    finally:
        connection.close()

    game_bounds = {row["game_id"]: _bounds_from(row) for row in games}
    round_game = {row["round_id"]: row for row in cohort}
    points = []
    cluster_points: list[tuple[float, float]] = []
    for moment in moments:
        feature = round_game.get(moment["round_id"])
        if feature is None:
            continue
        bounds = game_bounds.get(moment["game_id"])
        if bounds is None:
            continue
        nx, ny = _norm_pair(moment["x"], moment["y"], bounds)
        if nx is None or ny is None:
            continue
        aim_dx, aim_dy = _aim_delta(moment["aim_x"], moment["aim_y"], bounds)
        vnx, vny = _norm_pair(moment["victim_x"], moment["victim_y"], bounds)
        relation = "us" if moment["team_id"] == query["team_id"] else "them"
        points.append(
            {
                "round_id": moment["round_id"],
                "kind": moment["kind"],
                "nx": nx,
                "ny": ny,
                "aim_dx": aim_dx,
                "aim_dy": aim_dy,
                "victim_nx": vnx,
                "victim_ny": vny,
                "relation": relation,
                "agent": moment["agent_name"],
                "player": moment["player_name"],
                "ability": moment["ability"],
                "slot": moment["slot"],
                "weapon": moment["weapon"],
                "quality": moment["quality"],
                "in_grid": moment["in_grid"],
                "t_ms": moment["t_ms"],
                "opponent": feature.get("opponent_name"),
                "round_number": feature["round_number"],
                "won": feature["won"],
                "victim": moment["victim_name"],
            }
        )
        if moment["kind"] in {"kill", "plant"} and relation == "us":
            cluster_points.append((nx, ny))
        if moment["kind"] == "plant":
            cluster_points.append((nx, ny))

    tape = []
    for row in sorted(cohort, key=lambda item: (item.get("scheduled_start") or "", item["round_number"], item["round_id"])):
        tape.append(
            {
                "round_id": row["round_id"],
                "series_id": row["series_id"],
                "opponent": row.get("opponent_name") or row["opponent_id"],
                "round_number": row["round_number"],
                "economy": row["economy"],
                "numbers": row["numbers"],
                "pressure": row["pressure"],
                "pattern": row["pattern"],
                "man_diff": row["man_diff"],
                "score_for": row["score_for"],
                "score_against": row["score_against"],
                "won": row["won"],
                "plant_site": row.get("plant_site"),
                "loadout_for": row.get("loadout_for"),
                "loadout_against": row.get("loadout_against"),
                "scheduled_start": row.get("scheduled_start"),
                "agents": players.get(row["round_id"], []),
                "distance": round(distance(row, query), 4),
            }
        )

    neighbours = nearest(pool, query, cohort_ids)
    for neighbour in neighbours:
        match = next((row for row in pool if row["round_id"] == neighbour["round_id"]), None)
        neighbour["opponent"] = (match or {}).get("opponent_name") or neighbour["opponent_id"]

    diagram = _diagram_for_games(games)
    return {
        "provenance": provenance_view(meta),
        "query": query,
        "blocked": None,
        "cohort": {
            "n": n,
            "wins": wins,
            "rate": (wins / n) if n else None,
            "wilson": None
            if interval is None
            else {"low": low, "high": high, "width": width, "z": 1.96},
            "confidence": level,
            "headline": headline,
            "narrative": narrative(headline, wins, n, low, high, level),
            "caution": _caution(level, n),
        },
        "agents": agents,
        "operator_kills": operator_kills,
        "diagram": diagram,
        "points": points,
        "clusters": kmeans(cluster_points) if level != "weak" else [],
        "rounds": tape,
        "neighbours": neighbours,
    }


def _caution(level: str, n: int) -> str | None:
    if level != "weak":
        return None
    if n <= 0:
        return "No rounds match this situation."
    noun = "round" if n == 1 else "rounds"
    return f"You only have {n} {noun} of this. Don't trust it."


def _matches(row: dict, query: dict) -> bool:
    for key in ("economy", "numbers", "pressure", "pattern"):
        selected = query.get(key) or "any"
        if selected != "any" and row.get(key) != selected:
            return False
    return True


def _id_clause(round_ids: set[str]) -> tuple[str, list[str]]:
    ids = sorted(round_ids)
    marks = ", ".join("?" for _ in ids)
    return marks, ids


def _agents(connection, round_ids: set[str], team_id: str) -> list[dict]:
    if not round_ids:
        return []
    marks, ids = _id_clause(round_ids)
    rows = fetch_all(
        connection,
        f"""
        SELECT agent_name AS name, count(DISTINCT round_id) AS rounds
        FROM round_players
        WHERE team_id = ? AND round_id IN ({marks}) AND agent_name IS NOT NULL
        GROUP BY 1
        ORDER BY rounds DESC, name
        """,
        [team_id, *ids],
    )
    return [{"name": row["name"], "rounds": row["rounds"]} for row in rows]


def _players(connection, round_ids: set[str], team_id: str) -> dict[str, list[str]]:
    if not round_ids:
        return {}
    marks, ids = _id_clause(round_ids)
    rows = fetch_all(
        connection,
        f"""
        SELECT round_id, agent_name
        FROM round_players
        WHERE team_id = ? AND round_id IN ({marks})
        ORDER BY agent_name
        """,
        [team_id, *ids],
    )
    grouped: dict[str, list[str]] = {}
    for row in rows:
        if row["agent_name"]:
            grouped.setdefault(row["round_id"], []).append(row["agent_name"])
    return grouped


def _moments(connection, round_ids: set[str]) -> list[dict]:
    if not round_ids:
        return []
    marks, ids = _id_clause(round_ids)
    return fetch_all(connection, f"SELECT * FROM moments WHERE round_id IN ({marks})", ids)


def _operator_kills(moments: list[dict], team_id: str) -> int:
    return sum(
        1
        for moment in moments
        if moment["kind"] == "kill"
        and moment["team_id"] == team_id
        and isinstance(moment.get("weapon"), str)
        and moment["weapon"].lower() == "operator"
    )


def _diagram_for_games(games: list[dict]) -> dict | None:
    if not games:
        return None
    if not all(row["schematic_aligned"] for row in games):
        return {"aligned": False, "regions": [], "lines": [], "note": "Positions are normalised with each game's map.bounds. Site boxes stay hidden until a calibration file matches this map."}
    bounds = _bounds_from(games[0])
    diagram = diagram_for(games[0]["map_name"], bounds)
    if diagram is None:
        return {"aligned": False, "regions": [], "lines": [], "note": "No original diagram is aligned to these coordinates."}
    payload = diagram.as_api()
    payload["aligned"] = True
    payload["note"] = "Original diagram, aligned to this sample's coordinates. Not a Riot minimap. Aim ticks are facing at the cast, not where an ability landed."
    return payload


def _empty(meta, query, blocked, diagram, pool) -> dict:
    return {
        "provenance": provenance_view(meta),
        "query": query,
        "blocked": blocked,
        "cohort": {
            "n": 0,
            "wins": 0,
            "rate": None,
            "wilson": None,
            "confidence": "weak",
            "headline": headline_for(query["pattern"]),
            "narrative": blocked,
            "caution": None,
        },
        "agents": [],
        "operator_kills": 0,
        "diagram": diagram,
        "points": [],
        "clusters": [],
        "rounds": [],
        "neighbours": nearest(pool, query, set()) if not blocked else [],
    }
