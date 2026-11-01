"""Authoritative PokerKit adapter with pure configuration/event replay.

PokerKit indexes SB then BB at multiway tables, but BB then SB heads-up.
Our seat permutation starts left of the button in both cases.
"""

from dataclasses import dataclass
from decimal import Decimal

from pokerkit import Automation, Mode, NoLimitTexasHoldem, State

from backend.cards.evaluator import validate_cards
from backend.game.models import Event, HandConfig

AUTOMATIONS = (
    Automation.ANTE_POSTING,
    Automation.BET_COLLECTION,
    Automation.BLIND_OR_STRADDLE_POSTING,
    Automation.HAND_KILLING,
    Automation.CHIPS_PUSHING,
    Automation.CHIPS_PULLING,
    Automation.RUNOUT_COUNT_SELECTION,
)


@dataclass
class Replayed:
    state: State
    seats: list[int]
    holes: dict[int, list[str]]
    board: list[str]
    config: HandConfig

    def view(self) -> dict:
        s, cfg = self.state, self.config
        n = len(self.seats)
        actor = self.seats[s.actor_index] if s.actor_index is not None else None
        order = {seat: i for i, seat in enumerate(self.seats)}
        names = ["SB", "BB", "UTG", "HJ", "CO", "BTN"][-n:] if n > 2 else ["BB", "BTN / SB"]
        if n > 2:
            names = ["SB", "BB"] + {
                3: ["BTN"],
                4: ["CO", "BTN"],
                5: ["UTG", "CO", "BTN"],
                6: ["UTG", "HJ", "CO", "BTN"],
            }[n]
        players = []
        for seat, p in enumerate(cfg.players):
            i = order[seat]
            players.append(
                {
                    "id": p.id,
                    "name": p.name,
                    "stack": s.stacks[i],
                    "bet": s.bets[i],
                    "active": s.statuses[i],
                    "position": names[i],
                }
            )
        needs_board = (
            (3 if not self.board else 1) if s.can_burn_card() else (s.board_dealing_count or 0)
        )
        showdown = []
        if s.showdown_index is not None:
            showdown = [
                self.seats[i]
                for i in s.player_indices
                if s.statuses[i] and self.seats[i] not in self.holes
            ]
        legal = {
            "fold": bool(s.checking_or_calling_amount) and s.can_fold(),
            "check_call": s.can_check_or_call(),
            "call_amount": s.checking_or_calling_amount or 0,
            "min_raise": s.min_completion_betting_or_raising_to_amount
            if s.can_complete_bet_or_raise_to()
            else None,
            "max_raise": s.max_completion_betting_or_raising_to_amount
            if s.can_complete_bet_or_raise_to()
            else None,
        }
        # total_pot_amount already includes current street bets.
        pot = int(s.total_pot_amount) if s.status else 0
        raked = sum(p.stack for p in cfg.players) - sum(s.stacks) if not s.status else 0
        if sum(s.stacks) + pot + raked != sum(p.stack for p in cfg.players):
            raise ValueError("Chip conservation failed")
        return {
            "schema_version": 1,
            "players": players,
            "hero": cfg.hero,
            "button": cfg.button,
            "board": self.board,
            "hero_cards": self.holes.get(cfg.hero, []),
            "known_cards": {str(k): v for k, v in self.holes.items()},
            "pot": pot,
            "rake_paid": raked,
            "street": "complete"
            if not s.status
            else ["preflop", "flop", "turn", "river"][min(3, s.street_index or 0)],
            "actor": actor,
            "legal": legal,
            "needs_board": needs_board,
            "needs_showdown": showdown,
            "status": "playing" if s.status else "complete",
            "payouts": [s.payoffs[order[seat]] for seat in range(n)],
            "side_pots": [
                {"amount": p.unraked_amount, "eligible": [self.seats[i] for i in p.player_indices]}
                for p in s.pots
            ],
            "config": cfg.model_dump(),
        }


def replay(config: HandConfig, events: list[Event]) -> Replayed:
    n = len(config.players)
    seats = [(config.button + 1 + i) % n for i in range(n)]
    holes = {config.hero: list(config.hero_cards)} if config.hero_cards else {}
    board: list[str] = []
    ids = set()
    # Hole-card corrections reconstruct state; past board cards remain immutable events.
    for event in events:
        if event.event_id:
            if event.event_id in ids:
                raise ValueError("Duplicate event identifier")
            ids.add(event.event_id)
        if event.type == "cards":
            if event.player is None or not 0 <= event.player < n:
                raise ValueError("Invalid hole-card seat")
            holes[event.player] = list(event.cards)
        elif event.type == "board":
            board.extend(event.cards)
    validate_cards([c for cs in holes.values() for c in cs] + board)

    def rake(amount, state):
        # Pure callback: PokerKit may inspect pots repeatedly. Cap is per pot.
        charge = 0
        if any(state.board_cards):
            charge = min(config.rake_cap, int(Decimal(amount) * Decimal(str(config.rake))))
        return charge, amount - charge

    state = NoLimitTexasHoldem.create_state(
        AUTOMATIONS,
        True,
        config.ante,
        (config.small_blind, config.big_blind),
        config.big_blind,
        [config.players[i].stack for i in seats],
        n,
        mode=Mode.CASH_GAME,
        rake=rake,
    )
    for i, seat in enumerate(seats):
        state.deal_hole("".join(holes.get(seat, ["??", "??"])), i)
    result = Replayed(state, seats, holes, [], config)
    settle_known(result)
    for event in events:
        if event.type == "cards":
            continue
        if not state.status:
            raise ValueError("Hand is complete; no more actions or board cards are accepted")
        if event.type == "board":
            if state.can_burn_card():
                state.burn_card("??")
            if state.board_dealing_count != len(event.cards):
                raise ValueError("Board cards are out of order or betting is unfinished")
            state.deal_board("".join(event.cards))
            result.board.extend(event.cards)
        elif event.action == "fold":
            state.fold()
        elif event.action == "check_call":
            state.check_or_call()
        elif event.action == "raise":
            state.complete_bet_or_raise_to(event.amount)
        settle_known(result)
    result.view()  # enforce accounting at every accepted prefix
    return result


def settle_known(result: Replayed) -> None:
    s = result.state
    while s.showdown_index is not None:
        i = s.showdown_index
        if i is None or result.seats[i] not in result.holes:
            break  # unknown observed cards cannot be fabricated or randomly settled
        s.show_or_muck_hole_cards(True, i)
