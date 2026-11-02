"""Frozen paired-deal holdout comparison; promotion requires every registered bound positive."""

import argparse
import hashlib
import json
import random
from dataclasses import asdict
from pathlib import Path

from backend.solvers.holdem import HoldemCFR, SampledDeal
from backend.strategy.promotion import compare_paired


def compare(baseline_path, candidate_path, *, deals=256, seed=20261102):
    if (
        type(deals) is not int
        or not 2 <= deals <= 10000
        or type(seed) is not int
        or not 0 <= seed < 2**32
    ):
        raise ValueError("Use 2..10000 paired deals and nonnegative32-bit seed")
    baseline, candidate = HoldemCFR.load(baseline_path), HoldemCFR.load(candidate_path)

    def game(solver):
        data = asdict(solver.abstraction)
        return {k: v for k, v in data.items() if k not in ("nodes_per_traversal", "max_infosets")}

    if game(baseline) != game(candidate):
        raise ValueError("Holdout comparison requires the same game/action/card abstraction")
    population = ("uniform", "check_call", "aggressive")
    protocol = {
        "game": game(baseline),
        "deals": deals,
        "seed": seed,
        "opponents": population,
        "criterion": "Every simultaneous lower improvement bound must be strictly positive",
        "alpha": 0.05,
        "external_play_enabled": False,
    }
    # Freeze protocol before evaluating a single heldout outcome.
    digest = hashlib.sha256(json.dumps(protocol, sort_keys=True).encode()).hexdigest()
    chance = random.Random(seed)
    sampled = [SampledDeal.sample(chance) for _ in range(deals)]
    reports = {}
    for opponent in population:
        differences = []
        base_values = []
        candidate_values = []
        for index, deal in enumerate(sampled):
            values = []
            for solver in (baseline, candidate):
                outcomes = [
                    solver.play(deal, random.Random(seed + 100000 * index + hero), opponent, hero)[
                        "gains"
                    ][hero]
                    for hero in (0, 1)
                ]
                values.append(sum(outcomes) / 2)
            base_values.append(values[0])
            candidate_values.append(values[1])
            differences.append(values[1] - values[0])
        reports[opponent] = {
            **compare_paired(
                differences, stack=baseline.abstraction.stack, comparisons=len(population)
            ),
            "baseline_mean": sum(base_values) / deals,
            "candidate_mean": sum(candidate_values) / deals,
        }
    return {
        "protocol": protocol,
        "protocol_sha256": digest,
        "populations": reports,
        "checkpoint_sha256": {
            label: hashlib.sha256(Path(path).read_bytes()).hexdigest()
            for label, path in [("baseline", baseline_path), ("candidate", candidate_path)]
        },
        "promotion_gate_passed": all(v["candidate_improves"] for v in reports.values()),
        "production_model_modified": False,
        "full_game_gto": False,
        "scope": "Local finite Hold’em abstraction and registered scripted holdouts only; no equilibrium or real-world strength claim",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--deals", type=int, default=256)
    parser.add_argument("--seed", type=int, default=20261102)
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/reports/holdem-promotion.json")
    )
    args = parser.parse_args()
    report = compare(args.baseline, args.candidate, deals=args.deals, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(
        json.dumps(
            {
                "report": str(args.output),
                "promotion_gate_passed": report["promotion_gate_passed"],
                "production_model_modified": False,
            }
        )
    )


if __name__ == "__main__":
    main()
