"""Validated tournament inputs. Money/prizes and poker chips are distinct integer units."""

from typing import Annotated

from pydantic import Field, StrictInt, model_validator

from backend.game.models import Model, Player
from simulator.opponents.policies import NAMES

Positive = Annotated[StrictInt, Field(gt=0, le=1_000_000_000)]
Nonnegative = Annotated[StrictInt, Field(ge=0, le=1_000_000_000)]


class TournamentPlayer(Player):
    policy: str = "random"

    @model_validator(mode="after")
    def valid_policy(self):
        if self.policy not in (*NAMES, "icm"):
            raise ValueError("Unsupported tournament policy")
        return self


class TournamentLevel(Model):
    hands: Positive = 10
    small_blind: Annotated[StrictInt, Field(gt=0, le=1_000_000)] = 1
    big_blind: Annotated[StrictInt, Field(gt=0, le=1_000_000)] = 2
    ante: Nonnegative = 0

    @model_validator(mode="after")
    def valid_blinds(self):
        if self.small_blind > self.big_blind:
            raise ValueError("Small blind cannot exceed big blind")
        return self


def default_levels():
    return [
        TournamentLevel(hands=10, small_blind=sb, big_blind=bb, ante=ante)
        for sb, bb, ante in [
            (1, 2, 0),
            (2, 4, 0),
            (5, 10, 1),
            (10, 20, 2),
            (25, 50, 5),
            (50, 100, 10),
            (100, 200, 20),
            (500, 1000, 100),
        ]
    ]


class TournamentConfig(Model):
    name: str = Field(default="Local tournament", min_length=1, max_length=100)
    seed: Annotated[StrictInt, Field(ge=0, le=2**32 - 1)] = 42
    players: list[TournamentPlayer] = Field(min_length=2, max_length=36)
    levels: list[TournamentLevel] = Field(
        default_factory=default_levels, min_length=1, max_length=100
    )
    payouts: list[Nonnegative] = Field(default_factory=lambda: [100], min_length=1, max_length=36)
    max_seats: Annotated[StrictInt, Field(ge=3, le=6)] = 6
    compute_icm: bool = True
    icm_samples: Annotated[StrictInt, Field(ge=100, le=4096)] = 256
    decision_samples: Annotated[StrictInt, Field(ge=100, le=1000)] = 100

    @model_validator(mode="after")
    def valid_tournament(self):
        if len({p.id for p in self.players}) != len(self.players):
            raise ValueError("Tournament player identities must be unique")
        if len(self.payouts) > len(self.players) or not sum(self.payouts):
            raise ValueError("Supply a positive prize pool with no more prizes than entrants")
        if any(a < b for a, b in zip(self.payouts, self.payouts[1:])):
            raise ValueError("Payouts must be descending")
        if sum(p.stack for p in self.players) > 1_000_000_000:
            raise ValueError("Total tournament chips exceed the hand engine limit")
        return self
