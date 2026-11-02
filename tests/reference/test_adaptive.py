import pytest

from backend.solvers.kuhn import KEYS, KuhnCFR, best_response, evaluate
from backend.strategy.adaptive import BayesianOpponent, constrained_response


def test_uncertainty_and_strict_observation_contract():
    model = BayesianOpponent()
    assert model.policy()["0:"] == [0.5, 0.5]
    assert model.uncertainty()["0:"]["observations"] == 0
    for _ in range(100):
        model.observe("0:", 1)
    assert model.policy()["0:"][1] > 0.98
    assert model.uncertainty()["0:"]["bet_probability_95"][0] > 0.96
    with pytest.raises(ValueError):
        model.observe("hidden:?", 1)


def test_exact_safety_and_independent_heldout_improvement():
    baseline = KuhnCFR("cfr+").train(1000).average_policy()
    model = BayesianOpponent()
    # Explicit labelled training data; holdout behavior is a distinct profile.
    for key in KEYS:
        if len(key.split(":")[1]) % 2 == 1:
            for i in range(100):
                model.observe(key, int(i < 95))
    result = constrained_response(baseline, model.policy(), max_worst_case_loss=0.1)
    heldout = {
        key: [0.1, 0.9] if len(key.split(":")[1]) % 2 == 1 else value
        for key, value in baseline.items()
    }
    challenger = heldout.copy()
    challenger.update(
        {key: value for key, value in result["policy"].items() if len(key.split(":")[1]) % 2 == 0}
    )
    assert evaluate(challenger) > evaluate(heldout) + 0.01
    assert result["worst_case_value"] >= result["baseline_worst_case_value"] - 0.1 - 1e-12
    assert result["worst_case_value"] == pytest.approx(-best_response(result["policy"], 1))
    zero = constrained_response(baseline, model.policy(), max_worst_case_loss=0)
    assert zero["worst_case_value"] >= zero["baseline_worst_case_value"] - 1e-12


def test_response_mixture_matches_realization_linear_value():
    baseline = KuhnCFR("cfr+").train(5000).average_policy()
    opponent = {k: [0.05, 0.95] for k in KEYS}
    result = constrained_response(baseline, opponent, max_worst_case_loss=0.1, grid=100)
    profile = opponent.copy()
    profile.update({k: v for k, v in baseline.items() if len(k.split(":")[1]) % 2 == 0})
    expected = (1 - result["mix"]) * evaluate(profile) + result["mix"] * best_response(opponent, 0)
    assert result["posterior_expected_value"] == pytest.approx(expected)
    assert result["mix"] > 0
