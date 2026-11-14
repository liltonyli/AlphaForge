"""Opt-in pinned SDK 1052.1 configuration evidence tests; fictional decoder ingress.

Run with isolated Python and explicit SDK source. No EClient or real Wire is
constructed, no outbound request exists, and socket audit events are denied.
"""

import argparse
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", required=True, type=Path)
    args = parser.parse_args()

    def deny(event: str, arguments: tuple) -> None:
        if event.startswith("socket."):
            raise PermissionError("Configuration SDK verification forbids real sockets")

    sys.addaudithook(deny)
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "src"), str(root / "tools")]
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    import pytest
    from verify_ibkr_wire import FakeSocket

    from alphaforge.ibkr.sdk_source import stage_sdk

    with stage_sdk(args.sdk_source) as sdk:

        class SDKFixtures:
            @pytest.fixture
            def pinned_config_sdk(self):
                return sdk

            @pytest.fixture
            def config_fake_socket(self):
                return FakeSocket

        return int(
            pytest.main(
                [
                    "-q",
                    "-x",
                    str(root / "tests/test_ibkr_config_evidence.py"),
                ],
                plugins=[SDKFixtures()],
            )
        )


if __name__ == "__main__":
    raise SystemExit(main())
