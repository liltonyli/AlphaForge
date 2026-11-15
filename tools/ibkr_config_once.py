"""Dedicated isolated launcher; real use is unavailable until separate code review."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from alphaforge.ibkr.config_readback_gate import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
