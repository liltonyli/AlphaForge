"""Read-only, run-time research identity; never infer provenance at export time."""

import hashlib
import inspect
import json
import subprocess
from dataclasses import asdict, is_dataclass
from datetime import date
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Any

from alphaforge.data.storage import software_versions


def encode(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"unsupported research serialization: {type(value).__name__}")


def canonical(value: Any) -> str:
    return json.dumps(value, default=encode, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def implementation_hashes(strategy: Any) -> dict[str, str]:
    """Hash installed project source (including the engine), plus the custom model file."""
    package = Path(__file__).resolve().parent.parent
    hashes = {
        str(path.relative_to(package)): digest(path.read_bytes())
        for path in sorted(package.rglob("*.py"))
    }
    try:
        custom = Path(inspect.getfile(type(strategy)))
        hashes["strategy_class_source"] = digest(custom.read_bytes())
    except (OSError, TypeError):
        # Interactive/native classes may not have a source file. Disclose rather
        # than substitute an unrelated built-in model's digest.
        pass
    return hashes


def git_identity(package: Path, hashes: dict[str, str]) -> dict:
    root = next((path for path in package.parents if (path / ".git").exists()), None)
    if root is None:
        return {"commit": None, "dirty": None, "unavailable_reason": "package has no Git checkout"}

    def git(*args: str) -> bytes:
        return subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), *args],
            check=True,
            capture_output=True,
            timeout=10,
        ).stdout

    try:
        status = git("status", "--porcelain=v1", "--untracked-files=normal")
        workspace_matches = all(
            (root / "src/alphaforge" / name).is_file()
            and digest((root / "src/alphaforge" / name).read_bytes()) == value
            for name, value in hashes.items()
            if name != "strategy_class_source"
        )
        return {
            "commit": git("rev-parse", "HEAD").decode().strip(),
            "dirty": bool(status),
            "status_sha256": digest(status),
            "tracked_diff_sha256": digest(git("diff", "--binary", "HEAD", "--")),
            "installed_source_matches_checkout": workspace_matches,
            "lockfile_sha256": digest((root / "uv.lock").read_bytes())
            if (root / "uv.lock").is_file()
            else None,
            "unavailable_reason": None,
        }
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty": None, "unavailable_reason": "Git identity unavailable"}


def capture_provenance(configuration: dict, strategy: Any) -> dict:
    """Capture before any callback. The result is serialized immutably into ResearchResult."""
    hashes = implementation_hashes(strategy)
    package = Path(__file__).resolve().parent.parent
    config = canonical(configuration)
    return {
        "schema_version": 1,
        "configuration": json.loads(config),
        "configuration_sha256": digest(config.encode()),
        "implementation_sha256": hashes,
        "implementation_hash_semantics": "project and strategy source files at run start",
        "custom_strategy_source_unavailable": "strategy_class_source" not in hashes,
        "git": git_identity(package, hashes),
        "software": {**software_versions(), "matplotlib": version("matplotlib")},
        "execution_assumptions": {
            "calendar": "XNYS",
            "timing": "completed-close signal, next-session open, one eligible session",
            "orders": "long-only whole shares; all-or-none; no duplicate terminal identities",
            "sizing": (
                "close-marked projected portfolio; reserve buys and sale costs; "
                "no sale proceeds or exposure release"
            ),
            "accounting": (
                "six-decimal prices; exact sub-cent cash; 24-decimal pooled basis; "
                "cent-rounded per-order fees"
            ),
            "unsupported": (
                "adjusted-price execution, undeclared/unsupported corporate actions, "
                "settlement, liquidity, "
                "partial fills, latency"
            ),
        },
    }
