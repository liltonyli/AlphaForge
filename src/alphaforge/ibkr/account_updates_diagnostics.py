"""Offline Account Updates replay; dates and amounts never become funding authority."""

import re
from datetime import UTC, datetime

from alphaforge.ibkr.callback_bridge import Capture, _arguments
from alphaforge.ibkr.cash_diagnostics import (
    CashDiagnosticReport,
    CashEvidenceBinding,
    _frames,
    _replay,
    _validate_context,
    _validate_records,
)
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.wire import SDKBindings
from alphaforge.ibkr.wire_transport import WireRecord


def _updates_requests(
    sdk: SDKBindings, version: int, writes: dict[str, WireRecord], binding: CashEvidenceBinding
) -> None:
    """Require exact pinned SDK bytes and two separately named one-shot writes."""
    require(219 <= version <= 226, "updates_server_version")
    hello, start, subscribe = (writes[n] for n in ("api_hello", "startApi", "reqAccountUpdates"))
    require(hello.sequence < start.sequence < subscribe.sequence, "updates_request_order")
    require(hello.data == b"API\0" + sdk.comm.make_initial_msg("v100..226"), "updates_hello")
    expected = {
        "startApi": (
            sdk.client.startApi,
            "createStartApiRequestProto",
            271,
            (binding.client_id, ""),
        ),
        "reqAccountUpdates": (
            sdk.client.reqAccountUpdates,
            "createAccountDataRequestProto",
            206,
            (True, binding.account),
        ),
        "unsubscribeAccountUpdates": (
            sdk.client.reqAccountUpdates,
            "createAccountDataRequestProto",
            206,
            (False, binding.account),
        ),
    }
    for operation, (method, builder, code, args) in expected.items():
        if operation not in writes:
            continue  # An incomplete cleanup is retained and reported by the caller.
        payload = method.__globals__[builder](*args).SerializeToString()
        require(
            writes[operation].data == sdk.comm.make_msg_proto(code, payload),
            "updates_request_parameters",
        )
    if "unsubscribeAccountUpdates" in writes:
        require(
            writes["unsubscribeAccountUpdates"].sequence > subscribe.sequence,
            "updates_unsubscribe_order",
        )


def analyze_account_updates(
    *,
    sdk: SDKBindings,
    records: tuple[WireRecord, ...],
    captures: tuple[Capture, ...],
    binding: CashEvidenceBinding,
    expected: CashEvidenceBinding,
    now: datetime,
) -> CashDiagnosticReport:
    """Replay native callbacks exactly; report presence/conflicts without selecting cash."""
    try:
        _validate_context(binding, expected)
        require(type(now) is datetime and now.tzinfo is UTC, "analysis_time")
        writes = _validate_records(records, binding, account_updates=True)
        rows, packets = _replay(
            sdk, _frames(records), captures, binding, writes, records, account_updates=True
        )
    except Exception:
        return CashDiagnosticReport("EVIDENCE_REJECTED", ("NATIVE_EVIDENCE_INVALID",))
    findings: set[str] = set()
    ready: list[str] = []
    seen: set[tuple[str, str]] = set()
    currencies: set[str] = set()
    settlement = 0
    accounts = ends = 0
    classic_names = {
        "updateAccountValue",
        "updatePortfolio",
        "updateAccountTime",
        "accountDownloadEnd",
    }
    for packet_id, message_id, name, source in rows:
        try:
            code = message_id - 200 if message_id > 200 else message_id
            require(code in {4, 6, 7, 8, 9, 15, 54}, "updates_inbound_scope")
            args, kwargs = _arguments(source)
            require(not kwargs, "updates_kwargs")
            if name.endswith("ProtoBuf"):
                # Raw proto and classic correspondence was checked above; ensure a
                # proto-only malformed portfolio packet cannot disappear silently.
                expected_classic = {
                    6: "updateAccountValue",
                    7: "updatePortfolio",
                    8: "updateAccountTime",
                    54: "accountDownloadEnd",
                }.get(code)
                if expected_classic:
                    require(
                        any(r[0] == packet_id and r[2] == expected_classic for r in rows),
                        "updates_missing_classic_callback",
                    )
                continue
            if name == "managedAccounts":
                require(
                    args == (binding.account,)
                    and packets[packet_id].first_record > writes["startApi"].sequence,
                    "updates_account",
                )
                accounts += 1
                continue
            if name == "nextValidId":
                continue
            if name == "error":
                findings.add(
                    "BROKER_INFORMATION_OBSERVED"
                    if args[0] == -1 and args[2] in {2104, 2106, 2158}
                    else "BROKER_ERROR_OBSERVED"
                )
                continue
            require(name in classic_names, "updates_callback_scope")
            require(
                packets[packet_id].first_record > writes["reqAccountUpdates"].sequence,
                "updates_early_response",
            )
            if name == "accountDownloadEnd":
                require(args == (binding.account,), "updates_end_account")
                ends += 1
                continue
            if ends:
                findings.add("UPDATES_AFTER_INITIAL_DOWNLOAD")
            if name == "updatePortfolio":
                require(len(args) == 8 and args[-1] == binding.account, "updates_portfolio_account")
                findings.add("PORTFOLIO_OBSERVED_ONLY")
                continue
            if name == "updateAccountTime":
                require(len(args) == 1 and type(args[0]) is str and bool(args[0]), "updates_time")
                findings.add("ACCOUNT_UPDATE_TIME_OBSERVED_ONLY")
                continue
            key, value, currency, account = args
            require(
                all(type(v) is str for v in args) and account == binding.account,
                "updates_value_scope",
            )
            if key == "AccountReady":
                ready.append(value.lower())
                if value.lower() != "true":
                    findings.add("ACCOUNT_NOT_READY_OR_INVALID")
            base_key = key.removeprefix("$LEDGER-")
            if base_key == "SettledCash" or base_key.startswith("SettledCashByDate"):
                if key.startswith("$LEDGER-"):
                    findings.add("SETTLEMENT_LEDGER_PREFIX_PRESENT")
                identity = (key, currency)
                if identity in seen:
                    findings.add("SETTLEMENT_KEY_CURRENCY_REPEATED")
                seen.add(identity)
                if base_key == "SettledCash":
                    findings.add("SETTLED_CASH_OBSERVED_NOT_ADMITTED")
                    continue
                settlement += 1
                currencies.add(currency)
                if base_key != "SettledCashByDate":
                    findings.add("SETTLEMENT_SEGMENTS_PRESENT")
                if currency == "BASE":
                    findings.add("SETTLEMENT_BASE_DUPLICATE_PRESENT")
                elif not re.fullmatch(r"[A-Z]{3}", currency):
                    findings.add("SETTLEMENT_CURRENCY_INVALID")
                # Retain text unchanged. No date timezone, settlement cutoff,
                # cumulative addition or current-cash equivalence is assumed.
                findings.add("SETTLEMENT_DATES_NOT_INTERPRETED")
                if not value:
                    findings.add("SETTLEMENT_VALUE_EMPTY")
        except Exception:
            findings.add("ACCOUNT_UPDATES_SCOPE_OR_ORDER_CONFLICT")
    if accounts != 1:
        findings.add("ACCOUNT_BINDING_CONFLICT")
    if ends != 1:
        findings.add("ACCOUNT_DOWNLOAD_END_MISSING_OR_REPEATED")
    if not ready:
        findings.add("ACCOUNT_READY_MISSING")
    elif len(ready) > 1:
        findings.add("ACCOUNT_READY_REPEATED")
    if not settlement:
        findings.add("SETTLED_CASH_BY_DATE_MISSING")
    if len(currencies) > 1:
        findings.add("SETTLEMENT_MULTIPLE_CURRENCIES_PRESENT")
    if "unsubscribeAccountUpdates" not in writes:
        findings.add("UNSUBSCRIBE_WRITE_MISSING")
    if (
        not 0 <= (now - binding.started_at).total_seconds() < 60
        or now < binding.completed_at
        or binding.completed_ns - binding.started_ns > 60_000_000_000
    ):
        findings.add("EVIDENCE_STALE_OR_FUTURE")
    findings.add("ACCOUNT_UPDATES_OBSERVED_ONLY")
    return CashDiagnosticReport("DIAGNOSTIC_READY", tuple(sorted(findings)))
