from backend.game.engine import replay
from backend.game.models import Event, HandConfig, Player
from backend.ranges.inference import infer


def test_range_inference_uses_observed_raise_and_retains_uncertainty():
    c = HandConfig(
        players=[Player(id=str(i), name=str(i)) for i in range(2)], hero=1, hero_cards=["As", "Ah"]
    )
    event = Event(type="action", action="raise", amount=6)
    v = replay(c, [event]).view()
    v["events"] = [event.model_dump()]
    ranges, notes = infer(v, [0])
    assert ranges[0]["AA"] > ranges[0]["32o"]
    assert all(w >= 0.1 for w in ranges[0].values())
    assert "1 observed" in notes[0]


def test_unknown_no_actions_remains_uniform():
    c = HandConfig(players=[Player(id=str(i), name=str(i)) for i in range(2)])
    v = replay(c, []).view()
    assert infer(v, [1])[0] == [None]
