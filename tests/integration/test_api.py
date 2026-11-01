import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "poker.db")))


def cfg():
    return {
        "name": "Test hand",
        "players": [
            {"id": "hero", "name": "Hero", "stack": 200},
            {"id": "villain", "name": "Alex", "stack": 200},
        ],
        "hero_cards": ["As", "Kh"],
    }


def create(client):
    r = client.post("/api/hands", json=cfg())
    assert r.status_code == 200, r.text
    return r.json()


def test_analyze_and_replay_undo_import(client):
    v = create(client)
    base = f"/api/hands/{v['id']}"
    a = client.post(base + "/analyze", json={"revision": 0, "samples": 100}).json()
    assert a["approximate"] and a["model"].startswith("holdem")
    assert sum(x["probability"] for x in a["actions"]) == pytest.approx(1)
    assert 0 <= a["equity"]["equity"] <= 1
    r = client.post(
        base + "/events", json={"revision": 0, "event": {"type": "action", "action": "check_call"}}
    )
    assert r.status_code == 200
    assert r.json()["players"][0]["stack"] == 198
    assert (
        client.post(
            base + "/events", json={"revision": 0, "event": {"type": "action", "action": "fold"}}
        ).status_code
        == 409
    )
    assert client.post(base + "/replay", json={"index": 0}).json()["pot"] == 3
    u = client.post(base + "/undo", json={"revision": 1})
    assert u.status_code == 200 and u.json()["revision"] == 2
    assert u.json()["actor"] == 0
    assert client.post(base + "/analyze", json={"revision": 0}).status_code == 409
    exported = client.get(base + "/export").json()
    imported = client.post("/api/hands/import", json=exported).json()
    assert imported["hero_cards"] == ["As", "Kh"]
    assert imported["id"] != v["id"]
    fork = client.post(base + "/fork", json={"index": 0, "name": "Variation"}).json()
    assert fork["name"] == "Variation"
    assert len(client.get("/api/hands").json()) == 3


def test_bad_commands_are_atomic_and_inputs_strict(client):
    v = create(client)
    base = f"/api/hands/{v['id']}"
    for event in [
        {"type": "action", "action": "raise", "amount": 3},
        {"type": "board", "cards": ["2h", "3h", "4h"]},
        {"type": "cards", "player": 1, "cards": ["As", "Ad"]},
    ]:
        r = client.post(base + "/events", json={"revision": 0, "event": event})
        assert r.status_code == 422, r.text
        assert client.get(base).json()["revision"] == 0
    invalid = cfg()
    invalid["players"][0]["stack"] = 1.5
    assert client.post("/api/hands", json=invalid).status_code == 422
    assert client.post(base + "/replay", json={"index": 1}).status_code == 422
    assert client.get("/api/hands/absent").status_code == 404

    long_name = cfg()
    long_name["name"] = "x" * 100
    h = client.post("/api/hands", json=long_name).json()
    fork = client.post(f"/api/hands/{h['id']}/fork", json={"index": 0})
    assert fork.status_code == 200
    assert len(fork.json()["name"]) == 100
    assert client.get(f"/api/hands/{fork.json()['id']}").status_code == 200


def test_recovery_new_app_uses_same_sqlite(tmp_path):
    path = str(tmp_path / "recovery.db")
    a = TestClient(create_app(path))
    v = create(a)
    a.post(
        f"/api/hands/{v['id']}/events",
        json={"revision": 0, "event": {"type": "action", "action": "fold"}},
    )
    b = TestClient(create_app(path))
    w = b.get(f"/api/hands/{v['id']}").json()
    assert w["status"] == "complete" and w["revision"] == 1


def test_loopback_origin_and_size_boundary(client):
    assert (
        client.post(
            "/api/hands", json=cfg(), headers={"Origin": "https://evil.example"}
        ).status_code
        == 403
    )
    assert client.post("/api/hands/import", content="x" * 262145).status_code == 413
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/health").json()["external_play_enabled"] is False
