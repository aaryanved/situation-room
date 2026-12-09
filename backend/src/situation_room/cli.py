"""Command line: generate the sample, ingest it or a GRID checkout, serve the app."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from situation_room.ingest import ingest, ingest_sample
from situation_room.paths import default_db_path, repo_root, sample_root
from situation_room.queries import situation
from situation_room.synthetic.emit import emit_all
from situation_room.synthetic.plans import GAMES


def _generate(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    events = root / "events"
    ability = root / "ability"
    events.mkdir(exist_ok=True)
    ability.mkdir(exist_ok=True)
    files = emit_all(GAMES)
    with (root / "series.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["series_id", "event", "stage", "scheduled_start", "teams", "file", "ability_supplement"],
        )
        writer.writeheader()
        for produced in files:
            feed_name = f"events/events_{produced.series_id}_grid.jsonl"
            supplement_name = f"ability/{produced.series_id}.jsonl"
            (root / feed_name).write_text(
                "".join(json.dumps(envelope, separators=(",", ":")) + "\n" for envelope in produced.envelopes),
                encoding="utf-8",
            )
            (root / supplement_name).write_text(
                "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in produced.supplements),
                encoding="utf-8",
            )
            writer.writerow(
                {
                    "series_id": produced.series_id,
                    "event": produced.event,
                    "stage": produced.stage,
                    "scheduled_start": produced.scheduled_start,
                    "teams": produced.teams_label,
                    "file": feed_name,
                    "ability_supplement": supplement_name,
                }
            )
    provenance = {
        "kind": "synthetic",
        "label": "Fictional sample. Not GRID and not a real team. Same event shape as the hackathon starter, so the app runs before GRID access.",
        "generator": "situation_room.synthetic",
        "tournament": "Harbor Circuit",
        "series": len(files),
        "note": "Team and player names are invented. Map diagrams are original. Do not read these numbers as a scouting report.",
    }
    (root / "PROVENANCE.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(files)} synthetic series to {root}")


def _check(db: Path) -> int:
    presets = json.loads((repo_root() / "shared" / "presets.json").read_text(encoding="utf-8"))
    expected = {"ascent-anti-eco-b-retake": (23, "solid"), "thin-pistol": (3, "weak")}
    failed = False
    for preset in presets["presets"]:
        view = situation(db, preset["query"])
        cohort = view["cohort"]
        want = expected.get(preset["id"])
        print(f"{preset['id']}: n={cohort['n']} confidence={cohort['confidence']} wins={cohort['wins']}")
        print(f"  {cohort['narrative']}")
        if want and (cohort["n"], cohort["confidence"]) != want:
            print(f"  expected n={want[0]} confidence={want[1]}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="situation-room", description="Situation Room scouting tool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    generate = sub.add_parser("generate-sample", help="Rewrite sample/synthetic from the scripted games")
    generate.add_argument("--out", type=Path, default=sample_root())

    ingest_parser = sub.add_parser("ingest", help="Build the local DuckDB from a feed directory")
    ingest_parser.add_argument("--sample", action="store_true", help="Ingest the bundled fictional sample")
    ingest_parser.add_argument("--grid", type=Path, help="Path to a local stl-hackathon-2026-grid-starter checkout")
    ingest_parser.add_argument("--db", type=Path, default=None)

    serve = sub.add_parser("serve", help="Ingest the sample if needed, then serve the API and built UI")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--db", type=Path, default=None)
    serve.add_argument("--no-auto-sample", action="store_true")

    check = sub.add_parser("check", help="Confirm the demo slices in the current database")
    check.add_argument("--db", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.cmd == "generate-sample":
        _generate(args.out)
        return
    db = args.db or default_db_path()
    if args.cmd == "ingest":
        if args.sample == bool(args.grid):
            raise SystemExit("Pass exactly one of --sample or --grid PATH")
        if args.sample:
            meta = ingest_sample(db)
        else:
            meta = ingest(args.grid, db, expect_kind="grid")
        print(json.dumps(meta, indent=2))
        return
    if args.cmd == "serve":
        if not db.exists() and not args.no_auto_sample:
            print(f"No database at {db}. Ingesting the synthetic sample.")
            ingest_sample(db)
        import os

        import uvicorn

        os.environ["SITUATION_ROOM_DB"] = str(db)
        uvicorn.run("situation_room.api:app", host=args.host, port=args.port, factory=False)
        return
    if args.cmd == "check":
        raise SystemExit(_check(db))


if __name__ == "__main__":
    main()
