import hashlib
import json

import pytest
from pydantic import ValidationError

from adapters.simulator.local import LocalAdapter
from backend.game.models import HandConfig, Player
from backend.tournament import (
    TournamentConfig,
    TournamentSession,
    call_objective,
    choose_icm_action,
    prize_equities,
    rank_busts,
)


def config(n=6, **kwargs):
    return TournamentConfig(
        players=[{"id": f"person-{i}", "name": f"Player {i}", "stack": 100} for i in range(n)],
        **kwargs,
    )


@pytest.mark.parametrize("n", range(2, 37))
def test_balanced_allocation_without_singletons(n):
    session = TournamentSession(config(n))
    tables = session.view()["tables"]
    sizes = [len(t["players"]) for t in tables]
    assert sum(sizes) == n
    assert 2 <= min(sizes) <= max(sizes) <= 6
    assert max(sizes) - min(sizes) <= 1
    assert len(tables) == (n + 5) // 6
    assert len({pid for table in tables for pid in table["players"]}) == n
    assert all(table["button"] in table["players"] for table in tables)


def test_level_boundaries_final_level_and_antes():
    session = TournamentSession(
        config(
            levels=[
                {"hands": 2, "small_blind": 1, "big_blind": 2},
                {"hands": 3, "small_blind": 2, "big_blind": 4, "ante": 1},
            ]
        )
    )
    assert [session.level_at(i)["index"] for i in range(7)] == [0, 0, 1, 1, 1, 1, 1]
    assert session.level_at(100)["ante"] == 1
    with pytest.raises(ValueError):
        session.level_at(-1)


def test_simultaneous_bust_order_and_integer_shared_prizes():
    finishes = rank_busts(
        {"short": 5, "b": 10, "a": 10, "winner": 40},
        {"short": 0, "b": 0, "a": 0, "winner": 65},
        4,
        [100, 31, 20, 9],
    )
    assert [(x["player_id"], x["place"], x["prize"]) for x in finishes] == [
        ("a", 2, 26),
        ("b", 2, 25),
        ("short", 4, 9),
    ]
    assert finishes[0]["tied"] and finishes[1]["tied"]
    assert sum(x["prize"] for x in finishes) == 60
    assert all(type(x["prize"]) is int for x in finishes)


def test_configuration_rejects_identity_money_and_chip_errors():
    valid = config().model_dump()
    for update in [
        {"payouts": [10, 20]},
        {"payouts": [0]},
        {"payouts": [1.1]},
        {"max_seats": 2},
        {"seed": True},
        {"levels": []},
    ]:
        with pytest.raises(ValidationError):
            TournamentConfig.model_validate({**valid, **update})
    valid["players"][1]["id"] = valid["players"][0]["id"]
    with pytest.raises(ValidationError):
        TournamentConfig.model_validate(valid)
    with pytest.raises(ValidationError):
        TournamentConfig(
            players=[{"id": str(i), "name": str(i), "stack": 1_000_000_000} for i in range(2)]
        )


def test_icm_and_chip_expected_value_can_select_different_actions():
    # Independent three-player bubble example, 10 chips already committed by A.
    fold = prize_equities({"a": 90, "b": 110, "short": 10}, [100, 60])["equities"]["a"]
    win = prize_equities({"a": 200, "b": 0, "short": 10}, [100, 60])["equities"]["a"]
    lose = prize_equities({"a": 0, "b": 200, "short": 10}, [100, 60])["equities"]["a"]
    decision = call_objective(fold, win, lose, 0.55, 90, 200)
    assert decision["chip_ev_diagnostic"] > 0
    assert decision["call_prize_delta"] < 0
    assert decision["action"] == "fold"
    assert decision["required_equity"] > decision["chip_pot_odds"]
    assert decision["risk_premium"] > 0 and decision["bubble_factor"] > 1


def test_exact_and_sampled_icm_conserve_expected_remaining_prizes():
    exact = prize_equities({"a": 10, "b": 10, "c": 10}, [100, 60])
    assert list(exact["equities"].values()) == pytest.approx([160 / 3] * 3)
    stacks = {str(i): 10 + i for i in range(36)}
    a = prize_equities(stacks, [100, 60, 40], seed=4, samples=256)
    assert a == prize_equities(stacks, [100, 60, 40], seed=4, samples=256)
    assert sum(a["equities"].values()) == pytest.approx(200)
    assert a["method"].startswith("seeded Monte Carlo")


def test_actor_only_icm_decisions_ignore_actual_unknown_opponent_cards():
    cfg = HandConfig(
        players=[Player(id="a", name="A", stack=100), Player(id="b", name="B", stack=100)], button=0
    )
    decisions = []
    for opponent_cards in [["2s", "3h"], ["Ac", "Ad"]]:
        env = LocalAdapter(cfg, [["As", "Kh"], opponent_cards], ["4c", "5d", "7h", "8c", "9s"])
        observation = env.observation(env.state()["actor"])
        decisions.append(
            choose_icm_action(observation, {"a": 100, "b": 100, "short": 10}, [100, 60], seed=42)
        )
        leaked = dict(observation, known_cards={"0": ["As", "Kh"], "1": opponent_cards})
        with pytest.raises(ValueError, match="hidden"):
            choose_icm_action(leaked, {"a": 100, "b": 100}, [100], seed=42)
    assert decisions[0] == decisions[1]
    assert decisions[0]["supported_objective"]
    assert decisions[0]["approximate"]
    assert "prize" in decisions[0]["objective"]


def test_checkpoint_corruption_is_detected_and_run_is_bounded():
    session = TournamentSession(config())
    checkpoint = session.serialize()
    checkpoint["state"]["stacks"]["person-0"] += 1
    with pytest.raises(ValueError, match="checksum"):
        TournamentSession.load(checkpoint)
    body = {k: v for k, v in checkpoint.items() if k != "checksum"}
    checkpoint["checksum"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    with pytest.raises(ValueError, match="conservation"):
        TournamentSession.load(checkpoint)
    for invalid in [0, -1, 10001, True]:
        with pytest.raises(ValueError):
            session.run(invalid)
    with pytest.raises(ValueError):
        session.play_next_hand(-1)


def test_checkpoint_rejects_unearned_prizes_even_with_recomputed_checksum():
    checkpoint = TournamentSession(config()).serialize()
    checkpoint["state"]["awards"]["person-0"] = 1
    body = {k: v for k, v in checkpoint.items() if k != "checksum"}
    checkpoint["checksum"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    with pytest.raises(ValueError, match="Unfinished"):
        TournamentSession.load(checkpoint)
