import itertools

import pytest

from backend.strategy.tournament import BlindLevel, blind_level_at, icm_equity


def test_icm_heads_up_and_winner_take_all():
    assert icm_equity([100, 300], [100, 20]) == pytest.approx([40, 80])
    assert icm_equity([100, 300, 600], [100]) == pytest.approx([10, 30, 60])


def test_icm_equal_stacks_equal_payouts_and_conservation():
    assert icm_equity([10, 10, 10], [100, 50]) == pytest.approx([50, 50, 50])
    assert icm_equity([1, 2, 7], [40, 40, 40]) == pytest.approx([40, 40, 40])
    stacks, awards = [10, 20, 30, 40], [100, 50, 20]
    result = icm_equity(stacks, awards)
    assert sum(result) == pytest.approx(sum(awards))
    assert list(result) == sorted(result)
    for permutation in itertools.permutations(range(4)):
        assert icm_equity([stacks[i] for i in permutation], awards) == pytest.approx(
            [result[i] for i in permutation]
        )
    assert icm_equity([s * 11 for s in stacks], awards) == pytest.approx(result)


def test_icm_three_player_independent_finish_enumeration():
    stacks = [2, 3, 5]
    expected = [0.0, 0.0, 0.0]
    for order in itertools.permutations(range(3)):
        probability = stacks[order[0]] / 10 * stacks[order[1]] / (10 - stacks[order[0]])
        for rank, player in enumerate(order):
            expected[player] += probability * [100, 60, 0][rank]
    assert icm_equity(stacks, [100, 60]) == pytest.approx(expected)


@pytest.mark.parametrize(
    "stacks,payouts",
    [
        ([], []),
        ([0, 1], [10]),
        ([-1, 1], [10]),
        ([1.5, 2], [10]),
        ([1, 2], [10, 20]),
        ([1], [10, 0]),
        ([1], [float("nan")]),
    ],
)
def test_invalid_icm(stacks, payouts):
    with pytest.raises(ValueError):
        icm_equity(stacks, payouts)


def test_blinds_boundaries():
    first, second = BlindLevel(60, 5, 10), BlindLevel(60, 10, 20, 2)
    assert blind_level_at((first, second), 59) == first
    assert blind_level_at((first, second), 60) == second
    assert blind_level_at((first, second), 999) == second
    with pytest.raises(ValueError):
        BlindLevel(0, 5, 10)
