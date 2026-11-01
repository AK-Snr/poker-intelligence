"""Card validation and independent five/seven card ranking."""

from itertools import combinations

from treys import Card as TreysCard
from treys import Evaluator

RANKS = "23456789TJQKA"
SUITS = "cdhs"
DECK = tuple(r + s for r in RANKS for s in SUITS)
EVALUATOR = Evaluator()
ENCODED = {c: TreysCard.new(c) for c in DECK}


def validate_cards(cards: list[str] | tuple[str, ...]) -> None:
    if any(c not in ENCODED for c in cards):
        raise ValueError("Cards must use rank 2–A and suit c/d/h/s, e.g. As")
    if len(set(cards)) != len(cards):
        raise ValueError("Duplicate cards are not permitted")


def rank(cards: list[str] | tuple[str, ...]) -> int:
    """Lower is stronger. Accept five, six or seven distinct cards."""
    validate_cards(cards)
    if len(cards) not in (5, 6, 7):
        raise ValueError("Hand evaluation requires five to seven cards")
    return int(EVALUATOR.evaluate([], [ENCODED[c] for c in cards]))


def category(cards: list[str]) -> str:
    return str(EVALUATOR.class_to_string(EVALUATOR.get_rank_class(rank(cards))))


def remaining(cards: list[str]) -> list[str]:
    validate_cards(cards)
    return [c for c in DECK if c not in cards]


def combinations_count(n: int, k: int) -> int:
    from math import comb

    if not 0 <= k <= n <= 52:
        raise ValueError("Require 0 <= k <= n <= 52")
    return comb(n, k)


def independent_rank(cards: list[str]) -> tuple[int, ...]:
    """Simple reference evaluator independent of lookup tables; larger is better."""
    validate_cards(cards)

    def five(cs):
        rs = sorted((RANKS.index(c[0]) + 2 for c in cs), reverse=True)
        counts = sorted(((rs.count(r), r) for r in set(rs)), reverse=True)
        unique = sorted(set(rs), reverse=True)
        straight = unique[0] if len(unique) == 5 and unique[0] - unique[-1] == 4 else 0
        if unique == [14, 5, 4, 3, 2]:
            straight = 5
        flush = len({c[1] for c in cs}) == 1
        if straight and flush:
            return (8, straight)
        if counts[0][0] == 4:
            return (7, counts[0][1], counts[1][1])
        if [c[0] for c in counts] == [3, 2]:
            return (6, counts[0][1], counts[1][1])
        if flush:
            return (5, *rs)
        if straight:
            return (4, straight)
        if counts[0][0] == 3:
            return (3, counts[0][1], *sorted((r for n, r in counts if n == 1), reverse=True))
        pairs = sorted((r for n, r in counts if n == 2), reverse=True)
        if len(pairs) == 2:
            return (2, *pairs, next(r for n, r in counts if n == 1))
        if pairs:
            return (1, pairs[0], *sorted((r for n, r in counts if n == 1), reverse=True))
        return (0, *rs)

    if len(cards) not in (5, 6, 7):
        raise ValueError("Reference evaluator requires five to seven cards")
    return max(five(c) for c in combinations(cards, 5))
