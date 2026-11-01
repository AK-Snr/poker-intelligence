"""Derive per-hand descriptive observations from a completed, observed event log."""

from backend.game.engine import replay
from backend.game.models import Event, HandConfig


def observations(hand_id: str, config: HandConfig, events: list[Event]) -> list[tuple[str, dict]]:
    if replay(config, events).view()["status"] != "complete":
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
        }
        for _ in config.players
    ]
    for i in range(len(events)):
        e = events[i]
        if e.type != "action":
            continue
        before = replay(config, events[:i]).view()
        actor = before["actor"]
        if actor is None:
            raise ValueError("Action history has no acting player")
        r = records[actor]
        facing = before["legal"]["call_amount"] > 0
        r["facing_bet"] = r["facing_bet"] or facing
        r["folded_to_bet"] = r["folded_to_bet"] or (facing and e.action == "fold")
        r["aggressive"] = r["aggressive"] or e.action == "raise"
        if before["street"] == "preflop":
            r["pfr"] = r["pfr"] or e.action == "raise"
            r["vpip"] = r["vpip"] or e.action == "raise" or (facing and e.action == "check_call")
    positions = replay(config, []).view()["players"]
    for i, r in enumerate(records):
        r["position"] = positions[i]["position"]
    return [(p.id, r) for p, r in zip(config.players, records)]
