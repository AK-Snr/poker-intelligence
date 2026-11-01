"""Diverse transparent holdout opponents; none claim equilibrium quality."""

import random

NAMES = (
    "random",
    "passive",
    "tight-aggressive",
    "loose-aggressive",
    "bluff-heavy",
    "overfolding",
    "calling-station",
    "three-bettor",
    "adaptive",
)


def choose(view: dict, name: str, rng: random.Random, hand_index: int = 0):
    legal = view["legal"]
    if name == "adaptive":
        name = "passive" if hand_index % 20 < 10 else "bluff-heavy"
    if name not in NAMES:
        raise ValueError("Unsupported opponent")
    aggression = {
        "random": 0.2,
        "passive": 0,
        "tight-aggressive": 0.15,
        "loose-aggressive": 0.3,
        "bluff-heavy": 0.5,
        "overfolding": 0.05,
        "calling-station": 0.02,
        "three-bettor": 0.4,
    }[name]
    fold_rate = {
        "random": 0.2,
        "passive": 0.05,
        "tight-aggressive": 0.45,
        "loose-aggressive": 0.1,
        "bluff-heavy": 0.05,
        "overfolding": 0.7,
        "calling-station": 0.01,
        "three-bettor": 0.15,
    }[name]
    r = rng.random()
    if legal["call_amount"] and legal["fold"] and r < fold_rate:
        return "fold", None
    if legal["min_raise"] is not None and r > 1 - aggression:
        amount = min(
            legal["max_raise"],
            max(
                legal["min_raise"],
                view["players"][view["actor"]]["bet"]
                + legal["call_amount"]
                + max(1, round(view["pot"] * 0.67)),
            ),
        )
        return "raise", amount
    return "check_call", None
