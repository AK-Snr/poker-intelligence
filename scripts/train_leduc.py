"""Experimental Leduc training: python -m scripts.train_leduc --iterations 5000."""

import argparse
import json
from pathlib import Path

from backend.solvers.leduc import (
    DEALS,
    LeducCFR,
    LeducState,
    apply_action,
    information_key,
    utility,
)


def open_spiel_reference(solver, reference_iterations=200):
    """Optional oracle installed separately; exhaustive state/payoff comparison.

    OpenSpiel's native exploitability is NashConv/2 (also verified by the known
    uniform Kuhn value 11/24). No package is installed by this function.
    """
    import pyspiel

    game = pyspiel.load_game("leduc_poker")
    profile = solver.average_policy()
    converted = {}
    counters = {"decision_states_checked": 0, "terminal_states_checked": 0}
    mapping = {"f": 0, "c": 1, "r": 2}

    def compare(local, reference, cards):
        if reference.is_chance_node():
            remaining = dict(reference.chance_outcomes())
            assert cards[2] in remaining and remaining[cards[2]] == 0.25
            reference = reference.child(cards[2])
        assert local.complete == reference.is_terminal()
        if local.complete:
            assert reference.returns() == [utility(local, cards), -utility(local, cards)]
            counters["terminal_states_checked"] += 1
            return
        assert local.player == reference.current_player()
        actions = local.legal_actions
        assert [mapping[action] for action in actions] == reference.legal_actions()
        key = information_key(local, cards)
        probabilities = profile.get(key, [1 / len(actions)] * len(actions))
        converted[reference.information_state_string()] = list(
            zip([mapping[a] for a in actions], probabilities)
        )
        counters["decision_states_checked"] += 1
        for action in actions:
            compare(apply_action(local, action), reference.child(mapping[action]), cards)

    for cards in DEALS:
        reference = game.new_initial_state()
        assert dict(reference.chance_outcomes())[cards[0]] == 1 / 6
        reference.apply_action(cards[0])
        assert dict(reference.chance_outcomes())[cards[1]] == 1 / 5
        reference.apply_action(cards[1])
        compare(LeducState(), reference, cards)
    policy = pyspiel.TabularPolicy(converted)
    reference_solver = pyspiel.CFRSolver(game)
    for _ in range(reference_iterations):
        reference_solver.evaluate_and_update_policy()
    return {
        "engine": "OpenSpiel",
        "version": pyspiel.__version__,
        "ordered_deals_checked": len(DEALS),
        **counters,
        "exploitability": pyspiel.exploitability(game, policy),
        "exploitability_units": "ante chips per hand; NashConv/2",
        "uniform_policy_exploitability": pyspiel.exploitability(game, pyspiel.UniformPolicy()),
        "self_play_value_player_zero": pyspiel.expected_returns(
            game.new_initial_state(), policy, -1, True
        )[0],
        "reference_cfr_iterations": reference_iterations,
        "reference_cfr_exploitability": pyspiel.exploitability(
            game, reference_solver.average_policy()
        ),
        "reference_cfr_value_player_zero": pyspiel.expected_returns(
            game.new_initial_state(), reference_solver.average_policy(), -1, True
        )[0],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    parser.add_argument(
        "--open-spiel-reference",
        action="store_true",
        help="validate against optional independently installed OpenSpiel",
    )
    args = parser.parse_args()
    if not 1 <= args.iterations <= 1_000_000:
        parser.error("iterations must be between one and one million")
    solver = LeducCFR(args.seed).train(args.iterations)
    solver.save(args.output / "models" / "leduc-cfr.json")
    result = solver.report()
    if args.open_spiel_reference:
        result["open_spiel_reference"] = open_spiel_reference(solver)
        result["exploitability"] = result["open_spiel_reference"]["exploitability"]
        result["independent_solver_validation"] = True
        result["limitations"] = (
            "Experimental chance-sampled training; exact exploitability measured using optional OpenSpiel native best response. No Hold'em strategy claim."
        )
    destination = args.output / "reports" / "leduc.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
