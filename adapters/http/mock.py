"""Bounded local HTTP simulator. Private dealer state never crosses the observation boundary."""

import random
from copy import deepcopy
from threading import RLock
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import Field, StrictInt, model_validator

from adapters.simulator.local import LocalAdapter
from backend.cards.evaluator import DECK
from backend.game.models import Event, HandConfig, Model


class CreateSession(Model):
    config: HandConfig
    seed: Annotated[StrictInt, Field(ge=0, le=2**32 - 1)] = 42


class SubmitAction(Model):
    revision: Annotated[StrictInt, Field(ge=0)]
    actor: Annotated[StrictInt, Field(ge=0, le=5)]
    event: Event
    action_id: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def action_only(self):
        if self.event.type != "action":
            raise ValueError("Clients submit player actions; only the local dealer supplies cards")
        return self


def create_mock_router(*, max_sessions: int = 32) -> APIRouter:
    """Create an isolated, thread-safe router. No external transport or account exists."""
    if type(max_sessions) is not int or not 1 <= max_sessions <= 32:
        raise ValueError("Mock capacity must be 1..32")
    router = APIRouter(prefix="/api/mock", tags=["local HTTP simulator"])
    lock = RLock()
    sessions: dict[str, tuple[LocalAdapter, int]] = {}

    def lookup(session_id: UUID):
        result = sessions.get(str(session_id))
        if result is None:
            raise HTTPException(404, "Local simulator session not found")
        return result

    def observation(session_id: UUID, *, advance: bool):
        env, seed = lookup(session_id)
        view = env.state()
        if advance:
            for _ in range(3):
                if not view["needs_board"] or view["status"] == "complete":
                    break
                env.advance_board()
                view = env.state()
        if view["status"] == "complete":
            # Completed hands expose settlement, never folded/private hole cards.
            result = {
                key: deepcopy(view[key])
                for key in (
                    "schema_version",
                    "status",
                    "actor",
                    "revision",
                    "board",
                    "payouts",
                    "rake_paid",
                    "pot",
                )
            }
            result["players"] = [
                {key: p[key] for key in ("id", "name", "stack")} for p in view["players"]
            ]
        elif view["actor"] is not None:
            result = env.observation(view["actor"])
            if set(result["known_cards"]) != {str(result["actor"])}:
                raise RuntimeError("Private card boundary failed")
        else:
            # Read-only recovery can observe a pending dealer transition.
            result = deepcopy(view)
            result["hero_cards"] = []
            result["known_cards"] = {}
            result["config"]["hero_cards"] = []
            result["events"] = [e.model_dump() for e in env.events if e.type != "cards"]
        result.update(
            {
                "session_id": str(session_id),
                "seed": seed,
                "transport": "local-http-simulator",
                "external_play_enabled": False,
            }
        )
        return result

    @router.post("/sessions")
    def create(request: CreateSession):
        with lock:
            if len(sessions) >= max_sessions:
                raise HTTPException(
                    429, "Local simulator session capacity reached; delete a completed session"
                )
            rng = random.Random(request.seed)
            fixed = list(request.config.hero_cards)
            deck = [card for card in DECK if card not in fixed]
            drawn = rng.sample(deck, 2 * len(request.config.players) + 5 - len(fixed))
            holes = []
            offset = 0
            for seat in range(len(request.config.players)):
                if seat == request.config.hero and fixed:
                    holes.append(fixed)
                else:
                    holes.append(drawn[offset : offset + 2])
                    offset += 2
            env = LocalAdapter(request.config, holes, drawn[offset : offset + 5])
            session_id = uuid4()
            sessions[str(session_id)] = env, request.seed
            return observation(session_id, advance=False)

    @router.get("/sessions/{session_id}")
    def recovery(session_id: UUID):
        """Read-only snapshot. Does not deal board cards or change revisions."""
        with lock:
            return observation(session_id, advance=False)

    @router.get("/sessions/{session_id}/observation")
    def observe(session_id: UUID):
        with lock:
            return observation(session_id, advance=True)

    @router.post("/sessions/{session_id}/actions")
    def submit(session_id: UUID, request: SubmitAction):
        with lock:
            env, _ = lookup(session_id)
            try:
                ack = env.submit(**request.model_dump(exclude={"event"}), event=request.event)
                return deepcopy(ack)
            except ValueError as error:
                status = 409 if "Stale" in str(error) or "ID reused" in str(error) else 422
                raise HTTPException(status, str(error)) from error

    @router.delete("/sessions/{session_id}")
    def remove(session_id: UUID):
        with lock:
            lookup(session_id)
            del sessions[str(session_id)]
            return {"session_id": str(session_id), "deleted": True}

    return router
