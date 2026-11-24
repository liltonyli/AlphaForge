"""Synthetic subprocess worker only; never invoke a real workflow action CLI.

Every phase uses an actual controlling terminal supplied by the test driver,
official pinned SDK, fictional private files and FakeSocket under socket denial.
The production launcher has no test factory, root override or fake approval flag.
"""

import argparse
import hashlib
import importlib.util
import json
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path


def main() -> int:
    def deny(event: str, _arguments: tuple) -> None:
        if event.startswith("socket."):
            raise PermissionError("Synthetic workflow subprocess forbids sockets")

    sys.addaudithook(deny)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--synthetic-root", type=Path, required=True)
    parser.add_argument("--sdk-source", type=Path, required=True)
    parser.add_argument("--phase", choices=("create", "resolve", "execute"), required=True)
    parser.add_argument("--functional", action="store_true", help="Synthetic profile selection")
    parser.add_argument("--local-recovery", action="store_true", help="Synthetic recovery policy")
    args = parser.parse_args()
    repository = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(repository / "src"), str(repository / "tests"), str(repository / "tools")]
    from test_ibkr_paper_buy_financial import sample
    from test_ibkr_paper_buy_wire import full_peer
    from verify_ibkr_wire import FakeSocket

    import alphaforge.ibkr.paper_buy_runtime as runtime
    import alphaforge.ibkr.paper_buy_workflow as workflow
    import alphaforge.ibkr.runtime_lease as leases
    from alphaforge.ibkr.activation_io import OperatorTerminal
    from alphaforge.ibkr.paper_buy import recover_slot
    from alphaforge.ibkr.paper_buy_diagnostics import BuyStopped
    from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE, FUNCTIONAL_TAGS
    from alphaforge.ibkr.paper_local_recovery import ORIGINAL_DEPLOYMENT, ORIGINAL_SOURCE
    from alphaforge.ibkr.sdk_source import stage_sdk
    from alphaforge.paper.storage import StateStore

    root = args.synthetic_root
    # Only the test creates this empty private root and a required synthetic marker.
    assert root.name.startswith("synthetic-workflow-")
    assert (root / "SYNTHETIC_ONLY").read_bytes() == b"no real account or evidence\n"
    leases.LEASE_ROOT = root / "synthetic-leases"
    if args.phase != "create":
        # The real launcher parse/source/canonical/SDK/TTY/core chain runs in this
        # isolated child. Only the external harness substitutes the canonical
        # location and socket factory; production has no bypass arguments.
        spec = importlib.util.spec_from_file_location(
            "synthetic_owner_launcher", repository / "tools/ibkr_paper_buy_workflow.py"
        )
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        workflow.canonical_root = lambda: root
        if args.functional:
            import alphaforge.ibkr.paper_functional_acceptance as functional

            actual_rth_guard = functional.require_rth
            functional.require_rth = lambda _now: actual_rth_guard(
                datetime(2026, 11, 23, 15, tzinfo=UTC)
            )
        peers = []
        original_run = runtime.run_successor_once
        original_init = runtime._BuyActivation.__init__

        def synthetic_run(proposal, sdk, **kwargs):
            peer = full_peer(
                sdk,
                FakeSocket,
                proposal,
                mode="filled",
                summary_tags=FUNCTIONAL_TAGS if args.functional else None,
            )
            peers.append(peer)
            runtime._BuyActivation.__init__ = lambda self, check: original_init(
                self, check, test_factory=lambda: peer
            )
            return original_run(proposal, sdk, **kwargs)

        runtime.run_successor_once = synthetic_run
        arguments = [
            "--resolve-presend" if args.phase == "resolve" else "--execute-successor",
            "--sdk-source",
            str(args.sdk_source),
            "--approved-source-sha256",
            launcher.source_digest(),
        ]
        if args.phase == "execute" and args.functional:
            arguments.append("--paper-functional-acceptance")
        if args.phase == "resolve" and args.local_recovery:
            arguments += [
                "--paper-local-presend-recovery",
                "--original-slot-sha256",
                (root / "synthetic-original.sha256").read_text(),
            ]
        elif args.phase == "resolve":
            coverage = json.loads((root / "synthetic-coverage.json").read_bytes())
            arguments += [
                "--orders-history",
                str(root / "synthetic-orders.txt"),
                "--executions-history",
                str(root / "synthetic-executions.txt"),
                "--history-start",
                coverage["start"],
                "--history-end",
                coverage["end"],
            ]
        result = launcher.cli(arguments)
        if result:
            return result
        if args.phase == "execute":
            assert len(peers) == 1 and sum(frame[0] == 203 for frame in peers[0].frames) == 1
            state = recover_slot(root / "slot.sqlite3")
            assert state["status"] == "FILLED_OBSERVED"
            if args.functional:
                assert state["financial_profile"] == FUNCTIONAL_PROFILE
                assert state["settlement_status"] == state["financing_status"] == "NOT_VERIFIED"
                assert state["strict_contract_pass"] is False
            assert state["original_reservation_released"] and not state["reservation_released"]
            assert (root / "native.sqlite3").exists()
        print("SYNTHETIC_PHASE_OK " + args.phase)
        return 0
    terminal = OperatorTerminal()
    try:
        with stage_sdk(args.sdk_source) as sdk:
            proposal = sample()[0]
            proposal = replace(proposal, contract=replace(proposal.contract, con_id=756733))

            def reply(peer, code):
                if code == 271:
                    return peer.classic(9, 1, 300) + peer.classic(15, 1, proposal.account)
                if code == 201:
                    return b"".join(
                        peer.classic(63, 1, 9001, proposal.account, tag, "1000", "USD")
                        for tag in ("AvailableFunds", "BuyingPower", "TotalCashValue")
                    ) + peer.classic(64, 1, 9001)
                return b""

            peer = FakeSocket(version=226, account=proposal.account, reply=reply)
            original = runtime._BuyActivation.__init__

            def initialize(self, check):
                original(self, check, test_factory=lambda: peer)

            runtime._BuyActivation.__init__ = initialize
            kwargs = dict(
                root=root,
                source_sha256=ORIGINAL_SOURCE if args.local_recovery else "a" * 64,
                deployment_sha256=ORIGINAL_DEPLOYMENT if args.local_recovery else "b" * 64,
                terminal=terminal,
                source_check=lambda: None,
            )
            try:
                runtime.run_once(proposal, sdk, **kwargs)
            except BuyStopped as failure:
                assert failure.code == "buy_summary_end"
            else:
                raise AssertionError("synthetic missing cash must reject")
            store = StateStore(root / "slot.sqlite3", create=False, timeout=0.1, execution=True)
            try:
                header, _, _ = store.read()
            finally:
                store.close()
            coverage = {
                "start": (header["initial_state"]["created_at"] - timedelta(seconds=1)).isoformat(),
                "end": datetime.now(UTC).isoformat(),
            }
            for name, data in (
                (
                    "synthetic-orders.txt",
                    b"SYNTHETIC complete original historical orders: empty",
                ),
                (
                    "synthetic-executions.txt",
                    b"SYNTHETIC complete original executions: empty",
                ),
                ("synthetic-coverage.json", json.dumps(coverage).encode()),
            ):
                path = root / name
                path.write_bytes(data)
                path.chmod(0o600)
            assert not [frame for frame in peer.frames if frame[0] == 203]
            if args.local_recovery:
                (root / "synthetic-original.sha256").write_text(
                    hashlib.sha256((root / "slot.sqlite3").read_bytes()).hexdigest()
                )
        print("SYNTHETIC_PHASE_OK " + args.phase)
        return 0
    finally:
        terminal.close()


if __name__ == "__main__":
    raise SystemExit(main())
