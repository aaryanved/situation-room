"""Nearest-neighbour match on round state, plus a small k-means on positions.

Hard filters (team, map, side) define the pool. The four situation filters set
the query point. Rounds outside the exact cohort are returned as neighbours and
are not folded into the win rate.
"""

from __future__ import annotations

import math
import random

LOADOUT_SCALE = 30000.0

# Centroids in team loadout credits, matching the sample's kits and the
# economy bands in features.py. Real feeds land near these, not on them.
ECON_TARGET = {
    "pistol": (800.0, 800.0, 1.0),
    "eco": (4000.0, 21500.0, 0.0),
    "force": (12250.0, 21500.0, 0.0),
    "full": (21500.0, 21500.0, 0.0),
    "anti-eco": (21500.0, 4000.0, 0.0),
}

NUMBER_TARGET = {"man-down": -1.0, "even": 0.0, "man-up": 1.0}
PRESSURE_TARGET = {"must-win": -8.0, "close": 0.0, "calm": 6.0}


def _site_bits(pattern: str, plant_site: str | None) -> tuple[float, float, float]:
    site_a = 1.0 if plant_site == "A" or pattern in {"a-hit", "a-retake"} else 0.0
    site_b = 1.0 if plant_site == "B" or pattern in {"b-hit", "b-retake"} else 0.0
    mid = 1.0 if pattern == "mid" and not plant_site else 0.0
    if plant_site == "A":
        site_a, site_b, mid = 1.0, 0.0, 0.0
    elif plant_site == "B":
        site_a, site_b, mid = 0.0, 1.0, 0.0
    elif pattern == "mid":
        site_a, site_b, mid = 0.0, 0.0, 1.0
    return site_a, site_b, mid


def _query_sites(pattern: str) -> tuple[float, float, float]:
    if pattern in {"a-hit", "a-retake"}:
        return 1.0, 0.0, 0.0
    if pattern in {"b-hit", "b-retake"}:
        return 0.0, 1.0, 0.0
    if pattern == "mid":
        return 0.0, 0.0, 1.0
    return 0.0, 0.0, 0.0


def distance(row: dict, query: dict) -> float:
    """Weighted Euclidean distance. A filter left on `any` drops that axis."""
    terms: list[tuple[float, float, float, bool]] = []

    econ = query.get("economy", "any")
    if econ in ECON_TARGET:
        self_load, opp_load, pistol = ECON_TARGET[econ]
        terms.append((1.4, (row.get("loadout_for") or 0) / LOADOUT_SCALE, self_load / LOADOUT_SCALE, True))
        terms.append((1.4, (row.get("loadout_against") or 0) / LOADOUT_SCALE, opp_load / LOADOUT_SCALE, True))
        terms.append((1.3, 1.0 if row.get("pistol") else 0.0, pistol, True))
    else:
        terms.append((0.0, 0.0, 0.0, False))

    numbers = query.get("numbers", "any")
    terms.append((1.5, (row.get("man_diff") or 0) / 4.0, NUMBER_TARGET.get(numbers, 0.0) / 4.0, numbers in NUMBER_TARGET))

    pressure = query.get("pressure", "any")
    score_diff = (row.get("score_for") or 0) - (row.get("score_against") or 0)
    terms.append(
        (1.0, score_diff / 12.0, PRESSURE_TARGET.get(pressure, 0.0) / 12.0, pressure in PRESSURE_TARGET)
    )

    pattern = query.get("pattern", "any")
    row_sites = _site_bits(row.get("pattern") or "", row.get("plant_site"))
    query_sites = _query_sites(pattern)
    active_site = pattern not in {"any", ""}
    for weight, rv, qv in zip((1.6, 1.6, 1.2), row_sites, query_sites, strict=True):
        terms.append((weight, rv, qv, active_site))

    acc = 0.0
    weight_sum = 0.0
    for weight, rv, qv, active in terms:
        if not active:
            continue
        acc += weight * (rv - qv) ** 2
        weight_sum += weight
    if weight_sum == 0:
        return 0.0
    return math.sqrt(acc / weight_sum)


def nearest(rows: list[dict], query: dict, cohort_ids: set[str], limit: int = 8) -> list[dict]:
    ranked = []
    for row in rows:
        if row["round_id"] in cohort_ids:
            continue
        ranked.append((distance(row, query), row.get("scheduled_start") or "", row.get("round_number") or 0, row))
    ranked.sort(key=lambda item: (item[0], item[1], item[2], item[3]["round_id"]))
    return [
        {
            "round_id": row["round_id"],
            "distance": round(dist, 4),
            "economy": row["economy"],
            "numbers": row["numbers"],
            "pressure": row["pressure"],
            "pattern": row["pattern"],
            "man_diff": row["man_diff"],
            "won": bool(row["won"]) if row.get("won") is not None else None,
            "score_for": row["score_for"],
            "score_against": row["score_against"],
            "round_number": row["round_number"],
            "series_id": row["series_id"],
            "opponent_id": row["opponent_id"],
            "plant_site": row.get("plant_site"),
        }
        for dist, _start, _number, row in ranked[:limit]
    ]


def kmeans(points: list[tuple[float, float]], k: int = 3, iters: int = 12, seed: int = 7) -> list[dict]:
    if len(points) < k:
        return []
    rng = random.Random(seed)
    indexes = list(range(len(points)))
    rng.shuffle(indexes)
    centers = [points[index] for index in indexes[:k]]
    for _ in range(iters):
        groups: list[list[tuple[float, float]]] = [[] for _ in centers]
        for point in points:
            nearest_index = min(range(k), key=lambda i: (point[0] - centers[i][0]) ** 2 + (point[1] - centers[i][1]) ** 2)
            groups[nearest_index].append(point)
        new_centers = []
        for index, group in enumerate(groups):
            if not group:
                new_centers.append(centers[index])
                continue
            new_centers.append((sum(p[0] for p in group) / len(group), sum(p[1] for p in group) / len(group)))
        centers = new_centers
    return [{"nx": center[0], "ny": center[1], "n": len(groups[index])} for index, center in enumerate(centers)]
