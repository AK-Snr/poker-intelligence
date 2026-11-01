"""Prize-equity diagnostics and an explicitly approximate heads-up ICM call policy."""

import random
from itertools import pairwise
from math import isfinite, log, sqrt

from backend.equity.calculate import calculate
from backend.strategy.tournament import icm_equity


def prize_equities(stacks: dict[str, int], payouts: list[int], *, seed=42, samples=256) -> dict:
    """Exact ICM up to nine live stacks; bounded seeded finish sampling above nine.

    Zero stacks in hypothetical outcomes tie for the remaining bottom places.
    Actual tournament finish ranking/awards are settled separately by the session.
    """
    if (
        not stacks
        or any(type(v) is not int or v < 0 for v in stacks.values())
        or not any(stacks.values())
    ):
        raise ValueError("ICM requires nonnegative chips and a live player")
    if (
        len(payouts) > len(stacks)
        or any(type(p) is not int or p < 0 for p in payouts)
        or any(a < b for a, b in pairwise(payouts))
    ):
        raise ValueError("ICM payouts must be descending nonnegative integer units")
    if type(samples) is not int or not 100 <= samples <= 4096:
        raise ValueError("ICM sampling budget must be 100..4096")
    live = [(pid, stack) for pid, stack in stacks.items() if stack > 0]
    dead = [pid for pid, stack in stacks.items() if stack == 0]
    awards = (list(payouts) + [0] * len(stacks))[: len(stacks)]
    values = {pid: 0.0 for pid in stacks}
    if len(live) <= 9:
        for (pid, _), equity in zip(
            live, icm_equity([s for _, s in live], [float(p) for p in awards[: len(live)]])
        ):
            values[pid] = equity
        method = "exact independent chip model"
    else:
        rng = random.Random(seed)
        # Exponential races generate size-biased finish orders without rejection.
        for _ in range(samples):
            order = sorted(live, key=lambda p: rng.expovariate(p[1]))
            for rank, (pid, _) in enumerate(order):
                values[pid] += awards[rank] / samples
        method = "seeded Monte Carlo independent chip model"
    if dead:
        share = sum(awards[len(live) :]) / len(dead)
        values.update({pid: share for pid in dead})
    half_width = max(awards, default=0) * sqrt(log(40) / (2 * samples)) if len(live) > 9 else 0.0
    return {
        "equities": values,
        "confidence_half_width": half_width,
        "confidence_intervals": {
            pid: [
                max(0.0, value - half_width),
                min(float(max(awards, default=0)), value + half_width),
            ]
            if pid not in dead
            else [value, value]
            for pid, value in values.items()
        },
        "sampling_uncertainty": "95% per-player Hoeffding bound; excludes ICM model uncertainty"
        if len(live) > 9
        else "Exact model computation; excludes ICM model uncertainty",
        "method": method,
        "samples": samples if len(live) > 9 else None,
        "approximate_model": True,
        "assumptions": "ICM assumes stack-proportional finishes; no skill, position or future blind model.",
    }


def call_objective(
    fold_value: float,
    win_value: float,
    lose_value: float,
    equity: float,
    call: int,
    eligible_pot: int,
) -> dict:
    """Compare prize outcomes directly; cash EV never selects the action."""
    if (
        not all(isfinite(v) for v in (fold_value, win_value, lose_value, equity))
        or not 0 <= equity <= 1
        or type(call) is not int
        or type(eligible_pot) is not int
        or not 0 <= call <= eligible_pot
    ):
        raise ValueError("Invalid tournament call objective inputs")
    spread = win_value - lose_value
    threshold = (
        (fold_value - lose_value) / spread
        if spread > 0
        else (0.0 if fold_value <= lose_value else 1.0)
    )
    threshold = max(0.0, min(1.0, threshold))
    chip_odds = call / eligible_pot if eligible_pot else 0.0
    expected = equity * win_value + (1 - equity) * lose_value
    return {
        "action": "check_call" if expected >= fold_value else "fold",
        "fold_prize_equity": fold_value,
        "call_prize_equity": expected,
        "call_prize_delta": expected - fold_value,
        "required_equity": threshold,
        "chip_pot_odds": chip_odds,
        "risk_premium": threshold - chip_odds,
        "bubble_factor": (fold_value - lose_value) / (win_value - fold_value)
        if win_value > fold_value
        else None,
        "chip_ev_diagnostic": equity * eligible_pot - call,
    }


def choose_icm_action(
    view: dict,
    global_stacks: dict[str, int],
    payouts: list[int],
    *,
    seed: int,
    samples: int = 100,
    icm_samples: int = 256,
) -> dict:
    """Supported objective: heads-up contested call versus fold, no raise search.

    Other tournament players, including other tables, remain in the ICM field.
    Ties are collapsed into binary showdown share; future betting and response
    ranges are absent. Hence these are approximate decisions, never optimal.
    """
    actor = view["actor"]
    if actor is None or view["hero"] != actor:
        raise ValueError("Tournament decision requires an actor-only observation")
    if set(view["known_cards"]) != {str(actor)}:
        raise ValueError("Opponent hidden cards must not enter tournament decisions")
    opponents = [i for i, p in enumerate(view["players"]) if p["active"] and i != actor]
    base = {
        "model": "approximate-tournament-icm-call-v1",
        "approximate": True,
        "objective": "expected tournament prize units, not cash chip EV",
        "assumptions": [
            "Uniform unknown opponent cards; no hidden-card access.",
            "Binary showdown-share approximation ignores tie-outcome ICM curvature.",
            "No future betting, opponent response or equilibrium search.",
        ],
    }
    if len(opponents) != 1 or not view["legal"]["fold"] or not view["legal"]["call_amount"]:
        return {
            **base,
            "action": "check_call",
            "amount": None,
            "supported_objective": False,
            "fallback": "conservative check/call outside heads-up contested calls",
        }
    opponent = opponents[0]
    players = view["players"]
    pid, oid = players[actor]["id"], players[opponent]["id"]
    stacks = dict(global_stacks)
    for p in players:
        stacks[p["id"]] = p["stack"]
    pot, call = view["pot"], view["legal"]["call_amount"]
    folded = dict(stacks)
    folded[oid] += pot
    contributions = [
        p["stack"] - current["stack"] for p, current in zip(view["config"]["players"], players)
    ]
    contributions[actor] += call
    eligible = sum(min(contributions[actor], c) for c in contributions)
    won, lost = dict(stacks), dict(stacks)
    won[pid] -= call
    lost[pid] -= call
    won[pid] += eligible
    won[oid] += pot + call - eligible
    lost[oid] += pot + call

    def value(outcome):
        return prize_equities(outcome, payouts, seed=seed, samples=icm_samples)["equities"][pid]

    eq = calculate(view["hero_cards"], view["board"], 1, seed=seed, samples=samples)
    objective = call_objective(value(folded), value(won), value(lost), eq["equity"], call, eligible)
    return {
        **base,
        **objective,
        "amount": None,
        "supported_objective": True,
        "showdown_equity": eq["equity"],
        "equity_samples": eq["samples"],
        "equity_standard_error": eq["standard_error"],
    }
