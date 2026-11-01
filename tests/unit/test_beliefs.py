import math

import pytest

from backend.opponents.beliefs import OpponentStore


def observation(number="1", **updates):
    result = {
        "observation_id": number,
        "hand_id": f"hand-{number}",
        "position": "BTN",
        "vpip": True,
        "pfr": False,
        "facing_bet": True,
        "folded_to_bet": False,
    }
    result.update(updates)
    return result


def test_unknown_reload_identity_and_correct_duplicate(tmp_path):
    path = tmp_path / "beliefs.db"
    store = OpponentStore(path)
    initial = store.profile("stable-id")
    assert initial["hands"] == 0
    assert initial["stats"]["vpip"]["mean"] == 0.5
    assert initial["tendencies"]["participation"] == "uncertain"
    item = observation()
    store.observe("stable-id", item)
    store.observe("stable-id", item)
    assert store.profile("stable-id")["hands"] == 1
    store.observe("stable-id", observation(vpip=False, position="BB"))
    profile = store.profile("stable-id")
    assert profile["stats"]["vpip"]["successes"] == 0
    assert profile["stats"]["vpip"]["mean"] == pytest.approx(1 / 3)
    assert profile["seat_history"] == [{"position": "BB", "hands": 1, "hand_ids": ["hand-1"]}]
    store.close()
    restored = OpponentStore(path)
    assert restored.profile("stable-id") == profile
    assert restored.profile("different-id")["hands"] == 0


def test_hand_counted_opportunities_raise_fold_and_seats(tmp_path):
    store = OpponentStore(tmp_path / "beliefs.db")
    store.import_observations(
        "p",
        [
            observation("1", aggressive=False),
            observation("2", hand_id="hand-1", pfr=True, aggressive=True),
            observation("3", vpip=False, facing_bet=False, position="UTG"),
            observation("4", folded_to_bet=True),
        ],
    )
    profile = store.profile("p")
    assert profile["hands"] == 3
    assert profile["observations"] == 4
    stats = profile["stats"]
    assert (stats["vpip"]["successes"], stats["vpip"]["opportunities"]) == (2, 3)
    assert (stats["pfr"]["successes"], stats["pfr"]["opportunities"]) == (1, 3)
    assert (stats["raise"]["successes"], stats["raise"]["opportunities"]) == (1, 1)
    assert (stats["fold_to_bet"]["successes"], stats["fold_to_bet"]["opportunities"]) == (1, 2)
    assert profile["seat_history"][0]["hands"] == 2


def test_atomic_import_roundtrip_remove_reset_and_player_isolation(tmp_path):
    store = OpponentStore(tmp_path / "beliefs.db")
    store.observe("p", observation())
    before = store.export("p")
    with pytest.raises(ValueError):
        store.import_observations("p", [observation("2"), observation("3", vpip=False, pfr=True)])
    assert store.export("p") == before
    store.import_observations("q", before)
    assert store.export("q") == before
    assert store.remove("p", "1")
    assert not store.remove("p", "1")
    assert store.profile("p")["hands"] == 0
    assert store.profile("q")["hands"] == 1
    store.reset("q")
    assert store.export("q") == []


@pytest.mark.parametrize(
    "updates",
    [
        {"pfr": True, "vpip": False},
        {"folded_to_bet": True, "facing_bet": False},
        {"vpip": 1},
        {"aggressive": None},
        {"position": "x" * 25},
        {"hand_id": "\n"},
        {"observation_id": ""},
        {"unknown": 1},
        {"vpip": math.nan},
    ],
)
def test_strict_validation(tmp_path, updates):
    store = OpponentStore(tmp_path / "beliefs.db")
    with pytest.raises(ValueError):
        store.observe("p", observation(**updates))
    assert store.export("p") == []


def test_priors_intervals_and_sample_uncertainty(tmp_path):
    store = OpponentStore(tmp_path / "beliefs.db", prior="tight")
    before = store.profile("p")["stats"]["vpip"]
    assert before["mean"] == 0.2
    store.import_observations("p", [observation(str(i), vpip=False) for i in range(100)])
    after = store.profile("p")["stats"]["vpip"]
    assert (
        after["credible_interval"][1] - after["credible_interval"][0]
        < before["credible_interval"][1] - before["credible_interval"][0]
    )
    assert store.profile("p")["tendencies"]["participation"] == "tight"
    for invalid in (math.nan, math.inf, 0, 1, "0.95"):
        with pytest.raises(ValueError):
            OpponentStore(tmp_path / "bad.db", credible_mass=invalid)
    with pytest.raises(ValueError):
        store.profile("bad\x00id")
