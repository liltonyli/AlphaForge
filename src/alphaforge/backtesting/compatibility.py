"""Offline compatibility evidence for preserved Yahoo snapshots; never convert prices.

Run from the checkout: python -m alphaforge.backtesting.compatibility
"""

import argparse
import hashlib
import inspect
import json
import tempfile
import uuid
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

import yfinance.scrapers.history
import yfinance.utils

from alphaforge.backtesting.engine import BacktestEngine
from alphaforge.backtesting.models import UNIVERSE, DataSource, PriceBasis, UnsupportedDataError
from alphaforge.data import providers
from alphaforge.data.storage import DatasetStore, sha256, software_versions
from alphaforge.data.validation import validate_daily
from alphaforge.strategies.provenance import git_identity

REFERENCES = {
    "issuer_split_faq": (
        "https://investor.nvidia.com/files/doc_downloads/2024/06/"
        "nvidia-2024-stock-split_faq_investors.pdf"
    ),
    "issuer_announcement": (
        "https://investor.nvidia.com/news/press-release-details/2024/"
        "NVIDIA-Announces-Financial-Results-for-First-Quarter-Fiscal-2025/"
    ),
    "provider_adjustment_notes": "https://github.com/ranaroussi/yfinance/wiki/Price-repair",
}


def inspect_snapshots(root: Path) -> dict:
    """Read and hash-check each immutable snapshot; run the strict execution gate."""
    store = DatasetStore(root)
    datasets = []
    attempts = []
    for symbol in sorted(UNIVERSE):
        loaded = store.load(symbol)
        if loaded is None:
            datasets.append({"symbol": symbol, "unavailable_reason": "no local snapshot"})
            continue
        frame, manifest = loaded
        validation = validate_daily(frame, symbol, manifest["start"], manifest["end_exclusive"])
        if (
            manifest["provider"] != "yfinance"
            or "split-adjusted" not in manifest["adjustments"]["ohlc"]
        ):
            raise ValueError("This inspector requires explicitly identified Yahoo snapshots")
        datasets.append(
            {
                "symbol": symbol,
                "dataset_id": manifest["dataset_id"],
                "provider": manifest["provider"],
                "manifest_sha256": sha256(root / "processed" / symbol / "latest.json"),
                "processed_path": manifest["processed_path"],
                "processed_sha256": manifest["processed_sha256"],
                "source_snapshots": manifest["sources"],
                "adjustments": manifest["adjustments"],
                "validation": validation,
                "hash_verification": "processed and all source Parquet bytes match manifest",
            }
        )
        if symbol != "NVDA":
            continue
        start, end = "2024-06-06", "2024-06-13"
        candidate = frame.loc[(frame.date >= start) & (frame.date < end)].copy()
        coverage = validate_daily(candidate, symbol, start, end)
        calls = []
        try:
            BacktestEngine().run(
                {symbol: candidate},
                DataSource(manifest["provider"], manifest["dataset_id"], PriceBasis.SPLIT_ADJUSTED),
                start,
                end,
                calls.append,
            )
        except UnsupportedDataError as error:
            attempts.append(
                {
                    "symbol": symbol,
                    "start": start,
                    "end_exclusive": end,
                    "coverage": coverage,
                    "status": "blocked",
                    "reason": str(error),
                    "strategy_callbacks": len(calls),
                    "fills": 0,
                    "performance": None,
                    "observed_provider_rows": [
                        {
                            key: value.isoformat() if hasattr(value, "isoformat") else value
                            for key, value in row.items()
                        }
                        for row in candidate.to_dict(orient="records")
                    ],
                    "issuer_cross_check": {
                        "split_ratio": "10/1",
                        "first_new_unit_session": "2024-06-10",
                        "split_distribution_after_close": "2024-06-07",
                        "dividend_usd_per_postsplit_share": "0.01",
                        "dividend_record_date": "2024-06-11",
                        "dividend_payment_date": "2024-06-28",
                        "announced_on": "2024-05-22",
                        "ex_date_evidence": (
                            "Yahoo snapshot reports 2024-06-11; issuer dates alone do not "
                            "constitute a complete verified execution/action dataset"
                        ),
                        "references": REFERENCES,
                    },
                }
            )
        else:
            raise RuntimeError("Safety regression: adjusted Yahoo execution was accepted")
    return {"datasets": datasets, "real_market_attempts": attempts}


def write_compatibility_report(root: Path, output: Path, test_results: Path | None = None) -> Path:
    package = Path(__file__).resolve().parent.parent
    hashes = {str(p.relative_to(package)): sha256(p) for p in sorted(package.rglob("*.py"))}
    # Git refers to this checkout; installed-source hashes reveal any mismatch.
    checkout_package = Path.cwd() / "src" / "alphaforge"
    source_files = {
        label: Path(inspect.getfile(module))
        for label, module in (
            ("alphaforge_provider", providers),
            ("yfinance_utils", yfinance.utils),
            ("yfinance_history", yfinance.scrapers.history),
        )
    }
    verification = {"unavailable_reason": "no test-results file supplied"}
    if test_results is not None:
        suites = ET.parse(test_results).getroot().iter("testsuite")
        totals = {key: 0 for key in ("tests", "failures", "errors", "skipped")}
        for suite in suites:
            for key in totals:
                totals[key] += int(suite.get(key, "0"))
        verification = {
            "junit_path": str(test_results),
            "junit_sha256": sha256(test_results),
            **totals,
            "passed": totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"],
            "scope": "supplied Pytest JUnit evidence; warnings/Ruff recorded in PROGRESS.md",
        }
    report = {
        "schema_version": 1,
        "report_generated_at_utc": datetime.now(UTC).isoformat(),
        "git": git_identity(checkout_package, hashes),
        "implementation_sha256": hashes,
        "software": software_versions(),
        "source_inspection_sha256": {name: sha256(path) for name, path in source_files.items()},
        "dataset_root": str(root.resolve()),
        "test_verification": verification,
        "source_findings": {
            "open_high_low_close": "Yahoo split-adjusted OHLC; not original executable quotes",
            "adj_close": "split- and distribution-adjusted close; total-return price proxy",
            "volume": "unchanged provider values; as-traded share units not independently verified",
            "raw_directory": "provider DataFrame snapshot, not raw executable quotes or HTTP bytes",
            "auto_adjust_false": "retains Yahoo quote OHLC; does not undo split adjustment",
            "parse_quotes": "copies chart indicators.quote; adjclose from indicators.adjclose",
            "auto_adjust_true": "yfinance multiplies OHLC by Adj Close / Close; disabled here",
            "point_in_time": False,
        },
        "corporate_action_assumptions": {
            "supported": ["integer-result forward/reverse splits", "ordinary USD cash dividends"],
            "fractional_entitlement": "reject; no rounding or fabricated cash-in-lieu",
            "dividend": "owned before ex open; receivable at ex; cash at verified pay-date EOD",
            "payment_missing": "reject; no inferred payment dates",
            "price_gap": "50% or more after declared split needs sourced review; never infer split",
            "execution": "raw per as-traded share; next-open whole-share all-or-none fills",
            "indicator": "causal split normalization or separately evidenced point-in-time series",
            "unsupported": [
                "special distributions",
                "mergers/spinoffs",
                "taxes",
                "settlement",
                "fractional shares",
                "non-session payments",
                "unverified execution prices",
            ],
        },
        "primary_references": REFERENCES,
        **inspect_snapshots(root),
        "real_execution_ready": False,
        "blocker": (
            "No independently verified as-traded OHLCV input is available. Existing Yahoo "
            "snapshots and issuer action dates do not establish historical raw quotes. "
            "No reverse adjustment, relabelling, prices, payment dates or returns were invented."
        ),
    }
    output.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".incomplete-", dir=output))
    (staging / "compatibility.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    rows = [
        "# Phase 2C compatibility evidence",
        "",
        "Real execution: **BLOCKED**.",
        "",
        report["blocker"],
        "",
        "All inputs remain unchanged. See compatibility.json for hashes, acquisition times,",
        "query bounds, actual coverage, software/code identity and the rejected NVDA attempt.",
        "",
        "| Symbol | Rows | First session | Last session | Missing | Duplicates |",
        "| --- | ---: | --- | --- | ---: | ---: |",
    ]
    for item in report["datasets"]:
        if "validation" in item:
            v = item["validation"]
            rows.append(
                f"| {item['symbol']} | {v['rows']} | {v['first_session']} | "
                f"{v['last_session']} | {v['missing_sessions']} | {v['duplicate_sessions']} |"
            )
    (staging / "README.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    artifacts = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in staging.iterdir()}
    (staging / "COMPLETE.json").write_text(
        json.dumps(
            {
                "status": "complete_compatibility_inspection_not_a_successful_backtest",
                "artifacts_sha256": artifacts,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    destination = output / f"run-{uuid.uuid4().hex}"
    staging.rename(destination)
    return destination / "compatibility.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/research"))
    parser.add_argument("--output", type=Path, default=Path("reports/phase2c-compatibility"))
    parser.add_argument("--test-results", type=Path)
    args = parser.parse_args()
    print(write_compatibility_report(args.root, args.output, args.test_results))


if __name__ == "__main__":
    main()
