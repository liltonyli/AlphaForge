"""Offline SDK 1052.1 Account Updates delta verification; use OS denial too."""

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
            raise PermissionError("Readiness verification forbids real sockets")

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
            def pinned_readiness_sdk(self):
                return sdk

            @pytest.fixture
            def readiness_fake_socket(self):
                return FakeSocket

        return int(
            pytest.main(
                [
                    "-q",
                    "-x",
                    "-p",
                    "no:cacheprovider",
                    str(root / "tests/test_ibkr_account_updates_diagnostics.py"),
                    str(root / "tests/test_ibkr_cash_readonly_wire.py"),
                    str(root / "tests/test_ibkr_paper_cutoff_account.py"),
                    str(root / "tests/test_ibkr_paper_cutoff_orders.py"),
                    str(root / "tests/test_ibkr_paper_scoped_flow.py"),
                    str(root / "tests/test_ibkr_paper_scoped_admission.py"),
                    str(root / "tests/test_ibkr_paper_cutoff_activity.py"),
                    str(root / "tests/test_ibkr_paper_cutoff_positions.py"),
                    str(root / "tests/test_ibkr_paper_scoped_packet.py"),
                    str(root / "tests/test_ibkr_cash_diagnostics.py"),
                    str(root / "tests/test_ibkr_cash_readonly.py"),
                    str(root / "tests/test_ibkr_wire.py"),
                ],
                plugins=[SDKFixtures()],
            )
        )


if __name__ == "__main__":
    raise SystemExit(main())
