from fastapi.testclient import TestClient

from backend.api.main import create_app


def test_completed_hand_profiles_idempotent_and_undo_invalidation(tmp_path):
    c = TestClient(create_app(str(tmp_path / "profiles.db")))
    cfg = {
        "players": [{"id": "a", "name": "A", "stack": 200}, {"id": "b", "name": "B", "stack": 200}]
    }
    h = c.post("/api/hands", json=cfg).json()
    base = "/api/hands/" + h["id"]
    assert c.post(base + "/record-opponents", json={"revision": 0}).status_code == 422
    c.post(base + "/events", json={"revision": 0, "event": {"type": "action", "action": "fold"}})
    for _ in range(2):
        r = c.post(base + "/record-opponents", json={"revision": 1})
        assert r.status_code == 200, r.text
    p = c.get("/api/opponents/a").json()
    assert p["hands"] == 1 and p["stats"]["vpip"]["successes"] == 0
    assert p["stats"]["fold_to_bet"]["successes"] == 1
    c.post(base + "/undo", json={"revision": 1})
    assert c.get("/api/opponents/a").json()["hands"] == 0
