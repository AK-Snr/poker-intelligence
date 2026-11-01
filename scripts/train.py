"""Reproducible local Kuhn training: python -m scripts.train --iterations 10000."""

import argparse
import json
from pathlib import Path

from backend.neural.value import train_value_pipeline
from backend.solvers.kuhn import KuhnCFR


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    parser.add_argument("--skip-neural", action="store_true")
    args = parser.parse_args()
    if args.iterations < 1 or args.iterations > 1_000_000:
        parser.error("iterations must be between 1 and 1,000,000")
    reports = []
    strongest = None
    for variant in ("cfr", "cfr+", "dcfr"):
        solver = KuhnCFR(variant).train(args.iterations)
        solver.save(args.output / "models" / f"kuhn-{variant.replace('+', 'plus')}.json")
        report = solver.report()
        reports.append(report)
        if strongest is None or report["exploitability"] < strongest.report()["exploitability"]:
            strongest = solver
    result = {
        "schema_version": 1,
        "deterministic": True,
        "chance": "all six deals enumerated; no RNG needed for CFR",
        "seed": args.seed,
        "solvers": reports,
        "references": [
            "https://github.com/google-deepmind/open_spiel/blob/master/open_spiel/python/algorithms/cfr.py",
            "https://arxiv.org/abs/1809.04040",
            "https://www.csd.cs.cmu.edu/sites/default/files/phd-thesis/CMU-CS-22-144.pdf",
        ],
    }
    if not args.skip_neural:
        assert strongest is not None
        result["neural"] = train_value_pipeline(
            strongest, args.output / "models" / "kuhn-value.npz", args.seed
        )
    destination = args.output / "reports" / "cfr.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "report": str(destination),
                "solvers": [
                    {
                        k: r[k]
                        for k in (
                            "variant",
                            "iterations",
                            "value_player_zero",
                            "exploitability",
                        )
                    }
                    for r in reports
                ],
                "neural": result.get("neural"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
