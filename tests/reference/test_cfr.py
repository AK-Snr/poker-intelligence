import json

import pytest

from backend.solvers.kuhn import (
    KEYS,
    KuhnCFR,
    best_response,
    evaluate,
    exploitability,
    terminal,
)


def analytic_equilibrium(alpha=1 / 3):
    # Kuhn's analytic family: P0 J-bluff alpha, K-bet 3 alpha,
    # Q-call after check alpha+1/3; P1 J-bluff and Q-call 1/3.
    betting = {
        "0:": alpha,
        "1:": 0,
        "2:": 3 * alpha,
        "0:p": 1 / 3,
        "1:p": 0,
        "2:p": 1,
        "0:b": 0,
        "1:b": 1 / 3,
        "2:b": 1,
        "0:pb": 0,
        "1:pb": alpha + 1 / 3,
        "2:pb": 1,
    }
    return {key: [1 - betting[key], betting[key]] for key in KEYS}


@pytest.mark.parametrize("alpha", [0, 0.1, 1 / 3])
def test_independent_analytic_equilibrium(alpha):
    policy = analytic_equilibrium(alpha)
    assert evaluate(policy) == pytest.approx(-1 / 18)
    assert best_response(policy, 0) == pytest.approx(-1 / 18)
    assert best_response(policy, 1) == pytest.approx(1 / 18)
    assert exploitability(policy) == pytest.approx(0, abs=1e-14)


@pytest.mark.parametrize("variant", ["cfr", "cfr+", "dcfr"])
def test_cfr_convergence_against_analytic_value(variant):
    solver = KuhnCFR(variant).train(4000)
    report = solver.report()
    assert abs(report["value_player_zero"] + 1 / 18) < 0.005
    assert report["exploitability"] < 0.012
    for strategy in solver.average_policy().values():
        assert sum(strategy) == pytest.approx(1)
        assert min(strategy) >= 0
    if variant == "cfr+":
        assert all(min(r) >= 0 for r in solver.regrets.values())


@pytest.mark.parametrize("variant", ["cfr", "cfr+", "dcfr"])
def test_checkpoint_resume_exactly_reproducible(tmp_path, variant):
    uninterrupted = KuhnCFR(variant).train(120)
    interrupted = KuhnCFR(variant).train(50)
    path = tmp_path / "checkpoint.json"
    interrupted.save(path)
    resumed = KuhnCFR.load(path).train(70)
    assert resumed.regrets == uninterrupted.regrets
    assert resumed.strategy_sum == uninterrupted.strategy_sum
    assert resumed.report() == uninterrupted.report()
    data = json.loads(path.read_text())
    data["schema_version"] = 999
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        KuhnCFR.load(path)


def test_terminal_accounting_and_uniform_exploitability():
    assert terminal((2, 0), "pp") == 1
    assert terminal((0, 2), "pbb") == -2
    assert terminal((0, 2), "bp") == 1
    assert terminal((2, 0), "pbp") == -1
    assert evaluate({k: [0.5, 0.5] for k in KEYS}) == pytest.approx(0.125)
    assert exploitability({k: [0.5, 0.5] for k in KEYS}) == pytest.approx(11 / 24)


def test_experimental_neural_data_targets_and_checkpoint(tmp_path):
    import numpy as np

    from backend.neural.value import (
        ValueNetwork,
        conditional_value,
        generate_data,
        train_value_pipeline,
    )

    policy = analytic_equilibrium()
    assert sum(conditional_value(policy, card) for card in range(3)) / 3 == pytest.approx(-1 / 18)
    x, y = generate_data(policy, count=100, seed=4)
    x2, y2 = generate_data(policy, count=100, seed=4)
    assert np.array_equal(x, x2) and np.array_equal(y, y2)
    assert x.shape == (100, 15)
    assert np.all(x[:, :3].sum(axis=1) == 1)
    network = ValueNetwork(seed=4).fit(x, y, epochs=100)
    before = network.predict(x)
    network.save(tmp_path / "value.npz")
    assert np.array_equal(before, ValueNetwork.load(tmp_path / "value.npz").predict(x))
    report = train_value_pipeline(
        KuhnCFR("cfr+").train(100), tmp_path / "pipeline.npz", count=300, epochs=300
    )
    assert report["checkpoint_roundtrip"]
    assert report["heldout_mse"] < report["per_card_constant_baseline_mse"]
    assert report["exact_classical_evaluator_mse"] == 0
