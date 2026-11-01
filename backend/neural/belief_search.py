"""Kuhn public-belief neural value + public-action search experiment.

Inspired by ReBeL's public-belief/value/search decomposition:
https://arxiv.org/abs/2007.13544 . This is continuation-policy evaluation search,
not equilibrium re-solving, safe subgame solving, or a full ReBeL replication.
Joint deal beliefs preserve card-removal constraints and Bayesian action updates.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from backend.neural.deep_cfr import MLP
from backend.solvers.kuhn import DEALS, HISTORIES, KEYS, terminal

PUBLIC_HISTORIES = ("", "p", "b", "pb", "pp", "bp", "bb", "pbp", "pbb")
TERMINAL_HISTORIES = ("pp", "bp", "bb", "pbp", "pbb")


def validate_policy(policy):
    if not isinstance(policy, dict) or set(policy) != set(KEYS):
        raise ValueError("complete Kuhn continuation profile required")
    for probabilities in policy.values():
        values = np.asarray(probabilities, dtype=float)
        if (
            values.shape != (2,)
            or not np.isfinite(values).all()
            or (values < 0).any()
            or not np.isclose(values.sum(), 1.0, atol=1e-12, rtol=0)
        ):
            raise ValueError("invalid continuation probabilities")


@dataclass(frozen=True)
class PublicBelief:
    """Public history + posterior over six ordered deals, with no dealt-card input."""

    history: str = ""
    joint: tuple[float, ...] = (1 / 6,) * 6

    def __post_init__(self):
        if self.history not in PUBLIC_HISTORIES:
            raise ValueError("invalid public history")
        values = np.asarray(self.joint, dtype=float)
        if (
            values.shape != (6,)
            or not np.isfinite(values).all()
            or (values < 0).any()
            or not np.isclose(values.sum(), 1.0, atol=1e-12, rtol=0)
        ):
            raise ValueError("joint deal belief must be a probability distribution")
        object.__setattr__(self, "joint", tuple(float(v) for v in values))

    def marginal(self, player):
        if type(player) is not int or player not in (0, 1):
            raise ValueError("player must be zero or one")
        return tuple(
            sum(p for cards, p in zip(DEALS, self.joint) if cards[player] == card)
            for card in range(3)
        )

    def conditional(self, player, own_card):
        """Opponent distribution given one's own card, including card removal."""
        if type(own_card) is not int or not 0 <= own_card < 3:
            raise ValueError("own card must be 0..2")
        denominator = self.marginal(player)[own_card]
        if denominator <= 0:
            raise ValueError("conditioning event has zero probability")
        return tuple(
            sum(
                p
                for cards, p in zip(DEALS, self.joint)
                if cards[player] == own_card and cards[1 - player] == other
            )
            / denominator
            for other in range(3)
        )

    def transition(self, action, policy):
        """Return (public action probability, posterior); zero support is explicit."""
        if self.history in TERMINAL_HISTORIES or action not in ("p", "b"):
            raise ValueError("invalid public action")
        player = len(self.history) % 2
        action_index = "pb".index(action)
        weights = [
            p * policy[f"{cards[player]}:{self.history}"][action_index]
            for cards, p in zip(DEALS, self.joint)
        ]
        probability = sum(weights)
        return probability, PublicBelief(
            self.history + action, tuple(w / probability for w in weights)
        ) if probability > 0 else None

    def observe(self, action, policy):
        validate_policy(policy)
        _, posterior = self.transition(action, policy)
        if posterior is None:
            raise ValueError("observed action has zero probability under this profile")
        return posterior

    def reveal(self, player, card):
        """Bayesian update on an explicitly public terminal card reveal only."""
        if self.history not in TERMINAL_HISTORIES:
            raise ValueError("private cards may only be revealed at terminal states")
        if type(card) is not int or not 0 <= card < 3:
            raise ValueError("revealed card must be 0..2")
        probability = self.marginal(player)[card]
        if probability <= 0:
            raise ValueError("impossible reveal")
        return PublicBelief(
            self.history,
            tuple(
                p / probability if cards[player] == card else 0.0
                for cards, p in zip(DEALS, self.joint)
            ),
        )


def exact_value(state: PublicBelief, policy) -> tuple[float, float]:
    """Exact zero-sum expectation by Bayesian public-action tree expansion."""
    if state.history in TERMINAL_HISTORIES:
        value = 0.0
        for cards, probability in zip(DEALS, state.joint):
            payoff = terminal(cards, state.history)
            assert payoff is not None
            value += probability * payoff
        return value, -value
    value = 0.0
    for action in "pb":
        probability, posterior = state.transition(action, policy)
        if posterior is not None:
            value += probability * exact_value(posterior, policy)[0]
    return value, -value


def belief_features(state, policy):
    """Public joint belief, public history, continuation profile; no actual cards."""
    return np.concatenate(
        (
            np.array(state.joint),
            np.eye(9)[PUBLIC_HISTORIES.index(state.history)],
            np.array([policy[key][1] for key in KEYS]),
        )
    )


class BeliefValueModel:
    schema_version = 1

    def __init__(self, seed=17, hidden=48):
        self.network = MLP(inputs=27, outputs=1, hidden=hidden, seed=seed)

    def predict(self, state, policy):
        if state.history in TERMINAL_HISTORIES:
            return exact_value(state, policy)
        value = float(self.network.predict(belief_features(state, policy)[None, :])[0, 0])
        # Valid Kuhn net utility is bounded by two ante chips.
        value = float(np.clip(value, -2.0, 2.0))
        return value, -value

    def save(self, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                {
                    "schema_version": self.schema_version,
                    "game": "kuhn-public-belief-value",
                    "network": self.network.state(),
                },
                sort_keys=True,
            )
            + "\n"
        )

    @classmethod
    def load(cls, path):
        state = json.loads(Path(path).read_text())
        if (
            state.get("schema_version") != cls.schema_version
            or state.get("game") != "kuhn-public-belief-value"
        ):
            raise ValueError("unsupported belief model checkpoint")
        result = cls()
        result.network = MLP.from_state(state["network"])
        if (
            result.network.weights[0].shape[0] != 27
            or result.network.weights[-1].shape[1] != 1
            or result.network.probabilities
        ):
            raise ValueError("invalid belief model architecture")
        return result


def search_value(state, policy, model, depth=1):
    """Depth-limited public-action expectimax, using neural leaf values.

    Both players' fixed continuation policies determine action probabilities.
    This search improves evaluation depth, not the supplied strategy's strength.
    """
    if type(depth) is not int or not 0 <= depth <= 3:
        raise ValueError("Kuhn search depth must be integer 0..3")
    if state.history in TERMINAL_HISTORIES:
        return exact_value(state, policy)
    if depth == 0:
        return model.predict(state, policy)
    value = 0.0
    for action in "pb":
        probability, posterior = state.transition(action, policy)
        if posterior is not None:
            value += probability * search_value(posterior, policy, model, depth - 1)[0]
    return value, -value


def generate_belief_data(profiles=500, seed=17, blueprint=None, sharp=False):
    """All four nonterminal histories per sampled profile; group by whole profile.

    Initial rank ranges are independent and conditioned on card removal. Public
    actions update their joint distribution using a sampled behavioral profile.
    Train/test groups use disjoint RNG seeds; no profile appears in both splits.
    """
    rng = np.random.default_rng(seed)
    records = []
    for _ in range(profiles):
        if sharp:
            probabilities = rng.beta(0.2, 0.2, len(KEYS))
        else:
            probabilities = rng.uniform(0.05, 0.95, len(KEYS))
            if blueprint is not None:
                mix = rng.uniform(0.0, 0.8)
                probabilities = (
                    mix * np.array([blueprint[k][1] for k in KEYS]) + (1 - mix) * probabilities
                )
        policy = {key: [float(1 - p), float(p)] for key, p in zip(KEYS, probabilities)}
        ranges = rng.dirichlet(np.full(3, 0.2 if sharp else 1.0), size=2)
        joint = np.array([ranges[0, cards[0]] * ranges[1, cards[1]] for cards in DEALS])
        root = PublicBelief(joint=tuple(joint / joint.sum()))
        for history in HISTORIES:
            state = root
            for action in history:
                state = state.observe(action, policy)
            records.append((state, policy, exact_value(state, policy)[0]))
    return records


def run_belief_experiment(blueprint, output, seed=17, profiles=500, epochs=1000):
    training = generate_belief_data(profiles, seed, blueprint)
    heldout = generate_belief_data(max(50, profiles // 4), seed + 1, blueprint)
    shifted = generate_belief_data(max(50, profiles // 4), seed + 2, sharp=True)
    x = np.array([belief_features(state, policy) for state, policy, _ in training])
    y = np.array([[target] for _, _, target in training])
    model = BeliefValueModel(seed)
    model.network.fit(x, y, epochs=epochs, learning_rate=0.005)
    model.save(output)
    restored = BeliefValueModel.load(output)
    if model.predict(heldout[0][0], heldout[0][1]) != restored.predict(
        heldout[0][0], heldout[0][1]
    ):
        raise RuntimeError("belief checkpoint predictions changed")
    metrics = {}
    for label, records in (
        ("training", training),
        ("heldout", heldout),
        ("shifted_sharp_policy", shifted),
    ):
        targets = np.array([target for _, _, target in records])
        metric = {
            "samples": len(records),
            "constant_training_mean_rmse": float(np.sqrt(np.mean((targets - y.mean()) ** 2))),
            "exact_enumeration_rmse": 0.0,
        }
        for depth in range(4):
            estimates = np.array(
                [search_value(state, policy, restored, depth)[0] for state, policy, _ in records]
            )
            metric[f"depth_{depth}_rmse"] = float(np.sqrt(np.mean((estimates - targets) ** 2)))
            metric[f"depth_{depth}_maximum_absolute_error"] = float(
                np.max(np.abs(estimates - targets))
            )
        metrics[label] = metric
    return {
        "game": "kuhn",
        "status": "experimental",
        "scope": "public-belief continuation-policy evaluation with neural leaf expectimax; ReBeL-inspired component, not full ReBeL",
        "seed": seed,
        "architecture": [27, 48, 48, 1],
        "training_profiles": profiles,
        "epochs": epochs,
        "split": "whole continuation profiles and priors held out using separate seeds; all four histories stay within their profile split",
        "metrics": metrics,
        "checkpoint_roundtrip": True,
        "zero_sum": "player-one value is exactly negative player-zero value",
        "policy_promotion": False,
        "limitations": "Search evaluates a fixed continuation policy; no equilibrium re-solving, safe exploitation, counterfactual value vector network or full ReBeL implementation. Synthetic Kuhn beliefs only.",
        "reference": "https://arxiv.org/abs/2007.13544",
    }
