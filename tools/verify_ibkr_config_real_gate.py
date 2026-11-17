"""Pinned 1052.1 real-gate simulation; deny OS networking/credentials before running.

Only fictional OS/TTY claims and FakeSocket constructor replacements are used.
No reviewed production issuer is installed by this tool outside pytest fixtures.
"""

import argparse
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", required=True, type=Path)
    args = parser.parse_args()

    def deny(event, arguments):
        if event.startswith("socket."):
            raise PermissionError("Real-gate verification forbids real sockets")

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
            def pinned_readback_sdk(self):
                return sdk

            @pytest.fixture
            def readback_fake_socket(self):
                return FakeSocket

        return int(
            pytest.main(
                [
                    "-q",
                    "-x",
                    str(root / "tests/test_ibkr_config_real_gate.py"),
                    str(root / "tests/test_ibkr_first_connect_unblock.py"),
                ],
                plugins=[SDKFixtures()],
            )
        )


if __name__ == "__main__":
    raise SystemExit(main())
