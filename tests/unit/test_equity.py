import pytest

from backend.cards.evaluator import combinations_count, remaining
from backend.equity.calculate import calculate
from backend.ranges.weighted import expand, preset


def test_exact_royal_board_split():
    e = calculate(["2h", "3h"], ["As", "Ks", "Qs", "Js", "Ts"])
    assert e["equity"] == 0.5 and e["standard_error"] == 0 and e["samples"] == 990


def test_exact_nuts_and_dead_cards():
    e = calculate(["As", "Ks"], ["Qs", "Js", "Ts", "2h", "3d"])
    assert e["equity"] == 1
    assert len(remaining(["As", "Ks"])) == 50
    assert combinations_count(52, 2) == 1326


def test_seeded_preflop_across_known_ranges():
    args = {"hero": ["As", "Ah"], "board": [], "ranges": [{"KsKh": 1}], "samples": 2000, "seed": 12}
    a, b = calculate(**args), calculate(**args)
    assert a["equity"] == b["equity"]
    assert 0.78 < a["equity"] < 0.87
    assert a["method"].endswith("Monte Carlo")


def test_multiway_shared_board_tie():
    e = calculate(["2h", "3h"], ["As", "Ks", "Qs", "Js", "Ts"], 3, samples=1000)
    assert e["equity"] == 0.25 and e["standard_error"] == 0


def test_ranges_are_jointly_compatible_not_sequentially_biased():
    # Impossible shared card combinations must not slip through joint sampling.
    with pytest.raises(ValueError, match="compatible joint"):
        calculate(["As", "Ah"], [], 2, ranges=[{"KsKh": 1}, {"KsKd": 1}], samples=100)


def test_empty_duplicate_and_blocked_invalid():
    for ranges in [[{}], [{"AsAh": 1}], [{"KK": -1}], [{"bad": 0.2}]]:
        with pytest.raises(ValueError):
            calculate(["As", "Ah"], [], ranges=ranges, samples=100)
    with pytest.raises(ValueError):
        calculate(["As", "Ah"], ["As", "2h", "3h"])
    with pytest.raises(ValueError):
        calculate(["As", "Ah"], [], dead=["As"])


def test_range_expansion_counts_and_blockers():
    assert len(expand({"AA": 1}, set())) == 6
    assert len(expand({"AKs": 1}, set())) == 4
    assert len(expand({"AKo": 1}, set())) == 12
    assert len(expand({"AA": 1}, {"As"})) == 3
    assert len(expand(preset(), set())) == 1326


def test_monte_carlo_confidence_does_not_claim_certainty_at_boundary():
    e = calculate(["2h", "3h"], ["As", "Ks", "Qs", "Js", "Ts"], 3, samples=100)
    assert e["standard_error"] == 0
    assert e["confidence_interval"][0] < 0.25 < e["confidence_interval"][1]
    assert e["confidence_half_width"] > 0


def test_cached_result_cannot_be_corrupted_by_caller():
    a = calculate(["As", "Ah"], [], samples=100, seed=891)
    equity = a["equity"]
    a["equity"] = -1
    a["confidence_interval"][0] = -1
    b = calculate(["As", "Ah"], [], samples=100, seed=891)
    assert b["equity"] == equity and b["confidence_interval"][0] >= 0
