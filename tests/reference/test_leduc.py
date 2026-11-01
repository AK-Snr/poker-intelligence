import json
from collections import Counter

import pytest

from backend.solvers.leduc import (
    DEALS,
    LeducCFR,
    LeducState,
    apply_action,
    evaluate,
    information_key,
    utility,
    validate_cards,
)


def play(actions):
    state = LeducState()
    for action in actions:
        state = apply_action(state, action)
    return state


def test_chance_deck_and_conditioning():
    assert len(DEALS) == 120
    assert all(len(set(cards)) == 3 for cards in DEALS)
    assert Counter(cards[0] // 2 for cards in DEALS) == {0: 40, 1: 40, 2: 40}
    # Given a private J: one J, two Q, two K remain for the public card.
    boards = Counter(cards[2] // 2 for cards in DEALS if cards[0] == 0)
    assert boards == {0: 4, 1: 8, 2: 8}
    for invalid in [(0, 0, 1), (0, 1, 6), (True, 1, 2), (0, 1)]:
        with pytest.raises(ValueError):
            validate_cards(invalid)


def test_bet_caps_transitions_fold_and_integer_accounting():
    initial = LeducState()
    assert initial.legal_actions == ("c", "r")
    with pytest.raises(ValueError):
        apply_action(initial, "f")
    raised = play("rr")
    assert raised.contributions == (3, 5)
    assert raised.legal_actions == ("f", "c")
    assert utility(play("rrf"), (0, 2, 4)) == -3
    second_round = play("rrc")
    assert second_round.round == 1 and second_round.player == 0
    assert second_round.contributions == (5, 5)
    assert second_round.round_bets == (0, 0)
    showdown = play("rrcrrc")
    assert showdown.contributions == (13, 13)
    assert utility(showdown, (0, 2, 1)) == 13
    assert utility(showdown, (0, 2, 3)) == -13
    assert utility(showdown, (0, 1, 2)) == 0
    assert utility(play("rf"), (0, 2, 4)) == 1
    assert utility(play("ccrf"), (0, 2, 4)) == 1
    assert play("cccc").complete


def test_information_sets_hide_opponent_and_unexposed_board():
    state = LeducState()
    assert information_key(state, (0, 2, 4)) == information_key(state, (1, 4, 2))
    assert information_key(state, (0, 2, 4)) != information_key(state, (2, 0, 4))
    state = play("cc")
    assert information_key(state, (0, 2, 4)) == information_key(state, (1, 3, 5))
    assert information_key(state, (0, 2, 4)) != information_key(state, (0, 4, 2))


def test_uniform_value_against_independently_recorded_open_spiel():
    # OpenSpiel 2.0.2 UniformPolicy expected_returns, exact full tree.
    assert evaluate({}) == pytest.approx(-0.078125)


def test_training_checkpoint_and_policy_reproducibility(tmp_path):
    uninterrupted = LeducCFR(seed=7).train(150)
    interrupted = LeducCFR(seed=7).train(75)
    checkpoint = tmp_path / "leduc.json"
    interrupted.save(checkpoint)
    restored = LeducCFR.load(checkpoint).train(75)
    assert uninterrupted.regrets == restored.regrets
    assert uninterrupted.strategy_sum == restored.strategy_sum
    assert uninterrupted.rng.getstate() == restored.rng.getstate()
    assert len(restored.average_policy()) > 100
    assert any(abs(p[0] - 1 / len(p)) > 0.1 for p in restored.average_policy().values())
    for probabilities in restored.average_policy().values():
        assert sum(probabilities) == pytest.approx(1)
        assert min(probabilities) >= 0
    report = restored.report()
    assert report["exploitability"] is None
    assert not report["independent_solver_validation"]


def test_optional_open_spiel_exhaustive_rules_and_policy_oracle():
    pytest.importorskip("pyspiel")
    from scripts.train_leduc import open_spiel_reference

    solver = LeducCFR(seed=7).train(50)
    reference = open_spiel_reference(solver, reference_iterations=10)
    assert reference["ordered_deals_checked"] == 120
    assert reference["terminal_states_checked"] > 1000
    assert reference["self_play_value_player_zero"] == pytest.approx(
        evaluate(solver.average_policy())
    )
    assert 0 <= reference["exploitability"] < reference["uniform_policy_exploitability"]


def test_checkpoint_rejects_invalid_information_set(tmp_path):
    path = tmp_path / "invalid.json"
    solver = LeducCFR(seed=3).train(10)
    solver.save(path)
    data = json.loads(path.read_text())
    key = next(iter(data["regrets"]))
    data["regrets"][key].append(0.0)
    data["strategy_sum"][key].append(0.0)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        LeducCFR.load(path)
