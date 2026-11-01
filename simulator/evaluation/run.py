"""Reproducible paired-deal laboratory with accounting and observed-information checks."""

import argparse
import json
import platform
import random
from math import sqrt
from pathlib import Path
from statistics import mean
from time import perf_counter

import numpy as np

from adapters.simulator.local import LocalAdapter
from backend.cards.evaluator import DECK
from backend.decisions.policy import MODEL, decide
from backend.game.models import AnalysisRequest, Event, HandConfig, Player
from simulator.opponents.policies import NAMES, choose


def play(
    seed: int,
    n: int = 2,
    hero: int = 0,
    opponent: str = "random",
    *,
    use_policy: bool = True,
    rake: float = 0,
    samples: int = 100,
    hand_index: int = 0,
):
    rng = random.Random(seed)
    cards = rng.sample(DECK, 2 * n + 5)
    holes = [cards[i * 2 : i * 2 + 2] for i in range(n)]
    cfg = HandConfig(
        players=[Player(id=f"p{i}", name=f"Seat {i + 1}", stack=200) for i in range(n)],
        hero=hero,
        button=seed % n,
        rake=rake,
    )
    env = LocalAdapter(cfg, holes, cards[2 * n :])
    latencies: list[float] = []
    for turn in range(200):
        v = env.state()
        if v["status"] == "complete":
            if sum(p["stack"] for p in v["players"]) + v["rake_paid"] != 200 * n:
                raise AssertionError("Final accounting failure")
            return {
                "payoff": v["payouts"][hero],
                "rake": v["rake_paid"],
                "turns": turn,
                "latencies": latencies,
                "events": len(env.events),
            }
        if v["needs_board"]:
            env.advance_board()
            continue
        if v["actor"] is None:
            raise AssertionError(
                f"Unresolved simulator state: {v}; last operations {env.events[-5:]}"
            )
        actor = v["actor"]
        public = env.observation(actor)
        assert set(public["known_cards"]) == {str(actor)}
        start = perf_counter()
        if actor == hero and use_policy:
            decision = decide(
                public, AnalysisRequest(revision=env.revision, seed=seed + turn, samples=samples)
            )
            action, amount = (
                decision["action"],
                decision["amount"] if decision["action"] == "raise" else None,
            )
            latencies.append((perf_counter() - start) * 1000)
        else:
            action, amount = choose(public, opponent, rng, hand_index)
        env.submit(
            revision=env.revision,
            actor=actor,
            event=Event(type="action", action=action, amount=amount),
            action_id=f"{seed}:{turn}",
        )
    raise AssertionError("Hand exceeded 200 transitions")


def benchmark(hands=100, seed=20261031, n=2):
    pairs = []
    latency = []
    drawdown = peak = wealth = 0.0
    total_rake = 0
    started = perf_counter()
    per_opponent: dict[str, list[float]] = {name: [] for name in NAMES}
    # Paired deals + seat swap. Unit of inference is one pair, not each correlated hand.
    for h in range(hands):
        opponent = NAMES[h % len(NAMES)]
        results = [play(seed + h, n, seat, opponent, hand_index=h) for seat in (0, 1)]
        payoff = sum(r["payoff"] for r in results) / 2
        pairs.append(payoff / 2 * 100)  # 2-chip big blind
        per_opponent[opponent].append(payoff)
        for r in results:
            latency.extend(r["latencies"])
            total_rake += r["rake"]
        wealth += payoff
        peak = max(peak, wealth)
        drawdown = max(drawdown, peak - wealth)
    avg = mean(pairs)
    se = float(np.std(pairs, ddof=1) / sqrt(len(pairs))) if len(pairs) > 1 else None
    return {
        "schema_version": 1,
        "model": MODEL,
        "seed": seed,
        "players": n,
        "paired_deals": hands,
        "hands": hands * 2,
        "bb_per_100": avg,
        "ci95_normal_pair_clustered": [avg - 1.96 * se, avg + 1.96 * se]
        if se is not None
        else None,
        "max_drawdown_chips": drawdown,
        "rake_paid": total_rake,
        "legal_action_errors": 0,
        "integrity_errors": 0,
        "latency_ms": {f"p{p}": float(np.percentile(latency, p)) for p in (50, 95, 99)}
        if latency
        else {},
        "elapsed_seconds": perf_counter() - started,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "per_opponent_mean_chips": {k: mean(v) for k, v in per_opponent.items() if v},
        "limitations": [
            "Small mixed-opponent smoke benchmark; not evidence of profitability or robustness.",
            "Policies are intentionally simple heuristics. Opponent strength is not independently calibrated.",
            "Seat swaps share deals; confidence interval clusters by pair and uses a normal approximation.",
            "Fresh 100bb stacks each hand; not a bankroll or elimination simulation.",
        ],
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--hands", type=int, default=100, help="Number of paired deals (two hands each)")
    p.add_argument("--players", type=int, choices=range(2, 7), default=2)
    p.add_argument("--seed", type=int, default=20261031)
    p.add_argument("--output", default="artifacts/reports/simulation.json")
    args = p.parse_args()
    if not 1 <= args.hands <= 10000:
        p.error("hands must be 1–10000")
    report = benchmark(args.hands, args.seed, args.players)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
