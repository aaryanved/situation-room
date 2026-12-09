# GRID fields Situation Room uses

Sources, all public:

- [cloud9esports/stl-hackathon-2026-grid-starter](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter) README, `AGENTS.md`, and `val-ability-supplements/README.md`
- [GRID Series Events](https://docs.grid.gg/public/documentation/api-documentation/in-game-data/series-events) and the Series State reference. The Series Events API itself is not part of GRID Open Access. The hackathon distributes the event files. This app reads those files. It does not call the live API.

Positional data **does** exist, so ability marks stay in the product. Landing spots **do not**.

## What the feed actually contains

| Question | Answer |
| --- | --- |
| Player position on a kill | Yes. `actor.state.game.position` and `target.state.game.position`, `{x, y}` in centimetres. |
| Player position in a full state | Yes. `position` on the player object inside `seriesState`. |
| Ability cast position, aim, velocity | Yes, in the hackathon supplement, not in the GRID event alone. GRID's own ability position is 2D and can lag. The ingester prefers the supplement. |
| Ability landing location | **No.** The supplement README says so, and the category note says the same. Situation Room draws a short aim tick and does not invent a landing. |
| Bomb site name | **No.** Plants have a position and no callout. Site labels in the sample come from an original diagram whose bounds match the sample on purpose. Real series stay unlabelled until a calibration file exists. |
| Round economy | Derived. `loadoutValue` and `money` on each player at `round-ended-freezetime`. |
| Side | `team.side` is `attacker` or `defender`. |
| Weapon on a kill | Keys of `stateDelta.round.weaponKills` or `stateDelta.game.weaponKills` (item ids such as `vandal`). |
| Operator in the buy | `inventory.items[].id` contains `operator`. |

## Envelope and event fields that are read

Envelope: `occurredAt`, `seriesId`, `sequenceNumber`, `events[]`.

Event: `id`, `type`, `actor`, `target`, `seriesState`, `includesFullState` is not required. `seriesStateDelta` is not required. Unknown fields are ignored, so a real feed's extra keys do not matter. The synthetic envelopes add `"synthetic": true`. Real files simply omit it.

Event types the folder acts on:

| Type | What is kept |
| --- | --- |
| `grid-started-feed` / `grid-ended-feed` | Session boundary. `seriesState.valid` on the way out. `false` drops the session. |
| `series-!started-game` | `target.id` is a game to drop, including a technical restart. |
| `game-started-round` | Map name, `map.bounds.min/max.x/y`, teams, `side`, `score`, players, round `sequenceNumber` from `actor.stateDelta.segments[0]`. |
| `round-ended-freezetime` | Buy snapshot from `seriesState.games[]`: `loadoutValue`, `money`, `inventory.items[].id`, `character.id`, `character.name`, `alive`. |
| `player-killed-player` | Positions under `state.game.position`. Weapon and `firstKill` from `stateDelta`. |
| `player-completed-plantBomb` | Planter position. Alive flags from the full state GRID sends with plants. Optional site string if a future feed adds `site`, `bombSite`, or `callout`. |
| `player-used-ability` | `target.id` is the ability id. Position from the supplement when joined, otherwise `state.game.position`. |
| `team-won-round` | Winner team id. `stateDelta.round.winType` (`bombDefused`, `bombExploded`, `opponentEliminated`, …). |

A partial `seriesState` updates players by id and does not delete anyone who is merely absent from that event.

Index file: `val/series.csv` for a starter checkout, or `series.csv` for the sample. Columns: `series_id`, `event`, `stage`, `scheduled_start`, `teams`, `file`, `ability_supplement`. Paths are relative to the checkout root and may not contain `..`.

`meta/characters.csv` is optional and local. If it is present, `character_id` is joined to `name` for `title=val`. It is not copied into this repo.

## Ability supplement fields

Joined on `grid_event_id` = GRID `events[].id`. Read: `in_grid`, `quality`, `ability`, `slot`, `player_id`, `game_id`, `interpolated.position`, `interpolated.view`, `frame_before`, `frame_after`, `offset_ms`.

| Quality | Position used |
| --- | --- |
| `ok`, `missing_after`, `missing_before`, anything else with an `interpolated` position | `interpolated` |
| `gap_exceeded` | The frame with the smaller absolute `offset_ms`. `interpolated` is ignored. |
| `missing_both` | No position. The cast is not plotted. |
| `in_grid: false` | Not joined. These are mostly buy-phase casts. |

`view` is reduced to a 2D unit vector for the aim tick. Velocity is accepted and not drawn. Charges are not drawn.

## Fields that are intentionally unused

Damage breakdowns, assists, armor as a separate feature (it is inside `loadoutValue`), ultimate points, headshots, draft, and anything from League of Legends. There is no per-ability throw model and no estimated landing point.

## Sample versus a real checkout

`sample/synthetic/PROVENANCE.json` has `"kind": "synthetic"`. `situation-room ingest --sample` refuses any other folder. `ingest --grid` refuses the sample. The UI keeps the fictional-sample banner up whenever `kind` is synthetic.

The sample's map bounds are round numbers (`Ascent` 0–10000, `Bind` 0–12000 by 0–8000) so they match `shared/schematics.json` and do not collide with real GRID bounds. One series contains a decoy game, `syn-g-abandoned`, rolled back with `series-!started-game`. If that game survives ingest, the 23-round demo slice is wrong and `situation-room check` fails.
