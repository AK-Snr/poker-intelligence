"""Exact public-board range comparisons and future-payoff sensitivity arithmetic."""

from itertools import combinations
from math import isfinite

import numpy as np

from backend.cards.evaluator import DECK, ENCODED, EVALUATOR, validate_cards
from backend.ranges.weighted import expand


def _pool(weights, blocked):
    return (
        expand(weights, blocked)
        if weights is not None
        else [(pair, 1.0) for pair in combinations([c for c in DECK if c not in blocked], 2)]
    )


def range_comparison(board, hero_range=None, opponent_range=None, dead=()):
    """Exact current made-hand share under product priors conditioned on disjoint cards.

    These public ranges are blocked by public/dead cards, never by the actual hero
    hand. This is a range-strength diagnostic, not future-street equity or policy.
    """
    validate_cards(list(board) + list(dead))
    if len(board) not in (3, 4, 5):
        raise ValueError("Range comparison requires a flop, turn or river")
    blocked = set(board) | set(dead)
    pools = [_pool(weights, blocked) for weights in (hero_range, opponent_range)]
    eb = [ENCODED[c] for c in board]
    ranks = [
        np.array([EVALUATOR.evaluate(eb, [ENCODED[c] for c in pair]) for pair, _ in pool])
        for pool in pools
    ]
    # Bit masks keep pairwise compatibility exact without sampling or order bias.
    masks = [
        np.array([sum(1 << DECK.index(c) for c in pair) for pair, _ in pool], dtype=np.uint64)
        for pool in pools
    ]
    joint = np.outer(*[np.array([w for _, w in pool], dtype=float) for pool in pools])
    joint *= (masks[0][:, None] & masks[1][None, :]) == 0
    mass = float(joint.sum())
    if mass <= 0:
        raise ValueError("Public ranges have no compatible joint holdings")
    joint /= mass
    r0, r1 = ranks[0][:, None], ranks[1][None, :]
    share = float((joint * ((r0 < r1) + 0.5 * (r0 == r1))).sum())
    # Absolute nuts means the strongest attainable made hand on this public board.
    nuts = min(
        EVALUATOR.evaluate(eb, [ENCODED[c] for c in pair])
        for pair in combinations([c for c in DECK if c not in blocked], 2)
    )
    nut0 = float(joint.sum(axis=1)[ranks[0] == nuts].sum())
    nut1 = float(joint.sum(axis=0)[ranks[1] == nuts].sum())
    return {
        "method": "exact compatible public-range made-hand enumeration",
        "hero_made_hand_share": share,
        "opponent_made_hand_share": 1 - share,
        "range_advantage": 2 * share - 1,
        "hero_nut_mass": nut0,
        "opponent_nut_mass": nut1,
        "nut_advantage": nut0 - nut1,
        "compatible_joint_holdings": int(np.count_nonzero(joint)),
        "scope": "Current made hands; excludes future cards, betting and equity realisation",
    }


def draw_outcomes(hero, board, dead=()):
    """Exact category frequencies over all remaining board runouts, flop/turn only.

    Conditioned only on known cards. Unknown opponent-range card removal is not
    modelled here; equity calculations separately handle compatible joint hands.
    """
    validate_cards(list(hero) + list(board) + list(dead))
    if len(hero) != 2 or len(board) not in (3, 4, 5):
        raise ValueError("Draw report requires two hole cards and flop/turn/river")
    remaining = [c for c in DECK if c not in set(hero) | set(board) | set(dead)]
    if len(remaining) < 5 - len(board):
        raise ValueError("Not enough remaining cards for a complete runout")
    eb, eh = [ENCODED[c] for c in board], [ENCODED[c] for c in hero]
    current_rank = EVALUATOR.evaluate(eb, eh)
    current_class = EVALUATOR.get_rank_class(current_rank)
    categories: dict[str, int] = {}
    total = 0
    improved = 0
    for runout in combinations(remaining, 5 - len(board)):
        result = EVALUATOR.evaluate(eb + [ENCODED[c] for c in runout], eh)
        cls = EVALUATOR.get_rank_class(result)
        label = EVALUATOR.class_to_string(cls)
        categories[label] = categories.get(label, 0) + 1
        improved += cls < current_class
        total += 1
    next_cards: dict[str, list[str]] = {}
    if len(board) < 5:
        for card in remaining:
            cls = EVALUATOR.get_rank_class(EVALUATOR.evaluate(eb + [ENCODED[card]], eh))
            if cls < current_class:
                next_cards.setdefault(EVALUATOR.class_to_string(cls), []).append(card)
    return {
        "method": "exact remaining-board enumeration",
        "runouts": total,
        "current_category": EVALUATOR.class_to_string(current_class),
        "river_category_probability": {k: v / total for k, v in categories.items()},
        "category_improvement_probability": improved / total,
        "next_card_category_improvement": next_cards,
        "scope": "Hand-category improvement is not a clean winning out; opponent ranges excluded",
    }


def payoff_sensitivity(
    equity, eligible_pot, call, *, future_win=0.0, future_loss=0.0, realisation=1.0
):
    """Scenario EV from this decision, with explicit conditional future net transfers.

    eligible_pot includes this call. future_win/loss are conditional on win/loss;
    realisation scales showdown share as a sensitivity assumption, never an estimate.
    """
    values = (equity, eligible_pot, call, future_win, future_loss, realisation)
    if any(type(v) not in (float, int) or not isfinite(v) for v in values):
        raise ValueError("Payoff inputs must be finite numbers")
    if not 0 <= equity <= 1 or not 0 <= realisation <= 1 or min(values[1:5]) < 0:
        raise ValueError("Invalid payoff scenario bounds")
    if call > eligible_pot:
        raise ValueError("Call exceeds eligible pot")
    realised = equity * realisation
    ev = realised * (eligible_pot + future_win) - call - (1 - realised) * future_loss
    required = (
        (call + future_loss) / (eligible_pot + future_win + future_loss)
        if (eligible_pot + future_win + future_loss)
        else 0.0
    )
    extra = (
        max(0.0, (call + (1 - realised) * future_loss) / realised - eligible_pot)
        if realised
        else None
    )
    return {
        "scenario_ev": ev,
        "break_even_realised_share": required,
        "assumed_realised_share": realised,
        "future_win_needed_to_break_even": extra,
        "assumptions": {
            "future_win": future_win,
            "future_loss": future_loss,
            "realisation": realisation,
        },
        "scope": "Sensitivity arithmetic; future payments and realisation are assumptions",
    }
