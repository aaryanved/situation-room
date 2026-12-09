# JetBrains project setup

The project is set up so the IDEs open without a scavenger hunt.

## PyCharm

Open the repository root. The project has a Python module `backend` (`src` is the source root, `tests` is the test root) and a web module `frontend`.

1. Create `backend/.venv` and install with `pip install -e ".[dev]"`.
2. Point the project SDK at that interpreter. The shared files ask for an SDK named `Python 3.12`. If your install uses another name, choose the venv in the SDK dialog. That is expected.
3. Run configurations in `.run/`:
   - **Situation Room API** runs `python -m situation_room serve` from `backend/`.
   - **Backend tests** runs `python -m pytest -q` there.
4. A useful breakpoint is `situation_room/grid/fold.py`, on the `player-completed-plantBomb` branch. The sample's 23 retakes all pass through it. Step once and confirm `plant.alive` is the man-count snapshot, not the kills that happen after the plant.

PyCharm's pytest runner can also target `backend/tests` directly. The shell configuration is there so it works even before the SDK name matches.

## WebStorm

Open the `frontend` directory, not the repo root, if you want a clean JavaScript project. `frontend/.idea` is a web module that excludes `node_modules` and `dist`.

1. `npm install`.
2. The npm tool window script is `dev`. The shared configuration **Situation Room UI** runs it.
3. The canvas draw is `frontend/src/Minimap.tsx`. If a layer is wrong, break on `showPoint` and on `toCanvas` in `format.ts`. `npm test` covers the y-flip: feed y is up, canvas y is down.

The root PyCharm project also lists the frontend module, so one window can hold both. WebStorm is the better place to debug the canvas.

## DataGrip

Connect a DuckDB data source to `data/cache/situation_room.duckdb` after `situation-room ingest --sample`. Current DataGrip builds list DuckDB. If yours does not, add the DuckDB JDBC driver from the driver dialog and point it at that file.

Open `backend/sql/explore.sql` and run it top to bottom.

- Query 3 is the Ascent defense matrix. The anti-eco / B-retake cell should be 23 rounds and 14 wins. If it isn't, the sample and the app have drifted.
- Query 4 is the thin pistol slice. It should return 3 rows.
- Query 5 is how you draw a calibration file once real GRID coordinates are loaded. Plot `plant_x` and `plant_y` against `map.bounds`, then write `calibrations/<Map>.json` as normalised boxes. Do that on a copy of one series first. A wrong box mislabels every plant on that map.

When you ingest the starter, use a second database file (`--db`). Do not export a full table of GRID rows off the machine. Charts and counts are fine to keep. The files are not.

## Junie

Current Junie reads `.junie/AGENTS.md` and ignores other guideline files when that one exists. `.junie/guidelines.md` is the same text, kept because the hackathon brief asks for that path. If you edit one, edit both.

`.aiignore` keeps the starter checkout, DuckDB files, and the generated JSONL bodies out of context. The generator in `backend/src/situation_room/synthetic/` is the thing to read.

Junie should not be pointed at the starter directory. The license on those files says that if a tool lets you opt out of training or retention, you turn that on.
