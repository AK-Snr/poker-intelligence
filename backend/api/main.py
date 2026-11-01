"""Loopback-only application. Both interfaces call the same decision service."""

import json
import logging
import os
from pathlib import Path
from threading import RLock
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.decisions.policy import decide
from backend.game.models import AnalysisRequest, Command, HandConfig, HandExport, Replay, Revision
from backend.opponents.beliefs import OpponentStore
from backend.opponents.record import observations
from backend.persistence.store import Conflict, Store

logger = logging.getLogger("poker")
logging.basicConfig(level=logging.INFO, format="%(message)s")


def create_app(db_path: str | None = None) -> FastAPI:
    app = FastAPI(title="Poker Intelligence", version="0.1.0")
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    store = Store(db_path or os.environ.get("POKER_DB", "artifacts/poker.db"))
    app.state.store = store
    opponents = OpponentStore(store.path)
    app.state.opponents = opponents

    mutation_lock = RLock()

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            request.method in ("POST", "PUT", "DELETE", "PATCH")
            and origin
            and origin
            not in (
                "http://localhost:8000",
                "http://127.0.0.1:8000",
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:5174",
                "http://127.0.0.1:5174",
            )
        ):
            return JSONResponse(status_code=403, content={"detail": "Untrusted request origin"})
        if request.method in ("POST", "PUT", "PATCH"):
            size = 0
            chunks = []
            async for chunk in request.stream():
                size += len(chunk)
                if size > 262144:
                    return JSONResponse(
                        status_code=413, content={"detail": "Request exceeds 256 KiB limit"}
                    )
                chunks.append(chunk)
            request._body = b"".join(chunks)
        started = perf_counter()
        request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        logger.info(
            json.dumps(
                {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "elapsed_ms": round((perf_counter() - started) * 1000, 2),
                }
            )
        )
        return response

    @app.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError):
        return JSONResponse(
            status_code=409 if isinstance(exc, Conflict) else 422, content={"detail": str(exc)}
        )

    @app.exception_handler(KeyError)
    async def missing(request: Request, exc: KeyError):
        return JSONResponse(status_code=404, content={"detail": "Hand not found"})

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "schema_version": 1,
            "external_play_enabled": False,
            "strategy": "Approximate Hold’em; independently tested Kuhn CFR research",
        }

    @app.get("/api/hands")
    def hands():
        return store.list()

    @app.post("/api/hands")
    def create(config: HandConfig):
        return store.create(config)

    @app.post("/api/hands/import")
    def import_hand(data: HandExport):
        return store.create(data.config, data.events)

    @app.get("/api/hands/{hand_id}")
    def get(hand_id: str):
        return store.get(hand_id)

    @app.post("/api/hands/{hand_id}/events")
    def event(hand_id: str, command: Command):
        with mutation_lock:
            return store.mutate(hand_id, command.revision, command.event)

    @app.post("/api/hands/{hand_id}/undo")
    def undo(hand_id: str, command: Revision):
        with mutation_lock:
            return store.mutate(hand_id, command.revision, None)

    @app.post("/api/hands/{hand_id}/replay")
    def replay_hand(hand_id: str, command: Replay):
        return store.get(hand_id, command.index)

    @app.post("/api/hands/{hand_id}/fork")
    def fork(hand_id: str, command: Replay):
        return store.fork(hand_id, command.index, command.name)

    @app.get("/api/hands/{hand_id}/export")
    def export(hand_id: str):
        return store.export(hand_id)

    @app.post("/api/hands/{hand_id}/analyze")
    def analyze(hand_id: str, command: AnalysisRequest):
        view = store.get(hand_id)
        if view["revision"] != command.revision:
            raise Conflict("Analysis revision is stale. Reload the hand.")
        decision = decide(view, command)
        logger.info(
            json.dumps(
                {
                    "type": "decision",
                    "hand_id": hand_id,
                    "revision": view["revision"],
                    "model": decision["model"],
                    "seed": decision["seed"],
                    "action": decision["action"],
                    "amount": decision["amount"],
                    "samples": decision["equity"]["samples"],
                    "elapsed_ms": decision["elapsed_ms"],
                }
            )
        )
        return decision

    @app.get("/api/opponents/{player_id}")
    def profile(player_id: str):
        return opponents.profile(player_id)

    @app.get("/api/opponents/{player_id}/export")
    def export_observations(player_id: str):
        return opponents.export(player_id)

    @app.post("/api/opponents/{player_id}/observe")
    def observe(player_id: str, observation: dict):
        return opponents.observe(player_id, observation)

    @app.post("/api/opponents/{player_id}/import")
    def import_observations(player_id: str, data: list[dict]):
        return {"imported": opponents.import_observations(player_id, data)}

    @app.delete("/api/opponents/{player_id}")
    def reset_observations(player_id: str):
        opponents.reset(player_id)
        return {"reset": True}

    @app.post("/api/hands/{hand_id}/record-opponents")
    def record_opponents(hand_id: str, command: Revision):
        with mutation_lock:
            view = store.get(hand_id)
            if view["revision"] != command.revision:
                raise Conflict("Hand revision is stale")
            data = HandExport.model_validate(store.export(hand_id))
            derived = observations(hand_id, data.config, data.events)
            for player_id, observation in derived:
                opponents.observe(player_id, observation)
            return {"profiles": [opponents.profile(p) for p, _ in derived]}

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="copilot")
    return app


app = create_app()
