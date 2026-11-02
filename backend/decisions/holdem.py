"""Expose a compatible experimental all-street checkpoint without a GTO claim."""

import os
from functools import lru_cache
from pathlib import Path
from time import perf_counter

from backend.solvers.holdem import HoldemCFR


@lru_cache(maxsize=2)
def _load(path, modified, size):
    if size > 100_000_000:
        raise ValueError("Hold’em checkpoint exceeds the local size limit")
    return HoldemCFR.load(path)


def holdem_decision(view, base):
    started = perf_counter()
    root = Path(__file__).resolve().parents[2]
    default = root / "artifacts" / "models" / "holdem-cfr.json"
    if not default.exists():
        default = root / "research" / "models" / "holdem-cfr.json"
    path = Path(os.environ.get("POKER_HOLDEM_CHECKPOINT", str(default)))
    if not path.is_file():
        raise ValueError("Train an all-street Hold’em checkpoint before selecting this engine")
    stat = path.stat()
    solver = _load(str(path), stat.st_mtime_ns, stat.st_size)
    result = solver.query(view)
    actions = []
    for action, probability in result["probabilities"].items():
        if action.startswith("raise:"):
            name, amount = "raise", int(action.split(":")[1])
        else:
            name, amount = action, view["legal"]["call_amount"] if action == "check_call" else 0
        actions.append({"action": name, "amount": amount, "probability": probability, "ev": None})
    chosen = max(actions, key=lambda a: a["probability"])
    return {
        **base,
        "model": result["model"],
        "elapsed_ms": base["elapsed_ms"] + (perf_counter() - started) * 1000,
        "actions": actions,
        "action": chosen["action"],
        "amount": chosen["amount"],
        "checkpoint_coverage": result,
        "guarantee": {
            "kind": "sampled-all-street-abstraction",
            "full_game_gto": False,
            "exploitability": None,
        },
        "explanation": [
            "All-street sampled CFR checkpoint for this exact supported configuration.",
            "No conditional action EV or exact exploitability is available for this checkpoint.",
            "Unseen information sets use a disclosed uniform legal-action fallback."
            if result["unseen_infoset"]
            else "This information set was visited in training.",
        ],
        "assumptions": [
            result["scope"],
            "Finite card/action abstraction and sampled training; not full-game GTO.",
        ],
    }
