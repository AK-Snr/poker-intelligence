import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.solvers.holdem import HoldemCFR


def test_strict_gto_and_checkpoint_model_are_never_silent_substitutions(tmp_path, monkeypatch):
    checkpoint = tmp_path / "checkpoint.json"
    HoldemCFR().save(checkpoint)
    monkeypatch.setenv("POKER_HOLDEM_CHECKPOINT", str(checkpoint))
    c = TestClient(create_app(str(tmp_path / "hands.db")))
    h = c.post(
        "/api/hands",
        json={
            "players": [
                {"id": "a", "name": "A", "stack": 12},
                {"id": "b", "name": "B", "stack": 12},
            ],
            "hero": 0,
            "button": 0,
            "hero_cards": ["As", "Ah"],
        },
    ).json()
    path = f"/api/hands/{h['id']}/analyze"
    strict = c.post(path, json={"revision": 0, "strategy_requirement": "full_gto"})
    assert strict.status_code == 422 and "not certified" in strict.text
    r = c.post(
        path, json={"revision": 0, "solver": "holdem_cfr", "samples": 100, "diagnostics": True}
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["checkpoint_coverage"]["unseen_infoset"]
    assert not data["guarantee"]["full_game_gto"]
    assert sum(a["probability"] for a in data["actions"]) == pytest.approx(1)
    assert all(a["ev"] is None for a in data["actions"])
    assert "payoff_sensitivity" in data["diagnostics"]
    h = c.post(
        "/api/hands",
        json={
            "players": [
                {"id": "a", "name": "A", "stack": 200},
                {"id": "b", "name": "B", "stack": 200},
            ],
            "hero": 0,
            "button": 0,
            "hero_cards": ["As", "Ah"],
        },
    ).json()
    r = c.post(
        f"/api/hands/{h['id']}/analyze",
        json={"revision": 0, "solver": "holdem_cfr", "samples": 100},
    )
    assert r.status_code == 422


def test_draw_range_diagnostics_and_scenario_inputs_through_api(tmp_path):
    c = TestClient(create_app(str(tmp_path / "diagnostics.db")))
    h = c.post(
        "/api/hands",
        json={
            "players": [
                {"id": "a", "name": "A", "stack": 200},
                {"id": "b", "name": "B", "stack": 200},
            ],
            "hero": 1,
            "button": 0,
            "hero_cards": ["As", "Ks"],
        },
    ).json()
    path = f"/api/hands/{h['id']}"
    for event in (
        {"type": "action", "action": "check_call"},
        {"type": "action", "action": "check_call"},
        {"type": "board", "cards": ["2s", "7s", "Jd"]},
    ):
        r = c.post(path + "/events", json={"revision": h["revision"], "event": event})
        assert r.status_code == 200, r.text
        h = r.json()
    r = c.post(
        path + "/analyze",
        json={
            "revision": h["revision"],
            "diagnostics": True,
            "samples": 100,
            "future_win": 20,
            "future_loss": 5,
            "equity_realisation": 0.8,
            "hero_range": {"AsKs": 1},
            "ranges": [{"AcAd": 1}],
        },
    )
    assert r.status_code == 200, r.text
    d = r.json()["diagnostics"]
    assert d["draws"]["runouts"] == 1081
    assert d["public_ranges"]["compatible_joint_holdings"] == 1
    assert d["payoff_sensitivity"]["assumptions"] == {
        "future_win": 20,
        "future_loss": 5,
        "realisation": 0.8,
    }
    assert (
        c.post(
            path + "/analyze", json={"revision": h["revision"], "equity_realisation": 2}
        ).status_code
        == 422
    )
