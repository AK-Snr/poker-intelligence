"""Experimental chance-sampled CFR for standard two-player limit Leduc.

Six distinct cards JJQQKK, ante 1, bet increments 2/4 and a two-bet cap per
round (opening bet plus one re-raise), matching the original rules:
https://poker.cs.ualberta.ca/publications/UAI05.pdf
Sampling the ordered private/private/public deal without replacement gives an
unbiased chance-sampled full-action CFR update. No Hold'em or GTO claim.
"""

from __future__ import annotations

import itertools
import json
import random
from dataclasses import dataclass, replace
from functools import lru_cache
from math import isfinite
from pathlib import Path

DEALS = tuple(itertools.permutations(range(6), 3))


@dataclass(frozen=True)
class LeducState:
    round: int = 0
    player: int = 0
    contributions: tuple[int, int] = (1, 1)
    round_bets: tuple[int, int] = (0, 0)
    raises: int = 0
    checks: int = 0
    histories: tuple[str, str] = ("", "")
    folded: int | None = None
    complete: bool = False

    @property
    def legal_actions(self) -> tuple[str, ...]:
        if self.complete:
            return ()
        facing = max(self.round_bets) > self.round_bets[self.player]
        return (("f",) if facing else ()) + ("c",) + (("r",) if self.raises < 2 else ())


@lru_cache(maxsize=8192)
def apply_action(state: LeducState, action: str) -> LeducState:
    if action not in state.legal_actions:
        raise ValueError("illegal Leduc action")
    player = state.player
    history = list(state.histories)
    history[state.round] += action
    if action == "f":
        return replace(
            state,
            histories=(history[0], history[1]),
            player=1 - player,
            complete=True,
            folded=player,
        )
    facing = max(state.round_bets) - state.round_bets[player]
    contributions, bets = list(state.contributions), list(state.round_bets)
    payment = facing + ((2 if state.round == 0 else 4) if action == "r" else 0)
    contributions[player] += payment
    bets[player] += payment
    if action == "r":
        return replace(
            state,
            histories=(history[0], history[1]),
            player=1 - player,
            contributions=(contributions[0], contributions[1]),
            round_bets=(bets[0], bets[1]),
            raises=state.raises + 1,
            checks=0,
        )
    finish_round = facing > 0 or state.checks == 1
    if not finish_round:
        return replace(state, histories=(history[0], history[1]), player=1 - player, checks=1)
    if state.round == 1:
        return replace(
            state,
            histories=(history[0], history[1]),
            player=1 - player,
            contributions=(contributions[0], contributions[1]),
            round_bets=(bets[0], bets[1]),
            complete=True,
        )
    return LeducState(
        round=1,
        contributions=(contributions[0], contributions[1]),
        histories=(history[0], history[1]),
    )


def validate_cards(cards):
    if (
        not isinstance(cards, tuple)
        or len(cards) != 3
        or any(type(c) is not int or not 0 <= c < 6 for c in cards)
        or len(set(cards)) != 3
    ):
        raise ValueError("three distinct physical cards from 0..5 required")


def information_key(state: LeducState, cards: tuple[int, int, int]) -> str:
    """Only own rank, exposed board and public betting history enter the key."""
    board = str(cards[2] // 2) if state.round else "-"
    return f"{state.player}|{cards[state.player] // 2}|{board}|{state.histories[0]}/{state.histories[1]}"


def utility(state: LeducState, cards: tuple[int, int, int]) -> float:
    """Player-zero net ante chips; zero-sum, including ties and uncalled bets."""
    if not state.complete:
        raise ValueError("utility requires a terminal state")
    if state.folded is not None:
        return float(state.contributions[1] if state.folded == 1 else -state.contributions[0])
    board = cards[2] // 2
    ranks = [cards[p] // 2 for p in range(2)]
    strengths = [(rank == board, rank) for rank in ranks]
    if strengths[0] == strengths[1]:
        return (state.contributions[1] - state.contributions[0]) / 2
    return float(state.contributions[1] if strengths[0] > strengths[1] else -state.contributions[0])


def _information_action_count(key):
    """Validate a persisted public-history key and recover its action count."""
    if not isinstance(key, str) or len(key) > 64:
        raise ValueError("invalid information key")
    parts = key.split("|")
    if (
        len(parts) != 4
        or parts[0] not in ("0", "1")
        or parts[1] not in ("0", "1", "2")
        or parts[2] not in ("-", "0", "1", "2")
    ):
        raise ValueError("invalid information key")
    histories = parts[3].split("/")
    if len(histories) != 2:
        raise ValueError("invalid public history")
    state = LeducState()
    for action in "".join(histories):
        state = apply_action(state, action)
    if (
        state.complete
        or state.player != int(parts[0])
        or state.histories != tuple(histories)
        or (parts[2] == "-") != (state.round == 0)
    ):
        raise ValueError("inconsistent information key")
    return len(state.legal_actions)


def evaluate(policy: dict[str, list[float]], opponent_uniform: int | None = None) -> float:
    """Exact 120-deal self-play EV; optionally substitute one uniform player.

    Unvisited information sets use uniform actions. This is not exploitability.
    """
    if opponent_uniform not in (None, 0, 1):
        raise ValueError("uniform player must be zero, one or None")

    def walk(state, cards):
        if state.complete:
            return utility(state, cards)
        actions = state.legal_actions
        probabilities = policy.get(information_key(state, cards), [1 / len(actions)] * len(actions))
        if state.player == opponent_uniform:
            probabilities = [1 / len(actions)] * len(actions)
        return sum(
            probability * walk(apply_action(state, action), cards)
            for action, probability in zip(actions, probabilities)
        )

    return sum(walk(LeducState(), cards) for cards in DEALS) / len(DEALS)


class LeducCFR:
    """Seeded chance-sampled vanilla CFR, with simultaneous frozen-policy updates."""

    schema_version = 1

    def __init__(self, seed: int = 17):
        if type(seed) is not int:
            raise ValueError("seed must be an integer")
        self.seed = seed
        self.iterations = 0
        self.rng = random.Random(seed)
        self.regrets: dict[str, list[float]] = {}
        self.strategy_sum: dict[str, list[float]] = {}

    def average_policy(self):
        return {
            key: [value / sum(values) for value in values]
            if sum(values)
            else [1 / len(values)] * len(values)
            for key, values in self.strategy_sum.items()
        }

    def train(self, iterations: int):
        if type(iterations) is not int or not 0 <= iterations <= 1_000_000:
            raise ValueError("iterations must be an integer between zero and one million")
        for _ in range(iterations):
            cards = tuple(self.rng.sample(range(6), 3))
            deltas: dict[str, list[float]] = {}

            def walk(state, reach, cards=cards, deltas=deltas):
                if state.complete:
                    return utility(state, cards)
                key, actions = information_key(state, cards), state.legal_actions
                regret = self.regrets.setdefault(key, [0.0] * len(actions))
                accumulated = self.strategy_sum.setdefault(key, [0.0] * len(actions))
                positive = [max(0.0, value) for value in regret]
                total = sum(positive)
                strategy = (
                    [value / total for value in positive]
                    if total
                    else [1 / len(actions)] * len(actions)
                )
                utilities = []
                player = state.player
                for index, action in enumerate(actions):
                    next_reach = list(reach)
                    next_reach[player] *= strategy[index]
                    utilities.append(walk(apply_action(state, action), next_reach))
                value = sum(p * u for p, u in zip(strategy, utilities))
                delta = deltas.setdefault(key, [0.0] * len(actions))
                for index in range(len(actions)):
                    delta[index] += (
                        reach[1 - player] * (utilities[index] - value) * (1 if player == 0 else -1)
                    )
                    accumulated[index] += reach[player] * strategy[index]
                return value

            walk(LeducState(), [1.0, 1.0])
            for key, delta in deltas.items():
                for index, value in enumerate(delta):
                    self.regrets[key][index] += value
            self.iterations += 1
        return self

    def report(self):
        policy = self.average_policy()
        return {
            "game": "leduc",
            "status": "experimental",
            "algorithm": "chance-sampled vanilla CFR; simultaneous updates",
            "seed": self.seed,
            "iterations": self.iterations,
            "information_sets_visited": len(policy),
            "self_play_value_player_zero": evaluate(policy),
            "player_zero_value_vs_uniform": evaluate(policy, opponent_uniform=1),
            "player_one_value_vs_uniform": -evaluate(policy, opponent_uniform=0),
            "exploitability": None,
            "independent_solver_validation": False,
            "rules": "JJQQKK; ante1; bet2/4; two bet/raise actions per round; no replacement",
            "limitations": "Rules tests do not establish equilibrium convergence. Exact best response not implemented. No Hold'em strategy claim.",
            "references": ["https://poker.cs.ualberta.ca/publications/UAI05.pdf"],
        }

    def save(self, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                {
                    "schema_version": self.schema_version,
                    "game": "leduc",
                    "seed": self.seed,
                    "iterations": self.iterations,
                    "rng_state": self.rng.getstate(),
                    "regrets": self.regrets,
                    "strategy_sum": self.strategy_sum,
                },
                sort_keys=True,
            )
            + "\n"
        )

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text())
        if data.get("schema_version") != cls.schema_version or data.get("game") != "leduc":
            raise ValueError("unsupported checkpoint")
        solver = cls(data["seed"])
        if type(data["iterations"]) is not int or data["iterations"] < 0:
            raise ValueError("invalid iteration count")
        solver.iterations = data["iterations"]
        solver.regrets, solver.strategy_sum = data["regrets"], data["strategy_sum"]
        if set(solver.regrets) != set(solver.strategy_sum):
            raise ValueError("inconsistent checkpoint tables")
        for key in solver.regrets:
            regrets, weights = solver.regrets[key], solver.strategy_sum[key]
            if (
                not isinstance(regrets, list)
                or not isinstance(weights, list)
                or len(regrets) != len(weights)
                or len(regrets) != _information_action_count(key)
            ):
                raise ValueError("invalid action vectors")
            if (
                any(
                    type(value) not in (int, float) or not isfinite(value)
                    for value in regrets + weights
                )
                or min(weights) < 0
            ):
                raise ValueError("invalid checkpoint values")
        rng = data["rng_state"]
        solver.rng.setstate((rng[0], tuple(rng[1]), rng[2]))
        return solver
