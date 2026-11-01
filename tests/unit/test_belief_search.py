import numpy as np
import pytest

from backend.neural.belief_search import (
    BeliefValueModel,
    PublicBelief,
    belief_features,
    exact_value,
    generate_belief_data,
    search_value,
)
from backend.solvers.kuhn import DEALS, KEYS, evaluate


def uniform():
    return {key: [0.5, 0.5] for key in KEYS}


def test_joint_conditioning_bayesian_actions_terminal_reveal():
    root = PublicBelief()
    assert root.conditional(0, 0) == pytest.approx([0, 0.5, 0.5])
    policy = uniform()
    policy.update({f"{card}:": [float(card != 2), float(card == 2)] for card in range(3)})
    bet = root.observe("b", policy)
    assert bet.marginal(0) == pytest.approx([0, 0, 1])
    assert bet.marginal(1) == pytest.approx([0.5, 0.5, 0])
    showdown = bet.observe("b", policy)
    posterior = showdown.reveal(1, 1)
    assert posterior.joint[DEALS.index((2, 1))] == pytest.approx(1)
    assert exact_value(posterior, policy) == (2.0, -2.0)
    with pytest.raises(ValueError):
        root.reveal(0, 2)
    with pytest.raises(ValueError):
        showdown.reveal(1, 2)
    with pytest.raises(ValueError):
        bet.conditional(0, 0)


def test_zero_support_is_explicit_not_a_fabricated_posterior():
    policy = {key: [1.0, 0.0] for key in KEYS}
    assert PublicBelief().transition("b", policy) == (0.0, None)
    with pytest.raises(ValueError):
        PublicBelief().observe("b", policy)
    for invalid in ([0.0] * 6, [float("nan")] * 6, [-1.0, 2.0, 0, 0, 0, 0]):
        with pytest.raises(ValueError):
            PublicBelief(joint=tuple(invalid))


def test_exact_public_expansion_matches_independent_deal_evaluator_and_zero_sum():
    for _, policy, _ in generate_belief_data(10, seed=8):
        values = exact_value(PublicBelief(), policy)
        assert values[0] == pytest.approx(evaluate(policy))
        assert sum(values) == 0
    assert exact_value(PublicBelief(), uniform())[0] == pytest.approx(0.125)


def test_search_reaches_exact_answer_and_bayes_leaves_not_private_deals():
    class BadValueModel:
        def predict(self, state, policy):
            assert len(state.joint) == 6  # Search passes a public distribution.
            return 1.9, -1.9

    for state, policy, target in generate_belief_data(10, seed=5):
        assert search_value(state, policy, BadValueModel(), depth=3) == pytest.approx(
            [target, -target]
        )
        assert sum(search_value(state, policy, BadValueModel(), depth=1)) == 0
    with pytest.raises(ValueError):
        search_value(PublicBelief(), uniform(), BadValueModel(), depth=4)


def test_neural_belief_learning_checkpoint_and_profile_disjoint_data(tmp_path):
    train, heldout = generate_belief_data(40, seed=4), generate_belief_data(10, seed=5)
    train_profiles = {tuple(policy[k][1] for k in KEYS) for _, policy, _ in train}
    heldout_profiles = {tuple(policy[k][1] for k in KEYS) for _, policy, _ in heldout}
    assert not train_profiles & heldout_profiles
    x = np.array([belief_features(state, policy) for state, policy, _ in train])
    y = np.array([[target] for _, _, target in train])
    model = BeliefValueModel(seed=4, hidden=24)
    before = float(np.mean((model.network.predict(x) - y) ** 2))
    model.network.fit(x, y, epochs=200)
    after = float(np.mean((model.network.predict(x) - y) ** 2))
    assert after < before / 5
    path = tmp_path / "belief.json"
    model.save(path)
    restored = BeliefValueModel.load(path)
    for state, policy, _ in heldout:
        assert model.predict(state, policy) == restored.predict(state, policy)
        assert sum(restored.predict(state, policy)) == 0
        assert abs(restored.predict(state, policy)[0]) <= 2
