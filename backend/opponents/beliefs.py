"""Persistent descriptive Bayesian opponent statistics, never hidden-card inference.

One Bernoulli trial per distinct hand avoids treating repeated action events as
independent hands. Credible intervals are Beta posterior equal-tail intervals;
model assumptions and small samples are exposed rather than claiming certainty.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from scipy.stats import beta

_FIELDS = {
    "observation_id",
    "hand_id",
    "position",
    "vpip",
    "pfr",
    "facing_bet",
    "folded_to_bet",
    "aggressive",
    "trials",
    "bet_sizes",
}
_METRICS = (
    "three_bet",
    "four_bet",
    "continuation_bet",
    "fold_to_raise",
    "call",
    "bet_or_raise",
    "went_to_showdown",
    "won_showdown",
)
_REQUIRED = {"observation_id", "hand_id", "position", "vpip", "pfr", "facing_bet", "folded_to_bet"}
_FLAGS = ("vpip", "pfr", "facing_bet", "folded_to_bet")
_PRIORS = {
    "unknown": {
        "vpip": (1.0, 1.0),
        "pfr": (1.0, 1.0),
        "raise": (1.0, 1.0),
        "fold_to_bet": (1.0, 1.0),
    },
    "tight": {
        "vpip": (1.0, 4.0),
        "pfr": (1.0, 5.0),
        "raise": (1.0, 2.0),
        "fold_to_bet": (2.0, 2.0),
    },
    "loose": {
        "vpip": (3.0, 2.0),
        "pfr": (2.0, 3.0),
        "raise": (2.0, 2.0),
        "fold_to_bet": (1.0, 3.0),
    },
    "passive": {
        "vpip": (2.0, 2.0),
        "pfr": (1.0, 5.0),
        "raise": (1.0, 5.0),
        "fold_to_bet": (2.0, 2.0),
    },
    "aggressive": {
        "vpip": (2.0, 2.0),
        "pfr": (3.0, 2.0),
        "raise": (3.0, 2.0),
        "fold_to_bet": (1.0, 3.0),
    },
}


def _text(value, name, maximum=128):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > maximum
        or any(not c.isprintable() for c in value)
    ):
        raise ValueError(
            f"{name} must be a nonempty printable string of at most {maximum} characters"
        )
    return value


def _observation(value):
    if not isinstance(value, dict) or set(value) - _FIELDS or not _REQUIRED <= set(value):
        raise ValueError("observation has missing or unsupported fields")
    result = dict(value)
    for field in ("observation_id", "hand_id", "position"):
        _text(result[field], field, 24 if field == "position" else 128)
    for field in _FLAGS:
        if type(result[field]) is not bool:
            raise ValueError(f"{field} must be boolean")
    if "aggressive" in result and type(result["aggressive"]) is not bool:
        raise ValueError("aggressive must be boolean when supplied")
    if result["pfr"] and not result["vpip"]:
        raise ValueError("PFR requires VPIP")
    if result["folded_to_bet"] and not result["facing_bet"]:
        raise ValueError("folded_to_bet requires facing_bet")
    trials = result.get("trials", {})
    if not isinstance(trials, dict) or set(trials) - set(_METRICS):
        raise ValueError("Unsupported opportunity-counted metric")
    for entries in trials.values():
        if not isinstance(entries, list) or len(entries) > 1000:
            raise ValueError("Metric trials must be a bounded list")
        ids = set()
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {"id", "success"}:
                raise ValueError("Trials require id and boolean success")
            _text(entry["id"], "trial id", 100)
            if type(entry["success"]) is not bool or entry["id"] in ids:
                raise ValueError("Trials must have unique IDs and boolean outcomes")
            ids.add(entry["id"])
    sizes = result.get("bet_sizes", [])
    if not isinstance(sizes, list) or len(sizes) > 1000:
        raise ValueError("Bet sizes must be a bounded list")
    ids = set()
    for size in sizes:
        keys = {"id", "street", "amount", "raise_to", "pot_before", "call_amount"}
        if not isinstance(size, dict) or set(size) != keys:
            raise ValueError("Invalid bet-size fields")
        _text(size["id"], "bet size id", 100)
        if size["id"] in ids or size["street"] not in ("preflop", "flop", "turn", "river"):
            raise ValueError("Invalid or duplicate bet-size event")
        ids.add(size["id"])
        if any(
            type(size[k]) is not int or not 0 <= size[k] <= 6_000_000_000
            for k in ("amount", "raise_to", "pot_before", "call_amount")
        ):
            raise ValueError("Bet sizes require nonnegative integer chips")
        if not 0 < size["amount"] <= size["raise_to"] or size["call_amount"] >= size["amount"]:
            raise ValueError("Aggressive wager must invest more than its call amount")
    return result


class OpponentStore:
    """Store caller-provided stable player IDs, independent of seats/display names.

    Corrections replace the same (player_id, observation_id). Distinct event IDs
    within a hand are merged with OR for hand-counted metrics. `aggressive`
    records whether a raise occurred in that hand; absent means unobserved.
    Configure weak archetype priors with prior=unknown/tight/loose/passive/aggressive.
    Only locally observed/authorised data should be supplied by callers.
    """

    def __init__(self, path: str | Path, prior="unknown", credible_mass=0.95):
        if not isinstance(prior, str) or prior not in _PRIORS:
            raise ValueError("unsupported prior archetype")
        if type(credible_mass) not in (float, int) or not 0 < credible_mass < 1:
            raise ValueError("credible_mass must be finite and between zero and one")
        self.prior = prior
        self.credible_mass = float(credible_mass)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
        self._db.execute("""CREATE TABLE IF NOT EXISTS opponent_belief_observations (
            player_id TEXT NOT NULL, observation_id TEXT NOT NULL, hand_id TEXT NOT NULL,
            payload TEXT NOT NULL, PRIMARY KEY(player_id, observation_id))""")
        self._db.commit()

    def close(self):
        with self._lock:
            self._db.close()

    def observe(self, player_id, observation):
        """Insert or correct one observation; return its resulting player profile."""
        self.import_observations(player_id, [observation])
        return self.profile(player_id)

    def import_observations(self, player_id, observations):
        """Validate every record before atomic import; last duplicate ID wins."""
        _text(player_id, "player_id")
        if not isinstance(observations, list) or len(observations) > 100_000:
            raise ValueError("observations must be a list of at most 100000 entries")
        checked = [_observation(item) for item in observations]
        with self._lock, self._db:
            self._db.executemany(
                "INSERT INTO opponent_belief_observations(player_id,observation_id,hand_id,payload) VALUES(?,?,?,?) "
                "ON CONFLICT(player_id,observation_id) DO UPDATE SET hand_id=excluded.hand_id,payload=excluded.payload",
                [
                    (
                        player_id,
                        item["observation_id"],
                        item["hand_id"],
                        json.dumps(item, sort_keys=True),
                    )
                    for item in checked
                ],
            )
        return len(checked)

    def export(self, player_id):
        """Return a sorted observation list suitable for import_observations."""
        _text(player_id, "player_id")
        with self._lock:
            rows = self._db.execute(
                "SELECT payload FROM opponent_belief_observations WHERE player_id=? ORDER BY observation_id",
                (player_id,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def reset(self, player_id):
        _text(player_id, "player_id")
        with self._lock, self._db:
            self._db.execute(
                "DELETE FROM opponent_belief_observations WHERE player_id=?", (player_id,)
            )

    def remove(self, player_id, observation_id):
        _text(player_id, "player_id")
        _text(observation_id, "observation_id")
        with self._lock, self._db:
            cursor = self._db.execute(
                "DELETE FROM opponent_belief_observations WHERE player_id=? AND observation_id=?",
                (player_id, observation_id),
            )
        return bool(cursor.rowcount)

    def _summarize(self, observations):
        hands: dict[str, dict[str, bool]] = {}
        positions: dict[str, set[str]] = {}
        advanced: dict[str, dict[tuple[str, str], bool]] = {name: {} for name in _METRICS}
        sizes: dict[tuple[str, str], dict] = {}
        for item in observations:
            hand = hands.setdefault(
                item["hand_id"], {key: False for key in (*_FLAGS, "aggressive", "raise_known")}
            )
            for field in _FLAGS:
                hand[field] |= item[field]
            if "aggressive" in item:
                hand["aggressive"] |= item["aggressive"]
                hand["raise_known"] = True
            for name, entries in item.get("trials", {}).items():
                for entry in entries:
                    key = (item["hand_id"], entry["id"])
                    advanced[name][key] = advanced[name].get(key, False) or entry["success"]
            for entry in item.get("bet_sizes", []):
                sizes[(item["hand_id"], entry["id"])] = entry
            # Seat history preserves every observed hand/position, deduplicated.
            positions.setdefault(item["position"], set()).add(item["hand_id"])
        count = len(hands)
        successes = {
            "vpip": sum(h["vpip"] for h in hands.values()),
            "pfr": sum(h["pfr"] for h in hands.values()),
            "raise": sum(h["aggressive"] for h in hands.values()),
            "fold_to_bet": sum(h["folded_to_bet"] for h in hands.values()),
        }
        opportunities = {
            "vpip": count,
            "pfr": count,
            "raise": sum(h["raise_known"] for h in hands.values()),
            "fold_to_bet": sum(h["facing_bet"] for h in hands.values()),
        }
        successes.update({name: sum(entries.values()) for name, entries in advanced.items()})
        opportunities.update({name: len(entries) for name, entries in advanced.items()})
        stats: dict[str, dict[str, Any]] = {}
        for name, success in successes.items():
            a, b = _PRIORS[self.prior].get(name, (1.0, 1.0))
            trials = opportunities[name]
            posterior = (a + success, b + trials - success)
            tail = (1 - self.credible_mass) / 2
            interval = beta.ppf([tail, 1 - tail], *posterior)
            stats[name] = {
                "successes": success,
                "opportunities": trials,
                "mean": posterior[0] / sum(posterior),
                "credible_interval": [float(v) for v in interval],
                "prior_alpha": a,
                "prior_beta": b,
                "posterior_alpha": posterior[0],
                "posterior_beta": posterior[1],
            }
        return count, opportunities, stats, positions, list(sizes.values())

    @staticmethod
    def _sizes(entries):
        def distribution(values):
            values = sorted(values)
            if not values:
                return {"count": 0, "mean": None, "median": None, "q25": None, "q75": None}

            def quantile(fraction):
                index = (len(values) - 1) * fraction
                lower = int(index)
                return values[lower] + (values[min(lower + 1, len(values) - 1)] - values[lower]) * (
                    index - lower
                )

            return {
                "count": len(values),
                "mean": sum(values) / len(values),
                "median": quantile(0.5),
                "q25": quantile(0.25),
                "q75": quantile(0.75),
            }

        return {
            "invested_chips": distribution([entry["amount"] for entry in entries]),
            "pot_fraction": distribution(
                [
                    (entry["amount"] - entry["call_amount"])
                    / (entry["pot_before"] + entry["call_amount"])
                    for entry in entries
                    if entry["pot_before"] + entry["call_amount"] > 0
                ]
            ),
            "by_street": {
                street: distribution(
                    [entry["amount"] for entry in entries if entry["street"] == street]
                )
                for street in ("preflop", "flop", "turn", "river")
            },
            "definition": "Investment is total added chips; pot fraction is raise increment beyond call divided by pot after call. These are descriptive samples, not a fitted distribution.",
        }

    def profile(self, player_id):
        observations = self.export(player_id)
        count, opportunities, stats, positions, sizes = self._summarize(observations)
        participation = stats["vpip"]["credible_interval"]
        aggression = stats["raise"]["credible_interval"]
        return {
            "player_id": player_id,
            "hands": count,
            "observations": len(observations),
            "prior": self.prior,
            "credible_mass": self.credible_mass,
            "stats": stats,
            "seat_history": [
                {"position": position, "hands": len(ids), "hand_ids": sorted(ids)}
                for position, ids in sorted(positions.items())
            ],
            "bet_size_distributions": self._sizes(sizes),
            "position_stats": {
                position: {
                    "hands": len(ids),
                    "stats": self._summarize(
                        [item for item in observations if item["position"] == position]
                    )[2],
                }
                for position, ids in sorted(positions.items())
            },
            "metric_definitions": {
                "three_bet": "Preflop action facing exactly one voluntary raise, with a legal raise available.",
                "four_bet": "Preflop action facing exactly two voluntary raises, with a legal raise available.",
                "continuation_bet": "Flop action of the last preflop raiser before any flop wager, with a legal bet available; donk-led flops excluded.",
                "fold_to_raise": "Each decision facing a voluntary raise rather than an opening postflop bet.",
                "went_to_showdown": "Contested showdown among players who saw the flop.",
                "won_showdown": "Any gross pot receipt at a contested showdown, including split/side pots.",
                "call": "Calls divided by decisions facing a wager.",
                "bet_or_raise": "Aggressive actions divided by decisions with legal betting/raising available.",
            },
            "tendencies": {
                "participation": "tight"
                if count >= 20 and participation[1] < 0.25
                else "loose"
                if count >= 20 and participation[0] > 0.4
                else "uncertain",
                "aggression": "passive"
                if opportunities["raise"] >= 20 and aggression[1] < 0.25
                else "aggressive"
                if opportunities["raise"] >= 20 and aggression[0] > 0.5
                else "uncertain",
            },
            "limitations": "Descriptive Beta-Bernoulli model. Legacy metrics merge per hand; advanced opportunities deduplicate stable trial IDs within hands. Missing advanced data is unobserved, not a negative. Repeated decisions within a hand are correlated, so opportunity intervals can understate uncertainty. New metric priors are weak uniform priors, not calibrated archetypes. No causal, hidden-card or calibrated strategy-improvement claim.",
        }
