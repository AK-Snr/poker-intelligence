"""Canonical v1 commands. Chips are strict integers; unknown cards are absent."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

Chip = Annotated[StrictInt, Field(ge=0, le=1_000_000_000)]
Card = Annotated[str, Field(pattern=r"^[2-9TJQKA][cdhs]$")]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Player(Model):
    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=40)
    stack: Annotated[StrictInt, Field(gt=0, le=1_000_000_000)] = 200


class HandConfig(Model):
    name: str = Field(default="Untitled hand", min_length=1, max_length=100)
    players: list[Player] = Field(min_length=2, max_length=6)
    button: StrictInt = 0
    hero: StrictInt = 0
    small_blind: Annotated[StrictInt, Field(gt=0, le=1_000_000)] = 1
    big_blind: Annotated[StrictInt, Field(gt=0, le=1_000_000)] = 2
    ante: Chip = 0
    rake: float = Field(default=0, ge=0, le=0.1)
    rake_cap: Chip = 10
    hero_cards: list[Card] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def valid_table(self):
        n = len(self.players)
        if not 0 <= self.button < n or not 0 <= self.hero < n:
            raise ValueError("Button and hero must identify occupied seats")
        if self.small_blind > self.big_blind:
            raise ValueError("Small blind cannot exceed big blind")
        if len({p.id for p in self.players}) != n:
            raise ValueError("Player identities must be unique")
        if len(self.hero_cards) not in (0, 2) or len(set(self.hero_cards)) != len(self.hero_cards):
            raise ValueError("Choose two distinct hero cards or leave both unknown")
        return self


class Event(Model):
    type: Literal["action", "board", "cards"]
    action: Literal["fold", "check_call", "raise"] | None = None
    amount: Chip | None = None
    cards: list[Card] = Field(default_factory=list, max_length=3)
    player: StrictInt | None = None
    event_id: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def valid_event(self):
        if self.type == "action":
            if self.action is None or self.cards or self.player is not None:
                raise ValueError("Action requires an action and no card fields")
            if (self.action == "raise") != (self.amount is not None):
                raise ValueError("Only a raise requires an amount (total street contribution)")
        elif self.action is not None or self.amount is not None:
            raise ValueError("Card events cannot carry an action")
        elif self.type == "cards" and (self.player is None or len(self.cards) != 2):
            raise ValueError("Hole-card edits require a player and two cards")
        elif self.type == "board" and (self.player is not None or len(self.cards) not in (1, 3)):
            raise ValueError("Deal three flop cards or one turn/river card")
        if len(set(self.cards)) != len(self.cards):
            raise ValueError("Duplicate cards are not permitted")
        return self


class Command(Model):
    revision: Annotated[StrictInt, Field(ge=0)]
    event: Event


class Revision(Model):
    revision: Annotated[StrictInt, Field(ge=0)]


class Replay(Model):
    index: Annotated[StrictInt, Field(ge=0)]
    name: str | None = Field(default=None, max_length=100)


class HandExport(Model):
    schema_version: Literal[1] = 1
    config: HandConfig
    events: list[Event] = Field(default_factory=list, max_length=1000)


class AnalysisRequest(Model):
    strategy_requirement: Literal["supported", "full_gto"] = "supported"
    diagnostics: bool = False
    future_win: float = Field(default=0, ge=0, le=1_000_000_000)
    future_loss: float = Field(default=0, ge=0, le=1_000_000_000)
    equity_realisation: float = Field(default=1, ge=0, le=1)
    solver: Literal["heuristic", "river_cfr", "holdem_cfr"] = "heuristic"
    hero_range: dict[str, float] | None = None
    solver_iterations: int = Field(default=1000, ge=1, le=100000)
    solver_budget_ms: int = Field(default=3000, ge=10, le=120000)
    bet_fractions: list[Annotated[float, Field(gt=0, le=3)]] = Field(
        default_factory=lambda: [0.5, 1.0], min_length=1, max_length=5
    )
    revision: Annotated[StrictInt, Field(ge=0)]
    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    samples: int = Field(default=1000, ge=100, le=10000)
    dead_cards: list[Card] = Field(default_factory=list, max_length=20)
    ranges: list[dict[str, float] | None] | None = Field(default=None, max_length=5)
    profile: Literal["unknown", "tight", "loose", "passive", "aggressive"] = "unknown"
