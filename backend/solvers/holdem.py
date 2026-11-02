"""Experimental all-street short-stack heads-up Hold'em external-sampling CFR.

Every action, card transition and payoff is validated by the canonical PokerKit
replay adapter. Chance samples fresh disjoint holdings/runouts from 52 cards.
Policies see only their own holdings and already revealed public observations.
Finite bet/card abstractions, sparse sampling and incomplete coverage prevent any
claim of global Hold'em GTO, profitability or certified exploitability.
External sampling reference: https://proceedings.neurips.cc/paper_files/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import asdict, dataclass
from pathlib import Path

from backend.cards.evaluator import DECK, EVALUATOR, RANKS, rank, validate_cards
from backend.game.engine import replay
from backend.game.models import Event, HandConfig, Player

STREETS = ("preflop", "flop", "turn", "river")


@dataclass(frozen=True)
class HoldemAbstraction:
    stack: int = 12
    small_blind: int = 1
    big_blind: int = 2
    bet_fractions: tuple[float, ...] = (0.5, 1.0)
    include_all_in: bool = True
    raises_per_street: int = 2
    cards: str = "rank_texture"
    button: int = 0
    nodes_per_traversal: int = 2000
    max_infosets: int = 25000

    def __post_init__(self):
        for value in (
            self.stack,
            self.small_blind,
            self.big_blind,
            self.raises_per_street,
            self.nodes_per_traversal,
            self.max_infosets,
        ):
            if type(value) is not int:
                raise ValueError("Chip amounts and computation bounds must be strict integers")
        if (
            not 1 <= self.small_blind <= self.big_blind <= self.stack <= 2000
            or not 1 <= self.raises_per_street <= 3
        ):
            raise ValueError(
                "Use legal blinds, stack <=2000 chips and one to three raises per street"
            )
        if not 10 <= self.nodes_per_traversal <= 100000 or not 10 <= self.max_infosets <= 100000:
            raise ValueError("Node and information-set bounds must be 10..100000")
        if (
            type(self.button) is not int
            or self.button not in (0, 1)
            or type(self.include_all_in) is not bool
            or self.cards not in ("exact", "rank_texture")
        ):
            raise ValueError("Invalid button, all-in setting or card abstraction")
        if (
            not isinstance(self.bet_fractions, tuple)
            or len(self.bet_fractions) > 3
            or len(set(self.bet_fractions)) != len(self.bet_fractions)
            or any(
                type(f) not in (int, float) or not math.isfinite(f) or not 0 < f <= 4
                for f in self.bet_fractions
            )
        ):
            raise ValueError("Use up to three distinct finite pot fractions in (0,4]")
        if not self.bet_fractions and not self.include_all_in:
            raise ValueError("Supply at least one raise size")

    def hand_config(self):
        return HandConfig(
            name="All-street Hold'em CFR research",
            players=[
                Player(id=f"seat-{i}", name=f"Research {i}", stack=self.stack) for i in range(2)
            ],
            button=self.button,
            hero=0,
            small_blind=self.small_blind,
            big_blind=self.big_blind,
            hero_cards=[],
            rake=0.0,
        )


@dataclass(frozen=True)
class SampledDeal:
    holes: tuple[tuple[str, str], tuple[str, str]]
    runout: tuple[str, ...]

    def __post_init__(self):
        if len(self.holes) != 2 or any(len(h) != 2 for h in self.holes) or len(self.runout) != 5:
            raise ValueError("Two private pairs and a five-card runout are required")
        validate_cards([*self.holes[0], *self.holes[1], *self.runout])

    @classmethod
    def sample(cls, rng):
        cards = rng.sample(DECK, 9)
        return cls(((cards[0], cards[1]), (cards[2], cards[3])), tuple(cards[4:]))

    def initial_events(self):
        return tuple(
            Event(type="cards", player=i, cards=list(cards)) for i, cards in enumerate(self.holes)
        )


def regret_matching(regrets):
    positive = [max(0.0, value) for value in regrets]
    total = sum(positive)
    return [value / total for value in positive] if total else [1 / len(positive)] * len(positive)


def public_actions(events):
    street = 0
    result = []
    for event in events:
        if event.type == "board":
            street += 1
        elif event.type == "action":
            result.append((street, event.action, event.amount))
    return result


def _card_bucket(own, board):
    ranks = sorted((RANKS.index(card[0]) for card in own), reverse=True)
    preflop = (ranks[0], ranks[1], own[0][1] == own[1][1])
    memories = []
    for length in (3, 4, 5):
        if len(board) < length:
            break
        visible = board[:length]
        combined = list(own) + list(visible)
        suit_counts = [sum(card[1] == suit for card in combined) for suit in "cdhs"]
        board_ranks = [RANKS.index(card[0]) for card in visible]
        unique = {RANKS.index(card[0]) + 2 for card in combined}
        if 14 in unique:
            unique.add(1)
        straight_connectivity = max(
            sum(rank in unique for rank in range(start, start + 5)) for start in range(1, 11)
        )
        memories.append(
            (
                EVALUATOR.get_rank_class(rank(combined)),
                max(suit_counts),
                straight_connectivity,
                tuple(sorted((board_ranks.count(r) for r in set(board_ranks)), reverse=True)),
                max(board_ranks) // 3,
                sum(r > max(board_ranks) for r in ranks),
            )
        )
    return preflop, memories


def information_key(view, own_cards, events, abstraction: HoldemAbstraction):
    """Explicit allowlist: no opponent holes, undealt runout, known_cards or config.

    Rank-texture mode recalls each prior street's own/public bucket, private
    starting-hand class and all public actions. It is an approximate card model,
    not a proof that merged concrete histories have identical game values.
    """
    validate_cards(list(own_cards) + list(view["board"]))
    if len(own_cards) != 2 or view["actor"] not in (0, 1):
        raise ValueError("An acting player and two own cards are required")
    cards = (
        (tuple(sorted(own_cards)), tuple(view["board"]))
        if abstraction.cards == "exact"
        else _card_bucket(own_cards, view["board"])
    )
    public = {
        "actor": view["actor"],
        "button": view["button"],
        "street": view["street"],
        "cards": cards,
        "stacks": [p["stack"] for p in view["players"]],
        "bets": [p["bet"] for p in view["players"]],
        "pot": view["pot"],
        "actions": public_actions(events),
        "min_raise": view["legal"]["min_raise"],
        "max_raise": view["legal"]["max_raise"],
    }
    return json.dumps(public, sort_keys=True, separators=(",", ":"))


def abstract_actions(view, events, abstraction: HoldemAbstraction):
    """Finite subset of legal engine actions; raises are total street contributions."""
    if view["actor"] is None or view["status"] != "playing":
        return ()
    actions = []
    legal = view["legal"]
    if legal["fold"]:
        actions.append("fold")
    if legal["check_call"]:
        actions.append("check_call")
    street = len(view["board"]) and {3: 1, 4: 2, 5: 3}[len(view["board"])] or 0
    raises = sum(
        action == "raise" and seen_street == street
        for seen_street, action, _ in public_actions(events)
    )
    if raises < abstraction.raises_per_street and legal["min_raise"] is not None:
        minimum, maximum = legal["min_raise"], legal["max_raise"]
        actor = view["players"][view["actor"]]
        after_call = view["pot"] + legal["call_amount"]
        base = actor["bet"] + legal["call_amount"]
        sizes = {
            min(maximum, max(minimum, base + math.ceil(fraction * after_call)))
            for fraction in abstraction.bet_fractions
        }
        if abstraction.include_all_in:
            sizes.add(maximum)
        actions.extend(f"raise:{size}" for size in sorted(sizes))
    if not actions:
        raise ValueError("Unsupported engine state: no abstract legal action")
    return tuple(actions)


def action_event(label):
    if label.startswith("raise:"):
        return Event(type="action", action="raise", amount=int(label.split(":")[1]))
    if label not in ("fold", "check_call"):
        raise ValueError("Invalid abstract action")
    return Event(type="action", action=label)


class TraversalBudgetExceeded(Exception):
    pass


class HoldemCFR:
    schema_version = 1

    def __init__(self, abstraction=None, seed=17):
        self.abstraction = abstraction or HoldemAbstraction()
        if not isinstance(self.abstraction, HoldemAbstraction) or type(seed) is not int:
            raise ValueError("Use a HoldemAbstraction and integer seed")
        self.seed = seed
        self.rng = random.Random(seed)
        self.config = self.abstraction.hand_config()
        self.iterations = 0
        self.completed_traversals = 0
        self.aborted_traversals = 0
        self.nodes_visited = 0
        self.regrets: dict[str, list[float]] = {}
        self.strategy_sum: dict[str, list[float]] = {}
        self.action_sets: dict[str, tuple[str, ...]] = {}
        self.street_visits = {street: 0 for street in STREETS}

    def _settle_chance(self, deal, events):
        state = replay(self.config, list(events))
        view = state.view()
        while view["status"] == "playing" and view["actor"] is None:
            count = view["needs_board"]
            if not count:
                raise ValueError("Sampled known-card hand cannot advance or settle")
            start = len(view["board"])
            events += (Event(type="board", cards=list(deal.runout[start : start + count])),)
            state = replay(self.config, list(events))
            view = state.view()
        return view, events

    def probabilities(self, key, actions, average=False):
        known = self.action_sets.get(key)
        if known is not None and known != actions:
            raise ValueError("Information abstraction merged different legal action sets")
        values = (self.strategy_sum if average else self.regrets).get(key, [0.0] * len(actions))
        return regret_matching(values)

    def traverse_deal(self, deal: SampledDeal, traverser: int):
        """One external-sampling update; stage everything until complete settlement.

        Opponent actions are sampled. Every traverser's abstract action is
        expanded, including probability-zero actions. Abort discards all regret,
        average-strategy and coverage updates from this traversal.
        """
        if (
            not isinstance(deal, SampledDeal)
            or type(traverser) is not int
            or traverser not in (0, 1)
        ):
            raise ValueError("Valid sampled deal and traverser seat required")
        deltas: dict[str, list[float]] = {}
        averages: dict[str, list[float]] = {}
        observed: dict[str, tuple[str, ...]] = {}
        visits = {street: 0 for street in STREETS}
        nodes = 0

        def walk(events):
            nonlocal nodes
            nodes += 1
            if nodes > self.abstraction.nodes_per_traversal:
                raise TraversalBudgetExceeded
            view, events = self._settle_chance(deal, events)
            if view["status"] == "complete":
                gains = [p["stack"] - self.abstraction.stack for p in view["players"]]
                if sum(gains) != 0:
                    raise ValueError("Rake-free training payoff must be zero-sum")
                return float(gains[traverser])
            actor = view["actor"]
            actions = abstract_actions(view, events, self.abstraction)
            key = information_key(view, deal.holes[actor], events, self.abstraction)
            observed[key] = actions
            if (
                len(self.action_sets) + sum(k not in self.action_sets for k in observed)
                > self.abstraction.max_infosets
            ):
                raise TraversalBudgetExceeded
            visits[view["street"]] += 1
            strategy = self.probabilities(key, actions)
            if actor == traverser:
                values = [walk(events + (action_event(label),)) for label in actions]
                value = sum(p * u for p, u in zip(strategy, values))
                delta = deltas.setdefault(key, [0.0] * len(actions))
                for index, utility in enumerate(values):
                    delta[index] += utility - value
                return value
            total = averages.setdefault(key, [0.0] * len(actions))
            for index, probability in enumerate(strategy):
                total[index] += probability
            target = self.rng.random()
            cumulative = 0.0
            chosen = actions[-1]
            for label, probability in zip(actions, strategy):
                cumulative += probability
                if target < cumulative:
                    chosen = label
                    break
            return walk(events + (action_event(chosen),))

        try:
            value = walk(deal.initial_events())
        except TraversalBudgetExceeded:
            self.nodes_visited += nodes
            self.aborted_traversals += 1
            return None
        for key, actions in observed.items():
            self.action_sets[key] = actions
            self.regrets.setdefault(key, [0.0] * len(actions))
            self.strategy_sum.setdefault(key, [0.0] * len(actions))
        for key, delta in deltas.items():
            self.regrets[key] = [old + update for old, update in zip(self.regrets[key], delta)]
        for key, total in averages.items():
            self.strategy_sum[key] = [
                old + update for old, update in zip(self.strategy_sum[key], total)
            ]
        for street in STREETS:
            self.street_visits[street] += visits[street]
        self.nodes_visited += nodes
        self.completed_traversals += 1
        return value

    def train(self, iterations, traversals_per_player=1):
        if (
            type(iterations) is not int
            or not 0 <= iterations <= 100000
            or type(traversals_per_player) is not int
            or not 1 <= traversals_per_player <= 100
        ):
            raise ValueError("Use 0..100000 iterations and 1..100 traversals per player")
        for _ in range(iterations):
            for player in range(2):
                for _ in range(traversals_per_player):
                    self.traverse_deal(SampledDeal.sample(self.rng), player)
            self.iterations += 1
        return self

    def _observed_inputs(self, observation, own_cards=None, public_events=None):
        config = observation.get("config", {})
        players = config.get("players", [])
        if (
            len(players) != 2
            or any(p.get("stack") != self.abstraction.stack for p in players)
            or config.get("small_blind") != self.abstraction.small_blind
            or config.get("big_blind") != self.abstraction.big_blind
            or config.get("button") != self.abstraction.button
            or config.get("ante", 0) != 0
            or config.get("rake", 0) != 0
        ):
            raise ValueError(
                "This model supports only its trained heads-up starting stack, blinds, button, zero ante and zero rake. Train a matching model first."
            )
        if own_cards is None:
            if observation.get("actor") != observation.get("hero"):
                raise ValueError(
                    "All-street policy lookup requires the acting hero's own cards; opponent hidden cards are not used."
                )
            own_cards = observation.get("hero_cards", [])
        if public_events is None:
            if "events" not in observation:
                raise ValueError("Public event history is required for an information-set lookup")
            public_events = observation["events"]
        events = tuple(Event.model_validate(e) if isinstance(e, dict) else e for e in public_events)
        return own_cards, events

    def info_key(self, observation):
        own_cards, events = self._observed_inputs(observation)
        return information_key(observation, own_cards, events, self.abstraction)

    def legal_actions(self, observation):
        _, events = self._observed_inputs(observation)
        return abstract_actions(observation, events, self.abstraction)

    def average_policy(self):
        return {
            key: dict(zip(actions, self.probabilities(key, actions, average=True)))
            for key, actions in self.action_sets.items()
        }

    def query(self, observation, own_cards=None, public_events=None):
        """Average strategy; incompatible configs fail, unseen infosets are explicit.

        API callers provide only the observed HandView. Explicit card/event
        arguments support isolated research tests without consulting hidden data.
        """
        own_cards, events = self._observed_inputs(observation, own_cards, public_events)
        key = information_key(observation, own_cards, events, self.abstraction)
        actions = abstract_actions(observation, events, self.abstraction)
        supported = key in self.strategy_sum and sum(self.strategy_sum[key]) > 0
        return {
            "probabilities": dict(zip(actions, self.probabilities(key, actions, average=True))),
            "trained_information_set": supported,
            "unseen_infoset": not supported,
            "fallback": None
            if supported
            else "uniform legal-action fallback; this information set has no averaged training samples",
            "full_game_gto": False,
            "model": "experimental-all-street-hu-holdem-external-sampling-cfr-v1",
            "scope": "experimental all-street HU abstraction, not global Hold'em GTO",
        }

    def play(self, deal, rng, opponent="self", hero=0):
        """One real engine-settled evaluation hand; no training mutation."""
        if opponent not in ("self", "uniform", "check_call", "aggressive") or hero not in (0, 1):
            raise ValueError("Unsupported evaluation opponent or hero")
        events = deal.initial_events()
        decisions = unseen = 0
        while True:
            view, events = self._settle_chance(deal, events)
            if view["status"] == "complete":
                return {
                    "gains": [p["stack"] - self.abstraction.stack for p in view["players"]],
                    "events": events,
                    "board": view["board"],
                    "decisions": decisions,
                    "unseen_decisions": unseen,
                }
            actor = view["actor"]
            actions = abstract_actions(view, events, self.abstraction)
            key = information_key(view, deal.holes[actor], events, self.abstraction)
            strategy = self.probabilities(key, actions, average=True)
            if opponent != "self" and actor != hero:
                if opponent == "uniform":
                    strategy = [1 / len(actions)] * len(actions)
                else:
                    chosen = (
                        "check_call"
                        if opponent == "check_call"
                        else next(
                            (a for a in reversed(actions) if a.startswith("raise:")), "check_call"
                        )
                    )
                    strategy = [float(a == chosen) for a in actions]
            else:
                decisions += 1
                unseen += int(key not in self.strategy_sum or sum(self.strategy_sum[key]) == 0)
            draw, cumulative, chosen = rng.random(), 0.0, actions[-1]
            for action, probability in zip(actions, strategy):
                cumulative += probability
                if draw < cumulative:
                    chosen = action
                    break
            events += (action_event(chosen),)

    def evaluate(self, hands=64, seed=1000017):
        if type(hands) is not int or not 2 <= hands <= 10000 or type(seed) is not int:
            raise ValueError("Use 2..10000 heldout hands and integer seed")
        chance = random.Random(seed)
        deals = [SampledDeal.sample(chance) for _ in range(hands)]
        results = {}
        for opponent in ("self", "uniform", "check_call", "aggressive"):
            values, decisions, unseen = [], 0, 0
            for index, deal in enumerate(deals):
                seats = (0,) if opponent == "self" else (0, 1)
                seat_values = []
                for hero in seats:
                    result = self.play(
                        deal, random.Random(seed + 100000 * index + hero), opponent, hero
                    )
                    seat_values.append(result["gains"][hero])
                    decisions += result["decisions"]
                    unseen += result["unseen_decisions"]
                values.append(sum(seat_values) / len(seat_values))
            mean = sum(values) / len(values)
            variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
            stderr = math.sqrt(variance / len(values))
            results[opponent] = {
                "sampled_deals": hands,
                "mean_chips": mean,
                "standard_error": stderr,
                "approximate_95_percent_interval": [mean - 1.96 * stderr, mean + 1.96 * stderr],
                "decisions": decisions,
                "unseen_decision_fraction": unseen / decisions if decisions else 0.0,
                "seat_interpretation": "player zero value"
                if opponent == "self"
                else "mean hero result across both physical seats on paired deals",
            }
        return {
            "seed": seed,
            "opponents": results,
            "uncertainty": "Normal approximate intervals over independently sampled deal groups; both-seat outcomes paired within each deal, not evidence of profitability.",
        }

    def report(self):
        return {
            "schema_version": self.schema_version,
            "model": "experimental-all-street-hu-holdem-external-sampling-cfr-v1",
            "status": "experimental",
            "game": "heads-up no-limit Hold'em",
            "seed": self.seed,
            "iterations": self.iterations,
            "abstraction": asdict(self.abstraction),
            "information_sets": len(self.action_sets),
            "averaged_information_sets": sum(
                sum(values) > 0 for values in self.strategy_sum.values()
            ),
            "completed_traversals": self.completed_traversals,
            "aborted_traversals": self.aborted_traversals,
            "nodes_visited": self.nodes_visited,
            "street_visits": self.street_visits.copy(),
            "exploitability": None,
            "policy_promotion": False,
            "full_game_gto": False,
            "chance": "fresh 52-card private holdings + runouts sampled without replacement; no fixed deal corpus",
            "limitations": [
                "Short-stack heads-up only; finite bet fractions, per-street raise cap and approximate card buckets.",
                "Sparse training; unseen information sets return explicit uniform fallback. No solved-game or global Hold'em GTO claim.",
                "No exact best-response certificate; matchup samples do not establish profitability.",
                "Budget-aborted traversals discard all staged learning updates; budget-dependent sampling may bias learning if aborts occur.",
            ],
            "reference": "https://proceedings.neurips.cc/paper_files/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html",
        }

    def save(self, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                {
                    "schema_version": self.schema_version,
                    "game": "all-street-hu-holdem",
                    "seed": self.seed,
                    "abstraction": asdict(self.abstraction),
                    "iterations": self.iterations,
                    "rng_state": self.rng.getstate(),
                    "regrets": self.regrets,
                    "strategy_sum": self.strategy_sum,
                    "action_sets": self.action_sets,
                    "completed_traversals": self.completed_traversals,
                    "aborted_traversals": self.aborted_traversals,
                    "nodes_visited": self.nodes_visited,
                    "street_visits": self.street_visits,
                },
                sort_keys=True,
            )
            + "\n"
        )

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text())
        if (
            data.get("schema_version") != cls.schema_version
            or data.get("game") != "all-street-hu-holdem"
        ):
            raise ValueError("Unsupported Hold'em checkpoint")
        config = data["abstraction"]
        config["bet_fractions"] = tuple(config["bet_fractions"])
        solver = cls(HoldemAbstraction(**config), data["seed"])
        for field in ("iterations", "completed_traversals", "aborted_traversals", "nodes_visited"):
            value = data[field]
            if type(value) is not int or value < 0:
                raise ValueError("Invalid checkpoint counters")
            setattr(solver, field, value)
        solver.regrets, solver.strategy_sum = data["regrets"], data["strategy_sum"]
        solver.action_sets = {key: tuple(actions) for key, actions in data["action_sets"].items()}
        if (
            set(solver.regrets) != set(solver.strategy_sum)
            or set(solver.regrets) != set(solver.action_sets)
            or len(solver.regrets) > solver.abstraction.max_infosets
        ):
            raise ValueError("Inconsistent checkpoint information sets")
        for key, actions in solver.action_sets.items():
            if len(key) > 10000 or not 1 <= len(actions) <= 6 or len(set(actions)) != len(actions):
                raise ValueError("Invalid action abstraction checkpoint")
            json.loads(key)
            for action in actions:
                action_event(action)
            for values in (solver.regrets[key], solver.strategy_sum[key]):
                if (
                    not isinstance(values, list)
                    or len(values) != len(actions)
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in values)
                ):
                    raise ValueError("Invalid checkpoint action values")
            if min(solver.strategy_sum[key]) < 0:
                raise ValueError("Negative average strategy weight")
        solver.street_visits = data["street_visits"]
        if set(solver.street_visits) != set(STREETS) or any(
            type(v) is not int or v < 0 for v in solver.street_visits.values()
        ):
            raise ValueError("Invalid street coverage")
        state = data["rng_state"]
        solver.rng.setstate((state[0], tuple(state[1]), state[2]))
        return solver
