"""Isolated scoped launcher. Real use requires separate explicit operator approval."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from alphaforge.ibkr.scoped_acquisition import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
