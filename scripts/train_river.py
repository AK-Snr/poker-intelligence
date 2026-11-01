"""Train/checkpoint exact finite river abstraction; no global GTO claim."""

import argparse
import json
from pathlib import Path

from backend.solvers.river import RiverCFR, RiverGame


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--budget-ms", type=int, default=120000)
    args = parser.parse_args()
    game = RiverGame(("2c", "3d", "4h", "8s", "9c"), 10, 200, (5, 10, 20))
    solver = RiverCFR(game, (None, None)).train(args.iterations, args.budget_ms)
    report = solver.report()
    Path("artifacts/reports/river.json").write_text(json.dumps(report, indent=2) + "\n")
    solver.save("artifacts/models/river-blueprint.json")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
