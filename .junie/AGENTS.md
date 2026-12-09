# Situation Room

Scouting desk for one VALORANT opponent. Python (FastAPI, DuckDB) and a React canvas UI. Author: Aaryan Ved Bhalla. MIT.

Junie 2026 reads `.junie/AGENTS.md` first and, when that file exists, does not also read this one. Keep the two files identical.

## Before you edit

- Read `README.md` and `DATA.md`.
- Do not commit GRID starter files, `.zst`, decompressed feeds, parquet, sqlite, or any DuckDB built from them. Clone `stl-hackathon-2026-grid-starter` next to this repo. `.gitignore` already excludes it.
- The fictional sample under `sample/synthetic/` is generated. Change `backend/src/situation_room/synthetic/plans.py`, run `python -m situation_room generate-sample` from `backend/`, and re-ingest. Do not hand-edit the JSONL.
- Do not invent ability landing spots. The feed does not have them. Aim ticks are cast-time facing.
- Do not add Riot images, icons, fonts, or traced minimaps. Diagrams live in `shared/schematics.json` and are original.
- Do not label real GRID coordinates with the sample diagrams. Bounds must match, or a human-written file in `calibrations/` must.

## Commands

From `backend/` with the venv active:

| Task | Command |
| --- | --- |
| Tests | `python -m pytest -q` |
| Regenerate sample | `python -m situation_room generate-sample` |
| Ingest sample | `situation-room ingest --sample` |
| Demo check | `situation-room check` |
| API | `situation-room serve` |

From `frontend/`:

| Task | Command |
| --- | --- |
| Tests | `npm test` |
| Dev server | `npm run dev` |
| Typecheck and build | `npm run build` |

`situation-room check` must keep reporting 23 solid rounds for the anti-eco Ascent B retake and 3 weak rounds for the thin pistol preset.

## Code

- Package root is `backend/src/situation_room`. Tests are `backend/tests`.
- GRID parsing belongs in `grid/extract.py` and `grid/fold.py`. Situation labels belong in `features.py`. The Wilson badge belongs in `wilson.py`. Distance belongs in `match.py`.
- A partial `seriesState` updates players by id. It must not delete a player who is absent from that event.
- `series-!started-game` drops that game. A session with `seriesState.valid: false` is dropped.
- New GRID keys get a fixture in `tests/test_fold.py` before they grow a feature.
- UI copy for the badge comes from the API (`cohort.narrative`, `cohort.caution`). Do not recompute the interval in TypeScript.
- Feed y is up. Canvas y is down. `toCanvas` in `frontend/src/format.ts` is the flip. There is a test.

## Data honesty

- Sample provenance `kind` must stay `synthetic`, and the UI banner must stay up for that kind.
- Neighbours are not part of the win rate.
- Weak cohorts stay grey. Do not lower the badge thresholds to make the thin preset look solid.
- Team and player names in the sample are fictional (Northwind, Lantern, Kiln, Paper Club, Red Finch, Glass Harbor). Do not replace them with real roster names inside the committed sample.
