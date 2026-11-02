"""Transparent showdown-EV Hold'em heuristic, NOT a Hold'em equilibrium solver."""

from math import exp
from time import perf_counter
from typing import Any

from backend.equity.calculate import calculate
from backend.game.models import AnalysisRequest
from backend.ranges.inference import infer

MODEL = "holdem-showdown-heuristic-v2"


def decide(view: dict, request: AnalysisRequest) -> dict:
    if request.strategy_requirement == "full_gto":
        raise ValueError(
            "Full-game GTO is not certified for this Hold’em game. Scoped river CFR and experimental all-street abstractions cannot satisfy this requirement."
        )
    if request.solver == "holdem_cfr":
        from backend.decisions.holdem import holdem_decision

        return holdem_decision(
            view, decide(view, request.model_copy(update={"solver": "heuristic"}))
        )
    if request.solver == "river_cfr":
        from backend.decisions.river import river_decision

        base = decide(view, request.model_copy(update={"solver": "heuristic"}))
        return river_decision(view, request, base)
    started = perf_counter()
    if request.revision != view["revision"]:
        raise ValueError("Analysis revision is stale")
    hero = view["hero"]
    if view["actor"] != hero or view["status"] != "playing":
        raise ValueError("Analysis requires the hero to be the current acting player")
    if len(view["hero_cards"]) != 2:
        raise ValueError("Select both hero cards before analysing")
    players = view["players"]
    opponents = [i for i, p in enumerate(players) if p["active"] and i != hero]
    if not opponents:
        raise ValueError("No eligible opponent")
    ranges = request.ranges
    if ranges is not None and len(ranges) != len(opponents):
        raise ValueError("Supply one range per active opponent, in seat order")
    known = view.get("known_cards", {})
    inferred, range_notes = infer(view, opponents, request.profile)
    ranges = (
        [r if r is not None else inferred[j] for j, r in enumerate(ranges)]
        if ranges is not None
        else inferred
    )
    for j, seat in enumerate(opponents):
        if str(seat) in known:
            ranges[j] = {"".join(known[str(seat)]): 1.0}
    dead = list(request.dead_cards)
    for seat, cards in known.items():
        if not players[int(seat)]["active"]:
            dead.extend(cards)
    eq = calculate(
        view["hero_cards"],
        view["board"],
        len(opponents),
        ranges=ranges,
        dead=dead,
        samples=request.samples,
        seed=request.seed,
    )
    equity = eq["equity"]
    legal, pot = view["legal"], view["pot"]
    call = legal["call_amount"]
    cfg = view["config"]
    rake_rate = cfg["rake"]

    def rake(amount):
        return min(cfg.get("rake_cap", 10), int(amount * rake_rate))

    actions: list[dict[str, Any]] = []
    if legal["fold"]:
        actions.append({"action": "fold", "amount": 0, "ev": 0.0})
    # A short caller cannot win opponents' excess commitments.
    contributions = [cfg["players"][i]["stack"] - p["stack"] for i, p in enumerate(players)]
    hero_total = contributions[hero] + call
    eligible_pot = (
        min(hero_total, contributions[hero])
        + sum(min(hero_total, c) for i, c in enumerate(contributions) if i != hero)
        + call
    )
    if legal["check_call"]:
        actions.append(
            {
                "action": "check_call",
                "amount": call,
                "ev": equity * (eligible_pot - rake(eligible_pot)) - call,
            }
        )
    if legal["min_raise"] is not None:
        lower, upper = legal["min_raise"], legal["max_raise"]
        candidates = {
            lower,
            *[
                max(lower, min(upper, round(players[hero]["bet"] + call + (pot + call) * fraction)))
                for fraction in (0.33, 0.67, 1.0)
            ],
        }
        for amount in sorted(candidates):
            investment = amount - players[hero]["bet"]
            future_total = contributions[hero] + investment
            opponent_calls = sum(
                min(players[i]["stack"], max(0, amount - players[i]["bet"])) for i in opponents
            )
            # Conservative zero fold-equity scenario; all eligible opponents call.
            estimated_pot = min(contributions[hero], future_total) + investment
            for i, c in enumerate(contributions):
                if i != hero:
                    additional = (
                        min(players[i]["stack"], max(0, amount - players[i]["bet"]))
                        if i in opponents
                        else 0
                    )
                    estimated_pot += min(future_total, c + additional)
            ev = equity * (estimated_pot - rake(estimated_pot)) - investment
            actions.append(
                {
                    "action": "raise",
                    "amount": amount,
                    "ev": ev,
                    "opponent_call_chips": opponent_calls,
                }
            )
    if not actions:
        raise ValueError("No legal decision available")
    best = max(a["ev"] for a in actions)
    # Softmax is a heuristic mixed policy, not a CFR strategy.
    temperature = max(cfg["big_blind"] * 0.3, pot * max(0.02, eq["standard_error"]))
    weights = [exp(max(-700, (a["ev"] - best) / temperature)) for a in actions]
    for a, w in zip(actions, weights):
        a["probability"] = w / sum(weights)
    chosen = max(actions, key=lambda a: a["ev"])
    odds = call / (eligible_pot or 1) if call else 0
    from backend.strategy.metrics import draw_outcomes, payoff_sensitivity, range_comparison

    diagnostics = {}
    if request.diagnostics:
        diagnostics["payoff_sensitivity"] = payoff_sensitivity(
            equity,
            eligible_pot - rake(eligible_pot),
            call,
            future_win=request.future_win,
            future_loss=request.future_loss,
            realisation=request.equity_realisation,
        )
        diagnostics["effective_stacks"] = {
            str(i): min(players[hero]["stack"], p["stack"])
            for i, p in enumerate(players)
            if i in opponents
        }
        diagnostics["stack_to_pot_ratio"] = (
            min(players[hero]["stack"], max(players[i]["stack"] for i in opponents)) / pot
            if pot
            else None
        )
        if len(view["board"]) >= 3:
            diagnostics["draws"] = draw_outcomes(view["hero_cards"], view["board"], dead)
            if len(opponents) == 1:
                diagnostics["public_ranges"] = range_comparison(
                    view["board"], request.hero_range, ranges[0], dead
                )
    return {
        "guarantee": {"kind": "heuristic", "full_game_gto": False, "exploitability": None},
        "diagnostics": diagnostics,
        "model": MODEL,
        "action": chosen["action"],
        "amount": chosen["amount"],
        "equity": eq,
        "actions": actions,
        "pot_odds": odds,
        "elapsed_ms": (perf_counter() - started) * 1000,
        "approximate": True,
        "revision": view["revision"],
        "range_notes": range_notes,
        "seed": request.seed,
        "explanation": [
            f"Estimated showdown share is {equity:.1%}; calling requires {odds:.1%} before future betting.",
            "Action values compare a check-down or all-call scenario, measured from this decision.",
            "Frequencies are a heuristic mixture; the separate Kuhn CFR model does not solve Hold’em.",
        ],
        "assumptions": [
            "Unknown folded cards remain in the deck.",
            "Automatic ranges use broad preflop raise likelihoods; these are heuristic and not calibrated opponent models.",
            "Zero fold equity; no implied odds, future-street search or range-conditioned response model.",
            "Multiway side-pot EV uses shared showdown equity and is approximate.",
            "Sampling error excludes uncertainty in opponent ranges and strategy assumptions.",
        ],
        "uncertainty": {
            "equity_95_half_width": eq["confidence_half_width"],
            "strategy": "Uncalibrated heuristic; no profit or equilibrium guarantee",
        },
    }
