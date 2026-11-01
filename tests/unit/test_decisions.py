import pytest

from backend.decisions.policy import decide
from backend.game.engine import replay
from backend.game.models import AnalysisRequest, Event, HandConfig, Player


def test_shared_policy_reproducible_legal_and_explicit():
    cfg = HandConfig(
        players=[Player(id="a", name="A"), Player(id="b", name="B")], hero_cards=["As", "Ah"]
    )
    view = replay(cfg, []).view()
    view["revision"] = 0
    req = AnalysisRequest(revision=0, samples=500)
    a, b = decide(view, req), decide(view, req)
    assert a["action"] == b["action"] and a["equity"]["equity"] == b["equity"]["equity"]
    assert a["actions"] == b["actions"]
    assert a["approximate"] and a["uncertainty"]["strategy"]
    for action in a["actions"]:
        if action["action"] == "raise":
            replay(cfg, [Event(type="action", action="raise", amount=action["amount"])])
    assert sum(x["probability"] for x in a["actions"]) == pytest.approx(1)


def test_unknown_hole_cards_fail_safely():
    cfg = HandConfig(players=[Player(id="a", name="A"), Player(id="b", name="B")])
    v = replay(cfg, []).view()
    v["revision"] = 0
    with pytest.raises(ValueError, match="both hero cards"):
        decide(v, AnalysisRequest(revision=0))


def test_nonactor_stale_complete_fail_safely():
    cfg = HandConfig(
        players=[Player(id="a", name="A"), Player(id="b", name="B")], hero_cards=["As", "Ah"]
    )
    v = replay(cfg, []).view()
    v["revision"] = 1
    with pytest.raises(ValueError, match="stale"):
        decide(v, AnalysisRequest(revision=0))
    v["revision"] = 0
    v["hero"] = 1
    with pytest.raises(ValueError, match="acting"):
        decide(v, AnalysisRequest(revision=0))
