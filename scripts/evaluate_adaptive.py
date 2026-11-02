"""Measured labelled-training/independent-holdout Kuhn adaptation study."""

import json
from pathlib import Path

import numpy as np

from backend.solvers.kuhn import KEYS, KuhnCFR, evaluate
from backend.strategy.adaptive import BayesianOpponent, constrained_response


def main():
    baseline = KuhnCFR("cfr+").train(5000).average_policy()
    model = BayesianOpponent()
    rng = np.random.default_rng(17)
    for key in KEYS:
        if len(key.split(":")[1]) % 2 == 1:
            for action in rng.binomial(1, 0.95, 500):
                model.observe(key, int(action))
    result = constrained_response(baseline, model.policy(), max_worst_case_loss=0.1, grid=100)
    heldouts = []
    for p in (0.75, 0.85, 0.90, 0.99):
        population = {
            k: [1 - p, p] if len(k.split(":")[1]) % 2 == 1 else v for k, v in baseline.items()
        }
        challenger = population.copy()
        challenger.update(
            {k: v for k, v in result["policy"].items() if len(k.split(":")[1]) % 2 == 0}
        )
        heldouts.append(
            {
                "opponent_bet_call_probability": p,
                "baseline_value": evaluate(population),
                "challenger_value": evaluate(challenger),
                "gain": evaluate(challenger) - evaluate(population),
            }
        )
    report = {
        **result,
        "labelled_training_observations": sum(sum(v) for v in model.counts.values()),
        "posterior": model.uncertainty(),
        "independent_heldout": heldouts,
        "evaluation": "Exact all-deal policy values, separate scripted opponent profiles, no Monte Carlo uncertainty",
        "holdem_strategy_promoted": False,
    }
    path = Path("artifacts/reports/adaptive-kuhn.json")
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {
                "report": str(path),
                "gains": [r["gain"] for r in heldouts],
                "worst_case_value": report["worst_case_value"],
            }
        )
    )


if __name__ == "__main__":
    main()
