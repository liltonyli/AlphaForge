"""Structural/cross-file checks of the existing synthetic research publication contract.

Specification: strategies/{research,provenance,base,evaluation}.py and
backtesting/{reporting,models,contracts,actions}.py. No engine imports, replay,
metric calculation, source-reference following or provenance authentication.
"""

import csv
import io
import json
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Context, Decimal, DecimalException, localcontext

from .safeio import MAX_FILE, Rejected, decode_json, require, sha
from .schema import SYMBOLS, decimal, hash_value

Validator = Callable[[object], object]


def string(value: object) -> None:
    require(type(value) is str)


def integer(value: object) -> None:
    require(type(value) is int and value >= 0)


def boolean(value: object) -> None:
    require(type(value) is bool)


def short_text(value: object) -> None:
    require(type(value) is str and 0 < len(value) <= 256)


def day(value: object) -> None:
    string(value)
    require(date.fromisoformat(value).isoformat() == value)


def instant(value: object) -> None:
    string(value)
    require(datetime.fromisoformat(value).utcoffset() is not None)


def nullable(check: Validator) -> Validator:
    return lambda value: None if value is None else check(value)


def choice(*values: object) -> Validator:
    return lambda value: require(any(type(value) is type(v) and value == v for v in values))


def sequence(check: Validator) -> Validator:
    def validate(value: object) -> None:
        require(type(value) is list)
        for item in value:
            check(item)

    return validate


def fields(schema: dict[str, Validator]) -> Validator:
    def validate(value: object) -> None:
        require(type(value) is dict and set(value) == set(schema))
        for name, check in schema.items():
            check(value[name])

    return validate


def mapping(check: Validator) -> Validator:
    def validate(value: object) -> None:
        require(type(value) is dict)
        for key, item in value.items():
            require(type(key) is str and bool(key))
            check(item)

    return validate


def decimals(*names: str) -> dict[str, Validator]:
    return dict.fromkeys(names, decimal)


def parameter_decimal(value: object) -> Decimal:
    """Bound parsing of internal model parameters without restricting zero exponents."""
    require(type(value) is str and 0 < len(value) <= MAX_FILE)
    require(re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?", value))
    try:
        number = Decimal(value)
        require(number.is_finite() and number.copy_abs() < Decimal("1e100"))
    except DecimalException:
        raise Rejected("INVALID_DATA") from None
    return number


def measure(value: object) -> None:
    fields({"value": nullable(decimal), "unavailable_reason": nullable(short_text)})(value)
    require(
        bool(value["unavailable_reason"])
        if value["value"] is None
        else value["unavailable_reason"] is None
    )


SYMBOL = choice(*sorted(SYMBOLS))
SIDE = choice("buy", "sell")
TARGET = choice("flat", "long")
REGIME = choice("bullish", "bearish", "high_volatility", "sideways")
SOURCE = fields(
    {
        "provider": choice("synthetic"),
        "dataset_id": short_text,
        "price_basis": choice("raw_executable"),
        "illustrative": choice(True),
    }
)
# The producer currently admits only synthetic demonstrations. A mutable label
# must not open the unavailable historical adapter. Consistency is not authenticity.
LIMITS = fields(
    {
        **decimals(
            "starting_cash", "max_gross_exposure", "max_position_weight", "max_order_notional"
        ),
        "max_order_shares": integer,
    }
)
COSTS = fields(decimals("flat_fee", "per_share_fee", "slippage_bps"))
PERFORMANCE = fields(decimals("total_return", "maximum_drawdown"))
WINDOW = fields(dict.fromkeys(("start", "end", "holdout_start"), day))
REGIME_CONFIG = fields(
    {
        **dict.fromkeys(("trend_window", "volatility_window", "drawdown_window"), integer),
        "high_volatility": lambda value: require(0 < parameter_decimal(value) <= Decimal("1e18")),
        "trend_band": lambda value: require(0 <= parameter_decimal(value) < 1),
        "drawdown_trigger": lambda value: require(0 < parameter_decimal(value) <= 1),
    }
)
PARAMETERS = {
    "moving_average_trend": (
        "momentum.MovingAverageTrend",
        fields(
            {
                "short_window": integer,
                "long_window": integer,
            }
        ),
    ),
    "breakout_momentum": (
        "momentum.BreakoutMomentum",
        fields(
            {
                "lookback": integer,
                "exit_lookback": integer,
            }
        ),
    ),
    "rsi_mean_reversion": (
        "mean_reversion.RSIMeanReversion",
        fields(
            {
                "window": integer,
                **dict.fromkeys(("entry", "exit"), parameter_decimal),
            }
        ),
    ),
    "zscore_mean_reversion": (
        "mean_reversion.ZScoreMeanReversion",
        fields(
            {
                "window": integer,
                **dict.fromkeys(("entry", "exit"), parameter_decimal),
            }
        ),
    ),
}
METRICS = fields(
    {
        **dict.fromkeys(
            ("executed_fills", "closed_round_trips", "open_position_episodes"), integer
        ),
        **dict.fromkeys(
            (
                "total_return",
                "maximum_drawdown",
                "annualized_return",
                "transaction_fees",
                "realized_pnl",
                "unrealized_pnl",
                "dividend_income",
                "dividend_receivables",
                "sharpe_ratio",
                "sortino_ratio",
                "average_close_exposure",
                "maximum_close_exposure",
                "slippage_cost",
                "win_rate_closed_round_trips",
                "profit_factor_closed_round_trips",
            ),
            measure,
        ),
    }
)
ORDER = fields(
    {
        "order_id": string,
        "created_on": day,
        "eligible_on": nullable(day),
        "request": fields({"symbol": SYMBOL, "side": SIDE, "quantity": integer}),
    }
)
ORDER_RECORD = fields(
    {
        "order": ORDER,
        "status": choice("pending", "filled", "rejected", "expired"),
        "reason": string,
        "resolved_on": day,
    }
)
TRADE = fields(
    {
        "fill": fields(
            {
                "order": ORDER,
                "session": day,
                **decimals("reference_price", "execution_price", "fee"),
            }
        ),
        **decimals("notional", "realized_pnl", "cash_after"),
    }
)
SNAPSHOT = fields(
    {
        "session": day,
        **decimals(
            "cash",
            "holdings",
            "equity",
            "realized_pnl",
            "unrealized_pnl",
            "fees",
            "dividend_receivables",
            "dividend_income",
        ),
        "positions": sequence(
            fields(
                {
                    "position": fields(
                        {"symbol": SYMBOL, "quantity": integer, "total_cost": decimal}
                    ),
                    **decimals("mark", "market_value", "unrealized_pnl"),
                }
            )
        ),
    }
)
EVENT = fields(
    {
        "session": day,
        "kind": choice(
            "open",
            "close_valuation",
            "signal",
            "snapshot",
            "split",
            "dividend_entitlement",
            "dividend_payment",
            "order_rejected",
            "fill",
            "order_created",
            "order_expired",
        ),
        "order_id": nullable(string),
        "action_id": nullable(string),
    }
)
ACTION_RECORD = fields(
    {
        "event_id": string,
        "symbol": SYMBOL,
        "session": day,
        "kind": choice("split", "dividend_entitlement", "dividend_payment"),
        "quantity_before": integer,
        "quantity_after": integer,
        **decimals(
            "cost_before", "cost_after", "cash_change", "receivable_change", "dividend_income"
        ),
    }
)
EVIDENCE = fields(
    {
        "provider": string,
        "dataset_id": string,
        "acquired_at_utc": instant,
        "source_sha256": hash_value,
        "reference": string,
    }
)


def pairs(value: object, check: Validator) -> None:
    require(type(value) is list)
    names = []
    for pair in value:
        require(type(pair) is list and len(pair) == 2)
        string(pair[0])
        check(pair[1])
        names.append(pair[0])
    require(len(set(names)) == len(names))


def action(value: object) -> None:
    require(type(value) is dict)
    common = {
        "event_id": string,
        "symbol": SYMBOL,
        "known_at": instant,
        "evidence": EVIDENCE,
        "currency": choice("USD"),
    }
    schema = (
        {
            "effective_at": instant,
            "numerator": integer,
            "denominator": integer,
            "fractional_policy": choice("reject"),
        }
        if "effective_at" in value
        else {
            "ex_at": instant,
            "payment_date": day,
            "record_date": nullable(day),
            "amount_per_share": decimal,
            "amount_basis": choice("ex_session_share"),
            "kind": choice("ordinary_cash"),
        }
    )
    fields(common | schema)(value)


def action_session(effective_at: str) -> str:
    # A declared XNYS session open falls on its session date in UTC.
    return datetime.fromisoformat(effective_at).astimezone(UTC).date().isoformat()


def action_schedule(value: object) -> None:
    require(type(value) is list)
    event_ids = set()
    action_keys = set()
    for event in value:
        action(event)
        event_id = event["event_id"]
        if "effective_at" in event:
            kind, effective_at = "split", event["effective_at"]
        else:
            kind, effective_at = "dividend", event["ex_at"]
        key = (kind, event["symbol"], action_session(effective_at))
        require(event_id not in event_ids and key not in action_keys)
        event_ids.add(event_id)
        action_keys.add(key)


def corporate(value: object) -> None:
    fields(
        {
            "execution": fields(
                {
                    "evidence": EVIDENCE,
                    "frame_hashes": lambda v: pairs(v, hash_value),
                    "verification_reference": string,
                    "price_basis": choice("raw_executable"),
                    "currency": choice("USD"),
                    "volume_basis": choice("as_traded_shares"),
                }
            ),
            "actions": fields(
                {
                    "coverage_start": day,
                    "coverage_end": day,
                    "events": action_schedule,
                    "evidence": EVIDENCE,
                    "complete": choice(True),
                }
            ),
            "indicators": mapping(lambda v: None),
            "gap_reviews": sequence(
                fields(
                    {"symbol": SYMBOL, "session": day, "explanation": string, "reference": string}
                )
            ),
            "payment_policy": string,
            "fractional_policy": string,
            "boundary_policy": string,
        }
    )(value)
    indicators = value["indicators"]
    if set(indicators) == {"convention"}:
        require(indicators["convention"] == "causal_split_normalization_of_observed_raw_prefix")
    else:
        fields(
            {
                "evidence": EVIDENCE,
                "frame_hashes": lambda v: pairs(v, hash_value),
                "convention": choice("point_in_time_fixed_units"),
                "units": string,
            }
        )(indicators)


def git_identity(value: object) -> None:
    require(type(value) is dict)
    if value.get("commit") is None:
        fields({"commit": choice(None), "dirty": choice(None), "unavailable_reason": string})(value)
        require(bool(value["unavailable_reason"]))
    else:
        fields(
            {
                "commit": string,
                "dirty": boolean,
                "status_sha256": hash_value,
                "tracked_diff_sha256": hash_value,
                "installed_source_matches_checkout": boolean,
                "lockfile_sha256": nullable(hash_value),
                "unavailable_reason": choice(None),
            }
        )(value)
        require(re.fullmatch(r"[0-9a-f]{40}", value["commit"]))


def provenance(report: dict) -> dict:
    """Validate published identity and duplicated declarations without opening references."""
    name = report["strategy"]
    require(type(name) is str and name in PARAMETERS)
    implementation, parameters = PARAMETERS[name]
    specification = fields(
        {
            "strategy": parameters,
            "symbols": sequence(SYMBOL),
            "allocation": fields(
                {**decimals("max_weight", "max_order_notional"), "max_order_shares": integer}
            ),
            "regime": nullable(REGIME_CONFIG),
            "regime_symbol": SYMBOL,
            "permitted_regimes": sequence(REGIME),
        }
    )
    config_schema = fields(
        {
            "execution_mode": choice("synthetic_demonstration_only"),
            "strategy_implementation": choice("alphaforge.strategies." + implementation),
            "strategy_name": choice(name),
            "specification": specification,
            "window": WINDOW,
            "source": SOURCE,
            "caller_limits": LIMITS,
            "effective_limits": LIMITS,
            "costs": COSTS,
            "corporate_data": nullable(corporate),
        }
    )
    p = report["provenance"]
    fields(
        {
            "schema_version": choice(1),
            "configuration": config_schema,
            "configuration_sha256": hash_value,
            "implementation_sha256": mapping(hash_value),
            "implementation_hash_semantics": string,
            "custom_strategy_source_unavailable": boolean,
            "git": git_identity,
            "software": mapping(string),
            "execution_assumptions": fields(
                dict.fromkeys(
                    ("accounting", "calendar", "orders", "sizing", "timing", "unsupported"), string
                )
            ),
            "datasets": sequence(
                fields(
                    {
                        "symbol": SYMBOL,
                        "provider": string,
                        "dataset_id": string,
                        "price_basis": string,
                        "frame_sha256": hash_value,
                        "rows": integer,
                        "first_session": day,
                        "last_session": day,
                        "missing_sessions": choice(0),
                        "duplicate_sessions": choice(0),
                        "coverage_validation": string,
                    }
                )
            ),
        }
    )(p)
    config = p["configuration"]
    specification(report["specification"])
    parameters(report["parameters"])
    require(
        sha(json.dumps(config, sort_keys=True, separators=(",", ":")).encode())
        == p["configuration_sha256"]
    )
    for field in ("source", "window", "specification", "strategy_implementation"):
        require(report[field] == config[field])
    require(report["parameters"] == config["specification"]["strategy"])
    require(report["software"] == p["software"])
    require(
        report["implementation_sha256"]
        == {
            k.removeprefix("strategies/"): v
            for k, v in p["implementation_sha256"].items()
            if k.startswith("strategies/")
        }
    )
    require(bool(p["implementation_sha256"]) and bool(report["implementation_sha256"]))
    require(
        p["custom_strategy_source_unavailable"]
        == ("strategy_class_source" not in p["implementation_sha256"])
    )
    require(p["execution_assumptions"]["calendar"] == "XNYS")
    datasets = p["datasets"]
    require(bool(datasets) and len({d["symbol"] for d in datasets}) == len(datasets))
    require(report["input_frame_sha256"] == {d["symbol"]: d["frame_sha256"] for d in datasets})
    symbols = config["specification"]["symbols"]
    require(
        bool(symbols)
        and len(set(symbols)) == len(symbols)
        and set(symbols) <= set(report["input_frame_sha256"])
    )
    window = config["window"]
    require(window["start"] < window["end"] <= window["holdout_start"])
    for dataset in datasets:
        require(
            all(
                dataset[k] == report["source"][k] for k in ("provider", "dataset_id", "price_basis")
            )
        )
        require(
            dataset["rows"] > 0
            and window["start"]
            <= dataset["first_session"]
            <= dataset["last_session"]
            < window["end"]
        )
    contract = config["corporate_data"]
    if contract is not None:
        require(dict(contract["execution"]["frame_hashes"]) == report["input_frame_sha256"])
        require(
            all(
                contract["execution"]["evidence"][k] == report["source"][k]
                for k in ("provider", "dataset_id")
            )
        )
        require(
            (contract["actions"]["coverage_start"], contract["actions"]["coverage_end"])
            == (window["start"], window["end"])
        )
    return config


def same_number(left: object, right: object) -> None:
    decimal(left)
    decimal(right)
    require(Decimal(left) == Decimal(right))


def published_difference(left: str, right: str, difference: str) -> None:
    """Check an already-published arithmetic identity at the producer's precision.

    This does not derive a metric from prices/equity or add one to the response.
    """
    with localcontext(Context(prec=80, rounding=ROUND_HALF_UP)):
        require(Decimal(left) - Decimal(right) == Decimal(difference))


def position_quantities(
    trades: list[dict], actions: list[dict], contract: dict | None
) -> dict[str, int]:
    splits = {}
    for event in contract["actions"]["events"] if contract is not None else ():
        if "effective_at" in event:
            session = action_session(event["effective_at"])
            key = (event["event_id"], event["symbol"], session)
            require(key not in splits)
            splits[key] = (event["numerator"], event["denominator"])

    # Evaluation applies splits before same-session fills. Dividends do not change shares.
    timeline = sorted(
        [(a["session"], 0, a) for a in actions if a["kind"] == "split"]
        + [(t["fill"]["session"], 1, t) for t in trades],
        key=lambda item: item[:2],
    )
    quantities: dict[str, int] = {}
    for session, kind, row in timeline:
        if kind == 0:
            symbol = row["symbol"]
            before = quantities.get(symbol, 0)
            require(before >= 0 and row["quantity_before"] == before)
            numerator, denominator = splits.pop((row["event_id"], symbol, session))
            require(0 < numerator <= 10**9 and 0 < denominator <= 10**9)
            require(numerator != denominator)
            after, remainder = divmod(before * numerator, denominator)
            require(remainder == 0 and after <= 10**9 and row["quantity_after"] == after)
            quantities[symbol] = after
        else:
            request = row["fill"]["order"]["request"]
            symbol = request["symbol"]
            direction = 1 if request["side"] == "buy" else -1
            quantities[symbol] = quantities.get(symbol, 0) + direction * request["quantity"]
    require(not splits)
    return quantities


def bundle(
    files: dict[str, bytes],
    prefix: str,
    report: dict,
    config: dict,
    symbols: set[str],
    limits: dict,
    contract: dict | None,
) -> dict:
    """Check each report bundle and its duplicated ledger/CSV values, never replay it."""
    summary = decode_json(files[prefix + "summary.json"])
    extra = (
        {}
        if contract is None
        else {
            "data_contract": corporate,
            **decimals("dividend_income", "dividend_receivables"),
            "reconciliation": string,
        }
    )
    fields(
        {
            "execution_mode": choice("synthetic_demonstration_only"),
            "label": choice("Illustrative synthetic backtest"),
            "performance": PERFORMANCE,
            "source": SOURCE,
            "limits": LIMITS,
            "costs": COSTS,
            "start": day,
            "end_exclusive": day,
            "calendar": choice("XNYS"),
            "execution": string,
            "accounting": string,
            "final_cash_presentation": fields(
                {**decimals("exact", "rounded_cents", "retained_residual"), "policy": string}
            ),
            "limitations": string,
            **extra,
        }
    )(summary)
    require(
        summary["source"] == report["source"]
        and summary["limits"] == limits
        and summary["costs"] == config["costs"]
    )
    require(
        (summary["start"], summary["end_exclusive"])
        == (config["window"]["start"], config["window"]["end"])
    )
    require(summary.get("data_contract") == contract)
    rows = {}
    for name, validator in (
        ("orders", ORDER_RECORD),
        ("trades", TRADE),
        ("snapshots", SNAPSHOT),
        ("events", EVENT),
    ):
        rows[name] = decode_json(files[prefix + name + ".json"])
        sequence(validator)(rows[name])
    snapshots = rows["snapshots"]
    require(bool(snapshots))
    sessions = [s["session"] for s in snapshots]
    session_set = set(sessions)
    require(sessions == sorted(set(sessions)))
    require(all(summary["start"] <= s < summary["end_exclusive"] for s in sessions))
    for dataset in report["provenance"]["datasets"]:
        if dataset["symbol"] in symbols:
            require(
                (len(sessions), sessions[0], sessions[-1])
                == (dataset["rows"], dataset["first_session"], dataset["last_session"])
            )
    for snapshot in snapshots:
        held = [p["position"]["symbol"] for p in snapshot["positions"]]
        require(len(held) == len(set(held)) and set(held) <= symbols)
    orders = {r["order"]["order_id"]: r for r in rows["orders"]}
    require(len(orders) == len(rows["orders"]))
    for row in orders.values():
        order = row["order"]
        require(order["request"]["symbol"] in symbols and order["request"]["quantity"] > 0)
        require(order["created_on"] in session_set and row["resolved_on"] in session_set)
        require(order["eligible_on"] is None or order["eligible_on"] in session_set)
    fills = []
    for trade in rows["trades"]:
        fill = trade["fill"]
        identifier = fill["order"]["order_id"]
        require(identifier in orders and orders[identifier]["order"] == fill["order"])
        require(
            orders[identifier]["status"] == "filled"
            and fill["session"] == orders[identifier]["resolved_on"] == fill["order"]["eligible_on"]
        )
        fills.append(identifier)
    require(
        len(fills) == len(set(fills))
        and set(fills) == {i for i, r in orders.items() if r["status"] == "filled"}
    )
    expected_events = Counter()
    terminal_kind = {"filled": "fill", "rejected": "order_rejected", "expired": "order_expired"}
    for identifier, row in orders.items():
        require(row["status"] in terminal_kind)
        expected_events[(row["order"]["created_on"], "order_created", identifier)] += 1
        expected_events[(row["resolved_on"], terminal_kind[row["status"]], identifier)] += 1
    order_kinds = {"order_created", *terminal_kind.values()}
    actual_events = Counter()
    for event in rows["events"]:
        require(event["session"] in session_set)
        require(event["order_id"] is None or event["order_id"] in orders)
        if event["kind"] in order_kinds:
            require(event["order_id"] is not None and event["action_id"] is None)
            actual_events[(event["session"], event["kind"], event["order_id"])] += 1
        else:
            require(event["order_id"] is None)
    require(actual_events == expected_events)
    actions = []
    if contract is not None:
        actions = decode_json(files[prefix + "corporate_actions.json"])
        sequence(ACTION_RECORD)(actions)
        for row in actions:
            require(row["symbol"] in symbols and row["session"] in session_set)
        for key in ("dividend_income", "dividend_receivables"):
            same_number(summary[key], snapshots[-1][key])
    else:
        require(prefix + "corporate_actions.json" not in files)
    same_number(summary["final_cash_presentation"]["exact"], snapshots[-1]["cash"])
    cash = summary["final_cash_presentation"]
    published_difference(cash["exact"], cash["rounded_cents"], cash["retained_residual"])
    columns = ["session", "cash", "holdings", "equity"]
    if contract is not None:
        columns += ["dividend_receivables", "dividend_income"]
    csv_rows = list(csv.reader(io.StringIO(files[prefix + "equity.csv"].decode("utf-8"))))
    require(bool(csv_rows) and csv_rows[0] == columns and len(csv_rows) == len(snapshots) + 1)
    for row, snapshot in zip(csv_rows[1:], snapshots, strict=True):
        require(len(row) == len(columns) and row[0] == snapshot["session"])
        for key, value in zip(columns[1:], row[1:], strict=True):
            same_number(value, snapshot[key])
    # Charts are opaque, hash-checked artifacts: no image interpretation or financial claims.
    result = {"summary": summary, **rows}
    if prefix == "strategy/" or contract is not None:
        result["quantities"] = position_quantities(rows["trades"], actions, contract)
    return result


def subset_contract(contract: dict | None, symbols: set[str]) -> dict | None:
    if contract is None:
        return None
    result = json.loads(json.dumps(contract))
    result["execution"]["frame_hashes"] = [
        p for p in result["execution"]["frame_hashes"] if p[0] in symbols
    ]
    result["actions"]["events"] = [e for e in result["actions"]["events"] if e["symbol"] in symbols]
    if "frame_hashes" in result["indicators"]:
        result["indicators"]["frame_hashes"] = [
            p for p in result["indicators"]["frame_hashes"] if p[0] in symbols
        ]
    result["gap_reviews"] = [g for g in result["gap_reviews"] if g["symbol"] in symbols]
    return result


def validate_publication(files: dict[str, bytes], report: dict) -> None:
    try:
        _validate_publication(files, report)
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, csv.Error):
        raise Rejected("INVALID_DATA") from None


def _validate_publication(files: dict[str, bytes], report: dict) -> None:
    fields(
        {
            "run_id": string,
            "report_generated_at_utc": instant,
            "provenance": mapping(lambda v: None),
            "label": choice("Illustrative synthetic research"),
            "strategy": string,
            "parameters": mapping(lambda v: None),
            "specification": mapping(lambda v: None),
            "window": WINDOW,
            "metrics": METRICS,
            "source": SOURCE,
            "software": mapping(string),
            "benchmarks": sequence(
                fields(
                    {
                        "symbol": SYMBOL,
                        "comparison": nullable(
                            fields(
                                {
                                    "label": string,
                                    "strategy": PERFORMANCE,
                                    "benchmark": PERFORMANCE,
                                    "total_return_difference": decimal,
                                }
                            )
                        ),
                        "unavailable_reason": nullable(string),
                    }
                )
            ),
            "input_frame_sha256": mapping(hash_value),
            "hash_semantics": string,
            "strategy_implementation": string,
            "implementation_sha256": mapping(hash_value),
            "metric_conventions": fields(
                {
                    "annual_sessions": choice(252),
                    "risk_free_daily": choice("0"),
                    "downside_target_daily": choice("0"),
                    "volatility_ddof": choice(1),
                    "trade_statistics": string,
                    "sampling": string,
                }
            ),
            "methodology": string,
        }
    )(report)
    config = provenance(report)
    symbols = set(report["input_frame_sha256"])
    strategy = bundle(
        files,
        "strategy/",
        report,
        config,
        symbols,
        config["effective_limits"],
        config["corporate_data"],
    )
    metrics = report["metrics"]
    for name, value in strategy["summary"]["performance"].items():
        same_number(metrics[name]["value"], value)
    require(metrics["executed_fills"] == len(strategy["trades"]))
    quantities = strategy["quantities"]
    held = {
        p["position"]["symbol"]: p["position"]["quantity"]
        for p in strategy["snapshots"][-1]["positions"]
    }
    require(all(q >= 0 for q in quantities.values()))
    require(held == {s: q for s, q in quantities.items() if q > 0})
    require(metrics["open_position_episodes"] == sum(q > 0 for q in quantities.values()))
    for name, field in {
        "transaction_fees": "fees",
        "realized_pnl": "realized_pnl",
        "unrealized_pnl": "unrealized_pnl",
        "dividend_income": "dividend_income",
        "dividend_receivables": "dividend_receivables",
    }.items():
        same_number(metrics[name]["value"], strategy["snapshots"][-1][field])
    signals = decode_json(files["signals.json"])
    sequence(
        fields(
            {
                "session": day,
                "symbol": SYMBOL,
                "strategy": choice(report["strategy"]),
                "signal_at_utc": instant,
                "eligible_open_at_utc": nullable(instant),
                "decision": fields(
                    {
                        "target": nullable(TARGET),
                        "reason": string,
                        "indicators": lambda v: pairs(v, nullable(decimal)),
                    }
                ),
                "effective_target": TARGET,
                "regime": nullable(REGIME),
                "order_id": nullable(string),
                "side": nullable(SIDE),
                "quantity": integer,
                "note": string,
            }
        )
    )(signals)
    expected = {
        (s["session"], symbol)
        for s in strategy["snapshots"]
        for symbol in config["specification"]["symbols"]
    }
    require(
        len(signals) == len(expected) and {(s["session"], s["symbol"]) for s in signals} == expected
    )
    signal_orders = {}
    sessions = [s["session"] for s in strategy["snapshots"]]
    next_session = dict(zip(sessions, [*sessions[1:], None], strict=True))
    for signal in signals:
        observed = datetime.fromisoformat(signal["signal_at_utc"])
        require(
            observed.utcoffset().total_seconds() == 0
            and observed.date().isoformat() == signal["session"]
        )
        eligible = signal["eligible_open_at_utc"]
        following = next_session[signal["session"]]
        if following is None:
            require(eligible is None)
        else:
            require(eligible is not None)
            opened = datetime.fromisoformat(eligible)
            require(
                opened.utcoffset().total_seconds() == 0
                and opened > observed
                and opened.date().isoformat() == following
            )
        identifier = signal["order_id"]
        if identifier is None:
            require(signal["side"] is None and signal["quantity"] == 0)
        else:
            require(identifier not in signal_orders and signal["side"] is not None)
            signal_orders[identifier] = signal
    require(set(signal_orders) == {r["order"]["order_id"] for r in strategy["orders"]})
    for row in strategy["orders"]:
        order = row["order"]
        signal = signal_orders[order["order_id"]]
        require(order["created_on"] == signal["session"])
        eligible = signal["eligible_open_at_utc"]
        require(
            order["eligible_on"]
            == (datetime.fromisoformat(eligible).date().isoformat() if eligible else None)
        )
        require(order["request"] == {k: signal[k] for k in ("symbol", "side", "quantity")})
    benchmarks = report["benchmarks"]
    declared = {b["symbol"] for b in benchmarks}
    require(len(benchmarks) == len(declared))
    for entry in benchmarks:
        symbol = entry["symbol"]
        prefix = f"benchmarks/{symbol}/"
        present = any(n.startswith(prefix) for n in files)
        if symbol not in symbols:
            require(
                not present
                and entry["comparison"] is None
                and entry["unavailable_reason"] == "reference symbol absent; no download or filling"
            )
            continue
        require(present)
        reference = bundle(
            files,
            prefix,
            report,
            config,
            {symbol},
            config["caller_limits"],
            subset_contract(config["corporate_data"], {symbol}),
        )
        require(
            [s["session"] for s in reference["snapshots"]]
            == [s["session"] for s in strategy["snapshots"]]
        )
        if not reference["trades"]:
            require(
                entry["comparison"] is None
                and entry["unavailable_reason"]
                == "no benchmark entry filled; no price-exposure comparison"
            )
        else:
            comparison = entry["comparison"]
            require(comparison is not None and entry["unavailable_reason"] is None)
            for name in ("total_return", "maximum_drawdown"):
                same_number(comparison["strategy"][name], strategy["summary"]["performance"][name])
                same_number(
                    comparison["benchmark"][name], reference["summary"]["performance"][name]
                )
            published_difference(
                comparison["strategy"]["total_return"],
                comparison["benchmark"]["total_return"],
                comparison["total_return_difference"],
            )
    require(all(not n.startswith("benchmarks/") or n.split("/")[1] in declared for n in files))
