"""Bounded NumPy Deep CFR on Kuhn; no Hold'em or equilibrium guarantee.

Implements Brown et al. (2019), Algorithms 1/2: external-sampling traversals,
reservoir advantage/strategy memories, iteration-weighted losses, fresh advantage
networks each iteration, and a distinct average-strategy network.
https://proceedings.mlr.press/v97/brown19b.html
The two-hidden-layer architecture and tiny game differ from their large models.
"""

from __future__ import annotations

import json
import random
from itertools import pairwise
from pathlib import Path

import numpy as np

from backend.solvers.kuhn import HISTORIES, KEYS, evaluate, exploitability, terminal


def information_features(key: str) -> np.ndarray:
    """Own card and public betting history only; seven inputs, no hidden card."""
    if key not in KEYS:
        raise ValueError("invalid Kuhn information set")
    card, history = key.split(":")
    return np.concatenate((np.eye(3)[int(card)], np.eye(4)[HISTORIES.index(history)]))


FEATURES = np.array([information_features(key) for key in KEYS])


class MLP:
    """Two tanh hidden layers, deterministic weighted full-batch Adam.

    `probabilities` uses softmax with weighted squared error, as in Deep CFR.
    Loss reduction uses sum(weights); all data and arithmetic remain float64.
    """

    def __init__(self, inputs=7, outputs=2, hidden=32, seed=17, probabilities=False):
        rng = np.random.default_rng(seed)
        sizes = (inputs, hidden, hidden, outputs)
        self.weights = [rng.normal(0, 1 / np.sqrt(a), (a, b)) for a, b in pairwise(sizes)]
        self.biases = [np.zeros((1, size)) for size in sizes[1:]]
        self.probabilities = probabilities

    def predict(self, features):
        values = np.asarray(features, dtype=float)
        for weight, bias in zip(self.weights[:-1], self.biases[:-1]):
            values = np.tanh(values @ weight + bias)
        values = values @ self.weights[-1] + self.biases[-1]
        if self.probabilities:
            values = np.exp(values - values.max(axis=1, keepdims=True))
            values /= values.sum(axis=1, keepdims=True)
        return values

    def fit(self, features, targets, weights=None, epochs=300, learning_rate=0.01):
        x, y = np.asarray(features, dtype=float), np.asarray(targets, dtype=float)
        w = (
            np.ones((len(x), 1))
            if weights is None
            else np.asarray(weights, dtype=float).reshape(-1, 1)
        )
        if (
            x.ndim != 2
            or y.ndim != 2
            or len(x) != len(y)
            or len(x) == 0
            or w.shape != (len(x), 1)
            or not np.isfinite(x).all()
            or not np.isfinite(y).all()
            or not np.isfinite(w).all()
            or (w < 0).any()
            or w.sum() <= 0
        ):
            raise ValueError("invalid neural training arrays")
        if type(epochs) is not int or epochs < 0:
            raise ValueError("epochs must be nonnegative integer")
        params = self.weights + self.biases
        momentum, variance = [np.zeros_like(p) for p in params], [np.zeros_like(p) for p in params]
        for step in range(1, epochs + 1):
            activations = [x]
            for weight, bias in zip(self.weights[:-1], self.biases[:-1]):
                activations.append(np.tanh(activations[-1] @ weight + bias))
            output = activations[-1] @ self.weights[-1] + self.biases[-1]
            if self.probabilities:
                output = np.exp(output - output.max(axis=1, keepdims=True))
                output /= output.sum(axis=1, keepdims=True)
            error = 2 * (output - y) * w / w.sum()
            if self.probabilities:
                error = output * (error - np.sum(error * output, axis=1, keepdims=True))
            gradients_w: list[np.ndarray] = []
            gradients_b: list[np.ndarray] = []
            for layer in reversed(range(len(self.weights))):
                gradients_w.insert(0, activations[layer].T @ error)
                gradients_b.insert(0, error.sum(axis=0, keepdims=True))
                if layer:
                    error = (error @ self.weights[layer].T) * (1 - activations[layer] ** 2)
            gradients = gradients_w + gradients_b
            norm = np.sqrt(sum(float(np.sum(g * g)) for g in gradients))
            for i, (parameter, gradient) in enumerate(zip(params, gradients)):
                gradient = gradient / max(1.0, norm)
                momentum[i] = 0.9 * momentum[i] + 0.1 * gradient
                variance[i] = 0.999 * variance[i] + 0.001 * gradient * gradient
                parameter -= (
                    learning_rate
                    * momentum[i]
                    / (1 - 0.9**step)
                    / (np.sqrt(variance[i] / (1 - 0.999**step)) + 1e-8)
                )
        return self

    def state(self):
        return {
            "weights": [w.tolist() for w in self.weights],
            "biases": [b.tolist() for b in self.biases],
            "probabilities": self.probabilities,
        }

    @classmethod
    def from_state(cls, data):
        try:
            weights, biases = (
                [np.array(w, dtype=float) for w in data["weights"]],
                [np.array(b, dtype=float) for b in data["biases"]],
            )
            if (
                len(weights) != 3
                or len(biases) != 3
                or any(w.ndim != 2 or not np.isfinite(w).all() for w in weights)
            ):
                raise ValueError("invalid network weights")
            sizes = [weights[0].shape[0]] + [w.shape[1] for w in weights]
            if (
                sizes[1] != sizes[2]
                or min(sizes) < 1
                or max(sizes) > 1024
                or any(
                    w.shape != (sizes[i], sizes[i + 1])
                    or b.shape != (1, sizes[i + 1])
                    or not np.isfinite(b).all()
                    for i, (w, b) in enumerate(zip(weights, biases))
                )
                or type(data["probabilities"]) is not bool
            ):
                raise ValueError("invalid network shape")
            model = cls(
                inputs=sizes[0],
                outputs=sizes[-1],
                hidden=sizes[1],
                probabilities=data["probabilities"],
            )
            model.weights, model.biases = weights, biases
            return model
        except (KeyError, TypeError, IndexError) as error:
            raise ValueError("invalid network checkpoint") from error


class Reservoir:
    """Algorithm R: every observed entry has equal retention probability."""

    def __init__(self, capacity=20000):
        if type(capacity) is not int or not 10 <= capacity <= 1_000_000:
            raise ValueError("reservoir capacity must be 10..1000000")
        self.capacity = capacity
        self.seen = 0
        self.entries: list[tuple[int, int, list[float], int]] = []

    def add(self, index, iteration, target, rng):
        self.seen += 1
        entry = (index, iteration, list(target), self.seen)
        if len(self.entries) < self.capacity:
            self.entries.append(entry)
        else:
            slot = rng.randrange(self.seen)
            if slot < self.capacity:
                self.entries[slot] = entry

    def arrays(self, heldout=False):
        entries = [entry for entry in self.entries if (entry[3] % 5 == 0) == heldout]
        indices = np.array([e[0] for e in entries], dtype=int)
        targets = np.array([e[2] for e in entries], dtype=float).reshape(-1, 2)
        weights = np.array([e[1] for e in entries], dtype=float)
        return indices, targets, weights

    def aggregate(self):
        """Exact sufficient reduction of weighted MSE, not a tabular CFR update.

        Finite repeated feature vectors can be grouped without changing the loss
        gradient. Only neural models select strategies during traversals.
        """
        indices, targets, weights = self.arrays()
        totals, sums = np.zeros(12), np.zeros((12, 2))
        np.add.at(totals, indices, weights)
        np.add.at(sums, indices, targets * weights[:, None])
        mask = totals > 0
        return FEATURES[mask], sums[mask] / totals[mask, None], totals[mask]

    def losses(self, model):
        result = {}
        for heldout, label in ((False, "training"), (True, "heldout")):
            indices, targets, weights = self.arrays(heldout)
            if len(indices):
                result[f"{label}_weighted_mse"] = float(
                    np.sum(weights[:, None] * (model.predict(FEATURES[indices]) - targets) ** 2)
                    / (2 * weights.sum())
                )
                result[f"{label}_samples"] = len(indices)
        return result


def evaluate_opponents(policy):
    """Exact six-deal, both-seat values against distinct legal behavioral policies."""
    opponents = {
        "uniform": {key: [0.5, 0.5] for key in KEYS},
        "check_fold": {key: [1.0, 0.0] for key in KEYS},
        "bet_call": {key: [0.0, 1.0] for key in KEYS},
        "check_call": {
            key: ([0.0, 1.0] if key.split(":")[1] in ("b", "pb") else [1.0, 0.0]) for key in KEYS
        },
    }
    results = {}
    for name, opponent in opponents.items():
        seats = []
        for hero in range(2):
            combined = {
                key: (policy if len(key.split(":")[1]) % 2 == hero else opponent)[key]
                for key in KEYS
            }
            seats.append(evaluate(combined) * (1 if hero == 0 else -1))
        results[name] = {
            "player_zero_seat_value": seats[0],
            "player_one_seat_value": seats[1],
            "seat_balanced_value": sum(seats) / 2,
        }
    return results


class DeepCFR:
    """Experimental actual neural regret minimisation, restricted to Kuhn."""

    schema_version = 1

    def __init__(self, seed=17, traversals=128, capacity=20000, epochs=250, hidden=32):
        for value, name, maximum in (
            (traversals, "traversals", 100000),
            (epochs, "epochs", 10000),
            (hidden, "hidden", 256),
        ):
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError(f"invalid {name}")
        if type(seed) is not int:
            raise ValueError("seed must be integer")
        self.seed, self.traversals, self.epochs, self.hidden = seed, traversals, epochs, hidden
        self.rng = random.Random(seed)
        self.iterations = 0
        self.advantages = [MLP(seed=seed + p, hidden=hidden) for p in range(2)]
        self.advantage_memories = [Reservoir(capacity) for _ in range(2)]
        self.strategy_memory = Reservoir(capacity)
        self.strategy = MLP(seed=seed + 2, hidden=hidden, probabilities=True)

    def current_policy(self):
        predictions = [model.predict(FEATURES) for model in self.advantages]
        result = {}
        for index, key in enumerate(KEYS):
            player = len(key.split(":")[1]) % 2
            positive = (
                np.maximum(0.0, predictions[player][index])
                if self.advantage_memories[player].seen
                else np.zeros(2)
            )
            result[key] = (positive / positive.sum()).tolist() if positive.sum() > 0 else [0.5, 0.5]
        return result

    def _traverse(self, cards, history, traverser, policy, iteration):
        value = terminal(cards, history)
        if value is not None:
            return value * (1 if traverser == 0 else -1)
        player = len(history) % 2
        key = f"{cards[player]}:{history}"
        index, probabilities = KEYS.index(key), policy[key]
        if player == traverser:
            utilities = [
                self._traverse(cards, history + action, traverser, policy, iteration)
                for action in "pb"
            ]
            expected = sum(p * v for p, v in zip(probabilities, utilities))
            self.advantage_memories[traverser].add(
                index, iteration, [v - expected for v in utilities], self.rng
            )
            return expected
        self.strategy_memory.add(index, iteration, probabilities, self.rng)
        action = "p" if self.rng.random() < probabilities[0] else "b"
        return self._traverse(cards, history + action, traverser, policy, iteration)

    def train(self, iterations):
        if type(iterations) is not int or not 0 <= iterations <= 10000:
            raise ValueError("iterations must be integer in 0..10000")
        for _ in range(iterations):
            iteration = self.iterations + 1
            for player in range(2):
                policy = self.current_policy()
                for _ in range(self.traversals):
                    self._traverse(
                        tuple(self.rng.sample(range(3), 2)), "", player, policy, iteration
                    )
                x, y, weights = self.advantage_memories[player].aggregate()
                self.advantages[player] = MLP(
                    seed=self.seed + 1000 * iteration + player, hidden=self.hidden
                ).fit(x, y, weights, self.epochs)
            self.iterations = iteration
        self.fit_average_strategy()
        return self

    def fit_average_strategy(self):
        x, y, weights = self.strategy_memory.aggregate()
        if len(x):
            self.strategy = MLP(seed=self.seed + 3, hidden=self.hidden, probabilities=True).fit(
                x, y, weights, max(500, 2 * self.epochs)
            )

    def average_policy(self):
        if not self.iterations:
            return {key: [0.5, 0.5] for key in KEYS}
        return {
            key: probabilities.tolist()
            for key, probabilities in zip(KEYS, self.strategy.predict(FEATURES))
        }

    def report(self):
        policy = self.average_policy()
        return {
            "game": "kuhn",
            "algorithm": "Deep CFR with external sampling and linear iteration weighting",
            "status": "experimental",
            "seed": self.seed,
            "iterations": self.iterations,
            "traversals_per_player_per_iteration": self.traversals,
            "architecture": [7, self.hidden, self.hidden, 2],
            "value_player_zero": evaluate(policy),
            "reference_value": -1 / 18,
            "exploitability": exploitability(policy),
            "exploitability_units": "ante chips per hand; NashConv/2",
            "policy": policy,
            "advantage_memories": [
                {"seen": memory.seen, "retained": len(memory.entries), **memory.losses(model)}
                for memory, model in zip(self.advantage_memories, self.advantages)
            ],
            "strategy_memory": {
                "seen": self.strategy_memory.seen,
                "retained": len(self.strategy_memory.entries),
                **self.strategy_memory.losses(self.strategy),
            },
            "validation_split": "every fifth stream entry held out of training; shared infosets, different samples; finite reservoir",
            "exact_opponent_evaluation": evaluate_opponents(policy),
            "limitations": "Kuhn only; finite sampling and neural error; no Hold'em GTO or full-scale Deep CFR replication claim.",
        }

    def save(self, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        memories = self.advantage_memories + [self.strategy_memory]
        target.write_text(
            json.dumps(
                {
                    "schema_version": self.schema_version,
                    "game": "kuhn-deep-cfr",
                    "seed": self.seed,
                    "traversals": self.traversals,
                    "capacity": self.strategy_memory.capacity,
                    "epochs": self.epochs,
                    "hidden": self.hidden,
                    "iterations": self.iterations,
                    "rng_state": self.rng.getstate(),
                    "advantages": [model.state() for model in self.advantages],
                    "strategy": self.strategy.state(),
                    "memories": [{"seen": m.seen, "entries": m.entries} for m in memories],
                },
                sort_keys=True,
            )
            + "\n"
        )

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text())
        if data.get("schema_version") != cls.schema_version or data.get("game") != "kuhn-deep-cfr":
            raise ValueError("unsupported checkpoint")
        solver = cls(
            **{name: data[name] for name in ("seed", "traversals", "capacity", "epochs", "hidden")}
        )
        if (
            type(data["iterations"]) is not int
            or data["iterations"] < 0
            or len(data["advantages"]) != 2
            or len(data["memories"]) != 3
        ):
            raise ValueError("invalid training state")
        solver.iterations = data["iterations"]
        solver.advantages = [MLP.from_state(state) for state in data["advantages"]]
        solver.strategy = MLP.from_state(data["strategy"])
        if (
            any(model.probabilities for model in solver.advantages)
            or not solver.strategy.probabilities
        ):
            raise ValueError("incorrect network output semantics")
        for model in solver.advantages + [solver.strategy]:
            if model.weights[0].shape != (7, solver.hidden) or model.weights[-1].shape != (
                solver.hidden,
                2,
            ):
                raise ValueError("invalid model architecture")
        for memory, state in zip(
            solver.advantage_memories + [solver.strategy_memory], data["memories"]
        ):
            memory.seen = state["seen"]
            if (
                type(memory.seen) is not int
                or memory.seen < 0
                or len(state["entries"]) != min(memory.seen, memory.capacity)
            ):
                raise ValueError("invalid reservoir checkpoint")
            for index, iteration, target, sequence in state["entries"]:
                if (
                    type(index) is not int
                    or not 0 <= index < 12
                    or type(iteration) is not int
                    or not 1 <= iteration <= solver.iterations
                    or type(sequence) is not int
                    or not 1 <= sequence <= memory.seen
                    or len(target) != 2
                    or not np.isfinite(target).all()
                ):
                    raise ValueError("invalid reservoir entry")
                memory.entries.append((index, iteration, target, sequence))
        state = data["rng_state"]
        solver.rng.setstate((state[0], tuple(state[1]), state[2]))
        return solver
