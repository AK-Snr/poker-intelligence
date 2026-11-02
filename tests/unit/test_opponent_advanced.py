from copy import deepcopy

import pytest

from adapters.simulator.local import LocalAdapter
from backend.game.models import Event, HandConfig, Player
from backend.opponents.beliefs import OpponentStore
from backend.opponents.record import observations


def environment(n=2, stack=100):
    config = HandConfig(
        players=[Player(id=f"id{i}", name=f"P{i}", stack=stack) for i in range(n)], button=0
    )
    holes = [["As", "Ah"], ["Ks", "Kh"], ["Qs", "Qh"]][:n]
    return LocalAdapter(config, holes, ["2s", "3h", "4d", "8c", "9d"])


def action(env, kind="check_call", amount=None):
    view = env.state()
    env.submit(
        revision=view["revision"],
        actor=view["actor"],
        event=Event(type="action", action=kind, amount=amount),
        action_id=f"act-{env.revision}",
    )


def finish_checks(env):
    for _ in range(100):
        view = env.state()
        if view["status"] == "complete":
            return
        if view["needs_board"]:
            env.advance_board()
        else:
            action(env)
    raise AssertionError("Hand did not complete")


def derived(env):
    return dict(observations("test-hand", env.config, env.events))


def metric(row, name):
    trials = row["trials"].get(name, [])
    return sum(trial["success"] for trial in trials), len(trials)


def test_three_four_bet_opportunities_and_fold_to_raise_are_actual_choices():
    env = environment(3)
    action(env, "raise", 6)  # BTN opens; no 3-bet opportunity yet.
    action(env, "raise", 18)  # SB 3-bets.
    action(env, "fold")  # BB declines a legal 4-bet opportunity.
    action(env, "raise", 40)  # BTN 4-bets.
    action(env, "fold")
    rows = derived(env)
    assert metric(rows["id0"], "three_bet") == (0, 0)
    assert metric(rows["id0"], "four_bet") == (1, 1)
    assert metric(rows["id1"], "three_bet") == (1, 1)
    assert metric(rows["id2"], "four_bet") == (0, 1)
    assert metric(rows["id1"], "fold_to_raise") == (1, 2)
    assert metric(rows["id2"], "fold_to_raise") == (1, 1)
    assert metric(rows["id0"], "won_showdown") == (0, 0)


def test_opening_bet_is_not_raise_and_flop_cbet_has_conditional_denominator():
    env = environment()
    action(env, "raise", 6)
    action(env)
    env.advance_board()
    action(env)  # BB checks to preflop raiser.
    action(env, "raise", 8)
    action(env, "fold")
    rows = derived(env)
    assert metric(rows["id0"], "continuation_bet") == (1, 1)
    assert metric(rows["id1"], "continuation_bet") == (0, 0)
    assert metric(rows["id1"], "fold_to_raise") == (0, 1)  # Only the preflop call.
    assert metric(rows["id0"], "went_to_showdown") == (0, 1)
    assert len(rows["id0"]["bet_sizes"]) == 2
    assert rows["id0"]["bet_sizes"][1]["amount"] == 8


def test_donk_bet_removes_cbet_opportunity_and_flop_check_is_negative():
    env = environment()
    action(env, "raise", 6)
    action(env)
    env.advance_board()
    action(env, "raise", 8)  # Donk bet before previous raiser acts.
    action(env, "fold")
    assert metric(derived(env)["id0"], "continuation_bet") == (0, 0)
    checked = environment()
    action(checked, "raise", 6)
    action(checked)
    checked.advance_board()
    action(checked)
    action(checked)
    finish_checks(checked)
    assert metric(derived(checked)["id0"], "continuation_bet") == (0, 1)


def test_short_all_in_does_not_create_a_nonexistent_reraise_opportunity():
    config = HandConfig(
        players=[Player(id="a", name="A", stack=100), Player(id="b", name="B", stack=7)], button=0
    )
    env = LocalAdapter(config, [["As", "Ah"], ["Ks", "Kh"]], ["2s", "3h", "4d", "8c", "9d"])
    action(env, "raise", 6)
    action(env, "raise", 7)  # Short raise does not reopen betting for original opener.
    assert env.state()["legal"]["min_raise"] is None
    finish_checks(env)
    rows = derived(env)
    assert metric(rows["a"], "four_bet") == (0, 0)


def test_contested_showdown_and_gross_pot_winner_are_counted():
    env = environment()
    finish_checks(env)
    rows = derived(env)
    for row in rows.values():
        assert metric(row, "went_to_showdown") == (1, 1)
    assert metric(rows["id0"], "won_showdown") == (1, 1)
    assert metric(rows["id1"], "won_showdown") == (0, 1)


def test_unknown_cards_revealed_late_keep_all_showdown_participants():
    env = environment(3)
    finish_checks(env)
    cards = [event for event in env.events if event.type == "cards"]
    events = [event for event in env.events if event.type != "cards"] + cards
    rows = dict(observations("late", env.config, events))
    assert all(metric(row, "went_to_showdown") == (1, 1) for row in rows.values())
    assert metric(rows["id0"], "won_showdown") == (1, 1)


def legacy(**updates):
    value = {
        "observation_id": "old",
        "hand_id": "legacy-hand",
        "position": "BTN",
        "vpip": True,
        "pfr": False,
        "facing_bet": False,
        "folded_to_bet": False,
    }
    value.update(updates)
    return value


def test_old_rows_new_opportunities_corrections_and_position_stats(tmp_path):
    store = OpponentStore(tmp_path / "opponents.db")
    store.observe("player", legacy())
    old = store.profile("player")
    assert old["stats"]["three_bet"]["opportunities"] == 0
    assert old["stats"]["three_bet"]["credible_interval"] == pytest.approx([0.025, 0.975])
    row = legacy(
        observation_id="advanced",
        hand_id="new",
        position="BB",
        trials={"three_bet": [{"id": "event:1", "success": True}]},
        bet_sizes=[
            {
                "id": "event:1",
                "street": "preflop",
                "amount": 8,
                "raise_to": 10,
                "pot_before": 12,
                "call_amount": 2,
            }
        ],
    )
    store.observe("player", row)
    store.observe("player", row)
    # Overlapping imported observations deduplicate the same physical decision.
    store.observe("player", dict(row, observation_id="overlap"))
    profile = store.profile("player")
    assert profile["stats"]["three_bet"]["opportunities"] == 1
    assert profile["stats"]["three_bet"]["successes"] == 1
    assert profile["bet_size_distributions"]["invested_chips"]["count"] == 1
    assert profile["bet_size_distributions"]["pot_fraction"]["mean"] == pytest.approx(6 / 14)
    assert profile["position_stats"]["BTN"]["stats"]["three_bet"]["opportunities"] == 0
    assert profile["position_stats"]["BB"]["stats"]["three_bet"]["opportunities"] == 1
    store.remove("player", "overlap")
    corrected = deepcopy(row)
    corrected["trials"]["three_bet"][0]["success"] = False
    corrected["bet_sizes"] = []
    store.observe("player", corrected)
    after = store.profile("player")
    assert after["stats"]["three_bet"]["successes"] == 0
    assert after["stats"]["three_bet"]["opportunities"] == 1
    assert after["bet_size_distributions"]["invested_chips"]["count"] == 0
    store.close()
    restored = OpponentStore(tmp_path / "opponents.db")
    assert restored.profile("player") == after
    exported = restored.export("player")
    restored.import_observations("another", exported)
    assert restored.profile("another")["stats"] == after["stats"]


@pytest.mark.parametrize(
    "extra",
    [
        {"trials": {"unknown": []}},
        {"trials": {"three_bet": [{"id": "x", "success": 1}]}},
        {"trials": {"three_bet": [{"id": "x", "success": True}, {"id": "x", "success": True}]}},
        {
            "bet_sizes": [
                {
                    "id": "x",
                    "street": "flop",
                    "amount": True,
                    "raise_to": 3,
                    "pot_before": 5,
                    "call_amount": 0,
                }
            ]
        },
    ],
)
def test_invalid_advanced_rows_fail_atomically(tmp_path, extra):
    store = OpponentStore(tmp_path / "bad.db")
    with pytest.raises(ValueError):
        store.import_observations("p", [legacy(), legacy(observation_id="bad", **extra)])
    assert store.export("p") == []


def test_showdown_gross_side_pot_receipt_counts_even_with_negative_net_payoff():
    config = HandConfig(
        players=[
            Player(id="a", name="A", stack=80),
            Player(id="b", name="B", stack=100),
            Player(id="c", name="C", stack=100),
        ],
        button=0,
    )
    env = LocalAdapter(
        config, [["As", "Ah"], ["Qs", "Qh"], ["Ks", "Kh"]], ["2s", "3h", "4d", "8c", "9d"]
    )
    action(env, "raise", 80)
    action(env)
    action(env)
    for _ in range(2):
        env.advance_board()
        action(env)
        action(env)
    env.advance_board()
    action(env, "raise", 20)
    action(env)
    assert env.state()["status"] == "complete"
    assert env.state()["payouts"][2] < 0
    rows = derived(env)
    assert metric(rows["a"], "won_showdown") == (1, 1)
    assert metric(rows["c"], "won_showdown") == (1, 1)
    assert metric(rows["b"], "won_showdown") == (0, 1)


def test_split_pot_receipts_and_river_fold_exclusion():
    cfg = HandConfig(players=[Player(id="a", name="A"), Player(id="b", name="B")], button=0)
    env = LocalAdapter(cfg, [["2h", "3h"], ["4h", "5h"]], ["Ts", "Js", "Qs", "Ks", "As"])
    finish_checks(env)
    assert all(metric(row, "won_showdown") == (1, 1) for row in derived(env).values())
    env = environment(3)
    action(env)
    action(env)
    action(env)
    for _ in range(2):
        env.advance_board()
        for _ in range(3):
            action(env)
    env.advance_board()
    action(env, "raise", 8)
    action(env)
    action(env, "fold")
    rows = derived(env)
    assert metric(rows["id0"], "went_to_showdown") == (0, 1)
    assert metric(rows["id1"], "went_to_showdown") == (1, 1)
    assert metric(rows["id2"], "went_to_showdown") == (1, 1)


def test_advanced_small_sample_intervals_remain_wide_and_contract_with_evidence(tmp_path):
    store = OpponentStore(tmp_path / "intervals.db", prior="tight")
    initial = store.profile("p")["stats"]["three_bet"]
    store.observe("p", legacy(pfr=True, trials={"three_bet": [{"id": "choice", "success": True}]}))
    one = store.profile("p")["stats"]["three_bet"]
    assert one["mean"] == pytest.approx(2 / 3)
    assert one["credible_interval"][1] - one["credible_interval"][0] > 0.7
    store.import_observations(
        "p",
        [
            legacy(
                observation_id=f"hand-{i}",
                hand_id=f"hand-{i}",
                pfr=True,
                trials={"three_bet": [{"id": "choice", "success": True}]},
            )
            for i in range(100)
        ],
    )
    many = store.profile("p")["stats"]["three_bet"]
    assert initial["opportunities"] == 0
    assert many["opportunities"] == 101
    assert many["credible_interval"][1] - many["credible_interval"][0] < 0.1
