import json
import random

import numpy as np
import pytest

from backend.neural.deep_cfr import FEATURES, MLP, DeepCFR, Reservoir, information_features
from backend.solvers.kuhn import KEYS, exploitability


def test_information_encoding_has_no_opponent_card_or_privileged_state():
    assert FEATURES.shape == (12, 7)
    assert np.all(FEATURES[:, :3].sum(axis=1) == 1)
    assert np.all(FEATURES[:, 3:].sum(axis=1) == 1)
    assert len({tuple(row) for row in FEATURES}) == 12
    with pytest.raises(ValueError):
        information_features("3:pb")


def test_external_sampling_advantages_match_independent_fixed_deal_expectation():
    solver = DeepCFR(traversals=1, capacity=20000, epochs=1)
    uniform = {key: [0.5, 0.5] for key in KEYS}
    # Fixed K versus J, uniform continuations: check EV=.75, bet EV=1.5.
    # External sampling explores traverser actions, samples opponents only.
    for _ in range(6000):
        solver._traverse((2, 0), "", 0, uniform, 1)
    root = [
        entry[2] for entry in solver.advantage_memories[0].entries if entry[0] == KEYS.index("2:")
    ]
    assert np.mean(root, axis=0) == pytest.approx([-0.375, 0.375], abs=0.035)
    assert all(len(KEYS[e[0]].split(":")[1]) % 2 == 0 for e in solver.advantage_memories[0].entries)
    assert all(len(KEYS[e[0]].split(":")[1]) % 2 == 1 for e in solver.strategy_memory.entries)


def test_reservoir_bounds_determinism_and_weighted_mse_reduction():
    left, right = Reservoir(50), Reservoir(50)
    a, b = random.Random(1), random.Random(1)
    for i in range(200):
        for memory, rng in ((left, a), (right, b)):
            memory.add(i % 12, i // 12 + 1, [float(i % 3), float(-i % 3)], rng)
    assert left.entries == right.entries
    assert len(left.entries) == 50 and left.seen == 200
    assert any(e[3] < 100 for e in left.entries)  # Retains history rather than a rolling window.
    indices, targets, weights = left.arrays()
    x, y, grouped_weights = left.aggregate()
    raw = MLP(seed=5).fit(FEATURES[indices], targets, weights, epochs=3)
    grouped = MLP(seed=5).fit(x, y, grouped_weights, epochs=3)
    assert np.allclose(raw.predict(FEATURES), grouped.predict(FEATURES), atol=1e-12)
    assert not {e[3] for e in left.entries if e[3] % 5 == 0} & {
        e[3] for e in left.entries if e[3] % 5 != 0
    }


def test_neural_training_seeded_checkpoint_resume_and_exact_strength(tmp_path):
    whole = DeepCFR(seed=3, traversals=64, epochs=150).train(20)
    partial = DeepCFR(seed=3, traversals=64, epochs=150).train(8)
    path = tmp_path / "deep.json"
    partial.save(path)
    resumed = DeepCFR.load(path).train(12)
    assert resumed.average_policy() == whole.average_policy()
    assert resumed.current_policy() == whole.current_policy()
    assert resumed.strategy_memory.entries == whole.strategy_memory.entries
    assert resumed.rng.getstate() == whole.rng.getstate()
    assert resumed.report() == whole.report()
    assert exploitability(whole.average_policy()) < 0.15
    for probabilities in resumed.average_policy().values():
        assert sum(probabilities) == pytest.approx(1)
        assert min(probabilities) >= 0
    report = resumed.report()
    assert report["strategy_memory"]["heldout_samples"] > 0
    assert all(memory["heldout_samples"] > 0 for memory in report["advantage_memories"])
    assert report["status"] == "experimental"
    data = json.loads(path.read_text())
    data["schema_version"] = 99
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        DeepCFR.load(path)


def test_mlp_validation_and_serialisation():
    model = MLP(seed=9)
    assert np.array_equal(model.predict(FEATURES), MLP.from_state(model.state()).predict(FEATURES))
    state = model.state()
    state["weights"][0][0][0] = float("nan")
    with pytest.raises(ValueError):
        MLP.from_state(state)
    with pytest.raises(ValueError):
        model.fit(FEATURES, np.zeros((12, 2)), weights=np.zeros(12))


def test_optional_independent_open_spiel_oracle():
    pytest.importorskip("pyspiel")
    from scripts.train_deep_cfr import open_spiel_reference

    policy = {key: [0.5, 0.5] for key in KEYS}
    reference = open_spiel_reference(policy)
    assert reference["exploitability"] == pytest.approx(11 / 24)
    assert reference["value_player_zero"] == pytest.approx(0.125)
