"""Exact finite river betting-abstraction CFR+, not full-game Hold'em GTO.

All concrete holdings in both PUBLIC ranges are retained. Joint chance weights
condition on disjoint cards. Private information sets contain only own holdings
and public betting history. Betting abstraction: check, selected bet sizes, and
fold/call responses (one bet, no re-raise). Exact best responses certify only this
finite abstraction. Utilities allocate half the existing pot to each player;
adding half-pot converts player-zero utility to forward chip EV.
"""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import numpy as np

from backend.cards.evaluator import DECK, rank, validate_cards
from backend.ranges.weighted import expand


@dataclass(frozen=True)
class RiverGame:
    board: tuple[str, ...]
    pot: int
    stack: int
    bet_sizes: tuple[int, ...]
    check_response: bool = True

    def __post_init__(self):
        validate_cards(self.board)
        if len(self.board) != 5 or type(self.pot) is not int or self.pot <= 0:
            raise ValueError("River game needs five board cards and a positive integer pot")
        if type(self.stack) is not int or self.stack <= 0:
            raise ValueError("Effective stack must be a positive integer")
        if (
            not self.bet_sizes
            or len(self.bet_sizes) > 5
            or len(set(self.bet_sizes)) != len(self.bet_sizes)
        ):
            raise ValueError("Supply 1–5 distinct bet sizes")
        if any(type(b) is not int or not 0 < b <= self.stack for b in self.bet_sizes):
            raise ValueError("Bet sizes must be positive integers within effective stacks")

    def actions(self, history: tuple[str, ...]) -> tuple[str, ...]:
        if history == () or (history == ("check",) and self.check_response):
            return ("check", *(f"bet:{b}" for b in self.bet_sizes))
        if history and history[-1].startswith("bet:"):
            return ("fold", "call")
        return ()

    def actor(self, history):
        return len(history) % 2

    def terminal(self, history) -> tuple[str, float] | None:
        if not history:
            return None
        last = history[-1]
        if last == "fold":
            bettor = (len(history) - 2) % 2
            return "constant", self.pot / 2 * (1 if bettor == 0 else -1)
        if last == "call":
            return "showdown", self.pot / 2 + int(history[-2].split(":")[1])
        if last == "check" and (len(history) == 2 or not self.check_response):
            return "showdown", self.pot / 2
        return None


class RiverCFR:
    def __init__(
        self,
        game: RiverGame,
        ranges: tuple[dict[str, float] | None, dict[str, float] | None],
        dead: tuple[str, ...] = (),
    ):
        validate_cards(list(game.board) + list(dead))
        self.game = game
        self.dead = dead
        blocked = set(game.board + dead)
        uniform = {
            a + b: 1.0
            for i, a in enumerate(DECK)
            for b in DECK[i + 1 :]
            if a not in blocked and b not in blocked
        }
        pools = [expand(r if r is not None else uniform, blocked) for r in ranges]
        self.hands = [tuple(p[0] for p in pool) for pool in pools]
        self.weights = [np.array([p[1] for p in pool], dtype=np.float64) for pool in pools]
        self.weights = [w / w.sum() for w in self.weights]
        masks = [
            np.array([sum(1 << DECK.index(c) for c in h) for h in hs], dtype=np.uint64)
            for hs in self.hands
        ]
        self.compatible = (masks[0][:, None] & masks[1][None, :]) == 0
        self.z = float(self.weights[0] @ self.compatible @ self.weights[1])
        if self.z <= 0:
            raise ValueError("Public ranges have no compatible joint holdings")
        ranks = [np.array([rank(list(h) + list(game.board)) for h in hs]) for hs in self.hands]
        self.showdown = np.sign(ranks[1][None, :] - ranks[0][:, None]) * self.compatible
        self.compatible = self.compatible.astype(float)
        self.regrets: dict[tuple[str, ...], np.ndarray] = {}
        self.strategy_sum: dict[tuple[str, ...], np.ndarray] = {}

        def build(history):
            if game.terminal(history) is not None:
                return
            actions = game.actions(history)
            n = len(self.hands[game.actor(history)])
            self.regrets[history] = np.zeros((n, len(actions)))
            self.strategy_sum[history] = np.zeros((n, len(actions)))
            for a in actions:
                build(history + (a,))

        build(())
        self.iterations = 0

    def policy(self, average=False):
        result = {}
        for h, regret in self.regrets.items():
            positive = self.strategy_sum[h] if average else np.maximum(0, regret)
            totals = positive.sum(axis=1, keepdims=True)
            result[h] = np.divide(
                positive,
                totals,
                out=np.full_like(positive, 1 / positive.shape[1]),
                where=totals > 0,
            )
        return result

    def _terminal(self, terminal, reach, player):
        kind, value = terminal
        matrix = self.showdown if kind == "showdown" else self.compatible
        if player == 0:
            return value * (matrix @ (self.weights[1] * reach[1]))
        return -value * (matrix.T @ (self.weights[0] * reach[0]))

    def train(self, iterations=1000, deadline_ms=3000):
        if type(iterations) is not int or not 1 <= iterations <= 100000:
            raise ValueError("Use 1–100000 iterations")
        if not 1 <= deadline_ms <= 120000:
            raise ValueError("Budget must be 1–120000 ms")
        start = perf_counter()
        ones = [np.ones(len(h)) for h in self.hands]
        for _ in range(iterations):
            if self.iterations and (perf_counter() - start) * 1000 >= deadline_ms:
                break
            self.iterations += 1
            for updating in range(2):
                policy = self.policy()

                def walk(h, reach, updating=updating, policy=policy):
                    end = self.game.terminal(h)
                    if end is not None:
                        return self._terminal(end, reach, updating)
                    actor = self.game.actor(h)
                    children = []
                    for a, action in enumerate(self.game.actions(h)):
                        next_reach = list(reach)
                        next_reach[actor] = reach[actor] * policy[h][:, a]
                        children.append(walk(h + (action,), next_reach))
                    values = np.stack(children, axis=1)
                    if actor == updating:
                        value = (values * policy[h]).sum(axis=1)
                        self.regrets[h] = np.maximum(0, self.regrets[h] + values - value[:, None])
                        self.strategy_sum[h] += self.iterations * reach[actor][:, None] * policy[h]
                        return value
                    return values.sum(axis=1)

                walk((), ones)
        return self

    def value(self, policy=None):
        policy = self.policy(True) if policy is None else policy

        def walk(h, reach):
            end = self.game.terminal(h)
            if end is not None:
                return self._terminal(end, reach, 0)
            actor = self.game.actor(h)
            children = []
            for a, action in enumerate(self.game.actions(h)):
                nr = list(reach)
                nr[actor] = reach[actor] * policy[h][:, a]
                children.append(walk(h + (action,), nr))
            v = np.stack(children, axis=1)
            return (v * policy[h]).sum(axis=1) if actor == 0 else v.sum(axis=1)

        return float(self.weights[0] @ walk((), [np.ones(len(h)) for h in self.hands]) / self.z)

    def best_response(self, player, policy=None):
        if player not in (0, 1):
            raise ValueError("Player must be zero or one")
        policy = self.policy(True) if policy is None else policy

        def walk(h, opponent_reach):
            end = self.game.terminal(h)
            if end is not None:
                reach = [np.ones(len(hands)) for hands in self.hands]
                reach[1 - player] = opponent_reach
                return self._terminal(end, reach, player)
            actor = self.game.actor(h)
            values = np.stack(
                [
                    walk(
                        h + (a,),
                        opponent_reach if actor == player else opponent_reach * policy[h][:, i],
                    )
                    for i, a in enumerate(self.game.actions(h))
                ],
                axis=1,
            )
            return values.max(axis=1) if actor == player else values.sum(axis=1)

        return float(self.weights[player] @ walk((), np.ones(len(self.hands[1 - player]))) / self.z)

    def report(self):
        br = [self.best_response(p) for p in (0, 1)]
        return {
            "model": "holdem-river-cfrplus-v1",
            "iterations": self.iterations,
            "value_player_zero": self.value(),
            "best_responses": br,
            "exploitability": sum(br) / 2,
            "exploitability_units": "chips/hand; NashConv/2 within specified river abstraction only",
            "public_range_combos": [len(h) for h in self.hands],
            "bet_sizes": list(self.game.bet_sizes),
            "board": list(self.game.board),
            "pot": self.game.pot,
            "effective_stack": self.game.stack,
            "check_response": self.game.check_response,
            "limitations": [
                "River only, one bet then fold/call; re-raises and future streets omitted.",
                "Exact certification applies to supplied public ranges and action abstraction, not global Hold’em.",
            ],
        }

    def query(self, cards, history=()):
        validate_cards(cards)
        player = self.game.actor(history)
        canonical = tuple(sorted(cards))
        try:
            index = self.hands[player].index(canonical)
        except ValueError as exc:
            raise ValueError("Acting hand has no positive public-prior weight") from exc
        return dict(zip(self.game.actions(history), self.policy(True)[history][index].tolist()))

    def action_values(self, cards, history=()):
        """Conditional forward EV at an information set, using average continuation."""
        player = self.game.actor(history)
        index = self.hands[player].index(tuple(sorted(cards)))
        policy = self.policy(True)
        opponent_reach = np.ones(len(self.hands[1 - player]))
        prefix: tuple[str, ...] = ()
        for action in history:
            if self.game.actor(prefix) != player:
                opponent_reach *= policy[prefix][:, self.game.actions(prefix).index(action)]
            prefix += (action,)
        compatible = self.compatible[index, :] if player == 0 else self.compatible[:, index]
        denominator = float(compatible @ (self.weights[1 - player] * opponent_reach))
        if denominator <= 0:
            raise ValueError("Public history has zero probability for this hand")

        def walk(h, other_reach):
            end = self.game.terminal(h)
            if end is not None:
                reach = [np.ones(len(hands)) for hands in self.hands]
                reach[1 - player] = other_reach
                return self._terminal(end, reach, player)
            actor = self.game.actor(h)
            values = np.stack(
                [
                    walk(
                        h + (a,), other_reach if actor == player else other_reach * policy[h][:, i]
                    )
                    for i, a in enumerate(self.game.actions(h))
                ],
                axis=1,
            )
            return (values * policy[h]).sum(axis=1) if actor == player else values.sum(axis=1)

        return {
            a: float(walk(history + (a,), opponent_reach)[index] / denominator + self.game.pot / 2)
            for a in self.game.actions(history)
        }

    def save(self, path):
        import json
        from dataclasses import asdict
        from pathlib import Path

        body = {
            "schema_version": 1,
            "game": asdict(self.game),
            "dead": list(self.dead),
            "hands": self.hands,
            "weights": [w.tolist() for w in self.weights],
            "iterations": self.iterations,
            "regrets": {json.dumps(h): v.tolist() for h, v in self.regrets.items()},
            "strategy_sum": {json.dumps(h): v.tolist() for h, v in self.strategy_sum.items()},
        }
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(".tmp")
        temporary.write_text(json.dumps(body, allow_nan=False))
        temporary.replace(destination)

    @classmethod
    def load(cls, path):
        import json
        from pathlib import Path

        body = json.loads(Path(path).read_text())
        if (
            body.get("schema_version") != 1
            or type(body.get("iterations")) is not int
            or body["iterations"] < 0
        ):
            raise ValueError("Invalid river checkpoint schema/iteration")
        raw = body["game"]
        raw["board"] = tuple(raw["board"])
        raw["bet_sizes"] = tuple(raw["bet_sizes"])
        ranges = tuple(
            {"".join(hand): weight for hand, weight in zip(hands, weights)}
            for hands, weights in zip(body["hands"], body["weights"])
        )
        if len(ranges) != 2:
            raise ValueError("Checkpoint requires exactly two public ranges")
        restored = cls(RiverGame(**raw), (ranges[0], ranges[1]), tuple(body["dead"]))
        for p in (0, 1):
            values = np.asarray(body["weights"][p], dtype=float)
            if (
                values.shape != restored.weights[p].shape
                or not np.all(np.isfinite(values))
                or np.any(values <= 0)
                or abs(values.sum() - 1) > 1e-10
            ):
                raise ValueError("Invalid river chance weights")
            restored.weights[p] = values
        restored.z = float(restored.weights[0] @ restored.compatible @ restored.weights[1])
        for field in ("regrets", "strategy_sum"):
            source = body[field]
            target = getattr(restored, field)
            if set(source) != {json.dumps(h) for h in target}:
                raise ValueError("Invalid river information-set keys")
            for h in target:
                values = np.asarray(source[json.dumps(h)], dtype=float)
                if (
                    values.shape != target[h].shape
                    or not np.all(np.isfinite(values))
                    or np.any(values < 0)
                ):
                    raise ValueError("Invalid river information-set values")
                target[h] = values
        restored.iterations = body["iterations"]
        return restored
