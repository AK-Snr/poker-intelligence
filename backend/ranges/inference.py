"""Conservative action-conditioned preflop priors, explicitly heuristic."""

from backend.game.engine import replay
from backend.game.models import Event, HandConfig
from backend.ranges.weighted import condition, preset


def infer(view: dict, opponents: list[int], profile: str = "unknown") -> tuple[list, list[str]]:
    ranges = [preset(profile) for _ in opponents]
    updates = [0] * len(opponents)
    config = HandConfig.model_validate(view["config"])
    raw_events = view.get("events", [])
    events = [Event.model_validate(e) for e in raw_events]
    for i, event in enumerate(events):
        if event.type != "action" or event.action != "raise":
            continue
        before = replay(config, events[:i]).view()
        actor = before["actor"]
        if before["street"] != "preflop" or actor not in opponents:
            continue
        j = opponents.index(actor)
        ranges[j] = condition(ranges[j], "raise")
        # Keep a broad positive floor; few observations cannot create certainty.
        ranges[j] = {k: max(0.1, w) for k, w in ranges[j].items()}
        updates[j] += 1
    result = [
        None if profile == "unknown" and updates[j] == 0 else weights
        for j, weights in enumerate(ranges)
    ]
    notes = [
        f"Seat {seat + 1}: {updates[j]} observed preflop raise updates; broad heuristic prior."
        for j, seat in enumerate(opponents)
    ]
    return result, notes
