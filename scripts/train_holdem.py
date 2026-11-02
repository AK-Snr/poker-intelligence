"""Bounded local all-street HU Hold'em CFR: python -m scripts.train_holdem."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from backend.solvers.holdem import HoldemAbstraction, HoldemCFR


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--stack", type=int, default=12)
    parser.add_argument("--small-blind", type=int, default=1)
    parser.add_argument("--big-blind", type=int, default=2)
    parser.add_argument("--button", type=int, choices=(0, 1), default=0)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--bet-fractions", type=float, nargs="*", default=[0.5, 1.0])
    parser.add_argument("--raises-per-street", type=int, default=2)
    parser.add_argument("--cards", choices=("exact", "rank_texture"), default="rank_texture")
    parser.add_argument("--no-all-in", action="store_true")
    parser.add_argument("--nodes-per-traversal", type=int, default=2000)
    parser.add_argument("--max-infosets", type=int, default=25000)
    parser.add_argument("--evaluation-hands", type=int, default=64)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    solver = (
        HoldemCFR.load(args.resume)
        if args.resume
        else HoldemCFR(
            HoldemAbstraction(
                stack=args.stack,
                small_blind=args.small_blind,
                big_blind=args.big_blind,
                button=args.button,
                bet_fractions=tuple(args.bet_fractions),
                include_all_in=not args.no_all_in,
                raises_per_street=args.raises_per_street,
                cards=args.cards,
                nodes_per_traversal=args.nodes_per_traversal,
                max_infosets=args.max_infosets,
            ),
            seed=args.seed,
        )
    )
    started = perf_counter()
    solver.train(args.iterations)
    training_seconds = perf_counter() - started
    checkpoint = args.output / "models" / "holdem-cfr.json"
    solver.save(checkpoint)
    restored = HoldemCFR.load(checkpoint)
    if (
        solver.regrets != restored.regrets
        or solver.strategy_sum != restored.strategy_sum
        or solver.rng.getstate() != restored.rng.getstate()
    ):
        raise RuntimeError("Hold'em checkpoint roundtrip changed training state")
    report = solver.report()
    evaluation_started = perf_counter()
    report["evaluation"] = restored.evaluate(args.evaluation_hands, seed=solver.seed + 1000000)
    report["runtime"] = {
        "training_seconds": training_seconds,
        "evaluation_seconds": perf_counter() - evaluation_started,
        "total_seconds": perf_counter() - started,
    }
    report["checkpoint_roundtrip"] = True
    destination = args.output / "reports" / "holdem-cfr.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "report": str(destination),
                "information_sets": report["information_sets"],
                "completed_traversals": report["completed_traversals"],
                "aborted_traversals": report["aborted_traversals"],
                "street_visits": report["street_visits"],
                "runtime": report["runtime"],
                "evaluation": report["evaluation"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
