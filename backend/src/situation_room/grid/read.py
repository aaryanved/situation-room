"""Stream JSON Lines, including zstd, without loading a series into memory."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path


def open_text(path: Path):
    name = path.name
    if name.endswith(".zst"):
        try:
            from compression import zstd

            return zstd.open(path, "rt", encoding="utf-8")
        except ImportError:
            import zstandard

            return zstandard.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def iter_jsonl(path: Path) -> Iterator[dict]:
    with open_text(path) as handle:
        for line in handle:
            text = line.strip()
            if not text:
                continue
            yield json.loads(text)


def safe_join(base: Path, relative: str) -> Path:
    rel = Path(relative)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"Refusing a data path that leaves the data directory: {relative}")
    full = (base / rel).resolve()
    root = base.resolve()
    if full != root and root not in full.parents:
        raise ValueError(f"Refusing a data path that leaves the data directory: {relative}")
    return full
