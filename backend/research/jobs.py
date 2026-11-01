"""Single local neural experiment at a time; atomic status and resumable state."""

import json
from pathlib import Path
from threading import Event, RLock, Thread
from typing import Any
from uuid import UUID, uuid4

from pydantic import Field

from backend.game.models import Model
from backend.neural.belief_search import run_belief_experiment
from backend.neural.deep_cfr import DeepCFR
from backend.persistence.store import Conflict
from backend.solvers.kuhn import KuhnCFR


class TrainingConfig(Model):
    iterations: int = Field(default=20, ge=1, le=100)
    traversals: int = Field(default=32, ge=10, le=128)
    epochs: int = Field(default=100, ge=20, le=300)
    seed: int = Field(default=17, ge=0, le=2**32 - 1)
    belief_search: bool = True
    resume_id: str | None = None


class ResearchJobs:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.active: str | None = None
        self.cancel_event = Event()

    def path(self, job_id):
        try:
            canonical = str(UUID(job_id))
        except ValueError as exc:
            raise ValueError("Invalid experiment identifier") from exc
        return self.folder / canonical

    def _write(self, info):
        path = self.path(info["id"]) / "status.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(info, indent=2, allow_nan=False))
        temp.replace(path)

    def get(self, job_id):
        path = self.path(job_id) / "status.json"
        if not path.exists():
            raise KeyError("Experiment not found")
        info = json.loads(path.read_text())
        with self.lock:
            if info["status"] in ("running", "queued") and self.active != job_id:
                info["status"] = "interrupted"
                self._write(info)
        return info

    def list(self):
        return [
            self.get(p.parent.name)
            for p in sorted(
                self.folder.glob("*/status.json"), key=lambda p: p.stat().st_mtime, reverse=True
            )[:20]
        ]

    def cancel(self, job_id):
        with self.lock:
            if self.active == job_id:
                self.cancel_event.set()
        return self.get(job_id)

    def stop(self):
        self.cancel_event.set()

    def start(self, config: TrainingConfig):
        with self.lock:
            if self.active is not None:
                raise Conflict("A local experiment is already running")
            resume = self.path(config.resume_id) / "checkpoint.json" if config.resume_id else None
            if resume is not None and not resume.exists():
                raise ValueError("Resume checkpoint is unavailable")
            job_id = str(uuid4())
            folder = self.path(job_id)
            folder.mkdir()
            info: dict[str, Any] = {
                "id": job_id,
                "status": "queued",
                "config": config.model_dump(),
                "completed_iterations": 0,
                "target_iterations": config.iterations,
                "result": None,
                "error": None,
            }
            self._write(info)
            self.active = job_id
            self.cancel_event.clear()

        def run():
            try:
                info["status"] = "running"
                self._write(info)
                solver = (
                    DeepCFR.load(resume)
                    if resume
                    else DeepCFR(
                        seed=config.seed, traversals=config.traversals, epochs=config.epochs
                    )
                )
                start_iterations = solver.iterations
                for step in range(config.iterations):
                    if self.cancel_event.is_set():
                        break
                    solver.train(1)
                    info["completed_iterations"] = step + 1
                    self._write(info)
                    if step % 5 == 0 or step + 1 == config.iterations:
                        checkpoint = folder / "checkpoint.tmp"
                        solver.save(checkpoint)
                        checkpoint.replace(folder / "checkpoint.json")
                checkpoint = folder / "checkpoint.tmp"
                solver.save(checkpoint)
                checkpoint.replace(folder / "checkpoint.json")
                baseline = KuhnCFR("cfr+").train(2000)
                info["result"] = {
                    "deep_cfr": solver.report(),
                    "classical_baseline": baseline.report(),
                    "policy_promotion": False,
                    "starting_iterations": start_iterations,
                    "scope": "Kuhn Deep CFR research; exact exploitability, no Hold’em neural claim",
                }
                if config.belief_search and not self.cancel_event.is_set():
                    info["result"]["public_belief_search"] = run_belief_experiment(
                        baseline.average_policy(),
                        folder / "belief-value.json",
                        config.seed,
                        profiles=100,
                        epochs=300,
                    )
                info["status"] = "cancelled" if self.cancel_event.is_set() else "complete"
            except Exception as exc:  # noqa: BLE001 - background boundary must persist all failures
                info["status"] = "error"
                info["error"] = str(exc)
            finally:
                self._write(info)
                with self.lock:
                    self.active = None

        Thread(target=run, name="poker-neural-experiment", daemon=True).start()
        return info
