"""Exact three-card Kuhn research environment; no Hold'em strategy claims.

Full-tree alternating CFR with chance enumeration. CFR+ uses regret truncation
and linear averaging. DCFR uses alpha=1.5, beta=0, gamma=2 (Brown & Sandholm,
https://arxiv.org/abs/1809.04040). Reference algorithm structure:
https://github.com/google-deepmind/open_spiel/blob/master/open_spiel/python/algorithms/cfr.py
Kuhn's first-player equilibrium value is -1/18 ante chips.
"""

from __future__ import annotations

import itertools
import json
from math import isfinite
from pathlib import Path

DEALS = tuple(itertools.permutations(range(3), 2))
HISTORIES = ("", "p", "b", "pb")
KEYS = tuple(f"{card}:{history}" for card in range(3) for history in HISTORIES)


def terminal(cards: tuple[int, int], history: str) -> float | None:
    if history in ("bp", "pbp"):
        return 1.0 if history == "bp" else -1.0
    if history in ("pp", "bb", "pbb"):
        return (1.0 if cards[0] > cards[1] else -1.0) * (1 if history == "pp" else 2)
    return None


def evaluate(policy: dict[str, list[float]]) -> float:
    """Expected player-zero net chips, exactly enumerating all deals/paths."""

    def walk(cards, history):
        value = terminal(cards, history)
        if value is not None:
            return value
        player = len(history) % 2
        strategy = policy[f"{cards[player]}:{history}"]
        return sum(strategy[a] * walk(cards, history + action) for a, action in enumerate("pb"))

    return sum(walk(cards, "") for cards in DEALS) / len(DEALS)


def best_response(policy: dict[str, list[float]], player: int) -> float:
    """Exact information-set-consistent BR via all 64 pure policies.

    Maximisation happens across whole information sets, never separately for
    hidden opponent cards. Return utility for the responding player.
    """
    if player not in (0, 1):
        raise ValueError("player must be 0 or 1")
    keys = [key for key in KEYS if len(key.split(":")[1]) % 2 == player]
    values = []
    for choices in itertools.product(range(2), repeat=len(keys)):
        candidate = dict(policy)
        candidate.update(
            {key: [float(action == 0), float(action == 1)] for key, action in zip(keys, choices)}
        )
        values.append(evaluate(candidate) * (1 if player == 0 else -1))
    return max(values)


def exploitability(policy: dict[str, list[float]]) -> float:
    """NashConv / 2, in ante chips per hand (two-player zero-sum)."""
    return (best_response(policy, 0) + best_response(policy, 1)) / 2


class KuhnCFR:
    schema_version = 1

    def __init__(self, variant: str = "cfr"):
        if variant not in ("cfr", "cfr+", "dcfr"):
            raise ValueError("variant must be cfr, cfr+, or dcfr")
        self.variant = variant
        self.iterations = 0
        self.regrets = {key: [0.0, 0.0] for key in KEYS}
        self.strategy_sum = {key: [0.0, 0.0] for key in KEYS}

    def current_policy(self):
        policy = {}
        for key, regret in self.regrets.items():
            positive = [max(0.0, r) for r in regret]
            total = sum(positive)
            policy[key] = [r / total for r in positive] if total else [0.5, 0.5]
        return policy

    def average_policy(self):
        return {
            key: [v / sum(values) for v in values] if sum(values) else [0.5, 0.5]
            for key, values in self.strategy_sum.items()
        }

    def train(self, iterations: int):
        if not isinstance(iterations, int) or iterations < 0:
            raise ValueError("iterations must be a nonnegative integer")
        for _ in range(iterations):
            self.iterations += 1
            t = self.iterations
            if self.variant == "dcfr":
                for key in KEYS:
                    self.regrets[key] = [
                        r * ((t - 1) ** 1.5 / ((t - 1) ** 1.5 + 1) if r > 0 else 0.5)
                        for r in self.regrets[key]
                    ]
                    self.strategy_sum[key] = [
                        v * ((t - 1) / t) ** 2 for v in self.strategy_sum[key]
                    ]
            for updating in range(2):
                policy = self.current_policy()
                delta = {key: [0.0, 0.0] for key in KEYS}

                def walk(
                    cards,
                    history,
                    reach,
                    updating=updating,
                    policy=policy,
                    delta=delta,
                    t=t,
                ):
                    value = terminal(cards, history)
                    if value is not None:
                        return value * (1 if updating == 0 else -1)
                    player = len(history) % 2
                    key = f"{cards[player]}:{history}"
                    strategy = policy[key]
                    utilities = []
                    for a, action in enumerate("pb"):
                        next_reach = list(reach)
                        next_reach[player] *= strategy[a]
                        utilities.append(walk(cards, history + action, next_reach))
                    value = sum(p * v for p, v in zip(strategy, utilities))
                    if player == updating:
                        weight = t if self.variant == "cfr+" else 1
                        for a in range(2):
                            delta[key][a] += reach[1 - player] * (utilities[a] - value) / 6
                            self.strategy_sum[key][a] += weight * reach[player] * strategy[a] / 6
                    return value

                for cards in DEALS:
                    walk(cards, "", [1.0, 1.0])
                for key in KEYS:
                    for a in range(2):
                        self.regrets[key][a] += delta[key][a]
                        if self.variant == "cfr+":
                            self.regrets[key][a] = max(0.0, self.regrets[key][a])
        return self

    def report(self):
        policy = self.average_policy()
        return {
            "game": "kuhn",
            "variant": self.variant,
            "iterations": self.iterations,
            "value_player_zero": evaluate(policy),
            "reference_value": -1 / 18,
            "exploitability": exploitability(policy),
            "exploitability_units": "ante chips per hand; NashConv/2",
            "policy": policy,
            "scope": "exact Kuhn only; no Hold'em GTO claim",
        }

    def save(self, path: str | Path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                {
                    "schema_version": self.schema_version,
                    "game": "kuhn",
                    "variant": self.variant,
                    "iterations": self.iterations,
                    "regrets": self.regrets,
                    "strategy_sum": self.strategy_sum,
                },
                sort_keys=True,
                indent=2,
            )
            + "\n"
        )

    @classmethod
    def load(cls, path: str | Path):
        data = json.loads(Path(path).read_text())
        if data.get("schema_version") != cls.schema_version or data.get("game") != "kuhn":
            raise ValueError("unsupported checkpoint")
        solver = cls(data["variant"])
        if type(data.get("iterations")) is not int or data["iterations"] < 0:
            raise ValueError("invalid iteration count")
        solver.iterations = data["iterations"]
        solver.regrets = data["regrets"]
        solver.strategy_sum = data["strategy_sum"]
        if set(solver.regrets) != set(KEYS) or set(solver.strategy_sum) != set(KEYS):
            raise ValueError("invalid information sets")
        for table in (solver.regrets, solver.strategy_sum):
            for values in table.values():
                if (
                    not isinstance(values, list)
                    or len(values) != 2
                    or any(type(v) not in (int, float) or not isfinite(v) for v in values)
                ):
                    raise ValueError("invalid checkpoint values")
        if any(min(values) < 0 for values in solver.strategy_sum.values()):
            raise ValueError("negative strategy weight")
        return solver
