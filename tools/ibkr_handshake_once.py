"""Dedicated isolated launcher. Never run against TWS without separate approval."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from alphaforge.ibkr.activation_gate import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
