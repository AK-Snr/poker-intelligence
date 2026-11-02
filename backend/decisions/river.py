"""Connect public-range river CFR to the same validated Copilot/bot interface."""

from time import perf_counter
from typing import Any

from backend.game.models import AnalysisRequest
from backend.ranges.inference import infer
from backend.solvers.river import RiverCFR, RiverGame


def river_decision(view: dict, request: AnalysisRequest, base: dict) -> dict:
    started = perf_counter()
    active = [i for i, p in enumerate(view["players"]) if p["active"]]
    if len(active) != 2 or len(view["board"]) != 5:
        raise ValueError("River CFR currently supports exactly two active players on the river")
    if view["config"]["rake"]:
        raise ValueError("Zero-sum river certification requires zero rake")
    button = view["button"]
    n = len(view["players"])
    order = [(button + 1 + i) % n for i in range(n) if (button + 1 + i) % n in active]
    raw = view.get("events", [])
    after_board: list[dict[str, Any]] = []
    for event in raw:
        if event["type"] == "board":
            after_board = []
        elif event["type"] == "action":
            after_board.append(event)
    history: tuple[str, ...] = ()
    bet_seen = False
    stack = min(view["players"][i]["stack"] + view["players"][i]["bet"] for i in active)
    for event in after_board:
        if event["action"] == "raise":
            if bet_seen:
                raise ValueError("River CFR one-bet abstraction excludes re-raised histories")
            history += (f"bet:{min(stack, event['amount'])}",)
            bet_seen = True
        elif event["action"] == "check_call" and not bet_seen:
            history += ("check",)
        else:
            raise ValueError("River CFR history is outside the supported betting abstraction")
    actor_index = len(history) % 2
    if order[actor_index] != view["hero"]:
        raise ValueError("River action history is incomplete or inconsistent with acting seat")
    pot = view["pot"] - sum(view["players"][i]["bet"] for i in active)
    if stack <= 0 or pot <= 0:
        raise ValueError("No remaining contested river betting game")
    minimum = min(stack, view["config"]["big_blind"])
    sizes = {min(stack, max(minimum, round(pot * f))) for f in request.bet_fractions[:3]}
    sizes.add(stack)
    if bet_seen:
        sizes.add(int(history[-1].split(":")[1]))
    public_ranges: list[dict[str, float] | None] = [None, None]
    public_ranges[actor_index] = request.hero_range
    inferred, _ = infer(view, [order[1 - actor_index]], request.profile)
    public_ranges[1 - actor_index] = (
        request.ranges[0] if request.ranges and request.ranges[0] is not None else inferred[0]
    )
    other = order[1 - actor_index]
    known = view.get("known_cards", {}).get(str(other))
    if known:
        public_ranges[1 - actor_index] = {"".join(known): 1.0}
    dead = list(request.dead_cards)
    for seat, cards in view.get("known_cards", {}).items():
        if int(seat) not in active:
            dead.extend(cards)
    game = RiverGame(tuple(view["board"]), pot, stack, tuple(sorted(sizes)))
    solver = RiverCFR(game, (public_ranges[0], public_ranges[1]), tuple(dead)).train(
        request.solver_iterations, request.solver_budget_ms
    )
    probabilities = solver.query(view["hero_cards"], history)
    values = solver.action_values(view["hero_cards"], history)
    legal = view["legal"]
    actions = []
    for action, probability in probabilities.items():
        if action == "fold":
            name, amount = "fold", 0
        elif action in ("check", "call"):
            name, amount = "check_call", legal["call_amount"]
        else:
            name, amount = "raise", int(action.split(":")[1])
        valid = (
            (name == "fold" and legal["fold"])
            or (name == "check_call" and legal["check_call"])
            or (
                name == "raise"
                and legal["min_raise"] is not None
                and legal["min_raise"] <= amount <= legal["max_raise"]
            )
        )
        if not valid:
            raise ValueError("Abstraction generated an action outside authoritative legal bounds")
        actions.append(
            {"action": name, "amount": amount, "probability": probability, "ev": values[action]}
        )
    chosen = max(actions, key=lambda a: a["probability"])
    base.update(
        model="holdem-river-cfrplus-v1",
        actions=actions,
        action=chosen["action"],
        amount=chosen["amount"],
        solver=solver.report(),
        guarantee={
            "kind": "finite-river-abstraction",
            "full_game_gto": False,
            "exploitability": solver.report()["exploitability"],
        },
        elapsed_ms=(perf_counter() - started) * 1000 + base["elapsed_ms"],
        explanation=[
            "River CFR+ solves the selected finite betting abstraction using both public ranges.",
            "The opponent policy never receives your actual private cards.",
            "EV includes the average continuation and is measured forward from this decision.",
        ],
        assumptions=[
            "One bet then fold/call; re-raises are excluded from the action abstraction.",
            "Exact best-response exploitability certifies this river game only.",
            "Zero rake; public starting-range weights must describe beliefs before this river action history.",
        ],
    )
    return base
