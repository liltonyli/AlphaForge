"""Test-only subprocess harness. Never a production approval/transport option.

The parent runs this file inside OS network denial. The Python audit hook rejects
all socket events independently; every broker byte is explicitly synthetic.
"""

import argparse
import importlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True


def deny(event, args):
    if event.startswith("socket."):
        raise PermissionError("Synthetic cash CLI subprocess forbids sockets")


sys.addaudithook(deny)
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sdk-source", required=True, type=Path)
    parser.add_argument("--sandbox-root", required=True, type=Path)
    parser.add_argument("--mode", required=True)
    args = parser.parse_args()
    import ibkr_cash_readonly_once as entry
    from verify_ibkr_wire import FakeSocket

    import alphaforge.ibkr.cash_readonly as cash
    import alphaforge.ibkr.runtime_lease as leases
    from alphaforge.ibkr.activation_io import OperatorTerminal
    from alphaforge.ibkr.live_quote_probe import source_digest
    from alphaforge.ibkr.paper_buy_financial import TAGS

    private = args.sandbox_root.resolve()
    leases.LEASE_ROOT = private / "leases"
    destination = private / "evidence"
    sdk_path = args.sdk_source
    if args.mode == "dependency":
        sdk_path = private / "missing-sdk"
    if args.mode == "alias":
        historical = private / "PaperBuyV1"
        historical.mkdir(mode=0o700)
        alias = private / "alias"
        alias.symlink_to(historical, target_is_directory=True)
        destination = alias / "evidence"
    entry.defaults = lambda: (sdk_path, destination)
    opened, terminal_reads = [], []

    def frame(name, code, **values):
        from ibapi import comm

        module = importlib.import_module("ibapi.protobuf." + name + "_pb2")
        return comm.make_msg_proto(code, getattr(module, name)(**values).SerializeToString())

    def reply(peer, code):
        if code == 271:
            return frame("NextValidId", 209, orderId=300) + frame(
                "ManagedAccounts", 215, accountsList="DU0000001"
            )
        if code == 206:
            from ibapi.protobuf.AccountDataRequest_pb2 import AccountDataRequest

            message = AccountDataRequest.FromString(peer.frames[-1][1])
            assert message.acctCode == "DU0000001"
            if not message.subscribe:
                return b""
            return (
                frame(
                    "AccountValue",
                    206,
                    key="AccountReady",
                    value="true",
                    currency="",
                    accountName="DU0000001",
                )
                + frame(
                    "AccountValue",
                    206,
                    key="SettledCashByDate",
                    value="20261124:1234.50",
                    currency="USD",
                    accountName="DU0000001",
                )
                + frame("AccountDataEnd", 254, accountName="DU0000001")
            )
        if code == 262:
            return b"".join(
                frame(
                    "AccountSummary",
                    263,
                    reqId=9001,
                    account="DU0000001",
                    tag=tag,
                    value="1234.50",
                    currency="USD",
                )
                for tag in TAGS
                if args.mode != "missing" or tag != "SettledCash"
            ) + frame("AccountSummaryEnd", 264, reqId=9001)
        assert code == 263, "Production entry attempted an out-of-scope request"
        return b""

    peer = FakeSocket(version=226, reply=reply, short=7, fragment=7)

    def open_socket(self):
        self.check()
        assert not self.opened
        self.opened = True
        opened.append(True)
        return peer

    cash._CashActivation.open_socket = open_socket
    OperatorTerminal.__init__ = lambda self: None
    OperatorTerminal.close = lambda self: None

    def read(self, prompt, *, secret, deadline_ns):
        assert secret and deadline_ns > cash.monotonic_ns()
        terminal_reads.append(prompt)
        if "Enter its exact Paper account" in prompt:
            if args.mode == "account_interrupt":
                raise KeyboardInterrupt()
            return "DU0000001"
        if args.mode.startswith("updates_"):
            assert "OBSERVE ACCOUNT UPDATES READ ONLY " in prompt
            assert "ibkr-paper-account-updates-diagnostic-v1" in prompt
        else:
            assert "OBSERVE ACCOUNT UPDATES READ ONLY " not in prompt
        assert "Type exactly and press Enter: " in prompt
        if args.mode in {"denied", "updates_denied"}:
            return "NO"
        if args.mode == "timeout":
            raise ValueError("operator_approval_expired")
        if args.mode == "interrupt":
            raise KeyboardInterrupt()
        return prompt.split("Type exactly and press Enter: ")[1].strip()

    OperatorTerminal.read = read
    supplied = ["--observe", "--approved-source-sha256", source_digest(ROOT)]
    if args.mode.startswith("updates_"):
        supplied.append("--account-updates")
    if args.mode == "source":
        supplied[-1] = "0" * 64
    if args.mode == "explicit_sdk":
        supplied += ["--sdk-source", str(args.sdk_source)]
    try:
        code = entry.main(supplied)
    except (Exception, KeyboardInterrupt):
        code = 1
    if args.mode in {"complete", "missing", "explicit_sdk", "updates_complete"}:
        assert code == 0 and opened == [True]
        assert [c for c, _ in peer.frames] == (
            ["hello", 271, 206, 206]
            if args.mode.startswith("updates_")
            else ["hello", 271, 262, 263]
        )
        if args.mode.startswith("updates_"):
            destination = destination / "AccountUpdatesV1"
        paths = list(destination.glob("*/result.json"))
        assert len(paths) == 1
        result = json.loads(paths[0].read_text())
        assert result["cleanup_complete"] and not result["execution_authorized"]
        assert result["profile"] == (
            cash.UPDATES_PROFILE if args.mode.startswith("updates_") else cash.PROFILE
        )
        assert result["fields"] == (
            "INCOMPLETE_OR_CONFLICT" if args.mode == "missing" else "OBSERVED_ONLY"
        )
        assert len(terminal_reads) == 2
    else:
        assert code == 1 and not opened and not peer.frames
        if args.mode in {"denied", "timeout", "interrupt", "updates_denied"}:
            if args.mode == "updates_denied":
                destination = destination / "AccountUpdatesV1"
            paths = list(destination.glob("*/result.json"))
            assert len(paths) == 1
            assert json.loads(paths[0].read_text())["status"] == "NOT_COMPLETED"
        else:
            assert not destination.exists()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
