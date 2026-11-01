"""Six physical seats and atomic next-hand transitions in the hand-store database."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from backend.game.engine import replay
from backend.game.models import Event, HandConfig
from backend.persistence.store import Conflict, Store


def _empty(seat):
    return {
        "seat": seat,
        "player_id": None,
        "name": None,
        "stack": 0,
        "status": "empty",
        "fold_on_turn": False,
    }


def _name(value):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 40
        or not value.isprintable()
    ):
        raise ValueError("Enter a player name of 1–40 printable characters.")
    return value


def _stack(value):
    if type(value) is not int or not 1 <= value <= 1_000_000_000:
        raise ValueError("Enter a whole-chip stack between 1 and 1000000000.")
    return value


def _revision(value):
    if type(value) is not int or value < 0:
        raise ValueError("Table revision must be a nonnegative integer.")


class TableStore:
    """Session seats are independent of each immutable hand's compact seat list.

    All changes target the next hand. Pending names/stacks/identities are exposed
    separately; live stacks always come from authoritative event replay. Physical
    seats stay numbered 0..5 while new hand configs contain playing seats only.
    """

    def __init__(self, path: str, hand_store: Store):
        if Path(path).resolve() != Path(hand_store.path).resolve():
            raise ValueError(
                "Table and hand stores must use the same SQLite database for atomic transitions."
            )
        self.path, self.hands = str(path), hand_store
        with self.hands.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS table_sessions (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS table_hand_links (hand_id TEXT PRIMARY KEY, table_id TEXT NOT NULL, seat_map TEXT NOT NULL)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS table_hand_links_table ON table_hand_links(table_id)"
            )

    def _record(self, db, table_id):
        row = db.execute("SELECT * FROM table_sessions WHERE id=?", (table_id,)).fetchone()
        if row is None:
            raise KeyError("Table not found")
        return row, json.loads(row["payload"])

    def _write(self, db, table_id, revision, data):
        db.execute(
            "UPDATE table_sessions SET revision=?,payload=? WHERE id=?",
            (revision, json.dumps(data), table_id),
        )

    def _hand(self, db, hand_id):
        row, config, events = self.hands._record(db, hand_id)
        return row, config, events, self.hands._view(row, config, events)

    def _project(self, data, hand):
        seats = copy.deepcopy(data["seats"])
        live = {player["id"]: player for player in hand["players"]}
        for seat in seats:
            if seat["player_id"] in live:
                seat["stack"] = live[seat["player_id"]]["stack"]
        return seats

    def _view(self, db, row, data):
        _, _, _, hand = self._hand(db, data["current_hand_id"])
        seats = self._project(data, hand)
        for seat in seats:
            pending = data["pending"].get(str(seat["seat"]))
            if pending:
                seat["pending"] = pending["kind"]
                seat["pending_changes"] = copy.deepcopy(pending["target"])
                seat["pending_description"] = (
                    f"Replace with {pending['target']['name']} next hand"
                    if pending["kind"] == "replace"
                    else f"Seat {pending['target']['name']} next hand"
                    if pending["kind"] == "join"
                    else {
                        "leave": "Leave after this hand",
                        "sit_out": "Sit out next hand",
                        "return": "Return next hand",
                        "edit": "Apply name or stack edit next hand",
                    }[pending["kind"]]
                )
                if pending["target"]["status"] == "empty" and seat["player_id"]:
                    seat["status"] = "leaving"
        link = db.execute(
            "SELECT seat_map FROM table_hand_links WHERE hand_id=?", (data["current_hand_id"],)
        ).fetchone()
        return {
            "id": row["id"],
            "revision": row["revision"],
            "current_hand_id": data["current_hand_id"],
            "hero_id": data["hero_id"],
            "current_hero_id": hand["players"][hand["hero"]]["id"],
            "button_seat": data["button_seat"],
            "seats": seats,
            "history": list(data["history"]),
            "seat_map": json.loads(link["seat_map"]),
            "hand_status": hand["status"],
            "current_hand_revision": hand["revision"],
        }

    def _augment(self, db, hand):
        link = db.execute(
            "SELECT table_id,seat_map FROM table_hand_links WHERE hand_id=?", (hand["id"],)
        ).fetchone()
        if link:
            row, _ = self._record(db, link["table_id"])
            hand.update(
                table_id=link["table_id"],
                table_revision=row["revision"],
                physical_seats=json.loads(link["seat_map"]),
            )
        return hand

    def attach(self, hand_id):
        with self.hands.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            link = db.execute(
                "SELECT table_id FROM table_hand_links WHERE hand_id=?", (hand_id,)
            ).fetchone()
            if link:
                row, data = self._record(db, link["table_id"])
                return self._view(db, row, data)
            _, config, _, _ = self._hand(db, hand_id)
            table_id = str(uuid4())
            seats = [_empty(i) for i in range(6)]
            for i, player in enumerate(config.players):
                seats[i].update(
                    player_id=player.id, name=player.name, stack=player.stack, status="playing"
                )
            settings = config.model_dump(exclude={"players", "button", "hero", "hero_cards"})
            data = {
                "current_hand_id": hand_id,
                "hero_id": config.players[config.hero].id,
                "button_seat": config.button,
                "seats": seats,
                "history": [hand_id],
                "pending": {},
                "settings": settings,
            }
            db.execute("INSERT INTO table_sessions VALUES(?,?,?)", (table_id, 0, json.dumps(data)))
            db.execute(
                "INSERT INTO table_hand_links VALUES(?,?,?)",
                (hand_id, table_id, json.dumps(list(range(len(config.players))))),
            )
            row, data = self._record(db, table_id)
            return self._view(db, row, data)

    def get(self, table_id):
        with self.hands.connect() as db:
            row, data = self._record(db, table_id)
            return self._view(db, row, data)

    def for_hand(self, hand_id):
        """Current table view; seat_map belongs to current_hand_id, not old hands."""
        with self.hands.connect() as db:
            link = db.execute(
                "SELECT table_id FROM table_hand_links WHERE hand_id=?", (hand_id,)
            ).fetchone()
            if link is None:
                return None
            row, data = self._record(db, link["table_id"])
            result = self._view(db, row, data)
            result["requested_hand_seat_map"] = json.loads(
                db.execute(
                    "SELECT seat_map FROM table_hand_links WHERE hand_id=?", (hand_id,)
                ).fetchone()["seat_map"]
            )
            return result

    def change(self, table_id, revision, command):
        _revision(revision)
        if not isinstance(command, dict) or command.get("type") not in (
            "leave",
            "sit_out",
            "return",
            "join",
            "edit",
            "set_hero",
        ):
            raise ValueError("Choose leave, sit_out, return, join, edit or set_hero.")
        kind = command["type"]
        allowed = (
            {"type", "seat"}
            | ({"fold_on_turn"} if kind in ("leave", "sit_out") else set())
            | ({"name", "stack", "player_id"} if kind in ("edit", "join") else set())
        )
        if set(command) - allowed:
            raise ValueError("Unsupported seat-change fields.")
        physical = command.get("seat")
        if type(physical) is not int or not 0 <= physical < 6:
            raise ValueError("Choose a physical seat from 0 to 5.")
        if "fold_on_turn" in command and type(command["fold_on_turn"]) is not bool:
            raise ValueError("fold_on_turn must be boolean.")
        with self.hands.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row, data = self._record(db, table_id)
            if row["revision"] != revision:
                raise Conflict("This table changed. Reload before changing seats.")
            _, _, _, hand = self._hand(db, data["current_hand_id"])
            projected = self._project(data, hand)
            current = projected[physical]
            previous = data["pending"].get(str(physical))
            target = copy.deepcopy(previous["target"] if previous else current)
            override = previous["stack_override"] if previous else False
            if kind == "return" and not target["player_id"] and current["player_id"]:
                target = copy.deepcopy(current)
                override = False
            if kind == "set_hero":
                if not target["player_id"]:
                    raise ValueError(
                        "Choose a seated player as hero; an empty seat has no identity."
                    )
                data["hero_id"] = target["player_id"]
            else:
                if kind == "join":
                    if "player_id" in command:
                        raise ValueError(
                            "New occupants receive a fresh identity automatically; omit player_id."
                        )
                    target = {
                        **_empty(physical),
                        "player_id": str(uuid4()),
                        "name": _name(command.get("name")),
                        "stack": _stack(command.get("stack")),
                        "status": "playing",
                    }
                    override = True
                elif kind == "leave":
                    if not target["player_id"]:
                        raise ValueError("That seat is already empty.")
                    target = _empty(physical)
                    override = False
                else:
                    if not target["player_id"]:
                        raise ValueError("Seat a player before changing that seat.")
                    if kind == "edit":
                        if "player_id" in command and command["player_id"] != target["player_id"]:
                            raise ValueError(
                                "Editing preserves identity. Use join to replace a player."
                            )
                        if not ({"name", "stack"} & set(command)):
                            raise ValueError("Supply a name or stack to edit.")
                        if "name" in command:
                            target["name"] = _name(command["name"])
                        if "stack" in command:
                            target["stack"] = _stack(command["stack"])
                            override = True
                    elif kind == "sit_out":
                        target["status"] = "sitting_out"
                    else:
                        target["status"] = "playing"
                if kind in ("leave", "sit_out"):
                    data["seats"][physical]["fold_on_turn"] = command.get("fold_on_turn", False)
                elif kind == "return":
                    data["seats"][physical]["fold_on_turn"] = False
                if target["player_id"] is None and current["player_id"] is None:
                    data["pending"].pop(str(physical), None)
                else:
                    label = "replace" if kind == "join" and current["player_id"] else kind
                    data["pending"][str(physical)] = {
                        "kind": label,
                        "target": target,
                        "stack_override": override,
                    }
            self._write(db, table_id, revision + 1, data)
            row, data = self._record(db, table_id)
            return self._view(db, row, data)

    def next_hand(self, table_id, revision):
        _revision(revision)
        with self.hands.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row, data = self._record(db, table_id)
            if row["revision"] != revision:
                raise Conflict("This table changed. Reload before starting the next hand.")
            _, _, _, source = self._hand(db, data["current_hand_id"])
            if source["status"] != "complete":
                raise ValueError(
                    "Finish the current hand before starting the next hand. Committed chips and all-in eligibility must settle first."
                )
            seats = self._project(data, source)
            for physical, pending in data["pending"].items():
                index = int(physical)
                target = copy.deepcopy(pending["target"])
                if (
                    not pending["stack_override"]
                    and target["player_id"] == seats[index]["player_id"]
                ):
                    target["stack"] = seats[index]["stack"]
                seats[index] = target
            for seat in seats:
                seat["fold_on_turn"] = False
                if seat["player_id"] and seat["stack"] == 0:
                    seat["status"] = "sitting_out"
            participants = [s for s in seats if s["status"] == "playing" and s["stack"] > 0]
            if len(participants) < 2:
                raise ValueError(
                    "Seat or return at least two funded players before starting the next hand."
                )
            ids = [s["player_id"] for s in participants]
            if data["hero_id"] not in ids:
                raise ValueError(
                    "Select a funded playing hero before starting the next hand; hero identity is never reassigned automatically."
                )
            seat_map = [s["seat"] for s in participants]
            button = next(
                (data["button_seat"] + step) % 6
                for step in range(1, 7)
                if (data["button_seat"] + step) % 6 in seat_map
            )
            cfg = HandConfig.model_validate(
                {
                    **data["settings"],
                    "players": [
                        {"id": s["player_id"], "name": s["name"], "stack": s["stack"]}
                        for s in participants
                    ],
                    "button": seat_map.index(button),
                    "hero": ids.index(data["hero_id"]),
                    "hero_cards": [],
                }
            )
            replay(cfg, [])  # Validation before either table or hand write.
            hand_id = str(uuid4())
            db.execute(
                "INSERT INTO hands VALUES(?,?,?,?,?)",
                (hand_id, cfg.model_dump_json(), "[]", 0, datetime.now(UTC).isoformat()),
            )
            db.execute(
                "INSERT INTO table_hand_links VALUES(?,?,?)",
                (hand_id, table_id, json.dumps(seat_map)),
            )
            data.update(
                current_hand_id=hand_id,
                button_seat=button,
                seats=seats,
                pending={},
                history=[*data["history"], hand_id],
            )
            self._write(db, table_id, revision + 1, data)
            _, _, _, result = self._hand(db, hand_id)
            return self._augment(db, result)

    def auto_fold(self, hand_id):
        """Fold only explicitly marked absent current actors, never all-ins.

        Authoritative PokerKit can_fold also governs free-check folds. Every fold
        is a real event with a unique departure ID and increments hand revision.
        This method never deals cards, reveals cards, or mutates a hand config.
        """
        with self.hands.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            link = db.execute(
                "SELECT table_id FROM table_hand_links WHERE hand_id=?", (hand_id,)
            ).fetchone()
            if link is None:
                return None
            _, data = self._record(db, link["table_id"])
            if data["current_hand_id"] != hand_id:
                return None
            row, config, events, view = self._hand(db, hand_id)
            revision = row["revision"]
            changed = False
            while view["actor"] is not None and view["status"] == "playing":
                actor = view["players"][view["actor"]]
                seat = next((s for s in data["seats"] if s["player_id"] == actor["id"]), None)
                if seat is None or not seat["fold_on_turn"] or actor["stack"] == 0:
                    break
                state = replay(config, events)
                if not state.state.can_fold():
                    break
                if len(events) >= 1000:
                    raise ValueError(
                        "Hand event limit reached; automatic departure fold cannot be added."
                    )
                events.append(
                    Event(
                        type="action",
                        action="fold",
                        event_id=f"departure:{link['table_id']}:{revision}",
                    )
                )
                view = replay(config, events).view()
                revision += 1
                changed = True
            if not changed:
                return None
            db.execute(
                "UPDATE hands SET events=?,revision=?,updated_at=? WHERE id=?",
                (
                    json.dumps([event.model_dump() for event in events]),
                    revision,
                    datetime.now(UTC).isoformat(),
                    hand_id,
                ),
            )
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='opponent_belief_observations'"
            ).fetchone():
                db.execute(
                    "DELETE FROM opponent_belief_observations WHERE hand_id=? AND observation_id=?",
                    (hand_id, f"hand:{hand_id}"),
                )
            _, _, _, result = self._hand(db, hand_id)
            return self._augment(db, result)
