"""Immutable snapshots with content verification and atomic local pointers."""

import hashlib
import json
import os
import platform
import uuid
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pandas as pd

SCHEMA_VERSION = 1
ADJUSTMENTS = {
    "ohlc": "Yahoo historical split-adjusted OHLC; not original execution quotes",
    "adj_close": "Yahoo split- and distribution-adjusted close; retrospectively revisable",
    "actions": "Provider-reported dividends, split ratios and capital gains; no recomputation",
    "volume": "Provider-reported volume; preserved without further adjustment",
    "point_in_time": False,
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def software_versions() -> dict:
    return {
        "python": platform.python_version(),
        **{
            name: version(name)
            for name in [
                "alphaforge",
                "pandas",
                "numpy",
                "pyarrow",
                "yfinance",
                "exchange-calendars",
            ]
        },
    }


class DatasetStore:
    def __init__(self, root: Path):
        self.root = root

    def capture(
        self,
        frame: pd.DataFrame,
        *,
        symbol: str,
        start: str,
        end: str,
        provider: str,
        parameters: dict,
    ) -> dict:
        now = datetime.now(UTC)
        dataset_id = now.strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8]
        relative = Path("raw") / symbol / f"{dataset_id}.parquet"
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, index=True)
        source = {
            "schema_version": SCHEMA_VERSION,
            "dataset_id": dataset_id,
            "symbol": symbol,
            "provider": provider,
            "downloaded_at_utc": now.isoformat(),
            "start": start,
            "end_exclusive": end,
            "request_parameters": parameters,
            "raw_path": relative.as_posix(),
            "raw_sha256": sha256(path),
            "rows": len(frame),
            "source_timezone": str(frame.index.tz)
            if isinstance(frame.index, pd.DatetimeIndex)
            else None,
            "software": software_versions(),
            "raw_definition": "Unmodified provider-returned DataFrame, not HTTP response bytes",
        }
        write_json(path.with_suffix(".json"), source)
        return source

    def publish(
        self,
        frame: pd.DataFrame,
        *,
        source: dict,
        start: str,
        end: str,
        validation: dict,
        sources: list[dict],
        mode: str,
    ) -> dict:
        relative = Path("processed") / source["symbol"] / f"{source['dataset_id']}.parquet"
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, index=False)
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "dataset_id": source["dataset_id"],
            "symbol": source["symbol"],
            "provider": source["provider"],
            "start": start,
            "end_exclusive": end,
            "mode": mode,
            "processed_path": relative.as_posix(),
            "processed_sha256": sha256(path),
            "calendar": "XNYS",
            "session_timezone": "America/New_York",
            "date_convention": "timezone-naive normalized exchange session date",
            "adjustments": ADJUSTMENTS,
            "sources": sources,
            "validation": validation,
            "software": software_versions(),
        }
        write_json(path.with_suffix(".json"), manifest)
        write_json(self.root / "processed" / source["symbol"] / "latest.json", manifest)
        return manifest

    def load(self, symbol: str) -> tuple[pd.DataFrame, dict] | None:
        pointer = self.root / "processed" / symbol / "latest.json"
        if not pointer.exists():
            return None
        manifest = json.loads(pointer.read_text(encoding="utf-8"))
        if manifest.get("schema_version") != SCHEMA_VERSION or manifest.get("symbol") != symbol:
            raise ValueError(f"Unsupported or inconsistent manifest for {symbol}")
        path = self._verified_path(manifest["processed_path"], manifest["processed_sha256"])
        for source in manifest["sources"]:
            self._verified_path(source["raw_path"], source["raw_sha256"])
        return pd.read_parquet(path), manifest

    def _verified_path(self, relative: str, expected_hash: str) -> Path:
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError("Manifest path escapes the dataset root")
        if sha256(path) != expected_hash:
            raise ValueError(f"Dataset checksum mismatch: {relative}")
        return path
