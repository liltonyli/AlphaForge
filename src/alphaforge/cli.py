"""Offline validation and plotting; explicit network ingestion."""

import argparse
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from alphaforge.config import load_config
from alphaforge.data.pipeline import ingest, load_validated
from alphaforge.data.providers import YFinanceProvider
from alphaforge.data.reporting import quality_report
from alphaforge.data.storage import write_json


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        message = {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        for field in ("symbol", "status", "attempt", "error_type", "error"):
            if hasattr(record, field):
                message[field] = getattr(record, field)
        return json.dumps(message)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AlphaForge Phase 1 historical data pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("ingest", "validate", "plot", "run", "report"):
        command = commands.add_parser(name)
        command.add_argument("--config", type=Path, default=Path("configs/phase1.toml"))
        if name in {"ingest", "run"}:
            options = command.add_mutually_exclusive_group()
            options.add_argument(
                "--refresh", action="store_true", help="Force full provider refresh"
            )
            options.add_argument(
                "--incremental",
                action="store_true",
                help="Extend same-start datasets with action/revision checks",
            )
    args = parser.parse_args(argv)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("alphaforge")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        config = load_config(args.config)
        result: dict = {"success": True, "command": args.command}
        if args.command in {"ingest", "run"}:
            provider = YFinanceProvider(config.root / ".provider_cache")
            result = ingest(config, provider, refresh=args.refresh, incremental=args.incremental)
            result["quality_report"] = str(quality_report(config, result.copy()))
            if not result["success"]:
                print(json.dumps(result, indent=2))
                return 1
        if args.command == "report":
            result["quality_report"] = str(quality_report(config))
            # Offline reports must also return failure for incomplete coverage.
            load_validated(config)
        if args.command in {"validate", "plot", "run"}:
            frames, validation = load_validated(config)
            result["validation"] = validation
            write_json(config.plot_output.parent / "validation.json", validation)
            if args.command in {"plot", "run"}:
                from alphaforge.plotting import plot_comparison

                plot_comparison(frames, config.plot_output)
                write_json(
                    config.plot_output.with_suffix(".metadata.json"),
                    {
                        "created_at_utc": datetime.now(UTC).isoformat(),
                        "chart": config.plot_output.name,
                        "basis": "adj_close / first * 100",
                        "scale": "log",
                        "datasets": validation,
                        "note": "Historical adjusted prices; not strategy or trading performance",
                    },
                )
                result["chart"] = str(config.plot_output)
        print(json.dumps(result, indent=2))
        return 0
    except Exception as error:
        logger.error(
            "command_failed", extra={"error_type": type(error).__name__, "error": str(error)}
        )
        print(
            json.dumps({"success": False, "error_type": type(error).__name__, "error": str(error)})
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
