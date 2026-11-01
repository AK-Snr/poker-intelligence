from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import pytest

from backend.game.models import Event, HandConfig
from backend.persistence.store import Conflict, Store
from backend.table import TableStore


def setup(tmp_path, count=2, cards=None):
    path = str(tmp_path / "table.db")
    hands = Store(path)
    config = HandConfig(
        players=[{"id": f"p{i}", "name": f"Player {i}", "stack": 100} for i in range(count)],
        hero_cards=cards or [],
    )
    hand = hands.create(config)
    tables = TableStore(path, hands)
    return hands, tables, tables.attach(hand["id"])


def finish_folds(hands, hand_id):
    hand = hands.get(hand_id)
    while hand["status"] == "playing":
        assert hand["actor"] is not None
        hand = hands.mutate(hand_id, hand["revision"], Event(type="action", action="fold"))
    return hand


def test_attach_existing_live_hand_reloads_current_chips_and_six_physical_seats(tmp_path):
    hands, tables, table = setup(tmp_path)
    hand_id = table["current_hand_id"]
    changed = hands.mutate(hand_id, 0, Event(type="action", action="raise", amount=10))
    attached = tables.attach(hand_id)
    assert attached["id"] == table["id"] and attached["revision"] == 0
    assert len(attached["seats"]) == 6
    assert attached["seats"][0]["stack"] == changed["players"][0]["stack"]
    assert attached["seats"][2]["status"] == "empty"
    assert TableStore(tables.path, Store(tables.path)).get(table["id"]) == attached
    assert tables.for_hand(hand_id)["id"] == table["id"]
    assert tables.for_hand("missing") is None


def test_live_changes_are_queued_preserve_identity_and_do_not_edit_hand(tmp_path):
    hands, tables, table = setup(tmp_path)
    original = hands.export(table["current_hand_id"])
    table = tables.change(
        table["id"],
        0,
        {"type": "edit", "seat": 1, "name": "Renamed", "stack": 250, "player_id": "p1"},
    )
    assert table["seats"][1]["name"] == "Player 1"
    assert table["seats"][1]["pending_changes"]["player_id"] == "p1"
    table = tables.change(
        table["id"], 1, {"type": "join", "seat": 1, "name": "New person", "stack": 300}
    )
    replacement = table["seats"][1]["pending_changes"]
    assert replacement["player_id"] != "p1"
    UUID(replacement["player_id"])
    assert table["seats"][1]["pending"] == "replace"
    assert table["seats"][1]["player_id"] == "p1"
    assert hands.export(table["current_hand_id"]) == original
    finish_folds(hands, table["current_hand_id"])
    result = tables.next_hand(table["id"], table["revision"])
    assert result["config"]["players"][1] == {
        "id": replacement["player_id"],
        "name": "New person",
        "stack": 300,
    }
    assert hands.export(table["current_hand_id"])["config"] == original["config"]


def test_sitout_return_stack_edit_and_hero_explicit_validation(tmp_path):
    hands, tables, table = setup(tmp_path, count=3)
    table = tables.change(table["id"], 0, {"type": "sit_out", "seat": 1})
    table = tables.change(table["id"], 1, {"type": "edit", "seat": 1, "stack": 250})
    finish_folds(hands, table["current_hand_id"])
    hand = tables.next_hand(table["id"], 2)
    assert hand["physical_seats"] == [0, 2]
    current = tables.get(table["id"])
    assert current["seats"][1]["status"] == "sitting_out"
    assert current["seats"][1]["stack"] == 250
    current = tables.change(table["id"], 3, {"type": "return", "seat": 1})
    finish_folds(hands, hand["id"])
    hand = tables.next_hand(table["id"], 4)
    assert hand["physical_seats"] == [0, 1, 2]
    assert hand["config"]["players"][1]["id"] == "p1"
    current = tables.change(table["id"], 5, {"type": "leave", "seat": 0})
    finish_folds(hands, hand["id"])
    before = hands.list()
    with pytest.raises(ValueError, match="hero"):
        tables.next_hand(table["id"], 6)
    assert hands.list() == before
    assert tables.get(table["id"])["revision"] == 6
    current = tables.change(table["id"], 6, {"type": "set_hero", "seat": 1})
    next_hand = tables.next_hand(table["id"], 7)
    assert next_hand["players"][next_hand["hero"]]["id"] == "p1"


@pytest.mark.parametrize(
    "command",
    [
        {"type": "join", "seat": 2, "name": "New", "stack": True},
        {"type": "edit", "seat": 1, "player_id": "different", "name": "Other"},
        {"type": "leave", "seat": True},
        {"type": "set_hero", "seat": 5},
        {"type": "edit", "seat": 1, "name": "\n"},
        {"type": "leave", "seat": 0, "fold_on_turn": 1},
        {"type": "edit", "seat": 1, "name": "ok", "unknown": 1},
        {"type": "unknown", "seat": 0},
    ],
)
def test_invalid_changes_are_atomic(tmp_path, command):
    hands, tables, table = setup(tmp_path)
    original_hand = hands.export(table["current_hand_id"])
    with pytest.raises(ValueError):
        tables.change(table["id"], 0, command)
    assert tables.get(table["id"]) == table
    assert hands.export(table["current_hand_id"]) == original_hand


def test_optimistic_revision_and_atomic_concurrent_next_hand(tmp_path):
    hands, tables, table = setup(tmp_path)
    finish_folds(hands, table["current_hand_id"])
    barrier = Barrier(2)

    def start():
        other = TableStore(tables.path, Store(tables.path))
        barrier.wait()
        try:
            return other.next_hand(table["id"], 0)["id"]
        except Conflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: start(), range(2)))
    assert results.count("conflict") == 1
    assert len(hands.list()) == 2
    assert len(tables.get(table["id"])["history"]) == 2
    with pytest.raises(Conflict):
        tables.change(table["id"], 0, {"type": "leave", "seat": 0})


def test_next_validation_failure_inserts_neither_hand_nor_link(tmp_path):
    hands, tables, table = setup(tmp_path)
    table = tables.change(table["id"], 0, {"type": "sit_out", "seat": 1})
    finish_folds(hands, table["current_hand_id"])
    before = tables.get(table["id"])
    with pytest.raises(ValueError, match="two funded"):
        tables.next_hand(table["id"], 1)
    assert tables.get(table["id"]) == before
    assert len(hands.list()) == 1
    with hands.connect() as db:
        assert db.execute("SELECT count(*) FROM table_hand_links").fetchone()[0] == 1


def test_pending_changes_persist_and_database_failure_rolls_back_new_hand(tmp_path, monkeypatch):
    hands, tables, table = setup(tmp_path)
    table = tables.change(
        table["id"], 0, {"type": "join", "seat": 5, "name": "Joining", "stack": 75}
    )
    restored = TableStore(tables.path, Store(tables.path))
    assert restored.get(table["id"]) == table
    assert table["seats"][5]["pending_description"] == "Seat Joining next hand"
    finish_folds(hands, table["current_hand_id"])
    before = restored.get(table["id"])

    def fail(*args):
        raise RuntimeError("simulated write failure")

    monkeypatch.setattr(restored, "_write", fail)
    with pytest.raises(RuntimeError, match="write failure"):
        restored.next_hand(table["id"], 1)
    assert restored.get(table["id"]) == before
    assert len(hands.list()) == 1
    with hands.connect() as db:
        assert db.execute("SELECT count(*) FROM table_hand_links").fetchone()[0] == 1


def test_return_cancels_pending_leave_without_replacing_identity(tmp_path):
    hands, tables, table = setup(tmp_path)
    table = tables.change(table["id"], 0, {"type": "leave", "seat": 1, "fold_on_turn": True})
    table = tables.change(table["id"], 1, {"type": "return", "seat": 1})
    assert not table["seats"][1]["fold_on_turn"]
    assert table["seats"][1]["pending_changes"]["player_id"] == "p1"
    finish_folds(hands, table["current_hand_id"])
    hand = tables.next_hand(table["id"], 2)
    assert hand["config"]["players"][1]["id"] == "p1"
