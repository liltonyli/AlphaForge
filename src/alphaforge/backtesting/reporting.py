"""Export deterministic local research artifacts; decimal values remain strings."""

import csv
import json
from dataclasses import asdict, is_dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from alphaforge.backtesting.engine import BacktestResult, _require_synthetic_source
from alphaforge.backtesting.metrics import BenchmarkCurve, compare_benchmark, performance
from alphaforge.backtesting.models import decimal_math, money
from alphaforge.backtesting.publication import publish_report


def _json_value(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return _json_value(asdict(value))
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    return value


def _report_artifacts(result: BacktestResult) -> set[str]:
    artifacts = {
        "summary.json",
        "orders.json",
        "trades.json",
        "snapshots.json",
        "events.json",
        "equity.csv",
        "equity.png",
    }
    if result.data_contract_json is not None:
        artifacts.add("corporate_actions.json")
    return artifacts


def write_report(
    result: BacktestResult,
    output: Path,
    benchmark: BenchmarkCurve | None = None,
) -> Path:
    """Publish a fresh run directory and return its summary; never reuse old artifacts."""
    _require_synthetic_source(result.source)

    def writer(staging: Path, identifier: str, generated: str) -> None:
        _write_report(result, staging, benchmark)

    published = publish_report(output, _report_artifacts(result), writer)
    return published / "summary.json"


@decimal_math
def _write_report(
    result: BacktestResult,
    output: Path,
    benchmark: BenchmarkCurve | None = None,
) -> Path:
    sessions = [snapshot.session for snapshot in result.snapshots]
    equity = [snapshot.equity for snapshot in result.snapshots]
    summary: dict = {
        "execution_mode": "synthetic_demonstration_only",
        "label": "Illustrative synthetic backtest"
        if result.source.illustrative
        else "Historical simulation; no execution or performance guarantee",
        "performance": performance(result.limits.starting_cash, equity),
        "source": result.source,
        "limits": result.limits,
        "costs": result.costs,
        "start": result.start,
        "end_exclusive": result.end_exclusive,
        "calendar": "XNYS",
        "execution": "close signal -> next-session open; all-or-none, one session only",
        "accounting": (
            "Sub-cent cash/notional/marks; 24-decimal anchored pooled cost; "
            "cent-rounded per-order fees; ROUND_HALF_UP"
        ),
        "final_cash_presentation": {
            "exact": result.snapshots[-1].cash,
            "rounded_cents": money(result.snapshots[-1].cash),
            "retained_residual": result.snapshots[-1].cash - money(result.snapshots[-1].cash),
            "policy": "Presentation only; no settlement or residual write-off in the ledger",
        },
        "limitations": "No settlement, corporate actions, liquidity or intraday risk model",
    }
    if result.data_contract_json is not None:
        summary.update(
            data_contract=json.loads(result.data_contract_json),
            dividend_income=result.snapshots[-1].dividend_income,
            dividend_receivables=result.snapshots[-1].dividend_receivables,
            reconciliation=(
                "equity = cash + holdings + receivables = "
                "initial + realized + unrealized + dividend_income"
            ),
            limitations=(
                "Only verified ordinary cash dividends and integer-result splits; "
                "no settlement/liquidity model"
            ),
        )
    if benchmark is not None:
        summary["comparison"] = compare_benchmark(
            sessions, result.limits.starting_cash, equity, benchmark
        )
    output.mkdir(parents=True, exist_ok=True)
    for name, data in (
        ("summary", summary),
        ("orders", result.orders),
        ("trades", result.trades),
        ("snapshots", result.snapshots),
        ("events", result.events),
    ):
        (output / f"{name}.json").write_text(
            json.dumps(_json_value(data), indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    if result.data_contract_json is not None:
        (output / "corporate_actions.json").write_text(
            json.dumps(_json_value(result.corporate_actions), indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    with (output / "equity.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        extra = ("dividend_receivables", "dividend_income") if result.data_contract_json else ()
        writer.writerow(("session", "cash", "holdings", "equity", *extra))
        for snapshot in result.snapshots:
            writer.writerow(
                (
                    snapshot.session,
                    snapshot.cash,
                    snapshot.holdings,
                    snapshot.equity,
                    *(getattr(snapshot, field) for field in extra),
                )
            )
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(9, 4), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots()
    axes.plot(sessions, [float(value) for value in equity], label="Simulated equity")
    axes.axhline(float(result.limits.starting_cash), color="gray", linestyle="--", label="Initial")
    axes.set(title=summary["label"], xlabel="XNYS session", ylabel="USD")
    axes.legend()
    figure.savefig(output / "equity.png")
    return output / "summary.json"
