"""Seeded, checkpointable local tournaments backed by the authoritative hand engine."""

import hashlib
import json
import random
from copy import deepcopy
from math import ceil
from pathlib import Path
from typing import Any, TypedDict

from adapters.simulator.local import LocalAdapter
from backend.cards.evaluator import DECK
from backend.game.models import Event, HandConfig, Player
from backend.tournament.models import TournamentConfig
from backend.tournament.strategy import choose_icm_action, prize_equities
from simulator.opponents.policies import choose


class TableState(TypedDict):
    id: str
    players: list[str]
    button: str | None


class TournamentState(TypedDict):
    completed_hands: int
    stacks: dict[str, int]
    tables: list[TableState]
    table_cursor: int
    finishes: list[dict[str, Any]]
    awards: dict[str, int]
    winner: str | None
    transitions: list[dict[str, Any]]
    reports: list[dict[str, Any]]
    status: str


SCHEMA_VERSION = 1


def rank_busts(
    starting: dict[str, int], ending: dict[str, int], remaining_before: int, payouts: list[int]
) -> list[dict]:
    """Larger starting stacks finish higher; equal starts share occupied prizes.

    An indivisible prize remainder goes to stable IDs in lexical order. This is
    a disclosed deterministic local rule, not a universal casino tournament rule.
    """
    busts = [pid for pid in starting if ending[pid] == 0]
    place = remaining_before - len(busts) + 1
    result = []
    for stack in sorted({starting[pid] for pid in busts}, reverse=True):
        tied = sorted(pid for pid in busts if starting[pid] == stack)
        prize = sum(payouts[place - 1 : place - 1 + len(tied)])
        share, remainder = divmod(prize, len(tied))
        for i, pid in enumerate(tied):
            result.append(
                {
                    "player_id": pid,
                    "place": place,
                    "tied": len(tied) > 1,
                    "prize": share + (i < remainder),
                    "starting_stack": stack,
                }
            )
        place += len(tied)
    return result


class TournamentSession:
    def __init__(self, config: TournamentConfig | dict):
        self.config = TournamentConfig.model_validate(config).model_copy(deep=True)
        self.state: TournamentState = {
            "completed_hands": 0,
            "stacks": {p.id: p.stack for p in self.config.players},
            "tables": [],
            "table_cursor": 0,
            "finishes": [],
            "awards": {p.id: 0 for p in self.config.players},
            "winner": None,
            "transitions": [],
            "reports": [],
            "status": "playing",
        }
        self._balance(initial=True)
        self._validate()

    @property
    def completed_hands(self):
        return self.state["completed_hands"]

    @property
    def complete(self):
        return self.state["status"] == "complete"

    def level_at(self, hand_count: int | None = None) -> dict:
        count = self.completed_hands if hand_count is None else hand_count
        if type(count) is not int or count < 0:
            raise ValueError("Completed-hand count must be a nonnegative integer")
        for index, level in enumerate(self.config.levels):
            if count < level.hands:
                return {"index": index, **level.model_dump()}
            count -= level.hands
        return {"index": len(self.config.levels) - 1, **self.config.levels[-1].model_dump()}

    def _live(self):
        return {pid: value for pid, value in self.state["stacks"].items() if value > 0}

    def _balance(self, *, initial=False):
        old = {
            pid: (t["id"], seat)
            for t in self.state["tables"]
            for seat, pid in enumerate(t["players"])
        }
        live = self._live()
        count = ceil(len(live) / self.config.max_seats) if len(live) > 1 else 0
        tables = deepcopy(self.state["tables"][:count])
        while len(tables) < count:
            tables.append({"id": f"table-{len(tables) + 1}", "players": [], "button": None})
        assigned = set()
        for table in tables:
            table["players"] = [pid for pid in table["players"] if pid in live]
            assigned.update(table["players"])
        pool = [pid for pid in live if pid not in assigned]
        targets = [len(live) // count + (i < len(live) % count) for i in range(count)]
        for table, target in zip(tables, targets):
            while len(table["players"]) > target:
                # Move a player behind the next button where possible.
                candidates = [pid for pid in reversed(table["players"]) if pid != table["button"]]
                pid = candidates[0] if candidates else table["players"][-1]
                table["players"].remove(pid)
                pool.append(pid)
        for table, target in zip(tables, targets):
            while len(table["players"]) < target:
                table["players"].append(pool.pop(0))
            if table["button"] not in table["players"]:
                table["button"] = table["players"][0]
        self.state["tables"] = tables
        new = {pid: (t["id"], seat) for t in tables for seat, pid in enumerate(t["players"])}
        for pid in self.state["stacks"]:
            if old.get(pid) != new.get(pid):
                self.state["transitions"].append(
                    {
                        "after_hand": self.completed_hands,
                        "player_id": pid,
                        "from": list(old[pid]) if pid in old else None,
                        "to": list(new[pid]) if pid in new else None,
                        "reason": "initial allocation"
                        if initial
                        else "bust / balance / table closure",
                    }
                )
        self.state["table_cursor"] %= max(1, len(tables))

    def _remaining_payouts(self):
        return (self.config.payouts + [0] * len(self.config.players))[: len(self._live())]

    def _icm(self, stacks, seed):
        return prize_equities(
            stacks, self._remaining_payouts(), seed=seed, samples=self.config.icm_samples
        )

    def decision(self, observation: dict, *, seed: int = 42) -> dict:
        """API-friendly actor-only tournament objective for a current hand view."""
        return choose_icm_action(
            observation,
            self._live(),
            self._remaining_payouts(),
            seed=seed,
            samples=self.config.decision_samples,
            icm_samples=self.config.icm_samples,
        )

    def play_next_hand(self, seed: int | None = None) -> dict:
        if self.complete:
            raise ValueError("Tournament is complete")
        if seed is not None and (type(seed) is not int or not 0 <= seed <= 2**32 - 1):
            raise ValueError("Hand seed must be a 32-bit nonnegative integer")
        snapshot = deepcopy(self.state)
        try:
            return self._play_next_hand(seed)
        except Exception:
            self.state = snapshot
            raise

    def _play_next_hand(self, seed):
        index = self.completed_hands
        hand_seed = seed if seed is not None else (self.config.seed + 0x9E3779B9 * index) % 2**32
        rng = random.Random(hand_seed)
        tables = self.state["tables"]
        table_index = self.state["table_cursor"] % len(tables)
        table = tables[table_index]
        ids = list(table["players"])
        before = self._live()
        starting = {pid: before[pid] for pid in ids}
        players = {p.id: p for p in self.config.players}
        level = self.level_at()
        button = table["button"]
        if button is None:
            raise ValueError("Tournament table has no dealer")
        config = HandConfig(
            name=f"{self.config.name} / hand {index + 1}",
            players=[Player(id=pid, name=players[pid].name, stack=starting[pid]) for pid in ids],
            button=ids.index(button),
            hero=0,
            small_blind=level["small_blind"],
            big_blind=level["big_blind"],
            ante=level["ante"],
            rake=0,
        )
        cards = rng.sample(DECK, 2 * len(ids) + 5)
        env = LocalAdapter(
            config, [cards[2 * i : 2 * i + 2] for i in range(len(ids))], cards[2 * len(ids) :]
        )
        actions = []
        before_icm = self._icm(before, hand_seed) if self.config.compute_icm else None
        for turn in range(256):
            view = env.state()
            if view["status"] == "complete":
                break
            if view["needs_board"]:
                env.advance_board()
                continue
            actor = view["actor"]
            if actor is None:
                raise RuntimeError("Local tournament hand reached an unresolved state")
            public = env.observation(actor)
            if set(public["known_cards"]) != {str(actor)}:
                raise AssertionError("Hidden cards entered a tournament observation")
            pid = ids[actor]
            policy = players[pid].policy
            if policy == "icm":
                decision = self.decision(public, seed=(hand_seed + turn) % 2**32)
                action, amount = decision["action"], decision["amount"]
            else:
                action, amount = choose(public, policy, rng, index)
                decision = {
                    "model": f"approximate-baseline:{policy}",
                    "approximate": True,
                    "objective": "baseline local tournament simulation; no optimality claim",
                }
            event = Event(type="action", action=action, amount=amount)
            env.submit(
                revision=env.revision,
                actor=actor,
                event=event,
                action_id=f"tournament:{index}:{turn}",
            )
            actions.append(
                {
                    "player_id": pid,
                    "seat": actor,
                    "action": action,
                    "amount": amount,
                    "decision": decision,
                }
            )
        else:
            raise RuntimeError("Tournament hand exceeded 256 transitions")
        final = env.state()
        if final["status"] != "complete" or final["rake_paid"]:
            raise AssertionError("Tournament hand did not settle without rake")
        ending = {p["id"]: p["stack"] for p in final["players"]}
        if sum(ending.values()) != sum(starting.values()):
            raise AssertionError("Tournament hand lost chips")
        self.state["stacks"].update(ending)
        self.state["completed_hands"] += 1
        eliminated = rank_busts(starting, ending, len(before), self.config.payouts)
        for finish in eliminated:
            finish.update({"hand_number": index + 1, "table_id": table["id"]})
            self.state["finishes"].append(finish)
            self.state["awards"][finish["player_id"]] = finish["prize"]
        # Advance to the next surviving original seat before any balancing.
        old_button = config.button
        next_button = next(
            (
                ids[(old_button + offset) % len(ids)]
                for offset in range(1, len(ids) + 1)
                if ending[ids[(old_button + offset) % len(ids)]] > 0
            ),
            None,
        )
        table["button"] = next_button
        if len(self._live()) == 1:
            winner = next(iter(self._live()))
            self.state["winner"] = winner
            self.state["status"] = "complete"
            self.state["awards"][winner] = self.config.payouts[0]
            self.state["finishes"].append(
                {
                    "player_id": winner,
                    "place": 1,
                    "tied": False,
                    "prize": self.config.payouts[0],
                    "hand_number": index + 1,
                    "table_id": table["id"],
                    "starting_stack": starting.get(winner, before[winner]),
                }
            )
        self.state["table_cursor"] = table_index + 1
        self._balance()
        after = self._live()
        after_icm = self._icm(after, hand_seed) if self.config.compute_icm else None
        prize_changes = (
            {
                pid: after_icm["equities"].get(pid, self.state["awards"][pid])
                - before_icm["equities"][pid]
                for pid in before
            }
            if before_icm and after_icm
            else None
        )
        report = {
            "schema_version": 1,
            "hand_number": index + 1,
            "seed": hand_seed,
            "table_id": table["id"],
            "level": level,
            "button_player_id": ids[config.button],
            "next_button_player_id": next_button,
            "players": ids,
            "starting_stacks": starting,
            "ending_stacks": ending,
            "config": config.model_dump(),
            "events": [e.model_dump() for e in env.events],
            "actions": actions,
            "board": final["board"],
            "eliminated": eliminated,
            "winner": self.state["winner"],
            "icm_before": before_icm,
            "icm_after": after_icm,
            "prize_equity_change": prize_changes,
            "bubble": {
                "live_players_before": len(before),
                "live_players_after": len(after),
                "paid_places": sum(p > 0 for p in self.config.payouts),
                "on_money_bubble": len(before) == sum(p > 0 for p in self.config.payouts) + 1,
                "model": "ICM prize equity; decision risk premiums are reported for supported calls",
            },
            "tables_after": deepcopy(self.state["tables"]),
            "approximate_decisions": True,
        }
        self.state["reports"].append(report)
        self._validate()
        return deepcopy(report)

    def run(self, max_hands: int = 1000) -> dict:
        if type(max_hands) is not int or not 1 <= max_hands <= 10000:
            raise ValueError("Use a bounded hand budget of 1..10000")
        for _ in range(max_hands):
            if self.complete:
                break
            self.play_next_hand()
        return self.view()

    def view(self) -> dict:
        result = deepcopy({k: v for k, v in self.state.items() if k != "reports"})
        result.update(
            {
                "schema_version": 1,
                "name": self.config.name,
                "seed": self.config.seed,
                "level": self.level_at(),
                "total_chips": sum(self.state["stacks"].values()),
                "prize_pool": sum(self.config.payouts),
                "prizes_paid": sum(self.state["awards"].values()),
                "unpaid_prizes": sum(self.config.payouts) - sum(self.state["awards"].values()),
                "live_players": len(self._live()),
                "policy_label": "Approximate local tournament policies",
                "limitations": [
                    "Local simulation only. No external play adapters.",
                    "Blind levels count completed table hands, not time or simultaneous rounds.",
                    "Hands at different tables complete sequentially; no hand-for-hand synchronization.",
                    "Balancing preserves button identity when possible; moving-button local rules, no dead button.",
                    "Equal starting-stack simultaneous busts split occupied prizes; integer remainders by stable ID.",
                    "ICM is a model of finish chances, not an equilibrium strategy or profitability guarantee.",
                ],
            }
        )
        return result

    def _validate(self):
        if type(self.completed_hands) is not int or self.completed_hands < 0:
            raise ValueError("Invalid completed tournament hand count")
        if self.state["status"] not in ("playing", "complete"):
            raise ValueError("Invalid tournament status")
        if type(self.state["table_cursor"]) is not int or self.state["table_cursor"] < 0:
            raise ValueError("Invalid tournament table cursor")
        roster = {p.id for p in self.config.players}
        stacks = self.state["stacks"]
        if set(stacks) != roster or any(type(v) is not int or v < 0 for v in stacks.values()):
            raise ValueError("Invalid tournament stacks")
        if sum(stacks.values()) != sum(p.stack for p in self.config.players):
            raise ValueError("Tournament chip conservation failed")
        if self.completed_hands != len(self.state["reports"]):
            raise ValueError("Tournament hand history length mismatch")
        live = set(self._live())
        if self.complete != (len(live) == 1):
            raise ValueError("Tournament status disagrees with live players")
        table_ids = [t["id"] for t in self.state["tables"]]
        if len(table_ids) != len(set(table_ids)):
            raise ValueError("Duplicate tournament table identity")
        seated = [pid for t in self.state["tables"] for pid in t["players"]]
        if len(live) > 1:
            sizes = [len(t["players"]) for t in self.state["tables"]]
            if set(seated) != live or len(set(seated)) != len(seated) or not sizes:
                raise ValueError("Tournament table allocation is invalid")
            if min(sizes) < 2 or max(sizes) > self.config.max_seats or max(sizes) - min(sizes) > 1:
                raise ValueError("Tournament tables are not balanced")
            if any(t["button"] not in t["players"] for t in self.state["tables"]):
                raise ValueError("Tournament dealer must identify an occupied seat")
        elif seated or not self.complete or self.state["winner"] not in live:
            raise ValueError("Invalid final tournament winner")
        finishes = self.state["finishes"]
        finished = [f["player_id"] for f in finishes]
        if len(set(finished)) != len(finished) or not set(finished) <= roster:
            raise ValueError("Invalid tournament finish identities")
        expected_finished = roster if self.complete else roster - live
        if set(finished) != expected_finished:
            raise ValueError("Tournament finish records disagree with stacks")
        awards = self.state["awards"]
        if set(awards) != roster or any(type(v) is not int or v < 0 for v in awards.values()):
            raise ValueError("Tournament prizes must be nonnegative integer units")
        if any(awards[pid] for pid in roster - set(finished)):
            raise ValueError("Unfinished players cannot receive settled tournament prizes")
        groups: dict[int, list[dict]] = {}
        for finish in finishes:
            if type(finish["place"]) is not int or not 1 <= finish["place"] <= len(roster):
                raise ValueError("Invalid tournament finish place")
            if type(finish["prize"]) is not int or finish["prize"] < 0:
                raise ValueError("Invalid tournament finish prize")
            groups.setdefault(finish["place"], []).append(finish)
        occupied: list[int] = []
        for place, group in groups.items():
            occupied.extend(range(place, place + len(group)))
            total = sum(self.config.payouts[place - 1 : place - 1 + len(group)])
            share, remainder = divmod(total, len(group))
            for i, finish in enumerate(sorted(group, key=lambda f: f["player_id"])):
                if finish["prize"] != share + (i < remainder) or finish["tied"] != (len(group) > 1):
                    raise ValueError("Tournament finish prizes disagree with payout structure")
        expected_places = list(range(1 if self.complete else len(live) + 1, len(roster) + 1))
        if sorted(occupied) != expected_places:
            raise ValueError("Tournament finish places overlap or omit players")
        if any(awards[f["player_id"]] != f["prize"] for f in finishes):
            raise ValueError("Tournament awards disagree with finishes")
        if sum(awards.values()) > sum(self.config.payouts) or (
            self.complete and sum(awards.values()) != sum(self.config.payouts)
        ):
            raise ValueError("Tournament prize conservation failed")

    def serialize(self) -> dict:
        body = {
            "schema_version": SCHEMA_VERSION,
            "config": self.config.model_dump(),
            "state": deepcopy(self.state),
        }
        body["checksum"] = hashlib.sha256(
            json.dumps(body, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()
        return body

    def save(self, path: str | Path):
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        temporary.write_text(json.dumps(self.serialize(), indent=2, allow_nan=False) + "\n")
        temporary.replace(destination)

    @classmethod
    def load(cls, checkpoint: dict | str | Path):
        data = (
            deepcopy(checkpoint)
            if isinstance(checkpoint, dict)
            else json.loads(Path(checkpoint).read_text())
        )
        checksum = data.pop("checksum", None)
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("Unsupported tournament checkpoint schema")
        expected = hashlib.sha256(
            json.dumps(data, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()
        if checksum != expected:
            raise ValueError("Tournament checkpoint checksum mismatch")
        session = cls(data["config"])
        if set(data["state"]) != set(session.state):
            raise ValueError("Invalid tournament checkpoint fields")
        session.state = data["state"]
        session._validate()
        return session
