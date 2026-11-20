"""Strict v1 display projections. Source assertions are NOT authenticated evidence."""

import re
from datetime import UTC, datetime
from decimal import Decimal

from .safeio import require

VERSION = 1
SYMBOLS = {"SPY", "QQQ", "NVDA", "AMD", "MSFT"}
TAGS = {"NetLiquidation", "TotalCashValue", "BuyingPower", "AvailableFunds"}
TRUST = "OWNER_SELECTED_UNAUTHENTICATED_RESULT"
ACCOUNT_REASONS = ["SOURCE_UNAUTHENTICATED", "OBSERVATION_TIME_NOT_PUBLISHED"]
QUOTE_REASONS = ["SOURCE_UNAUTHENTICATED", "CONTRACT_AND_TYPE_NOT_PUBLISHED", "ONE_SHOT_ONLY"]


def keys(value: object, expected: set[str]) -> dict:
    require(type(value) is dict and set(value) == expected)
    return value


def decimal(value: object, *, positive: bool = False) -> str:
    require(type(value) is str and len(value) <= 128)
    require(re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]{1,3})?", value))
    number = Decimal(value)
    require(number.is_finite() and number.copy_abs() < Decimal("1e100"))
    require(not positive or number > 0)
    return value


def timestamp(value: object, now: datetime) -> datetime:
    require(type(value) is str and len(value) <= 40)
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)", value))
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        require(False)
    require(parsed.year >= 2000 and parsed <= now)
    return parsed


def utc_now() -> datetime:
    return datetime.now(UTC)


def hash_value(value: object) -> None:
    require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value))


def account_data(summary: object, positions: object) -> dict:
    require(type(summary) is list and 1 <= len(summary) <= len(TAGS))
    values = dict.fromkeys(sorted(TAGS))
    seen = set()
    for row in summary:
        keys(row, {"tag", "currency", "value"})
        require(type(row["tag"]) is str and row["tag"] in TAGS and row["tag"] not in seen)
        require(row["currency"] == "USD")
        values[row["tag"]] = decimal(row["value"])
        seen.add(row["tag"])
    require(values["NetLiquidation"] is not None)
    require(type(positions) is list and len(positions) <= len(SYMBOLS))
    held = set()
    projected = []
    for row in positions:
        keys(row, {"symbol", "currency", "quantity", "average_cost"})
        symbol = row["symbol"]
        require(type(symbol) is str and symbol in SYMBOLS and symbol not in held)
        require(row["currency"] == "USD")
        decimal(row["quantity"])
        decimal(row["average_cost"])
        require(Decimal(row["average_cost"]) >= 0)
        held.add(symbol)
        projected.append(dict(row))
    return {"currency": "USD", "values": values, "positions": projected, "pnl": None}


def project_account(source: dict) -> dict:
    expected = {
        "status",
        "finished",
        "acquisition_complete",
        "summary",
        "positions",
        "problems",
        "transport_closed",
        "lease_released",
        "reader_stopped",
        "native_close_seen",
        "operation",
        "account",
        "paper_identity",
        "provenance",
        "full_snapshot_complete",
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
        "sell_authorized",
        "authenticated",
    }
    require(set(source) in (expected, expected | {"evidence"}))
    require(source["operation"] == "account_positions_v1" and source["account"] == "REDACTED")
    require(source["paper_identity"] == "OPERATOR_ATTESTED_ONLY")
    require(source["provenance"] == "UNAUTHENTICATED_WIRE")
    require(source["status"] == "OBSERVED" and source["problems"] == [])
    for field in (
        "finished",
        "acquisition_complete",
        "transport_closed",
        "lease_released",
        "reader_stopped",
        "native_close_seen",
    ):
        require(source[field] is True)
    for field in (
        "full_snapshot_complete",
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
        "sell_authorized",
        "authenticated",
    ):
        require(source[field] is False)
    if "evidence" in source:
        evidence = keys(
            source["evidence"], {"attempt_id", "raw_file", "raw_sha256", "scope_sha256"}
        )
        require(
            type(evidence["attempt_id"]) is str
            and re.fullmatch(r"[A-Za-z0-9_-]{1,96}", evidence["attempt_id"])
        )
        require(evidence["raw_file"] == "raw.json")
        hash_value(evidence["raw_sha256"])
        hash_value(evidence["scope_sha256"])
        # Deliberately never follow this reference or expose it to a browser.
    return {
        "source_status": "OBSERVED",
        "observed_at": None,
        "reason_codes": ACCOUNT_REASONS.copy(),
        "data": account_data(source["summary"], source["positions"]),
    }


def project_quote(source: dict, now: datetime) -> dict:
    keys(
        source,
        {
            "profile",
            "status",
            "generation",
            "lease_epoch",
            "request_id",
            "prices",
            "raw_sha256",
            "wire_sha256",
            "problems",
            "cancel_write_completed",
            "cleanup_complete",
            "paper_identity",
            "exchange_timestamp",
            "order_freshness_established",
            "execution_authorized",
            "finished_at_utc",
        },
    )
    require(source["profile"] == "ibkr-spy-live-readonly-probe-v1")
    require(source["status"] == "LIVE_QUOTE_OBSERVED" and source["problems"] == [])
    require(source["paper_identity"] == "OPERATOR_ATTESTED_AND_CALLBACK_MATCHED")
    require(source["cancel_write_completed"] is True and source["cleanup_complete"] is True)
    require(source["exchange_timestamp"] is None)
    require(
        source["order_freshness_established"] is False and source["execution_authorized"] is False
    )
    for field in ("generation", "lease_epoch"):
        require(type(source[field]) is str and re.fullmatch(r"[0-9a-f]{32}", source[field]))
    require(type(source["request_id"]) is int and source["request_id"] == 9102)
    hash_value(source["raw_sha256"])
    hash_value(source["wire_sha256"])
    finished = timestamp(source["finished_at_utc"], now)
    prices = keys(source["prices"], {"1", "2"})
    for price in prices.values():
        keys(
            price,
            {
                "value",
                "callback_received_at_utc",
                "callback_received_ns",
                "packet_id",
                "request_id",
                "generation",
                "lease_epoch",
            },
        )
        decimal(price["value"], positive=True)
        received = timestamp(price["callback_received_at_utc"], now)
        require(0 <= (finished - received).total_seconds() <= 120)
        for field in ("callback_received_ns", "packet_id"):
            require(type(price[field]) is int and 0 < price[field] < 2**63)
        for field in ("request_id", "generation", "lease_epoch"):
            require(type(price[field]) is type(source[field]) and price[field] == source[field])
    require(Decimal(prices["1"]["value"]) <= Decimal(prices["2"]["value"]))
    observed = min(timestamp(p["callback_received_at_utc"], now) for p in prices.values())
    return {
        "source_status": "LIVE_QUOTE_OBSERVED",
        "observed_at": observed.isoformat(),
        "reason_codes": QUOTE_REASONS.copy(),
        "data": {
            "symbol": "SPY",
            "currency": "USD",
            "bid": prices["1"]["value"],
            "ask": prices["2"]["value"],
            "bid_received_at": prices["1"]["callback_received_at_utc"],
            "ask_received_at": prices["2"]["callback_received_at_utc"],
            "finished_at": source["finished_at_utc"],
            "exchange_timestamp": None,
            "market_data_type": None,
            "contract_verified": False,
        },
    }


def validate_snapshot(snapshot: dict, now: datetime) -> dict:
    keys(snapshot, {"schema_version", "exported_at", "trust", "source_sha256", "account", "quote"})
    require(type(snapshot["schema_version"]) is int and snapshot["schema_version"] == VERSION)
    require(snapshot["trust"] == TRUST)
    exported = timestamp(snapshot["exported_at"], now)
    keys(snapshot["source_sha256"], {"account", "quote"})
    for kind in ("account", "quote"):
        entry = snapshot[kind]
        if entry is None:
            require(snapshot["source_sha256"][kind] is None)
            continue
        hash_value(snapshot["source_sha256"][kind])
        keys(entry, {"source_status", "observed_at", "reason_codes", "data"})
        if kind == "account":
            require(entry["source_status"] == "OBSERVED" and entry["observed_at"] is None)
            require(entry["reason_codes"] == ACCOUNT_REASONS)
            data = keys(entry["data"], {"currency", "values", "positions", "pnl"})
            keys(data["values"], TAGS)
            require(data["currency"] == "USD" and data["pnl"] is None)
            rows = [
                {"tag": k, "currency": "USD", "value": v}
                for k, v in data["values"].items()
                if v is not None
            ]
            require(account_data(rows, data["positions"]) == data)
        else:
            require(entry["source_status"] == "LIVE_QUOTE_OBSERVED")
            require(entry["reason_codes"] == QUOTE_REASONS)
            data = keys(
                entry["data"],
                {
                    "symbol",
                    "currency",
                    "bid",
                    "ask",
                    "bid_received_at",
                    "ask_received_at",
                    "finished_at",
                    "exchange_timestamp",
                    "market_data_type",
                    "contract_verified",
                },
            )
            require(data["symbol"] == "SPY" and data["currency"] == "USD")
            decimal(data["bid"], positive=True)
            decimal(data["ask"], positive=True)
            require(Decimal(data["bid"]) <= Decimal(data["ask"]))
            times = [timestamp(data[k], exported) for k in ("bid_received_at", "ask_received_at")]
            finished = timestamp(data["finished_at"], exported)
            require(all(0 <= (finished - t).total_seconds() <= 120 for t in times))
            require(timestamp(entry["observed_at"], exported) == min(times))
            require(data["exchange_timestamp"] is None and data["market_data_type"] is None)
            require(data["contract_verified"] is False)
    require(snapshot["account"] is not None or snapshot["quote"] is not None)
    return snapshot


def view(
    entry: dict | None, exported_at: str | None, now: datetime, reason: str = "NO_SOURCE_CONFIGURED"
) -> dict:
    if entry is None:
        return {
            "availability": "UNAVAILABLE",
            "source_status": None,
            "observed_at": None,
            "exported_at": exported_at,
            "read_at": now.isoformat(),
            "trust": None,
            "freshness": "UNKNOWN",
            "reason_codes": [reason],
            "data": None,
        }
    observed = entry["observed_at"]
    freshness = (
        "UNKNOWN"
        if observed is None
        else ("RECENT" if (now - timestamp(observed, now)).total_seconds() <= 30 else "STALE")
    )
    return entry | {
        "availability": "LIMITED",
        "exported_at": exported_at,
        "read_at": now.isoformat(),
        "trust": TRUST,
        "freshness": freshness,
        "reason_codes": entry["reason_codes"]
        + (["OBSERVATION_EXPIRED"] if freshness == "STALE" else []),
    }
