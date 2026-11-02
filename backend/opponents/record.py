"""Derive opportunity-counted descriptive observations from completed event replay."""

from backend.game.engine import replay
from backend.game.models import Event, HandConfig


def observations(hand_id: str, config: HandConfig, events: list[Event]) -> list[tuple[str, dict]]:
    final = replay(config, events).view()
    if final["status"] != "complete":
        raise ValueError("Only completed hands can enter persistent opponent statistics")
    records = [
        {
            "observation_id": f"hand:{hand_id}",
            "hand_id": hand_id,
            "position": "",
            "vpip": False,
            "pfr": False,
            "facing_bet": False,
            "folded_to_bet": False,
            "aggressive": False,
            "trials": {},
            "bet_sizes": [],
        }
        for _ in config.players
    ]

    def trial(seat, metric, identifier, success):
        records[seat]["trials"].setdefault(metric, []).append(
            {"id": identifier, "success": success}
        )

    preflop_raises = 0
    preflop_aggressor = None
    street = "preflop"
    street_aggression = False
    last_was_raise = False
    saw_flop: set[int] = set()
    showdown: set[int] = set()
    showdown_base = None
    before = replay(config, []).view()
    for i, event in enumerate(events):
        identifier = event.event_id or f"event:{i}"
        if before["street"] != street:
            street = before["street"]
            street_aggression = False
            last_was_raise = False
        if event.type == "board" and not before["board"]:
            saw_flop.update(j for j, p in enumerate(before["players"]) if p["active"])
        if event.type == "action":
            actor = before["actor"]
            if actor is None:
                raise ValueError("Action history has no acting player")
            row = records[actor]
            legal = before["legal"]
            facing = legal["call_amount"] > 0
            row["facing_bet"] |= facing
            row["folded_to_bet"] |= facing and event.action == "fold"
            row["aggressive"] |= event.action == "raise"
            if facing:
                trial(actor, "call", identifier, event.action == "check_call")
                if last_was_raise:
                    trial(actor, "fold_to_raise", identifier, event.action == "fold")
            if legal["min_raise"] is not None:
                trial(actor, "bet_or_raise", identifier, event.action == "raise")
                if street == "preflop" and preflop_raises in (1, 2):
                    trial(
                        actor,
                        "three_bet" if preflop_raises == 1 else "four_bet",
                        identifier,
                        event.action == "raise",
                    )
                if street == "flop" and actor == preflop_aggressor and not street_aggression:
                    trial(actor, "continuation_bet", identifier, event.action == "raise")
            if street == "preflop":
                row["pfr"] |= event.action == "raise"
                row["vpip"] |= event.action == "raise" or (facing and event.action == "check_call")
            if event.action == "raise":
                investment = event.amount - before["players"][actor]["bet"]
                row["bet_sizes"].append(
                    {
                        "id": identifier,
                        "street": street,
                        "amount": investment,
                        "raise_to": event.amount,
                        "pot_before": before["pot"],
                        "call_amount": legal["call_amount"],
                    }
                )
                last_was_raise = any(p["bet"] > 0 for p in before["players"])
                street_aggression = True
                if street == "preflop":
                    preflop_raises += 1
                    preflop_aggressor = actor
        after = replay(config, events[: i + 1]).view()
        if (
            not showdown
            and before["status"] != "complete"
            and len(after["board"]) == 5
            and (after["status"] == "complete" or after.get("needs_showdown"))
        ):
            candidates = {j for j, p in enumerate(before["players"]) if p["active"]}
            if event.type == "action" and event.action == "fold":
                candidates.discard(before["actor"])
            if len(candidates) > 1:
                showdown = candidates
                showdown_base = [p["stack"] for p in before["players"]]
                if event.type == "action" and event.action == "check_call":
                    showdown_base[before["actor"]] -= before["legal"]["call_amount"]
        before = after
    positions = replay(config, []).view()["players"]
    for seat, row in enumerate(records):
        row["position"] = positions[seat]["position"]
        if seat in saw_flop:
            trial(seat, "went_to_showdown", "hand:showdown", seat in showdown)
        if seat in showdown and showdown_base:
            # Gross pot receipts, including side pots/splits, rather than net hand profit.
            won = final["players"][seat]["stack"] > showdown_base[seat]
            trial(seat, "won_showdown", "hand:showdown", won)
    return [(player.id, row) for player, row in zip(config.players, records)]
