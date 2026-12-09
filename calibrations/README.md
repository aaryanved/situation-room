# Site calibration

GRID does not name bomb sites. Situation Room labels a plant only when one of these is true:

1. The plant event itself carries a site string (`target.state.site`, `bombSite`, or `callout`). The 2026 starter feed does not.
2. A file here is named exactly `<Map name>.json` and its regions contain the plant's normalised position.
3. The game's `map.bounds` match an original diagram in `shared/schematics.json`. That is true for the fictional sample and false for real GRID bounds, on purpose.

A calibration file applies to every game with that map name. A bad box will mislabel real matches. Check plant coordinates in DataGrip with `backend/sql/explore.sql` before you add one.

```json
{
  "map": "Ascent",
  "regions": {
    "A": [0.62, 0.58, 0.3, 0.34],
    "B": [0.08, 0.08, 0.3, 0.32],
    "Mid": [0.4, 0.36, 0.22, 0.26]
  },
  "lines": []
}
```

Regions are `[x, y, width, height]` in normalised feed space, origin at the bottom left (`y` up). Do not name this example `Ascent.json` unless you mean to apply it. Set `SITUATION_ROOM_CALIBRATION_DIR` to point somewhere else.
