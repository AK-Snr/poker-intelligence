"""ReBeL-inspired recursive public-belief learning/search on Kuhn only.

Unlike fixed-policy belief evaluation, search changes both players' strategies.
The value network predicts PRIVATE conditional continuation values for each
player/card, not a single scalar leaf utility. Self-play search supplies new
beliefs; full subgame CFR supplies supervised targets. Finite training, neural
leaf error and exploration have no safe-resolving/full ReBeL guarantee.
Reference: Brown et al. 2020, https://arxiv.org/abs/2007.13544 .
"""

import json
from pathlib import Path

import numpy as np

from backend.neural.belief_search import PublicBelief
from backend.neural.deep_cfr import MLP
from backend.solvers.kuhn import DEALS, HISTORIES, KEYS, terminal


def features(state):
    if state.history not in HISTORIES:
        raise ValueError("Neural continuation requires a nonterminal public belief")
    return np.concatenate((np.array(state.joint), np.eye(4)[HISTORIES.index(state.history)]))


def conditional_values(state, policy):
    """Exact policy evaluation per PRIVATE card; zero-probability cards return zero."""

    def walk(cards, history):
        value = terminal(cards, history)
        if value is not None:
            return value
        actor = len(history) % 2
        return sum(
            policy[f"{cards[actor]}:{history}"][a] * walk(cards, history + action)
            for a, action in enumerate("pb")
        )

    values = np.zeros((2, 3))
    for player in (0, 1):
        marginal = state.marginal(player)
        for cards, probability in zip(DEALS, state.joint):
            card = cards[player]
            if probability and marginal[card]:
                values[player, card] += (
                    probability
                    * walk(cards, state.history)
                    * (1 if player == 0 else -1)
                    / marginal[card]
                )
    return values


class CounterfactualNetwork:
    def __init__(self, seed=17):
        self.network = MLP(inputs=10, outputs=6, hidden=48, seed=seed)

    def predict(self, state):
        values = np.clip(self.network.predict(features(state)[None, :])[0].reshape(2, 3), -2, 2)
        marginals = np.array([state.marginal(p) for p in (0, 1)])
        # Zero-sum projection is on expected private values, not individual cards.
        values -= float((values * marginals).sum()) / 2
        values *= min(1.0, 2 / max(2.0, float(np.abs(values).max())))
        return values

    def save(self, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "game": "kuhn-recursive-belief",
                    "network": self.network.state(),
                },
                allow_nan=False,
            )
        )

    @classmethod
    def load(cls, path):
        state = json.loads(Path(path).read_text())
        if state.get("schema_version") != 1 or state.get("game") != "kuhn-recursive-belief":
            raise ValueError("Unsupported recursive-belief checkpoint")
        result = cls()
        result.network = MLP.from_state(state["network"])
        if (
            result.network.weights[0].shape[0] != 10
            or result.network.weights[-1].shape[1] != 6
            or result.network.probabilities
        ):
            raise ValueError("Invalid recursive value architecture")
        return result


def solve(state, iterations=200, model=None, depth=3):
    """Chance-enumerated subgame CFR+ with policy-dependent Bayesian neural leaves.

    Neural-cutoff search keeps 0.1% exploration to define all reachable Bayesian
    posteriors. This is a disclosed constrained approximation, not safe solving.
    """
    if (
        state.history not in HISTORIES
        or type(iterations) is not int
        or not 1 <= iterations <= 10000
        or type(depth) is not int
        or not 1 <= depth <= 3
    ):
        raise ValueError("Use nonterminal Kuhn root, iterations1..10000 and depth1..3")
    regrets = {k: np.zeros(2) for k in KEYS}
    sums = {k: np.zeros(2) for k in KEYS}
    for iteration in range(1, iterations + 1):
        for updating in (0, 1):
            policy = {k: (v / v.sum() if v.sum() else np.full(2, 0.5)) for k, v in regrets.items()}
            if model is not None:
                policy = {k: 0.998 * v + 0.001 for k, v in policy.items()}
            leaves: dict[str, np.ndarray] = {}

            def build(pbs, level, leaves=leaves, policy=policy):
                if terminal(DEALS[0], pbs.history) is not None:
                    return
                if model is not None and level >= depth:
                    leaves[pbs.history] = model.predict(pbs)
                    return
                for action in "pb":
                    _, child = pbs.transition(action, policy)
                    if child is not None:
                        build(child, level + 1)

            build(state, 0)
            delta = {k: np.zeros(2) for k in KEYS}

            def walk(
                cards,
                history,
                reach,
                chance,
                updating=updating,
                leaves=leaves,
                policy=policy,
                delta=delta,
                iteration=iteration,
            ):
                value = terminal(cards, history)
                if value is not None:
                    return value * (1 if updating == 0 else -1)
                if history in leaves:
                    return float(leaves[history][updating, cards[updating]])
                actor = len(history) % 2
                key = f"{cards[actor]}:{history}"
                strategy = policy[key]
                values = []
                for a, action in enumerate("pb"):
                    r = list(reach)
                    r[actor] *= float(strategy[a])
                    values.append(walk(cards, history + action, r, chance))
                expected = float(np.dot(strategy, values))
                if actor == updating:
                    delta[key] += chance * reach[1 - actor] * (np.array(values) - expected)
                    sums[key] += iteration * chance * reach[actor] * strategy
                return expected

            for cards, probability in zip(DEALS, state.joint):
                if probability:
                    walk(cards, state.history, [1.0, 1.0], probability)
            regrets = {k: np.maximum(0, v + delta[k]) for k, v in regrets.items()}
    return {k: (v / v.sum()).tolist() if v.sum() else [0.5, 0.5] for k, v in sums.items()}


def train_recursive(
    *, rounds=3, episodes=20, search_iterations=60, target_iterations=200, epochs=200, seed=17
):
    if (
        any(
            type(n) is not int or n < 1
            for n in (rounds, episodes, search_iterations, target_iterations, epochs)
        )
        or rounds > 20
        or episodes > 500
        or epochs > 2000
    ):
        raise ValueError("Bound recursive training rounds1..20/episodes1..500/epochs1..2000")
    rng = np.random.default_rng(seed)
    model = CounterfactualNetwork(seed)
    x = []
    y = []
    losses = []
    for _ in range(rounds):
        for _ in range(episodes):
            # Independent positive root priors conditioned on physical card removal.
            prior = rng.dirichlet(np.ones(6) * 2)
            state = PublicBelief("", tuple(prior))
            while state.history in HISTORIES:
                teacher = solve(state, target_iterations)
                x.append(features(state))
                y.append(conditional_values(state, teacher).reshape(-1))
                search = solve(state, search_iterations, model, depth=1)
                # Positive exploration belongs to self-play behavior, not hidden cards.
                search = {k: [0.998 * p + 0.001 for p in ps] for k, ps in search.items()}
                options = [state.transition(a, search) for a in "pb"]
                chosen = int(rng.choice(2, p=[p for p, _ in options]))
                state = options[chosen][1]
        model.network.fit(np.array(x), np.array(y), epochs=epochs)
        losses.append(float(np.mean((model.network.predict(np.array(x)) - np.array(y)) ** 2)))
    return model, {
        "game": "kuhn",
        "algorithm": "recursive-public-belief-learning-and-CFR-search",
        "training_examples": len(x),
        "rounds": rounds,
        "seed": seed,
        "training_mse": losses,
        "full_rebel_replication": False,
        "full_game_gto": False,
        "scope": "Kuhn ReBeL-inspired research; neural errors and finite search are not safe-resolving certified",
    }


def subgame_report(state, policy):
    """Independent exhaustive pure best responses over complete information sets."""
    from itertools import product

    responses = []
    for player in (0, 1):
        keys = [
            k
            for k in KEYS
            if k.split(":")[1].startswith(state.history) and len(k.split(":")[1]) % 2 == player
        ]
        best = -float("inf")
        for choices in product((0, 1), repeat=len(keys)):
            candidate = dict(policy)
            candidate.update({k: [float(a == 0), float(a == 1)] for k, a in zip(keys, choices)})
            cfv = conditional_values(state, candidate)
            best = max(best, float(np.dot(state.marginal(player), cfv[player])))
        responses.append(best)
    values = conditional_values(state, policy)
    return {
        "value_player_zero": float(np.dot(state.marginal(0), values[0])),
        "exploitability": sum(responses) / 2,
        "best_responses": responses,
        "scope": "Exact Kuhn subgame best response; not Hold’em",
    }


def recursive_policy(state, model, iterations=200, depth=1):
    """Compose the actual re-solving execution policy, including descendants.

    A depth-limited solve returns only its searched prefix. Treating its unused
    cutoff entries as uniform continuation evaluates a different policy. Here
    every reached public belief is re-solved and its root actions are retained.
    Public 0.1% exploration matches self-play's posterior-support convention.
    """
    policy = {key: [0.5, 0.5] for key in KEYS}

    def visit(pbs):
        if pbs.history not in HISTORIES:
            return
        local = solve(pbs, iterations, model, depth)
        for card in range(3):
            key = f"{card}:{pbs.history}"
            policy[key] = [0.998 * p + 0.001 for p in local[key]]
        for action in "pb":
            _, child = pbs.transition(action, policy)
            if child is not None:
                visit(child)

    visit(state)
    return policy
