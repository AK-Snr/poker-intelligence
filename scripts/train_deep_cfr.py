"""Reproducible local neural experiments: python -m scripts.train_deep_cfr."""

import argparse
import json
from pathlib import Path

from backend.neural.belief_search import run_belief_experiment
from backend.neural.deep_cfr import DeepCFR, evaluate_opponents
from backend.solvers.kuhn import KuhnCFR, terminal


def open_spiel_reference(policy):
    """Optional independent native C++ best response and policy EV oracle."""
    import pyspiel

    game = pyspiel.load_game("kuhn_poker")
    converted = {}

    def walk(state, cards=(), history=""):
        if state.is_terminal():
            value = terminal(cards, history)
            assert value is not None
            assert state.returns() == [value, -value]
            return
        if state.is_chance_node():
            for card, _ in state.chance_outcomes():
                walk(state.child(card), (*cards, card), history)
            return
        player = state.current_player()
        key = f"{cards[player]}:{history}"
        converted[state.information_state_string()] = list(enumerate(policy[key]))
        for action in state.legal_actions():
            walk(state.child(action), cards, history + "pb"[action])

    walk(game.new_initial_state())
    reference_policy = pyspiel.TabularPolicy(converted)
    return {
        "engine": "OpenSpiel",
        "version": pyspiel.__version__,
        "exploitability": pyspiel.exploitability(game, reference_policy),
        "value_player_zero": pyspiel.expected_returns(
            game.new_initial_state(), reference_policy, -1, True
        )[0],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--traversals", type=int, default=128)
    parser.add_argument("--epochs", type=int, default=250)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--capacity", type=int, default=20000)
    parser.add_argument("--belief-profiles", type=int, default=500)
    parser.add_argument("--belief-epochs", type=int, default=1000)
    parser.add_argument("--skip-belief", action="store_true")
    parser.add_argument(
        "--open-spiel-reference",
        action="store_true",
        help="independent oracle from separately installed optional OpenSpiel",
    )
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    if (
        not 1 <= args.iterations <= 10000
        or not 10 <= args.belief_profiles <= 5000
        or not 1 <= args.belief_epochs <= 10000
    ):
        parser.error("invalid bounded training configuration")
    solver = (
        DeepCFR.load(args.resume)
        if args.resume
        else DeepCFR(
            seed=args.seed, traversals=args.traversals, capacity=args.capacity, epochs=args.epochs
        )
    )
    baseline = KuhnCFR("cfr+").train(10000)
    convergence = []
    remaining = args.iterations
    while remaining:
        count = min(25, remaining)
        solver.train(count)
        report = solver.report()
        convergence.append(
            {key: report[key] for key in ("iterations", "value_player_zero", "exploitability")}
        )
        remaining -= count
    checkpoint = args.output / "models" / "deep-cfr.json"
    solver.save(checkpoint)
    restored = DeepCFR.load(checkpoint)
    if restored.average_policy() != solver.average_policy():
        raise RuntimeError("Deep CFR checkpoint changed policy")
    result = {
        "schema_version": 1,
        "deep_cfr": solver.report(),
        "classical_baseline": baseline.report(),
        "convergence": convergence,
        "checkpoint_roundtrip": True,
        "outperforms_classical_in_this_run": solver.report()["exploitability"]
        < baseline.report()["exploitability"],
        "policy_promotion": False,
        "promotion_reason": "Research experiment only; a single training run does not promote a model.",
        "reference": "https://proceedings.mlr.press/v97/brown19b.html",
    }
    result["classical_baseline"]["exact_opponent_evaluation"] = evaluate_opponents(
        baseline.average_policy()
    )
    if args.open_spiel_reference:
        result["open_spiel_reference"] = open_spiel_reference(solver.average_policy())
    if not args.skip_belief:
        result["public_belief_search"] = run_belief_experiment(
            baseline.average_policy(),
            args.output / "models" / "deep-cfr-belief-value.json",
            seed=solver.seed,
            profiles=args.belief_profiles,
            epochs=args.belief_epochs,
        )
    destination = args.output / "reports" / "deep-cfr.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "report": str(destination),
                "convergence": convergence,
                "classical_exploitability": baseline.report()["exploitability"],
                "policy_promotion": result["policy_promotion"],
                "public_belief_metrics": result.get("public_belief_search", {}).get("metrics"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
