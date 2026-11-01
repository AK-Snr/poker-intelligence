import json
from itertools import pairwise

import pytest

from backend.game.engine import replay
from backend.game.models import Event, HandConfig
from backend.tournament import TournamentConfig, TournamentSession


def make_session(n=12, *, seed=42, policy="random", stack=25):
    return TournamentSession(
        TournamentConfig(
            seed=seed,
            players=[
                {"id": f"person-{i}", "name": f"Player {i}", "stack": stack, "policy": policy}
                for i in range(n)
            ],
            payouts=[101, 61, 39][:n],
            levels=[
                {"hands": 3, "small_blind": 1, "big_blind": 2, "ante": 0},
                {"hands": 3, "small_blind": 2, "big_blind": 4, "ante": 1},
                {"hands": 3, "small_blind": 5, "big_blind": 10, "ante": 2},
                {"hands": 100, "small_blind": 25, "big_blind": 50, "ante": 5},
            ],
        )
    )


def test_actual_complete_multitable_tournament_has_independent_accounting_and_replay():
    session = make_session()
    initial_total = 12 * 25
    while not session.complete and session.completed_hands < 200:
        report = session.play_next_hand()
        authoritative = replay(
            HandConfig.model_validate(report["config"]),
            [Event.model_validate(e) for e in report["events"]],
        ).view()
        assert authoritative["status"] == "complete"
        assert authoritative["rake_paid"] == 0
        assert {p["id"]: p["stack"] for p in authoritative["players"]} == report["ending_stacks"]
        assert sum(report["starting_stacks"].values()) == sum(report["ending_stacks"].values())
        assert session.view()["total_chips"] == initial_total
        assert sum(report["prize_equity_change"].values()) == pytest.approx(0)
        assert all(2 <= len(t["players"]) <= 6 for t in session.view()["tables"])
    view = session.view()
    assert view["status"] == "complete"
    assert len({r["table_id"] for r in session.state["reports"]}) >= 2
    assert len(view["finishes"]) == 12
    assert view["stacks"][view["winner"]] == initial_total
    assert sum(view["awards"].values()) == 201
    assert view["prizes_paid"] == view["prize_pool"]
    assert view["unpaid_prizes"] == 0
    assert any(t["from"] and t["to"] and t["from"][0] != t["to"][0] for t in view["transitions"])
    assert all(type(value) is int for value in view["awards"].values())
    with pytest.raises(ValueError, match="complete"):
        session.play_next_hand()


def test_checkpoint_resume_reproduces_entire_trace_and_prizes(tmp_path):
    uninterrupted = make_session(seed=77)
    uninterrupted.run(200)
    resumed = make_session(seed=77)
    resumed.run(3)
    path = tmp_path / "nested" / "checkpoint.json"
    resumed.save(path)
    resumed = TournamentSession.load(path)
    resumed.run(200)
    assert resumed.serialize() == uninterrupted.serialize()
    assert json.loads(path.read_text())["schema_version"] == 1


def test_dealer_rotation_and_blind_ante_progression_follow_actual_completed_hands():
    session = make_session(6, stack=1000, policy="passive")
    reports = [session.play_next_hand() for _ in range(7)]
    for previous, following in pairwise(reports):
        if previous["players"] == following["players"]:
            assert following["button_player_id"] == previous["next_button_player_id"]
            assert previous["button_player_id"] != following["button_player_id"]
    assert [r["level"]["index"] for r in reports] == [0, 0, 0, 1, 1, 1, 2]
    for report in reports:
        assert report["config"]["ante"] == report["level"]["ante"]
    assert any(r["config"]["ante"] > 0 for r in reports)


def test_36_player_complete_event_and_deterministic_icm_policy():
    session = make_session(36)
    result = session.run(300)
    assert result["status"] == "complete"
    assert result["stacks"][result["winner"]] == 900
    assert len(result["finishes"]) == 36
    assert len({r["table_id"] for r in session.state["reports"]}) >= 2
    assert (
        len({t["to"][0] for t in result["transitions"] if t["reason"] == "initial allocation"}) == 6
    )
    assert result["prizes_paid"] == 201
    a, b = make_session(3, policy="icm"), make_session(3, policy="icm")
    a.run(100)
    b.run(100)
    assert a.complete and b.complete
    assert a.serialize() == b.serialize()
    decisions = [x["decision"] for hand in a.state["reports"] for x in hand["actions"]]
    assert all(d["approximate"] for d in decisions)
    assert any(d.get("supported_objective") for d in decisions)
    assert any("risk_premium" in d for d in decisions)


def test_actual_simultaneous_busts_share_occupied_integer_payouts():
    session = TournamentSession(
        {
            "seed": 42,
            "players": [{"id": str(i), "name": str(i), "stack": 1} for i in range(6)],
            "levels": [{"hands": 1, "small_blind": 1, "big_blind": 2, "ante": 1}],
            "payouts": [101, 61, 39],
        }
    )
    report = session.play_next_hand()
    assert session.complete
    assert len(report["eliminated"]) == 5
    assert all(f["tied"] and f["place"] == 2 and f["prize"] == 20 for f in report["eliminated"])
    assert sorted(session.view()["awards"].values()) == [20, 20, 20, 20, 20, 101]
    assert sum(report["ending_stacks"].values()) == 6
