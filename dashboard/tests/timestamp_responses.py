"""Feed the real dashboard adapter a synthetic display snapshot at fixed UTC instants."""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dashboard.backend import server
from dashboard.backend.safeio import encode, sha
from dashboard.backend.schema import TRUST


def main() -> None:
    seed = json.load(sys.stdin)
    projections = {
        kind: {
            key: seed[kind][key] for key in ("source_status", "observed_at", "reason_codes", "data")
        }
        for kind in ("account", "quote")
    }
    snapshot = {
        "schema_version": 1,
        "trust": TRUST,
        "exported_at": seed["account"]["exported_at"],
        "source_sha256": {kind: sha(encode(entry)) for kind, entry in projections.items()},
        **projections,
    }
    observed = datetime.fromisoformat(seed["quote"]["observed_at"])
    responses = []
    with TemporaryDirectory() as tmp:
        display = Path(tmp).resolve() / "dashboard-display-v1"
        display.mkdir(mode=0o700)
        file = display / "snapshot.json"
        file.write_bytes(encode(snapshot))
        file.chmod(0o600)
        for age in (29_999_999, 30_000_000, 30_000_001, 30_001_000):
            with patch.object(
                server, "utc_now", return_value=observed + timedelta(microseconds=age)
            ):
                responses.append(server.dashboard(server.Config(display_dir=display)))
    json.dump(responses, sys.stdout)


if __name__ == "__main__":
    main()
