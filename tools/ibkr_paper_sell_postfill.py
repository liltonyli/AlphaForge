"""Read the first Paper SELL successor and optionally correlate one private Flex TCF."""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--journal-sha256", required=True)
    parser.add_argument("--confirmation-sha256")
    args = parser.parse_args()
    if not all(
        re.fullmatch("[0-9a-f]{64}", v)
        for v in (args.journal_sha256, args.confirmation_sha256)
        if v is not None
    ):
        parser.error("expected a lowercase SHA-256 digest")

    def deny_sockets(event, arguments):
        if event.startswith("socket."):
            raise PermissionError("offline post-fill verification")

    sys.addaudithook(deny_sockets)
    from alphaforge.ibkr.paper_buy_workflow import default_sdk_source
    from alphaforge.ibkr.paper_sell_postfill import inspect_postfill
    from alphaforge.ibkr.paper_sell_runtime import sell_root
    from alphaforge.ibkr.sdk_source import stage_sdk

    try:
        with stage_sdk(default_sdk_source()) as sdk:
            result = inspect_postfill(
                sell_root(), sdk, args.journal_sha256, args.confirmation_sha256
            )
    except Exception:
        sys.exit("BLOCKED: inputs did not verify. Preserve the evidence for inspection.")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
