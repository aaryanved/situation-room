"""DuckDB tables for rounds, situation labels, and plotted moments."""

from __future__ import annotations

from pathlib import Path

import duckdb

from situation_room.grid.fold import RoundRecord

SCHEMA = """
CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR);
CREATE TABLE teams (team_id VARCHAR PRIMARY KEY, name VARCHAR);
CREATE TABLE games (
    game_id VARCHAR PRIMARY KEY,
    series_id VARCHAR,
    map_name VARCHAR,
    min_x DOUBLE,
    min_y DOUBLE,
    max_x DOUBLE,
    max_y DOUBLE,
    schematic_aligned BOOLEAN,
    scheduled_start VARCHAR,
    event_name VARCHAR
);
CREATE TABLE rounds (
    round_id VARCHAR PRIMARY KEY,
    game_id VARCHAR,
    series_id VARCHAR,
    map_name VARCHAR,
    round_number INTEGER,
    attack_team_id VARCHAR,
    defense_team_id VARCHAR,
    winner_team_id VARCHAR,
    win_type VARCHAR,
    plant_site VARCHAR,
    plant_x DOUBLE,
    plant_y DOUBLE,
    site_source VARCHAR,
    scheduled_start VARCHAR
);
CREATE TABLE round_features (
    round_id VARCHAR,
    team_id VARCHAR,
    opponent_id VARCHAR,
    map_name VARCHAR,
    side VARCHAR,
    round_number INTEGER,
    economy VARCHAR,
    numbers VARCHAR,
    man_diff INTEGER,
    pressure VARCHAR,
    score_for INTEGER,
    score_against INTEGER,
    pattern VARCHAR,
    won BOOLEAN,
    loadout_for INTEGER,
    loadout_against INTEGER,
    pistol BOOLEAN,
    plant_site VARCHAR,
    series_id VARCHAR,
    scheduled_start VARCHAR,
    PRIMARY KEY (round_id, team_id)
);
CREATE TABLE round_players (
    round_id VARCHAR,
    team_id VARCHAR,
    player_id VARCHAR,
    player_name VARCHAR,
    agent_id VARCHAR,
    agent_name VARCHAR,
    loadout_value INTEGER,
    money INTEGER,
    has_operator BOOLEAN
);
CREATE TABLE moments (
    round_id VARCHAR,
    game_id VARCHAR,
    kind VARCHAR,
    team_id VARCHAR,
    player_id VARCHAR,
    player_name VARCHAR,
    agent_name VARCHAR,
    x DOUBLE,
    y DOUBLE,
    aim_x DOUBLE,
    aim_y DOUBLE,
    ability VARCHAR,
    slot VARCHAR,
    weapon VARCHAR,
    quality VARCHAR,
    in_grid BOOLEAN,
    t_ms INTEGER,
    victim_team_id VARCHAR,
    victim_player_id VARCHAR,
    victim_name VARCHAR,
    victim_x DOUBLE,
    victim_y DOUBLE
);
CREATE INDEX idx_features_query ON round_features (team_id, map_name, side, economy, pattern);
"""


def connect(path: Path, *, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def replace_database(path: Path, records: list[RoundRecord], meta: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    wal = Path(str(path) + ".wal")
    if wal.exists():
        wal.unlink()
    connection = connect(path)
    try:
        connection.execute(SCHEMA)
        connection.executemany("INSERT INTO meta VALUES (?, ?)", list(meta.items()))
        teams: dict[str, str] = {}
        games: list[tuple] = []
        rounds: list[tuple] = []
        features: list[tuple] = []
        players: list[tuple] = []
        moments: list[tuple] = []
        seen_games: set[str] = set()
        for record in records:
            teams.update(record.team_names)
            if record.game_id not in seen_games:
                seen_games.add(record.game_id)
                games.append(
                    (
                        record.game_id,
                        record.series_id,
                        record.map_name,
                        record.bounds.min_x,
                        record.bounds.min_y,
                        record.bounds.max_x,
                        record.bounds.max_y,
                        record.schematic_aligned,
                        record.scheduled_start,
                        record.event_name,
                    )
                )
            rounds.append(
                (
                    record.round_id,
                    record.game_id,
                    record.series_id,
                    record.map_name,
                    record.round_number,
                    record.attack_team_id,
                    record.defense_team_id,
                    record.winner_team_id,
                    record.win_type,
                    record.plant_site,
                    record.plant_x,
                    record.plant_y,
                    record.site_source,
                    record.scheduled_start,
                )
            )
            for feature in record.features:
                features.append(
                    (
                        record.round_id,
                        feature.team_id,
                        feature.opponent_id,
                        record.map_name,
                        feature.side,
                        record.round_number,
                        feature.economy,
                        feature.numbers,
                        feature.man_diff,
                        feature.pressure,
                        feature.score_for,
                        feature.score_against,
                        feature.pattern,
                        feature.won,
                        feature.loadout_for,
                        feature.loadout_against,
                        feature.pistol,
                        feature.plant_site,
                        record.series_id,
                        record.scheduled_start,
                    )
                )
            for player in record.players:
                players.append(
                    (
                        record.round_id,
                        player.team_id,
                        player.player_id,
                        player.name,
                        player.agent_id,
                        player.agent_name,
                        player.loadout_value,
                        player.money,
                        player.has_operator,
                    )
                )
            for moment in record.moments:
                moments.append(
                    (
                        record.round_id,
                        record.game_id,
                        moment.kind,
                        moment.team_id,
                        moment.player_id,
                        moment.player_name,
                        moment.agent_name,
                        moment.x,
                        moment.y,
                        moment.aim_x,
                        moment.aim_y,
                        moment.ability,
                        moment.slot,
                        moment.weapon,
                        moment.quality,
                        moment.in_grid,
                        moment.t_ms,
                        moment.victim_team_id,
                        moment.victim_player_id,
                        moment.victim_name,
                        moment.victim_x,
                        moment.victim_y,
                    )
                )
        if teams:
            connection.executemany("INSERT INTO teams VALUES (?, ?)", list(teams.items()))
        if games:
            connection.executemany("INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", games)
        if rounds:
            connection.executemany(
                "INSERT INTO rounds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rounds,
            )
        if features:
            connection.executemany(
                "INSERT INTO round_features VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                features,
            )
        if players:
            connection.executemany("INSERT INTO round_players VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", players)
        if moments:
            connection.executemany(
                "INSERT INTO moments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                moments,
            )
    finally:
        connection.close()


def fetch_all(connection: duckdb.DuckDBPyConnection, sql: str, params: list | tuple = ()) -> list[dict]:
    cursor = connection.execute(sql, params)
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def meta_dict(connection: duckdb.DuckDBPyConnection) -> dict[str, str]:
    rows = fetch_all(connection, "SELECT key, value FROM meta")
    return {row["key"]: row["value"] for row in rows}
