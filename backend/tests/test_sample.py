import json

from fastapi.testclient import TestClient

from situation_room.cli import _generate
from situation_room.ingest import ingest
from situation_room.paths import sample_root
from situation_room.queries import situation
from situation_room.store import connect, fetch_all
from situation_room.synthetic.emit import ABANDONED_GAME_ID


PRESETS = {
    "ascent-anti-eco-b-retake": {
        "team_id": "syn-team-northwind",
        "map": "Ascent",
        "side": "defense",
        "economy": "anti-eco",
        "numbers": "any",
        "pressure": "any",
        "pattern": "b-retake",
    },
    "thin-pistol": {
        "team_id": "syn-team-northwind",
        "map": "Ascent",
        "side": "attack",
        "economy": "pistol",
        "numbers": "man-down",
        "pressure": "must-win",
        "pattern": "a-hit",
    },
}


def _build(root, db):
    _generate(root)
    return ingest(root, db, expect_kind="synthetic")


def test_generated_sample_hits_the_demo_slices(tmp_path):
    root = tmp_path / "synthetic"
    db = tmp_path / "sr.duckdb"
    meta = _build(root, db)
    assert meta["kind"] == "synthetic"
    assert "Not GRID" in meta["label"]

    connection = connect(db, read_only=True)
    try:
        abandoned = fetch_all(connection, "SELECT count(*) AS n FROM games WHERE game_id = ?", [ABANDONED_GAME_ID])
        assert abandoned[0]["n"] == 0
    finally:
        connection.close()

    solid = situation(db, PRESETS["ascent-anti-eco-b-retake"])
    assert solid["cohort"]["n"] == 23
    assert solid["cohort"]["wins"] == 14
    assert solid["cohort"]["confidence"] == "solid"
    assert solid["cohort"]["wilson"]["low"] < solid["cohort"]["rate"] < solid["cohort"]["wilson"]["high"]
    assert solid["diagram"]["aligned"] is True
    assert solid["operator_kills"] > 0
    plants = [point for point in solid["points"] if point["kind"] == "plant"]
    abilities = [point for point in solid["points"] if point["kind"] == "ability" and point["relation"] == "us"]
    assert len(plants) == 23
    assert abilities
    assert all(point["aim_dx"] is not None for point in abilities)
    assert all(0.06 <= point["nx"] <= 0.36 and 0.06 <= point["ny"] <= 0.38 for point in plants)
    assert "too small" not in solid["cohort"]["narrative"]
    assert solid["provenance"]["synthetic"] is True

    neighbours = solid["neighbours"]
    assert neighbours
    assert all(item["round_id"] not in {row["round_id"] for row in solid["rounds"]} for item in neighbours)
    distances = [item["distance"] for item in neighbours]
    assert distances == sorted(distances)

    thin = situation(db, PRESETS["thin-pistol"])
    assert thin["cohort"]["n"] == 3
    assert thin["cohort"]["confidence"] == "weak"
    assert thin["cohort"]["caution"] == "You only have 3 rounds of this. Don't trust it."
    assert thin["clusters"] == []
    assert "too small to trust" in thin["cohort"]["narrative"]

    blocked = situation(
        db,
        {**PRESETS["ascent-anti-eco-b-retake"], "side": "attack"},
    )
    assert blocked["blocked"]
    assert blocked["cohort"]["n"] == 0

    man_down = situation(db, {**PRESETS["ascent-anti-eco-b-retake"], "numbers": "man-down"})
    assert man_down["cohort"]["n"] == 5
    assert man_down["cohort"]["confidence"] == "weak"


def test_packaged_sample_is_the_same_slice(tmp_path):
    root = sample_root()
    provenance = json.loads((root / "PROVENANCE.json").read_text(encoding="utf-8"))
    assert provenance["kind"] == "synthetic"
    db = tmp_path / "packaged.duckdb"
    ingest(root, db, expect_kind="synthetic")
    view = situation(db, PRESETS["ascent-anti-eco-b-retake"])
    assert view["cohort"]["n"] == 23
    assert view["cohort"]["confidence"] == "solid"
    thin = situation(db, PRESETS["thin-pistol"])
    assert thin["cohort"]["n"] == 3
    db.unlink(missing_ok=True)


def test_api_bootstrap_and_situation(tmp_path, monkeypatch):
    root = tmp_path / "synthetic"
    db = tmp_path / "sr.duckdb"
    _build(root, db)
    monkeypatch.setenv("SITUATION_ROOM_DB", str(db))
    from situation_room.api import create_app

    client = TestClient(create_app())
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True
    boot = client.get("/api/bootstrap")
    assert boot.status_code == 200
    body = boot.json()
    assert body["provenance"]["synthetic"] is True
    assert any(team["id"] == "syn-team-northwind" for team in body["teams"])
    params = PRESETS["ascent-anti-eco-b-retake"]
    found = client.get("/api/situation", params=params)
    assert found.status_code == 200
    assert found.json()["cohort"]["n"] == 23
    coverage = client.get(
        "/api/coverage",
        params={"team_id": params["team_id"], "map": params["map"], "side": params["side"]},
    )
    assert coverage.status_code == 200
    cells = {(cell["economy"], cell["pattern"]): cell["n"] for cell in coverage.json()["cells"]}
    assert cells[("anti-eco", "b-retake")] == 23
    bad = client.get("/api/situation", params={**params, "economy": "nope"})
    assert bad.status_code == 400
