from concurrent.futures import ThreadPoolExecutor

import pytest

from adapters.simulator.local import LocalAdapter
from backend.game.models import Event, HandConfig, Player
from backend.persistence.store import Conflict, Store
from simulator.evaluation.run import play


def cfg():
    return HandConfig(players=[Player(id="a", name="A"), Player(id="b", name="B")])


def environment(hidden=None):
    return LocalAdapter(
        cfg(), [["As", "Ah"], hidden or ["Ks", "Kh"]], ["2c", "3c", "4c", "8h", "9h"]
    )


def test_no_hidden_information_leakage_in_actor_observation():
    a, b = environment(), environment(["2h", "3h"])
    assert a.observation(0) == b.observation(0)
    view = a.observation(0)
    assert view["known_cards"] == {"0": ["As", "Ah"]}
    assert all(e["type"] != "cards" for e in view["events"])
    assert view["config"]["hero_cards"] == ["As", "Ah"]


def test_acknowledged_duplicate_is_idempotent_and_stale_rejected():
    env = environment()
    event = Event(type="action", action="check_call")
    first = env.submit(revision=0, actor=0, event=event, action_id="a")
    assert env.submit(revision=0, actor=0, event=event, action_id="a") == first
    assert env.revision == 1
    with pytest.raises(ValueError):
        env.submit(revision=0, actor=0, event=event, action_id="b")
    with pytest.raises(ValueError):
        env.submit(revision=0, actor=0, event=Event(type="action", action="fold"), action_id="a")
    assert env.revision == 1


def test_concurrent_actions_cannot_commit_twice(tmp_path):
    store = Store(str(tmp_path / "race.db"))
    h = store.create(cfg())

    def attempt(action):
        try:
            store.mutate(h["id"], 0, Event(type="action", action=action))
            return True
        except Conflict:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(attempt, ["fold", "check_call"])) == 1
    assert store.get(h["id"])["revision"] == 1


@pytest.mark.parametrize("n", range(2, 7))
def test_complete_seeded_session_no_illegal_actions(n):
    a = play(1234, n, opponent="loose-aggressive")
    b = play(1234, n, opponent="loose-aggressive")
    assert a["payoff"] == b["payoff"] and a["events"] == b["events"]
    assert a["turns"] < 200
