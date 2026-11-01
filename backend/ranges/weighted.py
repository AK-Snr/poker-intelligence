"""Blocker-aware weighted concrete combinations and 169-cell range expansion."""

from itertools import combinations
from math import isfinite

from backend.cards.evaluator import DECK, RANKS, SUITS, validate_cards


def hand_class(cards: tuple[str, str]) -> str:
    a, b = sorted(cards, key=lambda c: RANKS.index(c[0]), reverse=True)
    if a[0] == b[0]:
        return a[0] + b[0]
    return a[0] + b[0] + ("s" if a[1] == b[1] else "o")


_CLASS_COMBOS: dict[str, list[tuple[str, str]]] = {}
for _pair in combinations(DECK, 2):
    _CLASS_COMBOS.setdefault(hand_class(_pair), []).append(_pair)


def expand(weights: dict[str, float], blockers: set[str]) -> list[tuple[tuple[str, str], float]]:
    if len(weights) > 1326:
        raise ValueError("Range has too many entries")
    concrete: dict[tuple[str, str], float] = {}
    for key, weight in weights.items():
        if not isfinite(weight) or not 0 <= weight <= 1:
            raise ValueError("Range weights must be finite between 0 and 1")
        if len(key) == 4 and key[0] in RANKS and key[1] in SUITS:
            pair = (key[:2], key[2:])
            validate_cards(pair)
            hands = [pair]
        else:
            valid = (len(key) == 2 and key[0] in RANKS and key[1] == key[0]) or (
                len(key) == 3
                and key[0] in RANKS
                and key[1] in RANKS
                and RANKS.index(key[0]) > RANKS.index(key[1])
                and key[2] in "so"
            )
            if not valid:
                raise ValueError(f"Invalid range key: {key}")
            hands = _CLASS_COMBOS[key]
        for pair in hands:
            ordered = sorted(pair)
            canonical = (ordered[0], ordered[1])
            if canonical in concrete:
                raise ValueError("Overlapping concrete and class range entries")
            if weight > 0 and not blockers.intersection(pair):
                concrete[canonical] = weight
    if not concrete:
        raise ValueError("Range contains no compatible hands after blockers")
    return list(concrete.items())


def preset(name: str = "unknown") -> dict[str, float]:
    """Transparent heuristic priors; not equilibrium preflop charts."""
    result = {}
    for pair in combinations(DECK, 2):
        key = hand_class(pair)
        a, b = RANKS.index(key[0]) + 2, RANKS.index(key[1]) + 2
        strength = (a + b) / 28 + (0.35 if a == b else 0) + (0.08 if key.endswith("s") else 0)
        threshold = {"tight": 0.85, "loose": 0.45, "passive": 0.55, "aggressive": 0.65}.get(name, 0)
        result[key] = 1.0 if strength >= threshold else 0.05
    return result


def condition(weights: dict[str, float], action: str) -> dict[str, float]:
    """Likelihood update with disclosed heuristic likelihood; preserve uncertainty."""
    out = {}
    for key, weight in weights.items():
        strength = (RANKS.index(key[0]) + RANKS.index(key[1]) + 4) / 28
        strength += 0.3 if key[0] == key[1] else 0
        likelihood = min(0.95, 0.1 + 0.65 * strength) if action == "raise" else 0.7
        if action == "fold":
            likelihood = max(0.05, 1 - strength * 0.6)
        out[key] = min(1.0, weight * likelihood)
    return out
