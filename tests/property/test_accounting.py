import random

from hypothesis import given, settings
from hypothesis import strategies as st

from backend.cards.evaluator import DECK, independent_rank
from backend.game.engine import replay
from backend.game.models import Event, HandConfig, Player


@given(n=st.integers(2, 6), seed=st.integers(0, 2**20), raked=st.booleans())
@settings(max_examples=60, deadline=None)
def test_allin_independent_pots_and_chip_conservation(n, seed, raked):
    rng = random.Random(seed)
    stacks = [rng.randint(2, 200) for _ in range(n)]
    cards = rng.sample(DECK, n * 2 + 5)
    holes = [cards[i * 2 : i * 2 + 2] for i in range(n)]
    board = cards[n * 2 :]
    cfg = HandConfig(
        players=[Player(id=str(i), name=str(i), stack=s) for i, s in enumerate(stacks)],
        button=seed % n,
        rake=0.05 if raked else 0,
        rake_cap=10,
    )
    events = [Event(type="cards", player=i, cards=h) for i, h in enumerate(holes)]
    while True:
        v = replay(cfg, events).view()
        assert sum(p["stack"] for p in v["players"]) + v["pot"] + v["rake_paid"] == sum(stacks)
        if v["actor"] is None:
            break
        amount = v["legal"]["max_raise"]
        events.append(
            Event(type="action", action="raise", amount=amount)
            if amount is not None
            else Event(type="action", action="check_call")
        )
    investments = [stacks[i] - p["stack"] for i, p in enumerate(v["players"])]
    expected = [p["stack"] for p in v["players"]]
    prior = 0
    expected_rake = 0
    tiers = []
    for tier in sorted(set(investments)):
        participants = [i for i, c in enumerate(investments) if c >= tier]
        amount = (tier - prior) * len(participants)
        prior = tier
        if amount:
            ranks = {i: independent_rank(holes[i] + board) for i in participants}
            best = max(ranks.values())
            tiers.append((amount, participants, {i for i in participants if ranks[i] == best}))
    # Hands unable to win any tier are killed before settlement. Adjacent pots
    # with identical remaining eligibility consolidate, so their rake cap is shared.
    survivors = set().union(*(w for _, _, w in tiers))
    consolidated = []
    for amount, participants, winners in tiers:
        eligible = tuple(i for i in participants if i in survivors)
        if consolidated and consolidated[-1][1] == eligible:
            old, _, old_winners = consolidated.pop()
            consolidated.append((old + amount, eligible, old_winners))
        else:
            consolidated.append((amount, eligible, winners))
    for amount, _, winning in consolidated:
        fee = min(10, int(amount * 0.05)) if raked else 0
        expected_rake += fee
        amount -= fee
        winners = [i for i in [(cfg.button + 1 + j) % n for j in range(n)] if i in winning]
        for j, i in enumerate(winners):
            expected[i] += amount // len(winners) + (j < amount % len(winners))
    for cs in [board[:3], board[3:4], board[4:]]:
        events.append(Event(type="board", cards=cs))
    end = replay(cfg, events).view()
    assert end["status"] == "complete"
    assert [p["stack"] for p in end["players"]] == expected
    assert end["rake_paid"] == expected_rake
