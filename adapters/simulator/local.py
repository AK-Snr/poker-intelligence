"""Acknowledged local environment. No remote or real-money transport exists."""

from copy import deepcopy
from threading import Lock

from backend.game.engine import replay
from backend.game.models import Event, HandConfig


class LocalAdapter:
    def __init__(self, config: HandConfig, holes: list[list[str]], runout: list[str]):
        self.config = config
        self.holes = holes
        self.runout = runout
        self.events = [Event(type="cards", player=i, cards=cards) for i, cards in enumerate(holes)]
        self.revision = 0
        self.acks: dict[str, dict] = {}
        self.lock = Lock()
        replay(config, self.events)

    def state(self):
        view = replay(self.config, self.events).view()
        view["revision"] = self.revision
        return view

    def observation(self, player: int):
        view = deepcopy(self.state())
        if view["actor"] != player:
            raise ValueError("Observation requested for a non-acting seat")
        view["hero"] = player
        view["hero_cards"] = list(self.holes[player])
        view["known_cards"] = {str(player): list(self.holes[player])}
        view["config"]["hero"] = player
        view["config"]["hero_cards"] = list(self.holes[player])
        # Opponent hole-card events are never included in public observations.
        view["events"] = [e.model_dump() for e in self.events if e.type != "cards"]
        return view

    def submit(self, *, revision: int, actor: int, event: Event, action_id: str):
        with self.lock:
            signature = {"revision": revision, "actor": actor, "event": event.model_dump()}
            if action_id in self.acks:
                old = self.acks[action_id]
                if old["signature"] != signature:
                    raise ValueError("Action ID reused for different request")
                return old
            view = self.state()
            if revision != self.revision or actor != view["actor"] or event.type != "action":
                raise ValueError("Stale, ambiguous or non-action submission")
            proposed = self.events + [event]
            replay(self.config, proposed)
            self.events = proposed
            self.revision += 1
            ack = {
                "action_id": action_id,
                "revision": self.revision,
                "acknowledged": True,
                "signature": signature,
            }
            self.acks[action_id] = ack
            return ack

    def advance_board(self):
        with self.lock:
            view = self.state()
            count = view["needs_board"]
            if not count:
                raise ValueError("Board not ready")
            start = len(view["board"])
            event = Event(type="board", cards=self.runout[start : start + count])
            replay(self.config, self.events + [event])
            self.events.append(event)
            self.revision += 1
            return self.state()
