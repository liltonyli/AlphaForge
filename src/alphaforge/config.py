"""Small, explicit Phase 1 configuration surface."""

import re
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class Config:
    symbols: tuple[str, ...]
    start: str
    end: str
    root: Path
    plot_output: Path
    provider: str = "yfinance"


def load_config(path: Path) -> Config:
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
    )
