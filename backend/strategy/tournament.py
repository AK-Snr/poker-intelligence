"""Exact independent-chip-model prize equity, not tournament strategy optimality."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from math import isfinite


def icm_equity(
    stacks: list[int] | tuple[int, ...], payouts: list[float] | tuple[float, ...]
) -> tuple[float, ...]:
    """Enumerate finish orders under ICM's stack-proportional finish assumption.

    Equal stacks naturally have equal equities; tied payouts are supported.
    Requires positive live stacks: simultaneous bustout ranking needs external
    tournament rules and is deliberately not inferred from zero stacks.
    """
    stacks = tuple(stacks)
    payouts = tuple(payouts)
    if not 1 <= len(stacks) <= 9 or any(type(s) is not int or s <= 0 for s in stacks):
        raise ValueError("provide one to nine positive integer live stacks")
    if len(payouts) > len(stacks) or any(not isfinite(p) or p < 0 for p in payouts):
        raise ValueError("invalid payouts")
    if any(a < b for a, b in pairwise(payouts)):
        raise ValueError("payouts must be descending")
    awards = payouts + (0.0,) * (len(stacks) - len(payouts))

    @lru_cache(None)
    def recurse(remaining):
        rank = len(stacks) - len(remaining)
        result = [0.0] * len(stacks)
        total = sum(stacks[i] for i in remaining)
        for winner in remaining:
            chance = stacks[winner] / total
            result[winner] += chance * awards[rank]
            if len(remaining) > 1:
                continuation = recurse(tuple(i for i in remaining if i != winner))
                for i in remaining:
                    result[i] += chance * continuation[i]
        return tuple(result)

    return recurse(tuple(range(len(stacks))))


@dataclass(frozen=True)
class BlindLevel:
    duration_seconds: int
    small_blind: int
    big_blind: int
    ante: int = 0

    def __post_init__(self):
        values = (self.duration_seconds, self.small_blind, self.big_blind, self.ante)
        if (
            any(type(v) is not int for v in values)
            or self.duration_seconds <= 0
            or not 0 < self.small_blind <= self.big_blind
            or self.ante < 0
        ):
            raise ValueError("invalid blind level")


def blind_level_at(levels: tuple[BlindLevel, ...], elapsed_seconds: int) -> BlindLevel:
    """Final level continues indefinitely after the supplied schedule ends."""
    if not levels or type(elapsed_seconds) is not int or elapsed_seconds < 0:
        raise ValueError("nonempty schedule and nonnegative integer elapsed time required")
    for level in levels:
        if elapsed_seconds < level.duration_seconds:
            return level
        elapsed_seconds -= level.duration_seconds
    return levels[-1]
