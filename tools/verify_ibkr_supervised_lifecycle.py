"""Opt-in synthetic lifecycle tests with pinned SDK/FakeSocket; use OS denial too."""

import argparse
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", required=True, type=Path)
    parser.add_argument("tests", nargs="*")
    args = parser.parse_args()

    def deny(event: str, arguments: tuple) -> None:
        if event.startswith("socket."):
            raise PermissionError("Offline lifecycle verification forbids sockets")

    sys.addaudithook(deny)
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "src"), str(root / "tests"), str(root / "tools")]
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    import pytest
    from verify_ibkr_wire import FakeSocket

    from alphaforge.ibkr.sdk_source import stage_sdk

    with stage_sdk(args.sdk_source) as sdk:

        class Fixtures:
            @pytest.fixture(autouse=True)
            def isolated_operational_custody(self, monkeypatch, tmp_path):
                from alphaforge.ibkr import paper_operational

                monkeypatch.setattr(
                    paper_operational, "canonical_root", lambda: tmp_path / "PaperBuyV1"
                )

            @pytest.fixture
            def pinned_sdk_source(self):
                return args.sdk_source

            @pytest.fixture
            def pinned_readiness_sdk(self):
                return sdk

            @pytest.fixture
            def readiness_fake_socket(self):
                return FakeSocket

        selection = args.tests or ["tests/test_ibkr_supervised_lifecycle.py"]
        return int(pytest.main(["-q", "-p", "no:cacheprovider", *selection], plugins=[Fixtures()]))


if __name__ == "__main__":
    raise SystemExit(main())
