-- Situation Room queries for DataGrip.
-- Data source: data/cache/situation_room.duckdb (or a second file you built with --grid).
-- If the database was ingested from the GRID starter, keep the results on this machine.

-- 1. What is loaded?
SELECT key, value FROM meta ORDER BY key;

-- 2. How many rounds does each team have on each map and side?
SELECT t.name, rf.map_name, rf.side, count(*) AS rounds
FROM round_features rf
JOIN teams t ON t.team_id = rf.team_id
GROUP BY 1, 2, 3
ORDER BY rounds DESC;

-- 3. The demo matrix: Northwind on Ascent defense.
SELECT economy, pattern, count(*) AS rounds,
       sum(CASE WHEN won THEN 1 ELSE 0 END) AS wins
FROM round_features
WHERE team_id = 'syn-team-northwind'
  AND map_name = 'Ascent'
  AND side = 'defense'
GROUP BY 1, 2
ORDER BY rounds DESC;

-- 4. The thin slice, counted by hand before you trust the badge.
SELECT round_number, score_for, score_against, man_diff, won, series_id
FROM round_features
WHERE team_id = 'syn-team-northwind'
  AND map_name = 'Ascent'
  AND side = 'attack'
  AND economy = 'pistol'
  AND numbers = 'man-down'
  AND pressure = 'must-win'
  AND pattern = 'a-hit'
ORDER BY series_id, round_number;

-- 5. Plant coordinates, for drawing a calibration file.
-- x and y are centimetres inside that game's map.bounds.
SELECT r.map_name, r.plant_site, r.site_source,
       r.plant_x, r.plant_y,
       g.min_x, g.min_y, g.max_x, g.max_y, g.schematic_aligned
FROM rounds r
JOIN games g ON g.game_id = r.game_id
WHERE r.plant_x IS NOT NULL
LIMIT 50;
