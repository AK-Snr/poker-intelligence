import pytest

from backend.game.models import Event, HandConfig
from backend.persistence.store import Store
from backend.table import TableStore


def make(tmp_path, stacks=(100, 100), known=False):
    hands = Store(str(tmp_path / "sessions.db"))
    hand = hands.create(
        HandConfig(
            players=[
                {"id": f"p{i}", "name": f"Person {i}", "stack": stack}
                for i, stack in enumerate(stacks)
            ],
            hero_cards=["As", "Ah"] if known else [],
        )
    )
    tables = TableStore(hands.path, hands)
    return hands, tables, tables.attach(hand["id"])


def action(hands, hand_id, name, amount=None):
    hand = hands.get(hand_id)
    return hands.mutate(hand_id, hand["revision"], Event(type="action", action=name, amount=amount))


def folds(hands, hand_id):
    hand = hands.get(hand_id)
    while hand["status"] != "complete":
        hand = action(hands, hand_id, "fold")
    return hand


def test_heads_up_to_three_to_heads_up_physical_rotation_and_unknown_cards(tmp_path):
    hands, tables, table = make(tmp_path, known=True)
    source = table["current_hand_id"]
    table = tables.change(table["id"], 0, {"type": "join", "seat": 4, "name": "New", "stack": 200})
    newcomer = table["seats"][4]["pending_changes"]["player_id"]
    ending = folds(hands, source)
    source_export = hands.export(source)
    second = tables.next_hand(table["id"], 1)
    assert second["physical_seats"] == [0, 1, 4]
    assert second["config"]["button"] == 1
    assert second["config"]["hero_cards"] == []
    assert second["hero_cards"] == [] and second["board"] == [] and second["known_cards"] == {}
    assert [p["stack"] for p in second["config"]["players"]] == [
        p["stack"] for p in ending["players"]
    ] + [200]
    assert second["players"][2]["id"] == newcomer
    table = tables.change(table["id"], 2, {"type": "leave", "seat": 1})
    ending_second = folds(hands, second["id"])
    second_export = hands.export(second["id"])
    third = tables.next_hand(table["id"], 3)
    assert third["physical_seats"] == [0, 4]
    assert third["config"]["button"] == 1  # physical dealer 4, compact dealer 1.
    table = tables.get(table["id"])
    assert table["button_seat"] == 4
    assert table["seats"][1]["status"] == "empty"
    assert table["history"] == [source, second["id"], third["id"]]
    assert [p["stack"] for p in third["config"]["players"]] == [
        ending_second["players"][i]["stack"] for i in (0, 2)
    ]
    assert hands.export(source) == source_export
    assert hands.export(second["id"]) == second_export
    assert tables.for_hand(source)["requested_hand_seat_map"] == [0, 1]


def test_leave_while_all_in_keeps_pot_eligibility_until_real_showdown(tmp_path):
    hands, tables, table = make(tmp_path, stacks=(10, 10), known=True)
    hand_id = table["current_hand_id"]
    hands.mutate(hand_id, 0, Event(type="cards", player=1, cards=["Kc", "Kd"]))
    action(hands, hand_id, "raise", 10)
    before = action(hands, hand_id, "check_call")
    assert before["players"][0]["stack"] == 0
    snapshot = hands.export(hand_id)
    table = tables.change(table["id"], 0, {"type": "leave", "seat": 0, "fold_on_turn": True})
    assert table["seats"][0]["status"] == "leaving"
    assert tables.auto_fold(hand_id) is None
    after = hands.get(hand_id)
    assert after["side_pots"] == before["side_pots"]
    assert after["players"][0]["active"]
    assert hands.export(hand_id) == snapshot
    with pytest.raises(ValueError, match="Finish the current"):
        tables.next_hand(table["id"], 1)
    for cards in (["2c", "3d", "4h"], ["5s"], ["9c"]):
        hand = hands.get(hand_id)
        hands.mutate(hand_id, hand["revision"], Event(type="board", cards=cards))
    settled = hands.get(hand_id)
    assert settled["status"] == "complete"
    assert settled["players"][0]["stack"] == 20


def test_absent_nonactor_waits_and_then_folds_once_without_babysitting(tmp_path):
    hands, tables, table = make(tmp_path, stacks=(100, 100, 100))
    hand_id = table["current_hand_id"]
    initial = hands.get(hand_id)
    assert initial["actor"] == 0
    tables.change(table["id"], 0, {"type": "sit_out", "seat": 1, "fold_on_turn": True})
    assert tables.auto_fold(hand_id) is None
    action(hands, hand_id, "check_call")
    folded = tables.auto_fold(hand_id)
    assert folded is not None
    assert not folded["players"][1]["active"]
    assert folded["events"][-1]["event_id"].startswith("departure:")
    assert folded["events"][-1]["action"] == "fold"
    count = len(folded["events"])
    assert tables.auto_fold(hand_id) is None
    assert len(hands.get(hand_id)["events"]) == count
    assert tables.get(table["id"])["revision"] == 1


@pytest.mark.filterwarnings("ignore:There is no reason for this player to fold.:UserWarning")
def test_absent_free_check_actor_uses_authoritative_fold_rule(tmp_path):
    hands, tables, table = make(tmp_path)
    hand_id = table["current_hand_id"]
    action(hands, hand_id, "check_call")
    action(hands, hand_id, "check_call")
    hand = hands.get(hand_id)
    hands.mutate(hand_id, hand["revision"], Event(type="board", cards=["2c", "3d", "4h"]))
    hand = hands.get(hand_id)
    assert hand["actor"] == 1 and hand["legal"]["call_amount"] == 0
    tables.change(table["id"], 0, {"type": "leave", "seat": 1, "fold_on_turn": True})
    result = tables.auto_fold(hand_id)
    assert result is not None and result["status"] == "complete"


def test_multiple_absent_current_actors_fold_once_each_across_reload(tmp_path):
    hands, tables, table = make(tmp_path, stacks=(100, 100, 100))
    hand_id = table["current_hand_id"]
    table = tables.change(table["id"], 0, {"type": "leave", "seat": 0, "fold_on_turn": True})
    table = tables.change(table["id"], 1, {"type": "sit_out", "seat": 1, "fold_on_turn": True})
    restored = TableStore(hands.path, Store(hands.path))
    result = restored.auto_fold(hand_id)
    assert result["status"] == "complete"
    assert result["revision"] == 2
    assert len({event["event_id"] for event in result["events"]}) == 2
    assert result["players"][2]["stack"] == 101
    assert tables.auto_fold(hand_id) is None
    assert hands.get(hand_id)["revision"] == 2
