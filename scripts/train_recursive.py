"""Train and independently evaluate Kuhn recursive belief learning/search."""

import argparse
import json
from pathlib import Path

import numpy as np

from backend.neural.belief_search import PublicBelief
from backend.neural.recursive import (
    conditional_values,
    recursive_policy,
    solve,
    subgame_report,
    train_recursive,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--episodes", type=int, default=20)
    parser.add_argument("--epochs", type=int, default=200)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/reports/recursive-belief.json")
    )
    parser.add_argument(
        "--checkpoint", type=Path, default=Path("artifacts/models/recursive-belief.json")
    )
    args = parser.parse_args()
    model, report = train_recursive(
        rounds=args.rounds, episodes=args.episodes, epochs=args.epochs, seed=args.seed
    )
    model.save(args.checkpoint)
    # Entire beliefs disjoint from self-play training; exact BR checks policy quality.
    rng = np.random.default_rng(args.seed + 100000)
    results = []
    for _ in range(12):
        state = PublicBelief("", tuple(rng.dirichlet(np.ones(6) * 2)))
        reference = solve(state, 500)
        searched = recursive_policy(state, model, 200, depth=1)
        full = solve(state, 200)
        results.append(
            {
                "reference": subgame_report(state, reference),
                "neural_depth_one": subgame_report(state, searched),
                "classical_full_tree": subgame_report(state, full),
                "private_value_rmse": float(
                    np.sqrt(
                        np.mean((model.predict(state) - conditional_values(state, reference)) ** 2)
                    )
                ),
            }
        )
    report["independent_heldout"] = results
    report["promoted"] = False
    report["evaluation"] = (
        "Exact information-set-consistent Kuhn best responses of composed recursive execution; finite reference CFR, distinct heldout prior seed"
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(
        json.dumps(
            {
                "output": str(args.output),
                "training_examples": report["training_examples"],
                "heldout_neural_exploitability": float(
                    np.mean([r["neural_depth_one"]["exploitability"] for r in results])
                ),
                "heldout_classical_exploitability": float(
                    np.mean([r["classical_full_tree"]["exploitability"] for r in results])
                ),
                "promoted": False,
            }
        )
    )


if __name__ == "__main__":
    main()
