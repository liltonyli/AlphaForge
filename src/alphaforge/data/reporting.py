"""Local quality evidence, including explicit failed refreshes and provenance."""

from datetime import UTC, datetime
from pathlib import Path

from alphaforge.config import Config
from alphaforge.data.storage import ADJUSTMENTS, DatasetStore, software_versions, write_json
from alphaforge.data.validation import validate_daily


def quality_report(config: Config, ingestion: dict | None = None) -> Path:
    """Verify snapshots independently; never label a failed refresh as complete."""
    store = DatasetStore(config.root)
    records = []
    for symbol in config.symbols:
        record: dict = {"symbol": symbol}
        try:
            cached = store.load(symbol)
            if cached is None:
                raise FileNotFoundError("no accepted dataset available")
            frame, manifest = cached
            if (
                manifest["start"] != config.start
                or manifest["end_exclusive"] != config.end
                or manifest["provider"] != config.provider
            ):
                raise ValueError("accepted snapshot does not match resolved request")
            record.update(
                status="validated",
                validation=validate_daily(frame, symbol, config.start, config.end),
                manifest=manifest,
            )
        except (ValueError, OSError) as error:
            record.update(status="unavailable", error=str(error))
        records.append(record)
    report = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "provider": config.provider,
        "start": config.start,
        "end_exclusive": config.end,
        "end_policy": config.end_policy,
        "resolved_at_utc": config.resolved_at_utc,
        "calendar": "XNYS",
        "software": software_versions(),
        "adjustments": ADJUSTMENTS,
        "ingestion": ingestion,
        "symbols": records,
    }
    output = config.plot_output.parent / "data-quality.md"
    write_json(output.with_suffix(".json"), report)
    lines = [
        "# Market data quality report",
        "",
        f"Generated (UTC): {report['generated_at_utc']}",
        f"Source: Yahoo Finance via {config.provider}.",
        f"Resolved request: [{config.start}, {config.end}); calendar: XNYS.",
        f"End policy: {config.end_policy}; cutoff UTC: {config.resolved_at_utc}.",
        "",
        "| Symbol | First | Last | Rows | Missing | Duplicates | Dividends | Splits |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for record in records:
        symbol = record["symbol"]
        if record["status"] != "validated":
            lines.append(f"| {symbol} | unavailable | unavailable | N/A | N/A | N/A | N/A | N/A |")
            continue
        validation = record["validation"]
        lines.append(
            f"| {symbol} | {validation['first_session']} | {validation['last_session']} | "
            f"{validation['rows']} | {validation['missing_sessions']} | "
            f"{validation['duplicate_sessions']} | {validation['dividend_events']} | "
            f"{validation['split_events']} |"
        )
    lines.extend(["", "## Acquisition and integrity", ""])
    for record in records:
        if record["status"] != "validated":
            lines.append(f"- {record['symbol']}: {record['error']}.")
            continue
        manifest = record["manifest"]
        times = ", ".join(source["downloaded_at_utc"] for source in manifest["sources"])
        lines.append(
            f"- {record['symbol']}: downloaded UTC {times}; "
            f"dataset `{manifest['dataset_id']}`; source and output SHA-256 verified."
        )
        for warning in record["validation"]["warnings"]:
            lines.append(f"  Warning: {warning}.")
    if ingestion and ingestion["failures"]:
        lines.extend(["", "Refresh failures:", ""])
        lines.extend(f"- {item['symbol']}: {item['error']}" for item in ingestion["failures"])
    lines.extend(
        [
            "",
            "## Conventions and limitations",
            "",
            "- Yahoo OHLC is split-adjusted historical data, not original executable quotes.",
            "- Adjusted close also reflects distributions; OHLC and adjusted close are not mixed.",
            "- Provider action columns are retained without recomputation; no prices are filled.",
            "- Close-time eligibility does not guarantee vendor publication or finality. Missing",
            "  sessions fail validation; unavailable data is not reported as zero missing.",
            "- These retrospective snapshots are not point-in-time data. Later corporate actions",
            "  and vendor revisions can affect earlier values. Do not use adjusted-price levels",
            "  or same-session closing information as historically available execution inputs.",
            "- Structural checks do not independently verify vendor prices or eliminate universe",
            "  selection bias. No strategy, backtest, or performance claim is included.",
            "- For replay, replace latest_completed with the resolved exclusive end above and",
            "  retain these exact dataset IDs and files. Redownloads may differ after revisions.",
            "- The companion JSON contains full manifests, hashes, versions and refresh failures.",
        ]
    )
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output
