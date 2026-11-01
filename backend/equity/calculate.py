"""Exact river and seeded compatible-joint-range Monte Carlo showdown equity."""

import json
import random
from copy import deepcopy
from functools import lru_cache
from itertools import combinations
from math import log, sqrt
from time import perf_counter

from backend.cards.evaluator import DECK, ENCODED, EVALUATOR, validate_cards
from backend.ranges.weighted import expand


def _calculate(
    hero: list[str],
    board: list[str],
    opponents: int = 1,
    *,
    ranges: list[dict[str, float] | None] | None = None,
    dead: list[str] | None = None,
    samples: int = 1000,
    seed: int = 42,
    deadline_ms: int = 3000,
) -> dict:
    dead = dead or []
    validate_cards(hero + board + dead)
    if len(hero) != 2 or len(board) not in (0, 3, 4, 5):
        raise ValueError("Equity requires two hero cards and 0, 3, 4 or 5 board cards")
    if not 1 <= opponents <= 5 or not 100 <= samples <= 10000:
        raise ValueError("Use 1–5 opponents and 100–10000 samples")
    if ranges is not None and len(ranges) != opponents:
        raise ValueError("Supply exactly one range per eligible opponent")
    blocked = set(hero + board + dead)
    deck = [c for c in DECK if c not in blocked]
    if len(deck) < opponents * 2 + 5 - len(board):
        raise ValueError("Not enough remaining cards")
    rng = random.Random(seed)
    started = perf_counter()
    encoded_hero = [ENCODED[c] for c in hero]

    def share(holes, runout):
        eb = [ENCODED[c] for c in board + runout]
        ours = EVALUATOR.evaluate(eb, encoded_hero)
        ranks = [EVALUATOR.evaluate(eb, [ENCODED[c] for c in hole]) for hole in holes]
        best = min([ours, *ranks])
        return 1 / (1 + ranks.count(best)) if ours == best else 0.0

    pools = [expand(w, blocked) if w is not None else None for w in (ranges or [None] * opponents)]
    if len(board) == 5 and opponents == 1:
        pool = pools[0] or [(p, 1.0) for p in combinations(deck, 2)]
        total = sum(w for _, w in pool)
        value = sum(w * share([p], []) for p, w in pool) / total
        return {
            "equity": value,
            "standard_error": 0.0,
            "confidence_interval": [value, value],
            "confidence_half_width": 0.0,
            "confidence_method": "Exact conditional range enumeration; no sampling error",
            "samples": len(pool),
            "method": "exact river enumeration",
            "seed": seed,
            "converged": True,
            "elapsed_ms": (perf_counter() - started) * 1000,
        }
    # Rejection of WHOLE independent joint assignments preserves product weights.
    # Sequential renormalisation would bias earlier opponents' marginal ranges.
    choices = [(list(zip(*pool)) if pool else None) for pool in pools]
    values: list[float] = []
    attempts = 0
    while len(values) < samples:
        attempts += 1
        if attempts > max(10000, samples * 100):
            raise ValueError(
                "Opponent ranges have no sufficiently probable compatible joint assignment"
            )
        if attempts % 32 == 0 and (perf_counter() - started) * 1000 >= deadline_ms:
            if len(values) < 100:
                raise ValueError("Insufficient compatible samples within calculation budget")
            break
        if all(c is None for c in choices):
            drawn = rng.sample(deck, opponents * 2 + 5 - len(board))
            holes = [drawn[i * 2 : i * 2 + 2] for i in range(opponents)]
            runout = drawn[opponents * 2 :]
        else:
            holes = []
            for choice in choices:
                holes.append(
                    list(rng.choices(choice[0], weights=choice[1], k=1)[0])
                    if choice
                    else rng.sample(deck, 2)
                )
            flat = [c for pair in holes for c in pair]
            if len(set(flat)) != len(flat):
                continue
            runout = rng.sample([c for c in deck if c not in flat], 5 - len(board))
        values.append(share(holes, runout))
    n = len(values)
    mean = sum(values) / n
    variance = sum((v - mean) ** 2 for v in values) / max(1, n - 1)
    half_width = sqrt(log(40 if n == samples else 40 * n * (n + 1)) / (2 * n))
    return {
        "equity": mean,
        "confidence_interval": [max(0, mean - half_width), min(1, mean + half_width)],
        "confidence_half_width": half_width,
        "confidence_method": "95% Hoeffding bound"
        if n == samples
        else "95% time-uniform Hoeffding bound",
        "standard_error": sqrt(variance / n),
        "samples": n,
        "method": "compatible joint-range Monte Carlo",
        "seed": seed,
        "converged": n == samples,
        "elapsed_ms": (perf_counter() - started) * 1000,
        "assumptions": [
            "Product-weight opponent prior conditioned on disjoint hands",
            "Showdown equity excludes future betting and equity realisation",
        ],
    }


@lru_cache(maxsize=128)
def _cached(hero, board, opponents, ranges_json, dead, samples, seed, deadline_ms):
    return _calculate(
        list(hero),
        list(board),
        opponents,
        ranges=json.loads(ranges_json),
        dead=list(dead),
        samples=samples,
        seed=seed,
        deadline_ms=deadline_ms,
    )


def calculate(
    hero: list[str],
    board: list[str],
    opponents: int = 1,
    *,
    ranges: list[dict[str, float] | None] | None = None,
    dead: list[str] | None = None,
    samples: int = 1000,
    seed: int = 42,
    deadline_ms: int = 3000,
) -> dict:
    """Bounded memoization keyed by every mathematical input; return an isolated result."""
    started = perf_counter()
    result = deepcopy(
        _cached(
            tuple(hero),
            tuple(board),
            opponents,
            json.dumps(ranges, sort_keys=True, allow_nan=False),
            tuple(dead or []),
            samples,
            seed,
            deadline_ms,
        )
    )
    result["elapsed_ms"] = (perf_counter() - started) * 1000
    return result
