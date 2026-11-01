"""Experimental NumPy value approximation on Kuhn policy profiles.

This is supervised initial-information-state value regression, not Deep CFR or
ReBeL, and does not produce a replacement equilibrium policy. Inputs contain the
acting player's card and policy probabilities, never the opponent's dealt card.
Exact targets enumerate the public belief over remaining cards and self-play.
"""

from pathlib import Path

import numpy as np

from backend.solvers.kuhn import KEYS, KuhnCFR, terminal


def conditional_value(policy, own_card):
    def walk(cards, history):
        value = terminal(cards, history)
        if value is not None:
            return value
        player = len(history) % 2
        return sum(
            policy[f"{cards[player]}:{history}"][a] * walk(cards, history + action)
            for a, action in enumerate("pb")
        )

    return sum(walk((own_card, other), "") for other in range(3) if other != own_card) / 2


def generate_data(policy, count=1200, seed=17):
    """Seeded self-play profiles mixed with independent exploratory policies."""
    if count < 10:
        raise ValueError("at least ten profiles required")
    rng = np.random.default_rng(seed)
    inputs, targets = [], []
    base = np.array([policy[key][1] for key in KEYS])
    for _ in range(count):
        mix = rng.random()
        probabilities = mix * base + (1 - mix) * rng.random(len(KEYS))
        candidate = {key: [1 - p, p] for key, p in zip(KEYS, probabilities)}
        own_card = int(rng.integers(3))
        inputs.append(np.concatenate((np.eye(3)[own_card], probabilities)))
        targets.append(conditional_value(candidate, own_card))
    return np.array(inputs), np.array(targets).reshape(-1, 1)


class ValueNetwork:
    """One-hidden-layer tanh MLP with deterministic full-batch Adam training."""

    def __init__(self, seed=17, hidden=32):
        rng = np.random.default_rng(seed)
        self.w1 = rng.normal(0, 0.3, (15, hidden))
        self.b1 = np.zeros((1, hidden))
        self.w2 = rng.normal(0, 0.3, (hidden, 1))
        self.b2 = np.zeros((1, 1))

    def predict(self, features):
        return np.tanh(features @ self.w1 + self.b1) @ self.w2 + self.b2

    def fit(self, x, y, epochs=800, learning_rate=0.01):
        params = [self.w1, self.b1, self.w2, self.b2]
        momentum = [np.zeros_like(p) for p in params]
        variance = [np.zeros_like(p) for p in params]
        for step in range(1, epochs + 1):
            hidden = np.tanh(x @ self.w1 + self.b1)
            error = (hidden @ self.w2 + self.b2 - y) * (2 / len(x))
            dh = (error @ self.w2.T) * (1 - hidden**2)
            gradients = [
                x.T @ dh,
                dh.sum(axis=0, keepdims=True),
                hidden.T @ error,
                error.sum(axis=0, keepdims=True),
            ]
            for i, (p, g) in enumerate(zip(params, gradients)):
                momentum[i] = 0.9 * momentum[i] + 0.1 * g
                variance[i] = 0.999 * variance[i] + 0.001 * g * g
                p -= (
                    learning_rate
                    * (momentum[i] / (1 - 0.9**step))
                    / (np.sqrt(variance[i] / (1 - 0.999**step)) + 1e-8)
                )
        return self

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            path,
            schema_version=np.array(1),
            w1=self.w1,
            b1=self.b1,
            w2=self.w2,
            b2=self.b2,
        )

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as data:
            if int(data["schema_version"]) != 1:
                raise ValueError("unsupported neural checkpoint")
            network = cls(hidden=data["w1"].shape[1])
            for name in ("w1", "b1", "w2", "b2"):
                setattr(network, name, data[name].copy())
        return network


def train_value_pipeline(solver: KuhnCFR, output, seed=17, count=1200, epochs=800):
    features, targets = generate_data(solver.average_policy(), count, seed)
    split = int(0.8 * count)
    network = ValueNetwork(seed).fit(features[:split], targets[:split], epochs)
    predictions = network.predict(features[split:])
    baseline = np.array(
        [
            targets[:split][features[:split, card] == 1].mean()
            if np.any(features[:split, card] == 1)
            else targets[:split].mean()
            for card in range(3)
        ]
    )
    baseline_predictions = (features[split:, :3] @ baseline).reshape(-1, 1)
    mse = float(np.mean((predictions - targets[split:]) ** 2))
    network.save(output)
    restored = ValueNetwork.load(output)
    if not np.array_equal(restored.predict(features[split:]), predictions):
        raise RuntimeError("neural checkpoint roundtrip changed predictions")
    return {
        "status": "experimental",
        "task": "Kuhn initial private-information-state conditional self-play value",
        "seed": seed,
        "training_samples": split,
        "heldout_samples": count - split,
        "epochs": epochs,
        "heldout_mse": mse,
        "heldout_rmse": mse**0.5,
        "per_card_constant_baseline_mse": float(
            np.mean((baseline_predictions - targets[split:]) ** 2)
        ),
        "exact_classical_evaluator_mse": 0.0,
        "prediction_bias": float(np.mean(predictions - targets[split:])),
        "maximum_absolute_error": float(np.max(np.abs(predictions - targets[split:]))),
        "checkpoint_roundtrip": True,
        "limitations": "Synthetic heldout profiles from same mixture distribution; no out-of-distribution or policy-strength claim; not Deep CFR/ReBeL.",
    }
