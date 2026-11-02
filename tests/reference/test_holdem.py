import copy
import json
import random

import pytest

from adapters.simulator.local import LocalAdapter
from backend.cards.evaluator import independent_rank
from backend.game.engine import replay
from backend.game.models import Event
from backend.solvers.holdem import (
    HoldemAbstraction,
    HoldemCFR,
    SampledDeal,
    abstract_actions,
    regret_matching,
)

WIN = SampledDeal((("As", "Ah"), ("Kc", "Kd")), ("2c", "3d", "4h", "8s", "9c"))


def test_regret_matching_and_tiny_independent_one_bb_reference():
    assert regret_matching([-1.0, -2.0]) == [0.5, 0.5]
    assert regret_matching([1.0, 3.0, -5.0]) == [0.25, 0.75, 0.0]
    solver = HoldemCFR(HoldemAbstraction(stack=2))
    # SB has one chip behind, BB is already all-in. AA wins on this runout:
    # fold net=-1; call net=+2, uniform EV=.5, advantages=(-1.5,+1.5).
    assert solver.traverse_deal(WIN, 0) == pytest.approx(0.5)
    assert len(solver.regrets) == 1
    assert next(iter(solver.regrets.values())) == [-1.5, 1.5]
    assert next(iter(solver.action_sets.values())) == ("fold", "check_call")
    assert solver.traverse_deal(WIN, 0) == 2.0
    assert solver.completed_traversals == 2


def test_chance_draws_are_disjoint_seeded_and_not_a_fixed_corpus():
    left, right = random.Random(4), random.Random(4)
    pairs = [(SampledDeal.sample(left), SampledDeal.sample(right)) for _ in range(100)]
    assert all(a == b for a, b in pairs)
    assert len({a for a, _ in pairs}) == 100
    assert all(len({*a.holes[0], *a.holes[1], *a.runout}) == 9 for a, _ in pairs)
    with pytest.raises(ValueError):
        SampledDeal((("As", "As"), ("Kc", "Kd")), WIN.runout)


@pytest.mark.parametrize(
    "deal",
    [
        WIN,
        SampledDeal((("As", "Ah"), ("Kc", "Kd")), ("2c", "3d", "4h", "Kh", "9c")),
        SampledDeal((("2c", "2d"), ("3c", "3d")), ("Ts", "Js", "Qs", "Ks", "As")),
    ],
)
def test_all_in_full_runout_payoffs_match_independent_evaluator_and_local_adapter(deal):
    solver = HoldemCFR(HoldemAbstraction(stack=12))
    events = deal.initial_events() + (
        Event(type="action", action="raise", amount=12),
        Event(type="action", action="check_call"),
    )
    view, events = solver._settle_chance(deal, events)
    assert view["status"] == "complete" and view["board"] == list(deal.runout)
    strengths = [independent_rank([*cards, *deal.runout]) for cards in deal.holes]
    expected = 12 if strengths[0] > strengths[1] else -12 if strengths[0] < strengths[1] else 0
    assert [p["stack"] - 12 for p in view["players"]] == [expected, -expected]
    adapter = LocalAdapter(solver.config, [list(h) for h in deal.holes], list(deal.runout))
    for event in events:
        if event.type == "action":
            adapter.submit(
                revision=adapter.revision,
                actor=adapter.state()["actor"],
                event=event,
                action_id=str(adapter.revision),
            )
        elif event.type == "board":
            adapter.advance_board()
    assert adapter.state()["players"] == view["players"]


def _observed_flop(deal, config):
    adapter = LocalAdapter(config, [list(h) for h in deal.holes], list(deal.runout))
    for _ in range(2):
        adapter.submit(
            revision=adapter.revision,
            actor=adapter.state()["actor"],
            event=Event(type="action", action="check_call"),
            action_id=str(adapter.revision),
        )
    adapter.advance_board()
    adapter.submit(
        revision=adapter.revision,
        actor=adapter.state()["actor"],
        event=Event(type="action", action="check_call"),
        action_id=str(adapter.revision),
    )
    return adapter.observation(0)


@pytest.mark.parametrize("cards", ["exact", "rank_texture"])
def test_information_sets_invariant_to_opponent_cards_and_unrevealed_runout(cards):
    solver = HoldemCFR(HoldemAbstraction(stack=12, cards=cards))
    alternate = SampledDeal((("As", "Ah"), ("Qc", "Qd")), ("2c", "3d", "4h", "7s", "6c"))
    a = _observed_flop(WIN, solver.config)
    b = _observed_flop(alternate, solver.config)
    assert solver.info_key(a) == solver.info_key(b)
    assert solver.query(a) == solver.query(b)
    poisoned = copy.deepcopy(a)
    poisoned["known_cards"]["1"] = ["Kc", "Kd"]
    poisoned["config"]["private_runout"] = list(WIN.runout)
    poisoned["events"].append({"type": "cards", "player": 1, "cards": ["Kc", "Kd"]})
    assert solver.info_key(poisoned) == solver.info_key(a)
    assert solver.query(a)["unseen_infoset"]
    assert not solver.query(a)["full_game_gto"]
    assert abs(sum(solver.query(a)["probabilities"].values()) - 1) < 1e-12


def test_bet_abstraction_is_legal_and_caps_raises_without_omitting_later_streets():
    config = HoldemAbstraction(stack=20, bet_fractions=(0.5, 1.0), raises_per_street=1)
    solver = HoldemCFR(config)
    events = WIN.initial_events()
    view = replay(solver.config, list(events)).view()
    initial = abstract_actions(view, events, config)
    assert "fold" in initial and "check_call" in initial
    raises = [label for label in initial if label.startswith("raise:")]
    assert len(raises) >= 2
    for label in raises:
        amount = int(label.split(":")[1])
        assert view["legal"]["min_raise"] <= amount <= view["legal"]["max_raise"]
        next_events = events + (Event(type="action", action="raise", amount=amount),)
        after = replay(solver.config, list(next_events)).view()
        assert not any(
            label.startswith("raise:") for label in abstract_actions(after, next_events, config)
        )
    solver.train(8)
    assert all(solver.street_visits[street] > 0 for street in ("preflop", "flop", "turn", "river"))
    assert any(any(abs(r) > 0 for r in regrets) for regrets in solver.regrets.values())


def test_seeded_checkpoint_resume_and_evaluation_do_not_train(tmp_path):
    config = HoldemAbstraction(stack=8, bet_fractions=(1.0,), raises_per_street=1)
    whole = HoldemCFR(config, seed=6).train(6)
    split = HoldemCFR(config, seed=6).train(2)
    path = tmp_path / "holdem.json"
    split.save(path)
    restored = HoldemCFR.load(path).train(4)
    assert restored.regrets == whole.regrets
    assert restored.strategy_sum == whole.strategy_sum
    assert restored.average_policy() == whole.average_policy()
    assert restored.report() == whole.report()
    assert restored.rng.getstate() == whole.rng.getstate()
    before = restored.rng.getstate(), copy.deepcopy(restored.regrets)
    report = restored.evaluate(hands=4, seed=10)
    assert report == restored.evaluate(hands=4, seed=10)
    assert before == (restored.rng.getstate(), restored.regrets)
    assert report["opponents"]["uniform"]["standard_error"] >= 0
    assert restored.report()["exploitability"] is None
    data = json.loads(path.read_text())
    data["schema_version"] = 99
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        HoldemCFR.load(path)


def test_budget_aborts_discard_whole_traversal_updates():
    solver = HoldemCFR(HoldemAbstraction(stack=100, nodes_per_traversal=10), seed=17)
    # This deterministic branch needs more than ten nodes. Nothing is committed.
    assert solver.traverse_deal(WIN, 0) is None
    assert solver.aborted_traversals == 1 and solver.completed_traversals == 0
    assert solver.regrets == {} and solver.strategy_sum == {} and solver.action_sets == {}
    assert solver.street_visits == {street: 0 for street in ("preflop", "flop", "turn", "river")}


def test_api_rejects_incompatible_games_and_nonacting_private_information():
    solver = HoldemCFR()
    adapter = LocalAdapter(solver.config, [list(h) for h in WIN.holes], list(WIN.runout))
    view = adapter.observation(0)
    solver.query(view)
    for update in ({"small_blind": 2}, {"ante": 1}, {"rake": 0.05}, {"button": 1}):
        changed = copy.deepcopy(view)
        changed["config"].update(update)
        with pytest.raises(ValueError, match="matching model"):
            solver.query(changed)
    changed = copy.deepcopy(view)
    changed["config"]["players"][0]["stack"] = 200
    with pytest.raises(ValueError, match="matching model"):
        solver.query(changed)
    changed = copy.deepcopy(view)
    changed["hero"] = 1
    with pytest.raises(ValueError, match="acting hero"):
        solver.query(changed)


@pytest.mark.parametrize(
    "config",
    [
        {"stack": True},
        {"stack": 1},
        {"bet_fractions": (float("nan"),)},
        {"raises_per_street": 4},
        {"include_all_in": False, "bet_fractions": ()},
    ],
)
def test_strict_abstraction_validation(config):
    with pytest.raises(ValueError):
        HoldemAbstraction(**config)
