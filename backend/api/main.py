"""Loopback-only application. Both interfaces call the same decision service."""

import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import RLock
from time import perf_counter
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from adapters.http import create_mock_router
from backend.decisions.policy import decide
from backend.game.models import AnalysisRequest, Command, HandConfig, HandExport, Replay, Revision
from backend.opponents.beliefs import OpponentStore
from backend.opponents.record import observations
from backend.persistence.store import Conflict, Store
from backend.research.jobs import ResearchJobs, TrainingConfig
from backend.table import TableStore
from backend.tournament import TournamentConfig, TournamentSession

logger = logging.getLogger("poker")
logging.basicConfig(level=logging.INFO, format="%(message)s")


def create_app(db_path: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        yield
        research_jobs.stop()

    app = FastAPI(title="Poker Intelligence", version="0.3.0", lifespan=lifespan)
    app.include_router(create_mock_router())
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    store = Store(db_path or os.environ.get("POKER_DB", "artifacts/poker.db"))
    app.state.store = store
    opponents = OpponentStore(store.path)
    app.state.opponents = opponents
    tables = TableStore(store.path, store)
    app.state.tables = tables

    app_origin = os.environ.get("POKER_APP_ORIGIN")
    allowed_origins = {
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    }
    if app_origin:
        from urllib.parse import urlparse

        parsed = urlparse(app_origin)
        if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port:
            raise ValueError("Bundled app origin must be an explicit loopback port")
        allowed_origins.add(app_origin)
    mutation_lock = RLock()

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            request.method in ("POST", "PUT", "DELETE", "PATCH")
            and origin
            and origin not in allowed_origins
        ):
            return JSONResponse(status_code=403, content={"detail": "Untrusted request origin"})
        if request.method in ("POST", "PUT", "PATCH"):
            body_limit = (
                16 * 1024 * 1024 if request.url.path == "/api/tournaments/import" else 262144
            )
            size = 0
            chunks = []
            async for chunk in request.stream():
                size += len(chunk)
                if size > body_limit:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": f"Request exceeds {body_limit} byte limit"},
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
            view = store.mutate(hand_id, command.revision, command.event)
            return tables.auto_fold(hand_id) or view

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

    class TableChange(BaseModel):
        revision: Annotated[int, Field(ge=0)]
        command: dict

    @app.post("/api/hands/{hand_id}/table")
    def attach_table(hand_id: str):
        with mutation_lock:
            return tables.attach(hand_id)

    @app.get("/api/tables/{table_id}")
    def get_table(table_id: str):
        return tables.get(table_id)

    @app.post("/api/tables/{table_id}/changes")
    def change_table(table_id: str, command: TableChange):
        with mutation_lock:
            table = tables.change(table_id, command.revision, command.command)
            tables.auto_fold(table["current_hand_id"])
            return tables.get(table_id)

    @app.post("/api/tables/{table_id}/next-hand")
    def next_table_hand(table_id: str, command: Revision):
        with mutation_lock:
            return tables.next_hand(table_id, command.revision)

    research_jobs = ResearchJobs(Path(store.path).parent / "research-runs")

    @app.get("/api/research/jobs")
    def list_research_jobs():
        return research_jobs.list()

    @app.post("/api/research/jobs")
    def start_research_job(config: TrainingConfig):
        return research_jobs.start(config)

    @app.get("/api/research/jobs/{job_id}")
    def research_job(job_id: str):
        return research_jobs.get(job_id)

    @app.post("/api/research/jobs/{job_id}/cancel")
    def cancel_research_job(job_id: str):
        return research_jobs.cancel(job_id)

    tournament_dir = Path(store.path).parent / "tournaments"
    tournament_dir.mkdir(parents=True, exist_ok=True)

    def tournament_path(tournament_id):
        try:
            canonical = str(UUID(tournament_id))
        except ValueError as exc:
            raise ValueError("Invalid tournament identifier") from exc
        path = tournament_dir / (canonical + ".json")
        if not path.exists():
            raise KeyError("Tournament not found")
        return path

    def tournament_response(tournament_id, session):
        return {
            "id": tournament_id,
            **session.view(),
            "players": [p.model_dump() for p in session.config.players],
        }

    @app.post("/api/tournaments")
    def new_tournament(config: TournamentConfig):
        session = TournamentSession(config)
        tournament_id = str(uuid4())
        session.save(tournament_dir / (tournament_id + ".json"))
        return tournament_response(tournament_id, session)

    @app.get("/api/tournaments")
    def list_tournaments():
        paths = sorted(
            tournament_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )[:100]
        return [tournament_response(p.stem, TournamentSession.load(p)) for p in paths]

    @app.get("/api/tournaments/{tournament_id}")
    def get_tournament(tournament_id: str):
        return {
            "id": tournament_id,
            **TournamentSession.load(tournament_path(tournament_id)).view(),
        }

    class AdvanceTournament(BaseModel):
        revision: Annotated[int, Field(ge=0)]
        hands: Annotated[int, Field(ge=1, le=20)] = 1

    @app.post("/api/tournaments/{tournament_id}/advance")
    def advance_tournament(tournament_id: str, command: AdvanceTournament):
        with mutation_lock:
            path = tournament_path(tournament_id)
            session = TournamentSession.load(path)
            if session.completed_hands != command.revision:
                raise Conflict("Tournament changed; reload before continuing")
            reports = []
            for _ in range(command.hands):
                if session.complete:
                    break
                reports.append(session.play_next_hand())
                session.save(path)
            return {**tournament_response(tournament_id, session), "recent_hands": reports}

    @app.get("/api/tournaments/{tournament_id}/export")
    def export_tournament(tournament_id: str):
        return TournamentSession.load(tournament_path(tournament_id)).serialize()

    @app.post("/api/tournaments/import")
    def import_tournament(checkpoint: dict):
        session = TournamentSession.load(checkpoint)
        tournament_id = str(uuid4())
        session.save(tournament_dir / (tournament_id + ".json"))
        return tournament_response(tournament_id, session)

    @app.get("/api/research/reports")
    def research_reports():
        root = Path(__file__).resolve().parents[2]
        folder = root / "artifacts" / "reports"
        if not folder.exists():
            folder = root / "research" / "reports"
        allowed = [
            "river",
            "deep-cfr",
            "belief-search",
            "leduc",
            "cfr",
            "tournament",
            "holdem-cfr",
            "recursive-belief",
            "adaptive-kuhn",
        ]
        return {
            name: json.loads((folder / (name + ".json")).read_text())
            for name in allowed
            if (folder / (name + ".json")).exists()
        }

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="copilot")
    return app


app = create_app()
