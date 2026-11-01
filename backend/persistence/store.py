"""SQLite event store: atomic validation, revision checks, and crash recovery."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from backend.game.engine import replay
from backend.game.models import Event, HandConfig, HandExport


class Conflict(ValueError):
    pass


class Store:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                "CREATE TABLE IF NOT EXISTS hands (id TEXT PRIMARY KEY, config TEXT NOT NULL, events TEXT NOT NULL, revision INTEGER NOT NULL, updated_at TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS observations (id TEXT PRIMARY KEY, player_id TEXT NOT NULL, data TEXT NOT NULL)"
            )

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def create(self, config: HandConfig, events: list[Event] | None = None) -> dict:
        events = events or []
        replay(config, events)
        hand_id = str(uuid4())
        with self.connect() as db:
            db.execute(
                "INSERT INTO hands VALUES (?,?,?,?,?)",
                (
                    hand_id,
                    config.model_dump_json(),
                    json.dumps([e.model_dump() for e in events]),
                    0,
                    datetime.now(UTC).isoformat(),
                ),
            )
        return self.get(hand_id)

    def _record(self, db, hand_id):
        row = db.execute("SELECT * FROM hands WHERE id=?", (hand_id,)).fetchone()
        if row is None:
            raise KeyError("Hand not found")
        config = HandConfig.model_validate_json(row["config"])
        events = [Event.model_validate(e) for e in json.loads(row["events"])]
        return row, config, events

    def _view(self, row, config, events):
        view = replay(config, events).view()
        view.update(
            id=row["id"],
            name=config.name,
            revision=row["revision"],
            events=[e.model_dump(exclude_none=True) for e in events],
        )
        return view

    def get(self, hand_id, index=None):
        with self.connect() as db:
            row, config, events = self._record(db, hand_id)
            if index is not None:
                if not 0 <= index <= len(events):
                    raise ValueError("Replay index is outside the hand history")
                events = events[:index]
            return self._view(row, config, events)

    def list(self):
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, config, revision, updated_at FROM hands ORDER BY updated_at DESC LIMIT 100"
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "name": json.loads(r["config"])["name"],
                    "revision": r["revision"],
                    "updated_at": r["updated_at"],
                }
                for r in rows
            ]

    def mutate(self, hand_id, revision: int, event: Event | None):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row, config, events = self._record(db, hand_id)
            if row["revision"] != revision:
                raise Conflict("This hand changed. Reload it before acting.")
            if event is None:
                if not events:
                    raise ValueError("There is no event to undo")
                events.pop()
            else:
                if len(events) >= 1000:
                    raise ValueError("Hand event limit reached")
                events.append(event)
            view = replay(config, events).view()  # fail before write
            db.execute(
                "UPDATE hands SET events=?, revision=?, updated_at=? WHERE id=?",
                (
                    json.dumps([e.model_dump() for e in events]),
                    revision + 1,
                    datetime.now(UTC).isoformat(),
                    hand_id,
                ),
            )
            # Invalidate derived observations in the SAME transaction as the hand
            # edit, so interruption cannot preserve a stale completed-hand profile.
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='opponent_belief_observations'"
            ).fetchone():
                db.execute(
                    "DELETE FROM opponent_belief_observations WHERE hand_id=? AND observation_id=?",
                    (hand_id, f"hand:{hand_id}"),
                )
            view.update(
                id=hand_id,
                name=config.name,
                revision=revision + 1,
                events=[e.model_dump(exclude_none=True) for e in events],
            )
            return view

    def export(self, hand_id):
        with self.connect() as db:
            _, config, events = self._record(db, hand_id)
            return HandExport(config=config, events=events).model_dump()

    def fork(self, hand_id, index, name=None):
        source = self.export(hand_id)
        if not 0 <= index <= len(source["events"]):
            raise ValueError("Fork index is outside the hand history")
        fork_name = name or (source["config"]["name"] + " (variation)")[:100]
        cfg = HandConfig.model_validate({**source["config"], "name": fork_name})
        return self.create(cfg, [Event.model_validate(e) for e in source["events"][:index]])
