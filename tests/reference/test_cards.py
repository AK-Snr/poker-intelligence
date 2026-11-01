import random

from pokerkit import StandardHighHand

from backend.cards.evaluator import DECK, category, independent_rank, rank


def test_reference_ordering_1000_random_pairs():
    rng = random.Random(20261031)
    for i in range(1000):
        n = (5, 6, 7)[i % 3]
        a, b = rng.sample(DECK, n), rng.sample(DECK, n)
        actual = (rank(a) < rank(b)) - (rank(a) > rank(b))
        independent = (independent_rank(a) > independent_rank(b)) - (
            independent_rank(a) < independent_rank(b)
        )
        pk_a, pk_b = StandardHighHand.from_game("".join(a)), StandardHighHand.from_game("".join(b))
        reference = (pk_a > pk_b) - (pk_a < pk_b)
        assert actual == independent == reference


def test_known_ranks():
    assert category(["As", "Ks", "Qs", "Js", "Ts"]) == "Royal Flush"
    assert rank(["As", "2h", "3c", "4d", "5s"]) > rank(["As", "Ah", "Ac", "Kd", "Ks"])
    assert independent_rank(["As", "2h", "3c", "4d", "5s"]) == (4, 5)
    assert rank(["As", "Ks", "Qs", "Js", "Ts", "2h", "2d"]) == 1
