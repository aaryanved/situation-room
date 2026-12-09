"""Ingest a GRID starter checkout or the bundled synthetic sample into DuckDB.

Licensed GRID files stay in the starter checkout. This writes a local database
under data/cache, which is gitignored. The synthetic sample is original fiction
in the same event shape and is safe to keep in the repository.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from situation_room.grid.extract import parse_supplement
from situation_room.grid.fold import fold_series
from situation_room.grid.read import iter_jsonl, safe_join
from situation_room.paths import sample_root
from situation_room.store import replace_database


@dataclass(frozen=True)
class IndexedSeries:
    series_id: str
    event: str
    stage: str
    scheduled_start: str
    teams: str
    feed: Path
    supplement: Path | None


def locate_index(root: Path) -> tuple[Path, Path]:
    """Return (csv path, base directory for relative file columns)."""
    starter = root / "val" / "series.csv"
    if starter.exists():
        return starter, root
    local = root / "series.csv"
    if local.exists():
        return local, root
    raise FileNotFoundError(
        f"No series.csv under {root}. Point --grid at the starter repo root, or --sample at the synthetic folder."
    )


def read_provenance(root: Path) -> dict:
    path = root / "PROVENANCE.json"
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not payload.get("kind"):
            raise ValueError(f"{path} must be a JSON object with a kind field")
        return payload
    if (root / "val" / "series.csv").exists():
        return {
            "kind": "grid",
            "label": "Local GRID starter files. They are not part of this repository and must not be committed.",
        }
    raise FileNotFoundError(f"{root} has no PROVENANCE.json and is not a GRID starter checkout")


def load_index(root: Path) -> list[IndexedSeries]:
    csv_path, base = locate_index(root)
    rows: list[IndexedSeries] = []
    with csv_path.open(newline="", encoding="utf-8") as handle:
        for record in csv.DictReader(handle):
            supplement = (record.get("ability_supplement") or "").strip()
            rows.append(
                IndexedSeries(
                    series_id=record["series_id"].strip(),
                    event=(record.get("event") or "").strip(),
                    stage=(record.get("stage") or "").strip(),
                    scheduled_start=(record.get("scheduled_start") or "").strip(),
                    teams=(record.get("teams") or "").strip(),
                    feed=safe_join(base, record["file"].strip()),
                    supplement=safe_join(base, supplement) if supplement else None,
                )
            )
    return rows


def load_character_names(root: Path) -> dict[str, str]:
    path = root / "meta" / "characters.csv"
    if not path.exists():
        return {}
    names: dict[str, str] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for record in csv.DictReader(handle):
            if record.get("title") not in {None, "", "val"}:
                continue
            cid = (record.get("character_id") or "").strip()
            name = (record.get("name") or "").strip()
            if cid and name:
                names[cid] = name
    return names


def _aims_for(path: Path | None) -> tuple[dict, int, int]:
    if path is None or not path.exists():
        return {}, 0, 0
    joined: dict = {}
    seen = 0
    skipped = 0
    for row in iter_jsonl(path):
        seen += 1
        event_id, aim = parse_supplement(row)
        if event_id and aim is not None and aim.in_grid:
            joined[event_id] = aim
        else:
            skipped += 1
    return joined, seen, skipped


def ingest(root: Path, db_path: Path, *, expect_kind: str | None = None) -> dict[str, str]:
    root = root.resolve()
    provenance = read_provenance(root)
    kind = str(provenance.get("kind"))
    if expect_kind == "synthetic" and kind != "synthetic":
        raise SystemExit("Refusing --sample: this folder is not labelled synthetic.")
    if expect_kind == "grid" and kind == "synthetic":
        raise SystemExit("Refusing --grid: this folder is the synthetic sample. Use --sample.")
    index = load_index(root)
    names = load_character_names(root)
    records = []
    supplement_rows = 0
    supplement_skipped = 0
    for series in index:
        if not series.feed.exists():
            raise FileNotFoundError(f"Missing feed for series {series.series_id}: {series.feed}")
        aims, seen, skipped = _aims_for(series.supplement)
        supplement_rows += seen
        supplement_skipped += skipped
        envelopes = list(iter_jsonl(series.feed))
        records.extend(
            fold_series(
                envelopes,
                aims,
                series_id=series.series_id,
                scheduled_start=series.scheduled_start,
                event_name=series.event,
                character_names=names,
            )
        )
    ability_moments = sum(1 for record in records for moment in record.moments if moment.kind == "ability")
    meta = {
        "kind": kind,
        "label": str(provenance.get("label") or ""),
        "source": str(root),
        "ingested_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "series_count": str(len(index)),
        "round_count": str(len(records)),
        "ability_moments": str(ability_moments),
        "supplement_rows": str(supplement_rows),
        "supplement_unplotted": str(supplement_skipped),
        "tournament": str(provenance.get("tournament") or ""),
    }
    replace_database(db_path, records, meta)
    return meta


def ingest_sample(db_path: Path) -> dict[str, str]:
    return ingest(sample_root(), db_path, expect_kind="synthetic")
