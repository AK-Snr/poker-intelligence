"""Reproducible actual decision workloads, separate from model quality claims."""

import argparse
import cProfile
import json
import platform
from pathlib import Path
from time import perf_counter

import numpy as np

from backend.decisions.policy import decide
from backend.game.engine import replay
from backend.game.models import AnalysisRequest, HandConfig, Player


def run(repetitions=30):
    results = {}
    for samples, mode in [(1000, "fast"), (10000, "deep")]:
        timings = []
        for n in (2, 6):
            cfg = HandConfig(
                players=[Player(id=str(i), name=str(i)) for i in range(n)],
                hero=0 if n == 2 else 3,
                hero_cards=["As", "Kh"],
            )
            view = replay(cfg, []).view()
            view["revision"] = 0
            for i in range(repetitions):
                start = perf_counter()
                result = decide(view, AnalysisRequest(revision=0, samples=samples, seed=i))
                timings.append((perf_counter() - start) * 1000)
                assert result["equity"]["converged"]
        results[mode] = {
            "samples": samples,
            "workloads": repetitions * 2,
            "latency_ms": {f"p{p}": float(np.percentile(timings, p)) for p in (50, 95, 99)},
            "max_ms": max(timings),
            "target_ms": 1000 if mode == "fast" else 3000,
        }
        results[mode]["target_met"] = results[mode]["max_ms"] < results[mode]["target_ms"]
    return {
        "schema_version": 1,
        "seed_sequence": f"0..{repetitions - 1}",
        "platform": platform.platform(),
        "python": platform.python_version(),
        "modes": results,
        "limitations": [
            "Warm in-process preflop workloads, uniform opponent ranges; excludes UI/network latency.",
            "Targets are local measurements, not guarantees on other hardware.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repetitions", type=int, default=30)
    args = parser.parse_args()
    profiler = cProfile.Profile()
    profiler.runcall(run, 1)
    report = run(args.repetitions)
    Path("artifacts/reports").mkdir(parents=True, exist_ok=True)
    profiler.dump_stats("artifacts/reports/decision-profile.pstats")
    Path("artifacts/reports/performance.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
