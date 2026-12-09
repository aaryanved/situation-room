from situation_room.match import distance, kmeans, nearest


def _row(**overrides):
    base = {
        "round_id": "r",
        "loadout_for": 21500,
        "loadout_against": 4000,
        "pistol": False,
        "man_diff": 0,
        "score_for": 6,
        "score_against": 5,
        "pattern": "b-retake",
        "plant_site": "B",
        "economy": "anti-eco",
        "numbers": "even",
        "pressure": "close",
        "won": True,
        "round_number": 14,
        "series_id": "s",
        "opponent_id": "opp",
        "scheduled_start": "2026-02-01T00:00:00Z",
    }
    base.update(overrides)
    return base


def test_anti_eco_retake_is_closer_than_a_pistol_round():
    query = {"economy": "anti-eco", "numbers": "even", "pressure": "any", "pattern": "b-retake"}
    close = _row()
    far = _row(round_id="far", loadout_for=0, loadout_against=0, pistol=True, economy="pistol", pattern="mid", plant_site=None)
    assert distance(close, query) < distance(far, query)


def test_neighbours_skip_the_cohort_and_stay_sorted():
    query = {"economy": "anti-eco", "numbers": "any", "pressure": "any", "pattern": "b-retake"}
    rows = [
        _row(round_id="in", scheduled_start="2026-02-01T00:00:00Z"),
        _row(round_id="near", loadout_for=20000, scheduled_start="2026-02-02T00:00:00Z", pattern="a-retake", plant_site="A"),
        _row(round_id="far", loadout_for=0, loadout_against=0, pistol=True, economy="pistol", pattern="mid", plant_site=None),
    ]
    found = nearest(rows, query, {"in"})
    assert [item["round_id"] for item in found] == ["near", "far"]
    assert found[0]["distance"] <= found[1]["distance"]


def test_kmeans_returns_centers_inside_the_cloud():
    points = [(0.1, 0.1), (0.12, 0.08), (0.8, 0.8), (0.82, 0.78), (0.5, 0.5), (0.48, 0.52)]
    centers = kmeans(points, k=3, seed=1)
    assert len(centers) == 3
    assert all(0 <= center["nx"] <= 1 and 0 <= center["ny"] <= 1 for center in centers)
    assert kmeans(points[:2], k=3) == []
