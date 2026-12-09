# Situation Room

Situation Room is a VALORANT scouting desk for one question: what did this opponent do the last time the round looked like this?

You pick an opponent, a map, a side, and four situation filters: economy, man advantage, score pressure, and pattern (A/B hit, A/B retake, or mid). The app plots the matching rounds on an original minimap and puts the sample size on screen. A 95% Wilson interval decides the badge. A thin sample is greyed out, and the line on screen is the product: you only have a handful of rounds of this, so don't trust the picture.

This is an entry for Category 1 of the Cloud9 × JetBrains "Sky's The Limit" hackathon ([cloud9.devpost.com](https://cloud9.devpost.com/)). Built by Aaryan Ved Bhalla. Submissions close 12 January 2027 at 2:00 PM ET.

The repository ships a **fictional sample** in the GRID series-event shape so the app runs before GRID access exists. The banner in the UI says so. Numbers in that sample are not a scouting report.

## Run it

Python 3.11+ and Node 22.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
situation-room ingest --sample
situation-room serve
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). The API is on port 8000. Vite proxies `/api`.

To serve the built UI from the API instead, run `npm run build` in `frontend` and open [http://127.0.0.1:8000](http://127.0.0.1:8000).

Two presets are pinned:

- **Anti-eco B retake.** Northwind, Ascent, defense. 23 rounds, 14 wins, 95% interval 41–78%, badge **solid**.
- **Thin pistol sample.** Same team, attack, pistol, man down, must-win, A hit. 3 rounds, badge **weak**, plot greyed out.

`situation-room check` exits non-zero if those two slices drift.

## Tests

```bash
cd backend && python -m pytest -q
cd frontend && npm test
```

Or `make test` from the repo root after `make install`.

## GRID data, when you have it

The official starter is [cloud9esports/stl-hackathon-2026-grid-starter](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter). Clone it **next to** this repo, never inside it. The license forbids redistributing those files, including into a private git history.

```bash
git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git ../stl-hackathon-2026-grid-starter
situation-room ingest --grid ../stl-hackathon-2026-grid-starter --db ../data-grid.duckdb
```

Use a separate database path. `ingest` replaces the file you point it at. Keep the sample database if you still want the demo presets.

The ingester streams `.jsonl` and `.jsonl.zst`, joins `val-ability-supplements/` on `grid_event_id`, drops games rolled back by `series-!started-game`, and drops a feed session whose final `seriesState.valid` is false. Which fields it reads, and which it does not, is [DATA.md](DATA.md).

Real GRID coordinates will not line up with the sample diagrams. Site filters stay empty until you add a calibration file. See [calibrations/README.md](calibrations/README.md). Positions still plot, normalised by each game's `map.bounds`.

## How a round is matched

Team, map, and side are hard filters. The four situation filters select an exact cohort. The win rate, the Wilson interval, and the dots all come from that cohort only.

Nearest neighbours are a separate list: same team, map, and side, ranked by a weighted distance on loadout, pistol, man difference, score difference, and site. They are not mixed into the rate. When the cohort is thin, that list is the honest alternative, labelled as outside the filter.

A 3-means on kill and plant positions is drawn only when the badge is not weak.

Badge rules:

| Badge | Rule |
| --- | --- |
| Weak | Fewer than 8 decisive rounds, or a 95% interval wider than 0.55 |
| Solid | At least 20 rounds and a width of 0.42 or less |
| Limited | Anything else |

Economy, from the team's summed `loadoutValue` at the end of freeze:

| Label | Rule |
| --- | --- |
| Pistol | Round 1 or round 13 |
| Anti-eco | Not a pistol, this team ≥ 20,000, opponent < 5,000 |
| Eco | This team < 5,000 |
| Force | This team from 5,000 up to but not including 20,000 |
| Full | This team ≥ 20,000 and the round is not anti-eco |

Man advantage is allies alive minus opponents alive at the plant. Score pressure uses the score before the round. Must-win means the opponent has 12, or has at least 10 and leads by 3 or more. Pattern comes from the plant site when there is one (a hit or a retake, depending on side). With no plant, a first-contact in the mid box is mid. Otherwise the round is unlabelled and only shows up under pattern Any.

## JetBrains

Open the repo root in PyCharm and `frontend/` in WebStorm. Shared run configurations are in `.run/`. Junie guidelines are in `.junie/guidelines.md` (and `.junie/AGENTS.md`, which current Junie reads first). Setup notes for PyCharm, WebStorm, DataGrip, and Junie are in [JETBRAINS.md](JETBRAINS.md).

## Layout

```
backend/          FastAPI, DuckDB, GRID fold, tests
frontend/         React + canvas minimap
sample/synthetic  Fictional GRID-shaped series. See PROVENANCE.json
shared/           Original diagrams and the two demo presets
calibrations/     Optional real-map site boxes. Empty on purpose
```

## License and names

The code, the original diagrams, and the fictional sample are MIT. See [LICENSE](LICENSE).

The GRID starter files are not MIT and must not be committed. VALORANT, agent names, and weapon names are trademarks of Riot Games. This project is not endorsed by Riot Games, GRID, Cloud9, or JetBrains. The minimap is an original diagram. There are no Riot images, icons, or sounds.

[DATA.md](DATA.md) is the field contract.
