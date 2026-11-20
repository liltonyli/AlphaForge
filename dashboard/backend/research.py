"""Verify exact COMPLETE inventories before projecting a narrow research summary."""

import os
import re
from datetime import datetime
from pathlib import Path

from .safeio import MAX_TOTAL, decode, directory, entries, read_file, require, sha, stamp
from .schema import SYMBOLS, decimal, hash_value, keys, timestamp

BASE = {
    "summary.json",
    "orders.json",
    "trades.json",
    "snapshots.json",
    "events.json",
    "equity.csv",
    "equity.png",
}
STRATEGIES = {
    "moving_average_trend",
    "breakout_momentum",
    "rsi_mean_reversion",
    "zscore_mean_reversion",
}
METRICS = {"total_return", "maximum_drawdown", "annualized_return"}


def collect(fd: int, prefix: str = "") -> dict[str, bytes]:
    before = stamp(os.fstat(fd))
    names = entries(fd)
    require(len(names) <= 64)
    result = {}
    for name in sorted(names):
        relative = prefix + name
        is_directory = (not prefix and name in {"strategy", "benchmarks"}) or (
            prefix == "benchmarks/" and name in SYMBOLS
        )
        if is_directory:
            child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            try:
                child_before = stamp(os.fstat(child))
                result.update(collect(child, relative + "/"))
                require(stamp(os.stat(name, dir_fd=fd, follow_symlinks=False)) == child_before)
            finally:
                os.close(child)
        else:
            if not prefix:
                require(name in {"COMPLETE.json", "research.json", "signals.json"})
            else:
                require(
                    prefix == "strategy/"
                    or re.fullmatch(r"benchmarks/(SPY|QQQ|NVDA|AMD|MSFT)/", prefix)
                )
                require(name in BASE | {"corporate_actions.json"})
            result[relative] = read_file(fd, name)
        require(len(result) <= 64 and sum(map(len, result.values())) <= MAX_TOTAL)
    require(stamp(os.fstat(fd)) == before)
    return result


def read_run(path: Path, now: datetime) -> dict:
    require(re.fullmatch(r"run-[0-9a-f]{32}", path.name))
    with directory(path) as fd:
        before = stamp(os.fstat(fd))
        files = collect(fd)
        require("COMPLETE.json" in files)
        manifest = keys(
            decode(files["COMPLETE.json"]),
            {
                "status",
                "run_id",
                "report_generated_at_utc",
                "expected_artifacts",
                "artifacts_sha256",
            },
        )
        require(manifest["status"] == "complete" and path.name == "run-" + manifest["run_id"])
        generated = timestamp(manifest["report_generated_at_utc"], now)
        artifacts = set(files) - {"COMPLETE.json"}
        expected = manifest["expected_artifacts"]
        require(type(expected) is list and all(type(n) is str for n in expected))
        require(len(expected) == len(set(expected)) and set(expected) == artifacts)
        keys(manifest["artifacts_sha256"], artifacts)
        required = {"research.json", "signals.json"} | {"strategy/" + n for n in BASE}
        require(required <= artifacts)
        for symbol in SYMBOLS:
            prefix = f"benchmarks/{symbol}/"
            if any(n.startswith(prefix) for n in artifacts):
                require({prefix + n for n in BASE} <= artifacts)
        for name in artifacts:
            hash_value(manifest["artifacts_sha256"][name])
            require(sha(files[name]) == manifest["artifacts_sha256"][name])
        report = decode(files["research.json"])
        # Only projected fields are accepted into the API; provenance paths are never returned.
        require(report.get("run_id") == manifest["run_id"])
        require(report.get("report_generated_at_utc") == manifest["report_generated_at_utc"])
        require(type(report.get("strategy")) is str and report["strategy"] in STRATEGIES)
        source = keys(
            report.get("source"), {"provider", "dataset_id", "price_basis", "illustrative"}
        )
        require(type(source["illustrative"]) is bool)
        require(type(source["provider"]) is str and 0 < len(source["provider"]) <= 128)
        require(type(source["dataset_id"]) is str and 0 < len(source["dataset_id"]) <= 256)
        require(
            source["price_basis"] in {"raw_executable", "split_adjusted", "total_return_adjusted"}
        )
        require(source["provider"].lower() != "synthetic" or source["illustrative"] is True)
        label = (
            "Illustrative synthetic research"
            if source["illustrative"]
            else ("Historical research; unvalidated signals, no profitability claim")
        )
        require(report.get("label") == label)
        metrics = {}
        require(type(report.get("metrics")) is dict)
        for name in sorted(METRICS):
            measure = keys(report["metrics"].get(name), {"value", "unavailable_reason"})
            value, reason = measure["value"], measure["unavailable_reason"]
            if value is None:
                require(type(reason) is str and 0 < len(reason) <= 256)
            else:
                decimal(value)
                require(reason is None)
            metrics[name] = value
        require(collect(fd) == files and stamp(os.fstat(fd)) == before)
        with directory(path) as current:
            require(stamp(os.fstat(current)) == before)
        return {
            "run_id": manifest["run_id"],
            "generated_at": generated.isoformat(),
            "strategy": report["strategy"],
            "illustrative": source["illustrative"],
            "metrics": metrics,
            "freshness": "STALE",
            "reason_codes": ["HISTORICAL_RESEARCH"],
            "verification": "COMPLETE_INVENTORY_SHA256",
        }
