"""Uncertainty-aware, worst-case-constrained adaptation on exact Kuhn only.

The data contract accepts observed (private-card, public-history, action) labels.
It must never be populated with guessed hidden cards from real observed hands.
Holdout results and worst-case guarantees do not transfer to Hold'em.
"""

from itertools import product
from math import isfinite

from scipy.stats import beta

from backend.solvers.kuhn import KEYS, best_response, evaluate, exploitability


def validate_policy(policy):
    if set(policy) != set(KEYS):
        raise ValueError("Complete Kuhn policy required")
    for probabilities in policy.values():
        if (
            len(probabilities) != 2
            or any(not isfinite(p) or p < 0 for p in probabilities)
            or abs(sum(probabilities) - 1) > 1e-10
        ):
            raise ValueError("Invalid strategy probabilities")


class BayesianOpponent:
    def __init__(self, prior=1.0):
        if not isfinite(prior) or prior <= 0:
            raise ValueError("Positive finite prior required")
        self.prior = prior
        self.counts = {key: [0, 0] for key in KEYS}

    def observe(self, key, action):
        if key not in self.counts or type(action) is not int or action not in (0, 1):
            raise ValueError("Require an observed Kuhn information set and binary action")
        self.counts[key][action] += 1

    def policy(self):
        return {
            key: [(n + self.prior) / (sum(counts) + 2 * self.prior) for n in counts]
            for key, counts in self.counts.items()
        }

    def uncertainty(self):
        return {
            key: {
                "observations": sum(counts),
                "bet_probability_95": [
                    float(beta.ppf(q, counts[1] + self.prior, counts[0] + self.prior))
                    for q in (0.025, 0.975)
                ],
            }
            for key, counts in self.counts.items()
        }


def constrained_response(baseline, opponent, player=0, max_worst_case_loss=0.05, grid=20):
    """Enumerate exact pure BR, then certify realization-equivalent mixtures by exact BR.

    Mixture probabilities use own sequence reach, preserving mixed-plan equivalence.
    Each candidate also receives an independent exact worst-case check.
    """
    validate_policy(baseline)
    validate_policy(opponent)
    if player not in (0, 1) or type(player) is not int:
        raise ValueError("Kuhn player must be zero or one")
    if (
        not isfinite(max_worst_case_loss)
        or max_worst_case_loss < 0
        or type(grid) is not int
        or not 1 <= grid <= 100
    ):
        raise ValueError("Bound loss and use integer grid 1..100")
    keys = [key for key in KEYS if len(key.split(":")[1]) % 2 == player]
    sign = 1 if player == 0 else -1
    response = baseline.copy()
    highest = -float("inf")
    for choices in product((0, 1), repeat=len(keys)):
        candidate = opponent.copy()
        candidate.update({key: [float(a == 0), float(a == 1)] for key, a in zip(keys, choices)})
        value = sign * evaluate(candidate)
        if value > highest:
            highest, response = value, candidate
    floor = -best_response(baseline, 1 - player) - max_worst_case_loss

    def expected(candidate):
        profile = opponent.copy()
        profile.update({key: candidate[key] for key in keys})
        return sign * evaluate(profile)

    selected, selected_mix = baseline.copy(), 0.0
    selected_value = expected(baseline)
    for step in range(1, grid + 1):
        mix = step / grid
        candidate = baseline.copy()
        for key in keys:
            card, history = key.split(":")

            def own_reach(policy, history=history, card=card):
                reach = 1.0
                for position, action in enumerate(history):
                    if position % 2 == player:
                        reach *= policy[f"{card}:{history[:position]}"]["pb".index(action)]
                return reach

            base_weight = (1 - mix) * own_reach(baseline)
            response_weight = mix * own_reach(response)
            denominator = base_weight + response_weight
            candidate[key] = [
                (base_weight * baseline[key][a] + response_weight * response[key][a]) / denominator
                if denominator
                else baseline[key][a]
                for a in (0, 1)
            ]
        if -best_response(candidate, 1 - player) + 1e-12 < floor:
            continue
        value = expected(candidate)
        if value > selected_value:
            selected, selected_mix, selected_value = candidate, mix, value
    return {
        "policy": selected,
        "mix": selected_mix,
        "posterior_expected_value": selected_value,
        "worst_case_value": -best_response(selected, 1 - player),
        "baseline_worst_case_value": -best_response(baseline, 1 - player),
        "max_worst_case_loss": max_worst_case_loss,
        "exploitability": exploitability(selected),
        "scope": "Exact Kuhn guarantee for selected player only; Hold'em adaptation unvalidated",
    }
