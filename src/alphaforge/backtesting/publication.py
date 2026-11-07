"""Shared Phase 2B publication protocol: isolated staging, exact inventory, atomic rename."""

import hashlib
import json
import tempfile
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from alphaforge.backtesting.models import BacktestError


def publish_report(
    output: Path,
    expected_artifacts: set[str],
    writer: Callable[[Path, str, str], None],
    *,
    status: Literal["complete", "failed"] = "complete",
) -> Path:
    """Publish run-* directories with an exact COMPLETE or FAILED inventory.

    Publication failures remain under .incomplete-* for inspection; prior experiments are
    never modified. Writers cannot silently add logs/files or omit expected ones.
    An explicitly failed inspection uses FAILED.json, never COMPLETE.json.
    Existing successful backtest/research callers retain their default protocol.
    This is a local sequential publisher, not a hostile-process filesystem sandbox.
    """
    if status not in {"complete", "failed"}:
        raise BacktestError("invalid report publication status")
    if not expected_artifacts or any(
        Path(name).is_absolute()
        or ".." in Path(name).parts
        or name in {"COMPLETE.json", "FAILED.json"}
        for name in expected_artifacts
    ):
        raise BacktestError("invalid expected report inventory")
    output.mkdir(parents=True, exist_ok=True)
    identifier = uuid.uuid4().hex
    staging = Path(tempfile.mkdtemp(prefix=".incomplete-", dir=output))
    generated = datetime.now(UTC).isoformat()
    writer(staging, identifier, generated)
    paths = tuple(staging.rglob("*"))
    if any(path.is_symlink() or not (path.is_file() or path.is_dir()) for path in paths):
        raise BacktestError("report artifacts must be regular files/directories, not links")
    artifacts = {
        str(path.relative_to(staging)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(paths)
        if path.is_file()
    }
    if set(artifacts) != expected_artifacts:
        raise BacktestError("report artifact inventory differs from expected; publication aborted")
    manifest = "COMPLETE.json" if status == "complete" else "FAILED.json"
    (staging / manifest).write_text(
        json.dumps(
            {
                "status": status,
                "run_id": identifier,
                "report_generated_at_utc": generated,
                "expected_artifacts": sorted(expected_artifacts),
                "artifacts_sha256": artifacts,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    published = output / f"run-{identifier}"
    if published.exists():
        raise BacktestError("report identity collision; previous report preserved")
    staging.rename(published)
    return published
