"""Repository paths. The package is src-layout, so the repo root is three levels up."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def sample_root() -> Path:
    return repo_root() / "sample" / "synthetic"


def schematics_path() -> Path:
    return repo_root() / "shared" / "schematics.json"


def presets_path() -> Path:
    return repo_root() / "shared" / "presets.json"


def calibration_dir() -> Path:
    override = os.environ.get("SITUATION_ROOM_CALIBRATION_DIR")
    if override:
        return Path(override)
    return repo_root() / "calibrations"


def default_db_path() -> Path:
    override = os.environ.get("SITUATION_ROOM_DB")
    if override:
        return Path(override)
    return repo_root() / "data" / "cache" / "situation_room.duckdb"


def frontend_dist() -> Path:
    return repo_root() / "frontend" / "dist"
