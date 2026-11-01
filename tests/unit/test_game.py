import pytest
from pydantic import ValidationError

from backend.game.engine import replay
from backend.game.models import Event, HandConfig, Player


def config(n=2, stacks=None, **kw):
    stacks = stacks or [200] * n
    return HandConfig(
        players=[Player(id=str(i), name=f"Player {i}", stack=stacks[i]) for i in range(n)], **kw
    )


def act(action="check_call", amount=None):
    return Event(type="action", action=action, amount=amount)


def board(cards):
    return Event(type="board", cards=cards.split())


def known(player, cards):
    return Event(type="cards", player=player, cards=cards.split())


def test_heads_up_and_multiway_order():
    for n in range(2, 7):
        for button in range(n):
            v = replay(config(n, button=button), []).view()
            assert v["actor"] == (button if n == 2 else (button + 3) % n)
            assert v["players"][(button + (0 if n == 2 else 1)) % n]["bet"] == 1
            assert v["players"][(button + (1 if n == 2 else 2)) % n]["bet"] == 2
            assert sum(p["stack"] for p in v["players"]) + v["pot"] == 200 * n


def test_full_showdown():
    c = config(hero_cards=["As", "Ah"])
    es = [known(1, "Ks Kh")]
    for b in ["2c 3c 4c", "5h", "9h"]:
        es += [act(), act(), board(b)]
    es += [act(), act()]
    v = replay(c, es).view()
    assert v["status"] == "complete"
    assert v["payouts"] == [2, -2]
    assert v["players"][0]["stack"] == 202


def test_unknown_showdown_waits_and_correction_settles():
    c = config(hero_cards=["As", "Ah"])
    es = []
    for b in ["2c 3c 4c", "5h", "9h"]:
        es += [act(), act(), board(b)]
    es += [act(), act()]
    v = replay(c, es).view()
    assert v["status"] == "playing" and v["needs_showdown"] == [1]
    assert replay(c, es + [known(1, "Ks Kh")]).view()["status"] == "complete"


def test_sidepots_and_uncalled_return():
    c = config(3, [50, 100, 200], hero_cards=["As", "Ah"])
    es = [
        known(1, "Ks Kh"),
        known(2, "Qs Qh"),
        act("raise", 50),
        act("raise", 100),
        act(),
        board("2c 3c 4c"),
        board("8h"),
        board("9h"),
    ]
    v = replay(c, es).view()
    assert v["status"] == "complete"
    assert [p["stack"] for p in v["players"]] == [150, 100, 100]
    assert sum(v["payouts"]) == 0


def test_no_flop_no_drop_and_postflop_rake():
    c = config(hero_cards=["As", "Ah"], rake=0.1, rake_cap=1)
    assert replay(c, [act("fold")]).view()["rake_paid"] == 0
    es = [known(1, "Ks Kh")]
    for b in ["2c 3c 4c", "5h", "9h"]:
        es += [act(), act(), board(b)]
    es += [act(), act()]
    v = replay(c, es).view()
    assert sum(p["stack"] for p in v["players"]) + v["rake_paid"] == 400


def test_tie_and_odd_chip():
    c = config(3, hero_cards=["2s", "3s"])
    es = [
        known(1, "4s 5s"),
        known(2, "6s 7s"),
        act("fold"),
        act(),
        act(),
        board("Tc Jc Qc"),
        act(),
        act(),
        board("Kc"),
        act(),
        act(),
        board("Ac"),
        act(),
        act(),
    ]
    v = replay(c, es).view()
    assert v["status"] == "complete"
    assert sum(p["stack"] for p in v["players"]) == 600
    assert sorted(p["stack"] for p in v["players"]) == [200, 200, 200]


def test_invalid_events_and_cards():
    c = config(hero_cards=["As", "Ah"])
    for es in [
        [board("2c 3c 4c")],
        [act("raise", 3)],
        [known(1, "As Kh")],
        [act("fold"), act()],
        [known(4, "Ks Kh")],
    ]:
        with pytest.raises(ValueError):
            replay(c, es)
    with pytest.raises(ValidationError):
        config(hero_cards=["As", "As"])
    with pytest.raises(ValidationError):
        config(stacks=[1.5, 200])


def test_short_allin_does_not_reopen_prior_actor():
    # 3 seats, BTN opens to 10, SB shoves 15 (increment < 8), BB calls.
    c = config(3, [200, 15, 200])
    es = [act("raise", 10), act("raise", 15), act()]
    v = replay(c, es).view()
    assert v["actor"] == 0 and v["legal"]["call_amount"] == 5
    assert v["legal"]["min_raise"] is None


def test_duplicate_event_id():
    e = Event(type="action", action="check_call", event_id="one")
    with pytest.raises(ValueError, match="Duplicate event"):
        replay(config(), [e, e])
