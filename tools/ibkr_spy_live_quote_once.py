"""Offline by default. --observe requires a separately audited source and fresh Owner TTY consent.

Never invoke --observe during software verification. No orders, settings, paid
subscriptions, retry, reconnect, Live endpoint, file consent or BUY authorization.
"""

import argparse
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--describe", action="store_true")
    modes.add_argument("--observe", action="store_true")
    parser.add_argument("--approved-source-sha256")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--sdk-source", type=Path)
    parser.add_argument("--evidence-root", type=Path)
    args = parser.parse_args(argv)
    from alphaforge.ibkr.live_quote_probe import (
        PROFILE,
        ProbeConfig,
        digest,
        run_once,
        source_digest,
    )
    from alphaforge.ibkr.observations import require

    if not args.observe:
        print(
            json.dumps(
                {
                    "profile": PROFILE,
                    "default": "OFFLINE_NO_NETWORK",
                    "source_sha256": source_digest(ROOT),
                    "broker_connected": False,
                    "execution_authorized": False,
                }
            )
        )
        return 0
    from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence, read_preflight
    from alphaforge.ibkr.execution_evidence import NativeContract
    from alphaforge.ibkr.sdk_source import stage_sdk

    require(
        sys.flags.isolated == 1
        and sys.platform == "darwin"
        and sys.version_info[:3] == (3, 12, 16),
        "probe_isolated_mac_python",
    )
    require(
        args.config is not None and args.sdk_source is not None and args.evidence_root is not None,
        "probe_explicit_inputs",
    )
    expected = args.approved_source_sha256

    def check_source() -> None:
        require(
            type(expected) is str and len(expected) == 64 and source_digest(ROOT) == expected,
            "probe_source_not_approved",
        )

    check_source()

    def pairs(items: list[tuple]) -> dict:
        result = {}
        for key, value in items:
            require(key not in result, "probe_duplicate_json")
            result[key] = value
        return result

    data = json.loads(read_preflight(args.config), object_pairs_hook=pairs)
    require(
        type(data) is dict
        and set(data) == {"account", "client_id", "contract", "observation_seconds"},
        "probe_config_fields",
    )
    config = ProbeConfig(
        data["account"],
        data["client_id"],
        NativeContract(**data["contract"]),
        data["observation_seconds"],
    )
    config.validate()
    terminal = OperatorTerminal()
    try:
        evidence = PrivateEvidence(args.evidence_root, uuid.uuid4().hex)
        try:
            with stage_sdk(args.sdk_source) as sdk:
                result = run_once(
                    config,
                    sdk,
                    evidence=evidence,
                    terminal=terminal,
                    source_sha256=expected,
                    deployment_sha256=digest({"root": str(ROOT), "source": expected}),
                    source_check=check_source,
                )
            # Account/quotes/raw callbacks stay in private evidence, not stdout.
            print(
                json.dumps(
                    {
                        "status": result["status"],
                        "execution_authorized": False,
                        "order_freshness_established": False,
                    }
                )
            )
            return 0 if result["status"] == "LIVE_QUOTE_OBSERVED" else 1
        finally:
            evidence.close()
    finally:
        terminal.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        print(
            "Read-only probe stopped; preserve private evidence. No BUY authority.", file=sys.stderr
        )
        raise SystemExit(1) from None
