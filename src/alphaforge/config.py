"""Small, explicit Phase 1 configuration surface."""

import re
import tomllib
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from alphaforge.data.sessions import completed_session_end


@dataclass(frozen=True)
class Config:
    symbols: tuple[str, ...]
    start: str
    end: str
    root: Path
    plot_output: Path
    provider: str = "yfinance"
    end_policy: str = "fixed"
    resolved_at_utc: str | None = None


def load_config(path: Path, *, now: datetime | None = None) -> Config:
    path = path.resolve()
    with path.open("rb") as stream:
        content = tomllib.load(stream)
    data = content["data"]
    symbols = data["symbols"]
    if not isinstance(symbols, list) or not symbols:
        raise ValueError("data.symbols must be a nonempty list")
    if any(
        not isinstance(s, str) or not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", s) for s in symbols
    ) or len(set(symbols)) != len(symbols):
        raise ValueError("symbols must be unique uppercase ticker symbols")
    start, end = data["start"], data["end"]
    end_policy = "latest_completed" if end == "latest_completed" else "fixed"
    resolved_at = None
    if end_policy == "latest_completed":
        cutoff = now if now is not None else datetime.now(UTC)
        end = completed_session_end(cutoff)
        resolved_at = cutoff.astimezone(UTC).isoformat()
    if date.fromisoformat(start) >= date.fromisoformat(end):
        raise ValueError("start must precede exclusive end")
    if data.get("provider", "yfinance") != "yfinance":
        raise ValueError("Only the yfinance provider is implemented in Phase 1")
    if data.get("refresh", "full") != "full":
        raise ValueError("Default refresh must be full; opt in with --incremental")
    # Paths are relative to project root, independent of the shell working directory.
    base = path.parent.parent
    return Config(
        tuple(symbols),
        start,
        end,
        (base / data["root"]).resolve(),
        (base / content["plot"]["output"]).resolve(),
        end_policy=end_policy,
        resolved_at_utc=resolved_at,
    )
