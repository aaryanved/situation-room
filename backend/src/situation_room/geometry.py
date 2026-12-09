"""Normalised map geometry.

GRID positions are centimetres inside `map.bounds`. Site names are not a GRID
field. A point is labelled only when a bounds-matched original schematic, or a
user calibration file, contains it. Real GRID bounds do not match the sample
schematics, so real sites stay unlabelled until a calibration file is added.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from situation_room.paths import calibration_dir, schematics_path


@dataclass(frozen=True)
class Bounds:
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    def width(self) -> float:
        return self.max_x - self.min_x

    def height(self) -> float:
        return self.max_y - self.min_y

    def matches(self, other: Bounds, tol: float = 1.0) -> bool:
        return (
            abs(self.min_x - other.min_x) <= tol
            and abs(self.min_y - other.min_y) <= tol
            and abs(self.max_x - other.max_x) <= tol
            and abs(self.max_y - other.max_y) <= tol
        )


@dataclass(frozen=True)
class Region:
    name: str
    x: float
    y: float
    w: float
    h: float

    def contains(self, nx: float, ny: float) -> bool:
        return self.x <= nx <= self.x + self.w and self.y <= ny <= self.y + self.h

    def center(self) -> tuple[float, float]:
        return self.x + self.w / 2.0, self.y + self.h / 2.0

    def area(self) -> float:
        return self.w * self.h


@dataclass(frozen=True)
class Diagram:
    map_name: str
    bounds: Bounds | None
    regions: tuple[Region, ...]
    lines: tuple[tuple[float, float, float, float], ...]
    source: str

    def region_at(self, nx: float, ny: float) -> str | None:
        hits = [region for region in self.regions if region.contains(nx, ny)]
        if not hits:
            return None
        hits.sort(key=lambda region: (region.area(), region.name))
        return hits[0].name

    def as_api(self) -> dict:
        return {
            "map": self.map_name,
            "source": self.source,
            "regions": [
                {"name": region.name, "x": region.x, "y": region.y, "w": region.w, "h": region.h}
                for region in self.regions
            ],
            "lines": [{"x1": line[0], "y1": line[1], "x2": line[2], "y2": line[3]} for line in self.lines],
        }


def _region_list(raw: dict) -> tuple[Region, ...]:
    regions = []
    for name, box in raw.items():
        x, y, w, h = box
        regions.append(Region(name, float(x), float(y), float(w), float(h)))
    return tuple(regions)


def _lines(raw: list) -> tuple[tuple[float, float, float, float], ...]:
    return tuple(tuple(float(v) for v in line) for line in raw)  # type: ignore[misc]


@lru_cache(maxsize=1)
def load_schematics() -> dict[str, Diagram]:
    path = schematics_path()
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    diagrams = {}
    for name, spec in payload.get("maps", {}).items():
        bounds_raw = spec.get("bounds")
        bounds = None
        if bounds_raw:
            bounds = Bounds(
                float(bounds_raw["min_x"]),
                float(bounds_raw["min_y"]),
                float(bounds_raw["max_x"]),
                float(bounds_raw["max_y"]),
            )
        diagrams[name] = Diagram(
            map_name=name,
            bounds=bounds,
            regions=_region_list(spec.get("regions", {})),
            lines=_lines(spec.get("lines", [])),
            source="schematic",
        )
    return diagrams


def load_calibration(map_name: str) -> Diagram | None:
    path = calibration_dir() / f"{map_name}.json"
    if not path.exists():
        return None
    spec = json.loads(path.read_text(encoding="utf-8"))
    bounds_raw = spec.get("bounds")
    bounds = None
    if bounds_raw:
        bounds = Bounds(
            float(bounds_raw["min_x"]),
            float(bounds_raw["min_y"]),
            float(bounds_raw["max_x"]),
            float(bounds_raw["max_y"]),
        )
    return Diagram(
        map_name=map_name,
        bounds=bounds,
        regions=_region_list(spec.get("regions", {})),
        lines=_lines(spec.get("lines", [])),
        source="calibration",
    )


def diagram_for(map_name: str, bounds: Bounds) -> Diagram | None:
    """Calibration overrides a schematic. A schematic applies only when bounds match."""
    calibrated = load_calibration(map_name)
    if calibrated is not None and calibrated.regions:
        if calibrated.bounds is None or calibrated.bounds.matches(bounds):
            return calibrated
    schematic = load_schematics().get(map_name)
    if schematic is not None and schematic.bounds is not None and schematic.bounds.matches(bounds):
        return schematic
    return None


def normalise(x: float, y: float, bounds: Bounds) -> tuple[float, float]:
    width = bounds.width()
    height = bounds.height()
    if width == 0 or height == 0:
        return 0.0, 0.0
    return (x - bounds.min_x) / width, (y - bounds.min_y) / height


def denormalise(nx: float, ny: float, bounds: Bounds) -> tuple[float, float]:
    return bounds.min_x + nx * bounds.width(), bounds.min_y + ny * bounds.height()


def label_point(x: float, y: float, bounds: Bounds, diagram: Diagram | None) -> str | None:
    if diagram is None:
        return None
    nx, ny = normalise(x, y, bounds)
    return diagram.region_at(nx, ny)


def canon_site(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip().lower().replace("_", " ").replace("-", " ")
    text = " ".join(text.split())
    aliases = {
        "a": "A",
        "site a": "A",
        "a site": "A",
        "bombsite a": "A",
        "bomb site a": "A",
        "b": "B",
        "site b": "B",
        "b site": "B",
        "bombsite b": "B",
        "bomb site b": "B",
    }
    return aliases.get(text)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
