"""Predeclared bounded-outcome holdout gate; losing/uncertain models stay experimental."""

from math import isfinite, log, sqrt


def compare_paired(values, *, stack, alpha=0.05, comparisons=3):
    """Empirical Bernstein bound for independent paired-deal candidate-minus-baseline gains.

    Each complete hand gain lies in [-stack,stack]; paired difference therefore
    lies in [-2*stack,2*stack], with range4*stack. Seat swaps stay within a group.
    Bonferroni allocates family-wise error across both tails and all declared
    opponent populations (delta=alpha/(2*comparisons) per one-sided bound).
    Reference: Maurer/Pontil2009, Theorem4, arxiv.org/abs/0907.3740.
    """
    if (
        len(values) < 2
        or not isfinite(stack)
        or stack <= 0
        or not 0 < alpha < 1
        or type(comparisons) is not int
        or comparisons < 1
    ):
        raise ValueError("Require at least two bounded paired outcomes and valid gate parameters")
    if any(not isfinite(v) or abs(v) > 2 * stack for v in values):
        raise ValueError("Paired outcomes exceed declared finite-game gain bounds")
    n = len(values)
    mean = sum(values) / n
    variance = sum((v - mean) ** 2 for v in values) / (n - 1)
    confidence_log = log(4 * comparisons / alpha)
    half = sqrt(2 * variance * confidence_log / n) + 7 * (4 * stack) * confidence_log / (
        3 * (n - 1)
    )
    low, high = max(-2 * stack, mean - half), min(2 * stack, mean + half)
    return {
        "paired_deals": n,
        "mean_gain": mean,
        "sample_variance": variance,
        "simultaneous_confidence_interval": [low, high],
        "candidate_improves": low > 0,
        "familywise_alpha": alpha,
        "method": "bounded empirical Bernstein, Bonferroni across registered opponents",
    }
