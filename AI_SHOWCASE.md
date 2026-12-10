# JetBrains workflow: Situation Room

Everything below happened on December 9, 2026, in PyCharm 2026.3.1 (Pro license) with the project opened at the repository root. Screenshots are in [`docs/jetbrains/`](docs/jetbrains/).

## Tools used

| Tool | What it was used for |
| --- | --- |
| PyCharm | Project interpreter, shared run configurations, the Python debugger |
| Database tools in PyCharm | DuckDB data source on the sample database, running `backend/sql/explore.sql` |
| Junie (in PyCharm's AI session tab, JetBrains AI) | Code review that found a missing test, then writing that test |

## 1. Interpreter and shared run configuration

The project interpreter was set to `backend/.venv` (Python 3.13.5). The shared shell run configuration **Backend tests** from `.run/` ran `python -m pytest -q` in `backend/` and finished with no failures. `pyproject.toml` already passes `-q`, so the run configuration's own `-q` hides pytest's summary line. A plain `pytest` run afterwards reported **26 passed**.

## 2. Debugging the plant snapshot

A breakpoint was set on the `player-completed-plantBomb` branch in `backend/src/situation_room/grid/fold.py` (line 615). The shared shell configuration cannot be debugged, so a temporary pytest configuration targeting `backend/tests` was debugged instead.

It stopped inside `test_explicit_site_beats_geometry_and_kill_weapon_comes_from_state_delta`. Stepping to line 627, where `current.plant = PlantMark(` is built, showed:

```
alive = {'a1': True, 'a2': True, 'd1': True, 'd2': True}
```

That dict is the man-count snapshot. The branch merges the event's game state into the current players, then copies each known `alive` value into `PlantMark.alive`. Later kills only add kill marks, so they do not change the snapshot.

![PyCharm debugger stopped at the plant snapshot](docs/jetbrains/jetbrains-pycharm-debug-plantbomb.png)

## 3. Checking the sample in the database tools

A DuckDB data source was added in PyCharm's Database tool window, pointing at `data/cache/situation_room.duckdb` (DuckDB 2.0.1). `backend/sql/explore.sql` was run there.

- Query 3, the Ascent defense matrix, returned the anti-eco / B-retake cell as **23 rounds and 14 wins**, matching the app.
- Query 4, the thin pistol slice, returned **3 rows**, matching the app.

![Query 3 in PyCharm's database tools](docs/jetbrains/jetbrains-database-query3.png)

## 4. Junie review

Prompt, in short: read `fold.py` and the backend tests, explain how the plant event sets the man-count snapshot, and say whether any test checks that `plant.alive` is captured at the plant rather than after later kills. Do not modify files.

Junie read the code and answered that the snapshot is copied at the plant and that later kills do not update it. It then said: **"No test directly verifies plant-time capture against later kills."** It proposed no edits.

That was checked against the tests. The plant fixture in `test_fold.py` has a kill before the plant and asserts the site and weapon, not the man count. Junie was right.

## 5. Junie writes the missing test

Prompt, in short: add `test_plant_alive_snapshot_ignores_kills_after_the_plant` to `backend/tests/test_fold.py`, using the existing helpers. Build a round with everyone alive at the plant, then a kill after the plant that kills defender `d1`, and assert the plant snapshot still marks `d1` alive. Do not change non-test files. Then run the backend tests.

Junie added the test and changed only `backend/tests/test_fold.py` (+53 lines). It reported 27 backend tests passed.

![Junie's response after adding the test](docs/jetbrains/jetbrains-junie-test.png)

### Review of what Junie wrote

- The test was kept. It monkeypatches `fold._finish` to capture `rnd.plant.alive`, and asserts that `d1` is still alive in that snapshot, that the attack side's `man_diff` is 0, and that the later kill's victim is `d1`.
- To check that the test actually catches the bug, the kill branch in `fold.py` was temporarily changed on a scratch copy so that a kill after the plant marks the victim dead in `plant.alive`. With that change, the new test was the only failure (1 failed, 26 passed). The scratch change was not kept.
- Afterwards: backend **27 passed**, frontend **4 passed**, and `situation-room check` still reports the 23-round solid slice and the 3-round weak slice.

![Test run in PyCharm showing the new test passed](docs/jetbrains/jetbrains-tests-after.png)

## What was rejected or left alone

- PyCharm rewrote some project files while the sessions ran (`.idea/modules.xml`, `.idea/situation-room.iml`, and it replaced `backend/backend.iml` with a generated module). Those changes were not committed, so the shared project layout stays as it was.
- The DuckDB data source PyCharm saved under `.idea/` was left out of the repository.
