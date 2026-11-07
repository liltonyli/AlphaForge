"""Small strategy contract and immutable research decisions, independent of execution."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from alphaforge.backtesting.models import BacktestError, Bar


class Target(StrEnum):
    LONG = "long"
    FLAT = "flat"


@dataclass(frozen=True)
class Decision:
    target: Target | None
    reason: str
    indicators: tuple[tuple[str, Decimal | None], ...] = ()

    def __post_init__(self) -> None:
        if self.target is not None and not isinstance(self.target, Target):
            raise BacktestError("decision target must be Target.LONG, Target.FLAT, or None")


class Strategy(Protocol):
    name: str

    @property
    def warmup(self) -> int: ...

    def decide(self, history: Sequence[Bar], previous: Target) -> Decision: ...


@dataclass(frozen=True)
class SignalRecord:
    session: date
    symbol: str
    strategy: str
    signal_at_utc: datetime
    eligible_open_at_utc: datetime | None
    decision: Decision
    effective_target: Target
    regime: str | None
    order_id: str | None
    side: str | None
    quantity: int
    note: str
