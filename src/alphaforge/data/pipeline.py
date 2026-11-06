"""Validated downloads, conservative incremental updates, and cache loading."""

import logging
from datetime import date, timedelta

import numpy as np
import pandas as pd

from alphaforge.config import Config
from alphaforge.data.providers import DailyProvider
from alphaforge.data.storage import DatasetStore, write_json
from alphaforge.data.validation import normalize_history, validate_daily

LOGGER = logging.getLogger(__name__)
NUMERIC_COLUMNS = [
    "open",
    "high",
    "low",
    "close",
    "adj_close",
    "volume",
    "dividends",
    "stock_splits",
    "capital_gains",
]


def _fetch(provider: DailyProvider, store: DatasetStore, symbol: str, start: str, end: str):
    raw = provider.fetch(symbol, start, end)
    source = store.capture(
        raw,
        symbol=symbol,
        start=start,
        end=end,
        provider=provider.name,
        parameters=getattr(provider, "parameters", {}),
    )
    try:
        frame = normalize_history(raw, symbol)
        validate_daily(frame, symbol, start, end)
    except Exception as error:
        write_json(
            (store.root / source["raw_path"]).with_suffix(".validation.json"),
            {
                "accepted": False,
                "error_type": type(error).__name__,
                "error": str(error),
            },
        )
        raise
    return frame, source


def _consistent_overlap(old: pd.DataFrame, incoming: pd.DataFrame) -> bool:
    overlap = old.merge(incoming, on="date", suffixes=("_old", "_new"))
    if overlap.empty:
        return False
    for column in NUMERIC_COLUMNS:
        # Permit float representation noise, not revisions to prices/actions.
        if not np.allclose(
            overlap[f"{column}_old"], overlap[f"{column}_new"], rtol=1e-10, atol=1e-10
        ):
            return False
    new_rows = incoming[incoming["date"] > old["date"].max()]
    return not new_rows[["dividends", "stock_splits", "capital_gains"]].gt(0).any().any()


def ingest_symbol(
    config: Config,
    symbol: str,
    provider: DailyProvider,
    *,
    refresh: bool = False,
    incremental: bool = False,
) -> dict:
    if refresh and incremental:
        raise ValueError("refresh and incremental are mutually exclusive")
    if symbol not in config.symbols:
        raise ValueError("symbol is outside configured universe")
    store = DatasetStore(config.root)
    cached = None if refresh else store.load(symbol)
    if cached is not None:
        previous, manifest = cached
        validate_daily(previous, symbol, manifest["start"], manifest["end_exclusive"])
        if (
            manifest["start"] == config.start
            and manifest["end_exclusive"] == config.end
            and manifest["provider"] == provider.name
        ):
            return {
                "symbol": symbol,
                "status": "cached",
                "dataset_id": manifest["dataset_id"],
                "validation": manifest["validation"],
            }
        extendable = (
            incremental
            and manifest["start"] == config.start
            and manifest["provider"] == provider.name
            and manifest["end_exclusive"] < config.end
        )
        if extendable:
            overlap_start = max(
                date.fromisoformat(config.start),
                date.fromisoformat(manifest["end_exclusive"]) - timedelta(days=14),
            ).isoformat()
            incoming, source = _fetch(provider, store, symbol, overlap_start, config.end)
            if _consistent_overlap(previous, incoming):
                frame = pd.concat(
                    [
                        previous[previous["date"] < pd.Timestamp(overlap_start)],
                        incoming,
                    ],
                    ignore_index=True,
                )
                validation = validate_daily(frame, symbol, config.start, config.end)
                result = store.publish(
                    frame,
                    source=source,
                    start=config.start,
                    end=config.end,
                    validation=validation,
                    sources=[*manifest["sources"], source],
                    mode="incremental",
                )
                return {
                    "symbol": symbol,
                    "status": "incremental",
                    "dataset_id": result["dataset_id"],
                    "validation": validation,
                }
            LOGGER.info("incremental_requires_full_refresh", extra={"symbol": symbol})
    frame, source = _fetch(provider, store, symbol, config.start, config.end)
    validation = validate_daily(frame, symbol, config.start, config.end)
    result = store.publish(
        frame,
        source=source,
        start=config.start,
        end=config.end,
        validation=validation,
        sources=[source],
        mode="full",
    )
    return {
        "symbol": symbol,
        "status": "downloaded",
        "dataset_id": result["dataset_id"],
        "validation": validation,
    }


def ingest(
    config: Config, provider: DailyProvider, *, refresh: bool = False, incremental: bool = False
) -> dict:
    results, failures = [], []
    for symbol in config.symbols:
        try:
            result = ingest_symbol(
                config, symbol, provider, refresh=refresh, incremental=incremental
            )
            results.append(result)
            LOGGER.info("dataset_ready", extra={"symbol": symbol, "status": result["status"]})
        except Exception as error:
            failures.append(
                {"symbol": symbol, "error_type": type(error).__name__, "error": str(error)}
            )
            LOGGER.error("dataset_failed", extra=failures[-1])
    summary = {
        "success": not failures,
        "start": config.start,
        "end_exclusive": config.end,
        "end_policy": config.end_policy,
        "resolved_at_utc": config.resolved_at_utc,
        "results": results,
        "failures": failures,
    }
    write_json(config.root / "ingestion_report.json", summary)
    return summary


def load_validated(config: Config) -> tuple[dict[str, pd.DataFrame], dict]:
    store = DatasetStore(config.root)
    frames, summaries = {}, {}
    for symbol in config.symbols:
        cached = store.load(symbol)
        if cached is None:
            raise FileNotFoundError(f"{symbol}: no dataset; run ingest first")
        frame, manifest = cached
        if (
            manifest["start"] != config.start
            or manifest["end_exclusive"] != config.end
            or manifest["provider"] != config.provider
        ):
            raise ValueError(f"{symbol}: cached dataset does not match configuration; run ingest")
        summaries[symbol] = {
            "dataset_id": manifest["dataset_id"],
            **validate_daily(frame, symbol, config.start, config.end),
        }
        frames[symbol] = frame
    return frames, summaries
