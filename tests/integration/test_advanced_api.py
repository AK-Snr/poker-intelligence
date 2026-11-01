import time

from fastapi.testclient import TestClient

from backend.api.main import create_app


def config(n=2, hero=0):
    return {
        "players": [{"id": f"p{i}", "name": f"Player {i + 1}", "stack": 200} for i in range(n)],
        "hero": hero,
        "button": 0,
        "hero_cards": ["As", "Ah"],
    }


def test_river_solver_via_shared_api_has_legal_conditional_evs(tmp_path):
    c = TestClient(create_app(str(tmp_path / "river.db")))
    h = c.post("/api/hands", json=config(hero=1)).json()
    base = "/api/hands/" + h["id"]

    def event(e):
        nonlocal h
        r = c.post(base + "/events", json={"revision": h["revision"], "event": e})
        assert r.status_code == 200, r.text
        h = r.json()

    for board in [["2c", "3d", "4h"], ["8s"], ["9c"]]:
        event({"type": "action", "action": "check_call"})
        event({"type": "action", "action": "check_call"})
        event({"type": "board", "cards": board})
    options = {
        "revision": h["revision"],
        "solver": "river_cfr",
        "solver_iterations": 100,
        "solver_budget_ms": 500,
        "samples": 100,
        "hero_range": {"AsAh": 1, "Ts7h": 1},
        "ranges": [{"KsKh": 1, "QsQh": 1}],
    }
    r = c.post(base + "/analyze", json=options)
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["solver"]["exploitability"] >= 0
    assert abs(sum(x["probability"] for x in a["actions"]) - 1) < 1e-10
    event({"type": "action", "action": "check_call"})
    event({"type": "action", "action": "raise", "amount": 10})
    options["revision"] = h["revision"]
    r = c.post(base + "/analyze", json=options)
    assert r.status_code == 200, r.text
    actions = r.json()["actions"]
    assert {x["action"] for x in actions} == {"fold", "check_call"}
    assert next(x for x in actions if x["action"] == "fold")["ev"] == 0


def test_tournament_api_finishes_and_recovers_and_rejects_stale(tmp_path):
    path = str(tmp_path / "tournament.db")
    c = TestClient(create_app(path))
    cfg = {
        "players": [{"id": str(i), "name": str(i), "stack": 10} for i in range(6)],
        "levels": [{"hands": 1, "small_blind": 5, "big_blind": 10, "ante": 1}],
        "payouts": [100, 60, 40],
    }
    r = c.post("/api/tournaments", json=cfg)
    assert r.status_code == 200, r.text
    t = r.json()
    base = "/api/tournaments/" + t["id"]
    for _ in range(10):
        if t["status"] == "complete":
            break
        r = c.post(base + "/advance", json={"revision": t["completed_hands"], "hands": 10})
        assert r.status_code == 200, r.text
        t = r.json()
    assert t["status"] == "complete" and t["total_chips"] == 60 and t["prizes_paid"] == 200
    assert c.post(base + "/advance", json={"revision": 0}).status_code == 409
    assert TestClient(create_app(path)).get(base).json()["winner"] == t["winner"]
    exported = c.get(base + "/export").json()
    assert c.post("/api/tournaments/import", json=exported).status_code == 200
    assert c.get("/api/tournaments/bad").status_code == 422


def test_seat_departure_automatically_folds_and_next_hand_preserves_stacks(tmp_path):
    c = TestClient(create_app(str(tmp_path / "seats.db")))
    h = c.post("/api/hands", json=config()).json()
    base = "/api/hands/" + h["id"]
    table = c.post(base + "/table", json={}).json()
    assert table["seats"][0]["player_id"] == "p0"
    r = c.post(
        "/api/tables/" + table["id"] + "/changes",
        json={
            "revision": table["revision"],
            "command": {"type": "leave", "seat": 0, "fold_on_turn": True},
        },
    )
    assert r.status_code == 200, r.text
    table = r.json()
    ended = c.get(base).json()
    assert ended["status"] == "complete" and ended["players"][0]["stack"] == 199
    r = c.post(
        "/api/tables/" + table["id"] + "/changes",
        json={
            "revision": table["revision"],
            "command": {"type": "join", "seat": 0, "name": "New hero", "stack": 300},
        },
    )
    assert r.status_code == 200, r.text
    table = r.json()
    r = c.post(
        "/api/tables/" + table["id"] + "/changes",
        json={"revision": table["revision"], "command": {"type": "set_hero", "seat": 0}},
    )
    assert r.status_code == 200, r.text
    table = r.json()
    r = c.post("/api/tables/" + table["id"] + "/next-hand", json={"revision": table["revision"]})
    assert r.status_code == 200, r.text
    next_hand = r.json()
    assert next_hand["players"][0]["name"] == "New hero"
    assert next_hand["config"]["players"][1]["stack"] == 201
    assert next_hand["hero_cards"] == [] and next_hand["players"][0]["id"] != "p0"


def test_local_neural_job_trains_and_reports_exact_results(tmp_path):
    c = TestClient(create_app(str(tmp_path / "research.db")))
    r = c.post(
        "/api/research/jobs",
        json={"iterations": 1, "traversals": 10, "epochs": 20, "belief_search": True},
    )
    assert r.status_code == 200, r.text
    job = r.json()
    for _ in range(200):
        job = c.get("/api/research/jobs/" + job["id"]).json()
        if job["status"] not in ("queued", "running"):
            break
        time.sleep(0.05)
    assert job["status"] == "complete", job
    assert job["result"]["deep_cfr"]["iterations"] == 1
    assert "public_belief_search" in job["result"]
    assert not job["result"]["policy_promotion"]
