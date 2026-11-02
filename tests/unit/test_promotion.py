import pytest

from backend.strategy.promotion import compare_paired


def test_bounded_simultaneous_gate_does_not_promote_noisy_or_flat_results():
    flat = compare_paired([0.0] * 100, stack=12)
    assert not flat["candidate_improves"]
    positive = compare_paired([1.0] * 10000, stack=12)
    assert positive["candidate_improves"]
    stronger_control = compare_paired([1.0] * 10000, stack=12, comparisons=10)
    assert (
        stronger_control["simultaneous_confidence_interval"][0]
        < positive["simultaneous_confidence_interval"][0]
    )
    with pytest.raises(ValueError):
        compare_paired([25.0, 0.0], stack=12)
    with pytest.raises(ValueError):
        compare_paired([1.0], stack=12)
