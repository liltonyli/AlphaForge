"""Separate execution, indicator and corporate-action data contracts; no price recovery."""

import hashlib
import io
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from types import MappingProxyType

import exchange_calendars as xcals
import pandas as pd

from alphaforge.backtesting.actions import (
    ActionSchedule,
    Evidence,
    Split,
    aware,
    sha256_value,
    text,
)
from alphaforge.backtesting.models import (
    BacktestError,
    Bar,
    DataSource,
    PriceBasis,
    decimal_math,
    number,
    price,
)
from alphaforge.data.validation import validate_daily


def frame_sha256(frame: pd.DataFrame) -> str:
    stream = io.BytesIO()
    frame.to_parquet(stream, index=True)
    return hashlib.sha256(stream.getvalue()).hexdigest()


def _hashes(frames: Mapping[str, pd.DataFrame], declared: tuple[tuple[str, str], ...]) -> None:
    if type(declared) is not tuple or len(dict(declared)) != len(declared):
        raise BacktestError("hash manifest requires unique immutable symbol entries")
    if set(frames) != set(dict(declared)):
        raise BacktestError("hash manifest must cover exactly the supplied symbols")
    for symbol, digest in declared:
        sha256_value(digest)
        if frame_sha256(frames[symbol]) != digest:
            raise BacktestError(f"{symbol}: source revision or corruption: frame hash mismatch")


@dataclass(frozen=True)
class ExecutionContract:
    evidence: Evidence
    frame_hashes: tuple[tuple[str, str], ...]
    verification_reference: str
    price_basis: PriceBasis = PriceBasis.RAW
    currency: str = "USD"
    volume_basis: str = "as_traded_shares"

    def validate(self, frames: Mapping[str, pd.DataFrame], source: DataSource) -> None:
        if self.price_basis != PriceBasis.RAW or source.price_basis != PriceBasis.RAW:
            raise BacktestError(
                "execution requires raw as-traded prices; mixed adjustments rejected"
            )
        if self.currency != "USD" or self.volume_basis != "as_traded_shares":
            raise BacktestError("execution requires USD per as-traded share and as-traded volume")
        if not isinstance(self.evidence, Evidence) or (
            self.evidence.provider,
            self.evidence.dataset_id,
        ) != (source.provider, source.dataset_id):
            raise BacktestError("execution evidence must match the source identity")
        text(self.verification_reference, "raw execution-price verification reference")
        if not source.illustrative and not self.verification_reference.startswith("https://"):
            raise BacktestError(
                "real execution data requires an independent verification reference"
            )
        _hashes(frames, self.frame_hashes)
        for symbol, frame in frames.items():
            if not frame.adj_close.eq(frame.close).all():
                raise BacktestError(
                    f"{symbol}: execution compatibility adj_close must equal raw close"
                )
            last = frame.date.iloc[-1].date()
            calendar = xcals.get_calendar(
                "XNYS", start=last - timedelta(days=7), end=last + timedelta(days=7)
            )
            if self.evidence.acquired_at_utc < calendar.session_close(last).to_pydatetime():
                raise BacktestError("execution snapshot predates its final completed session")


@dataclass(frozen=True)
class IndicatorData:
    frames: Mapping[str, pd.DataFrame]
    evidence: Evidence
    frame_hashes: tuple[tuple[str, str], ...]
    convention: str = "point_in_time_fixed_units"
    units: str = "research index points"

    @decimal_math
    def prepare(self, symbols: set[str], start: str, end: str) -> dict[date, Mapping[str, Bar]]:
        if self.convention != "point_in_time_fixed_units" or not isinstance(
            self.evidence, Evidence
        ):
            raise BacktestError(
                "indicator series must explicitly declare point-in-time fixed units"
            )
        text(self.units, "indicator units")
        if set(self.frames) != symbols:
            raise BacktestError("indicator series must cover all execution symbols")
        frames = {symbol: frame.copy(deep=True) for symbol, frame in self.frames.items()}
        _hashes(frames, self.frame_hashes)
        calendar = xcals.get_calendar(
            "XNYS",
            start=date.fromisoformat(start) - timedelta(days=7),
            end=date.fromisoformat(end) + timedelta(days=7),
        )
        result: dict[date, dict[str, Bar]] = {}
        for symbol, frame in sorted(frames.items()):
            validate_daily(frame, symbol, start, end)
            if "available_at" not in frame:
                raise BacktestError("each indicator observation requires an availability timestamp")
            if frame[["dividends", "stock_splits", "capital_gains"]].ne(0).any().any():
                raise BacktestError(
                    "indicator actions must be separate, never embedded adjustments"
                )
            for row in frame.itertuples(index=False):
                aware(row.available_at, "indicator available_at")
                if row.available_at > calendar.session_close(row.date).to_pydatetime():
                    raise BacktestError("indicator observation unavailable at decision timestamp")
                if row.available_at > self.evidence.acquired_at_utc:
                    raise BacktestError("indicator availability postdates its source snapshot")
                session = row.date.date()
                result.setdefault(session, {})[symbol] = Bar(
                    session,
                    symbol,
                    number(row.open),
                    number(row.high),
                    number(row.low),
                    number(row.close),
                    number(row.volume),
                )
        return {session: MappingProxyType(bars) for session, bars in result.items()}


@dataclass(frozen=True)
class GapReview:
    symbol: str
    session: date
    explanation: str
    reference: str


@dataclass(frozen=True)
class CorporateData:
    execution: ExecutionContract
    actions: ActionSchedule
    indicators: IndicatorData | None = None
    gap_reviews: tuple[GapReview, ...] = ()

    def subset(self, symbols: set[str]) -> "CorporateData":
        indicators = self.indicators
        if indicators is not None:
            indicators = replace(
                indicators,
                frames={
                    symbol: frame
                    for symbol, frame in indicators.frames.items()
                    if symbol in symbols
                },
                frame_hashes=tuple(pair for pair in indicators.frame_hashes if pair[0] in symbols),
            )
        return replace(
            self,
            execution=replace(
                self.execution,
                frame_hashes=tuple(
                    pair for pair in self.execution.frame_hashes if pair[0] in symbols
                ),
            ),
            actions=replace(
                self.actions, events=tuple(e for e in self.actions.events if e.symbol in symbols)
            ),
            indicators=indicators,
            gap_reviews=tuple(g for g in self.gap_reviews if g.symbol in symbols),
        )

    @decimal_math
    def prepare(
        self, frames: Mapping[str, pd.DataFrame], source: DataSource, start: str, end: str
    ) -> dict[date, Mapping[str, Bar]] | None:
        self.execution.validate(frames, source)
        self.actions.validate(set(frames), start, end)
        reviews = {}
        for review in self.gap_reviews:
            if review.symbol not in frames or not start <= review.session.isoformat() < end:
                raise BacktestError("gap review outside input coverage")
            text(review.explanation, "gap explanation")
            text(review.reference, "gap verification reference")
            key = (review.symbol, review.session)
            if key in reviews:
                raise BacktestError("duplicate gap review")
            reviews[key] = review
        splits = {(e.symbol, e.session): e for e in self.actions.events if isinstance(e, Split)}
        observed_gaps = set()
        for symbol, frame in frames.items():
            previous = None
            for row in frame.itertuples(index=False):
                if previous is not None:
                    event = splits.get((symbol, row.date.date()))
                    reference = previous * (
                        Decimal(event.denominator) / event.numerator if event else 1
                    )
                    if any(
                        abs(number(value) / reference - 1) >= Decimal(".5")
                        for value in (row.open, row.close)
                    ):
                        key = (symbol, row.date.date())
                        observed_gaps.add(key)
                        if key not in reviews:
                            raise BacktestError(
                                f"{symbol} {row.date.date()}: large gap needs review; "
                                "no split inferred"
                            )
                previous = price(row.close)
        if set(reviews) != observed_gaps:
            raise BacktestError("gap acknowledgement must correspond to an observed large gap")
        return self.indicators.prepare(set(frames), start, end) if self.indicators else None

    def description(self) -> dict:
        indicator = self.indicators
        return {
            "execution": asdict(self.execution),
            "actions": asdict(self.actions),
            "indicators": {
                "evidence": asdict(indicator.evidence),
                "frame_hashes": indicator.frame_hashes,
                "convention": indicator.convention,
                "units": indicator.units,
            }
            if indicator
            else {"convention": "causal_split_normalization_of_observed_raw_prefix"},
            "gap_reviews": [asdict(review) for review in self.gap_reviews],
            "payment_policy": "verified XNYS pay date; cash after open trades, before close marks",
            "fractional_policy": "reject run atomically at action; no invented cash-in-lieu",
            "boundary_policy": "cash-only start; in-range actions; end receivables retained",
        }
