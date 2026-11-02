import numpy as np
import pytest

from backend.neural.belief_search import PublicBelief
from backend.neural.recursive import (
    CounterfactualNetwork,
    conditional_values,
    features,
    solve,
    train_recursive,
)
from backend.solvers.kuhn import evaluate, exploitability


def test_full_subgame_search_converges_and_private_values_sum_correctly():
    state = PublicBelief()
    policy = solve(state, 1000)
    assert exploitability(policy) < 0.001
    values = conditional_values(state, policy)
    assert np.mean(values[0]) == pytest.approx(evaluate(policy))
    assert np.mean(values[0]) + np.mean(values[1]) == pytest.approx(0)
    with pytest.raises(ValueError):
        solve(state, 0)


def test_neural_search_uses_beliefs_and_private_counterfactual_values(tmp_path):
    state = PublicBelief("p", tuple([1 / 6] * 6))
    net = CounterfactualNetwork()
    assert features(state).shape == (10,)
    values = net.predict(state)
    assert values.shape == (2, 3)
    assert sum(np.dot(state.marginal(p), values[p]) for p in (0, 1)) == pytest.approx(0)
    policy = solve(state, 20, net, depth=1)
    assert all(sum(p) == pytest.approx(1) for p in policy.values())
    path = tmp_path / "net.json"
    net.save(path)
    np.testing.assert_array_equal(
        net.predict(state), CounterfactualNetwork.load(path).predict(state)
    )


def test_recursive_selfplay_learns_targets_reproducibly():
    a, report = train_recursive(
        rounds=1, episodes=3, search_iterations=5, target_iterations=20, epochs=30
    )
    b, other = train_recursive(
        rounds=1, episodes=3, search_iterations=5, target_iterations=20, epochs=30
    )
    assert report == other and report["training_examples"] >= 3
    assert not report["full_game_gto"] and not report["full_rebel_replication"]
    np.testing.assert_array_equal(a.predict(PublicBelief()), b.predict(PublicBelief()))


def test_recursive_execution_composes_resolved_descendant_not_uniform_cutoff():
    from backend.neural.recursive import recursive_policy

    state = PublicBelief()
    net = CounterfactualNetwork()
    policy = recursive_policy(state, net, 30, 1)
    _, child = state.transition("p", policy)
    local = solve(child, 30, net, 1)
    for card in range(3):
        np.testing.assert_allclose(
            policy[f"{card}:p"], [0.998 * p + 0.001 for p in local[f"{card}:p"]]
        )
    assert any(abs(policy[f"{card}:p"][0] - 0.5) > 0.01 for card in range(3))
