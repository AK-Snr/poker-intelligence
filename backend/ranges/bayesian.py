"""Exact heads-up joint Bayesian range updates with explicit action likelihoods.

Likelihoods must come from a declared model or observed calibration data. This
class does not invent them from action names or treat heuristic weights as
calibrated evidence. Public posterior is separate from private conditioning.
"""

from itertools import combinations

import numpy as np

from backend.cards.evaluator import DECK, validate_cards
from backend.ranges.weighted import expand


class JointRangeBelief:
    def __init__(self, ranges, public=()):
        validate_cards(list(public))
        if len(ranges) != 2:
            raise ValueError("Joint belief requires two public ranges")
        self.public = tuple(public)
        deck = [c for c in DECK if c not in set(public)]
        pools = [
            expand(r, set(public)) if r is not None else [(p, 1.0) for p in combinations(deck, 2)]
            for r in ranges
        ]
        self.hands = [tuple((min(p), max(p)) for p, _ in pool) for pool in pools]
        masks = [
            np.array([sum(1 << DECK.index(c) for c in pair) for pair in hands], dtype=np.uint64)
            for hands in self.hands
        ]
        self._joint = np.outer(*[np.array([w for _, w in pool], dtype=float) for pool in pools])
        self._joint *= (masks[0][:, None] & masks[1][None, :]) == 0
        self._normalize()
        self.observations = []

    def _normalize(self):
        mass = float(self._joint.sum())
        if mass <= 0:
            raise ValueError("Evidence has zero probability under the joint belief")
        self._joint /= mass
        return mass

    def marginal(self, player):
        if type(player) is not int or player not in (0, 1):
            raise ValueError("Invalid player")
        weights = self._joint.sum(axis=1 - player)
        return {"".join(hand): float(w) for hand, w in zip(self.hands[player], weights) if w > 0}

    def observe_action(self, player, likelihoods, *, model):
        if (
            type(player) is not int
            or player not in (0, 1)
            or not isinstance(model, str)
            or not model.strip()
        ):
            raise ValueError("Supply actor and declared likelihood model")
        # Missing/zero entries explicitly mean zero action likelihood.
        likelihood = dict(expand(likelihoods, set(self.public)))
        vector = np.array([likelihood.get(hand, 0.0) for hand in self.hands[player]])
        updated = self._joint * (vector[:, None] if player == 0 else vector[None, :])
        probability = float(updated.sum())
        if probability <= 0:
            raise ValueError("Evidence has zero probability under the joint belief")
        self._joint = updated / probability
        self.observations.append({"player": player, "model": model, "probability": probability})
        return probability

    def reveal_public(self, cards):
        validate_cards([*self.public, *cards])
        blocked = set(cards)
        valid = [np.array([not blocked.intersection(h) for h in hands]) for hands in self.hands]
        updated = self._joint * valid[0][:, None] * valid[1][None, :]
        probability = float(updated.sum())
        if probability <= 0:
            raise ValueError("Public cards have zero probability under belief")
        self._joint = updated / probability
        self.public += tuple(cards)
        return probability

    def conditional_opponent(self, player, own_cards):
        validate_cards(list(own_cards))
        if type(player) is not int or player not in (0, 1) or len(own_cards) != 2:
            raise ValueError("Supply player and two private cards")
        own = tuple(sorted(own_cards))
        try:
            index = self.hands[player].index(own)
        except ValueError as exc:
            raise ValueError("Private holding not in public prior") from exc
        values = self._joint[index, :] if player == 0 else self._joint[:, index]
        mass = float(values.sum())
        if mass <= 0:
            raise ValueError("Private holding has zero posterior probability")
        return {
            "".join(h): float(w / mass) for h, w in zip(self.hands[1 - player], values) if w > 0
        }
