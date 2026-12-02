"""Validate the private evidence draft presented for a prospective Owner TTY review."""

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.activation_io import _private_directory
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_execution_register import _binding

POLICY = "alphaforge-paper-pilot-owner-review-v2"
POLICY_SCOPED_OWNER = "alphaforge-paper-pilot-scoped-owner-v3"
POLICY_PAIRED_OWNER = "alphaforge-paper-pilot-scoped-owner-v4"
SCOPED_POLICIES = (POLICY_SCOPED_OWNER, POLICY_PAIRED_OWNER)
CHANNELS = {"MANUAL_TWS", "MANUAL_WEB", "MOBILE", "API", "SCHEDULED", "LOCAL_UNTRANSMITTED"}
TERMS = ["BUY", "SPY", 756733, "STK", "SMART", "USD", 1, "LMT", "DAY", "RTH", "NO_REPLACE"]
SCOPE = {
    "users": "ALL",
    "clients": "ALL",
    "instruments": "ALL",
    "order_states": "ALL_WORKING_HELD_CONDITIONAL_ATTACHED",
}
MAX_BYTES = 32 * 1024 * 1024
MAX_REVIEW_BYTES = 32 * 1024


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _hex(value, length=64):
    require(type(value) is str and re.fullmatch(rf"[a-f0-9]{{{length}}}", value), "pilot_digest")
    return value


def _text(value):
    require(type(value) is str and 0 < len(value.strip()) <= len(value) <= 512, "pilot_text")
    require(value.isprintable(), "pilot_text")
    return value


def _shape(value, keys):
    require(type(value) is dict and set(value) == set(keys.split()), "pilot_evidence_shape")


def _rows(value, limit):
    require(type(value) is list and 0 < len(value) <= limit, "pilot_evidence_rows")
    return value


def _zero(value):
    require(type(value) is int and value == 0, "pilot_nonzero_or_unknown")


def _timestamp(value):
    require(type(value) is str, "pilot_time")
    at = datetime.fromisoformat(value)
    require(at.utcoffset() == timedelta(0) and at.isoformat() == value, "pilot_utc_required")
    return at


def _nanoseconds(delta):
    return delta // timedelta(microseconds=1) * 1000


def _money(value, *, cents=False):
    pattern = r"(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,8})?"
    require(type(value) is str and re.fullmatch(pattern, value), "pilot_dollar_amount")
    number = Decimal(value)
    require(number > 0 and (not cents or number % Decimal(".01") == 0), "pilot_dollar_amount")
    return number


def _boot_id():
    value = subprocess.run(
        ["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"],
        env={"LC_ALL": "C"},
        cwd="/",
        capture_output=True,
        text=True,
        timeout=3,
        check=True,
    ).stdout.strip()
    require(
        re.fullmatch(r"[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}", value),
        "pilot_boot_clock",
    )
    return value.lower()


def _clock():
    return datetime.now(UTC), monotonic_ns()


def clock_checkpoint() -> dict:
    """Collect a UTC and monotonic checkpoint on the supervised Mac."""
    boot = _boot_id()
    at, ns = _clock()
    return {"boot_id": boot, "utc": at.isoformat(), "monotonic_ns": ns}


@dataclass(frozen=True)
class PilotEvidence:
    receipt_sha256: str
    pilot_id: str
    grade: str
    login: str
    verified_at: datetime | None
    limit: Decimal
    fee_budget: Decimal
    ceiling: Decimal
    available_funds: Decimal
    total_cash_value: Decimal
    earliest: datetime
    latest: datetime
    earliest_ns: int
    latest_ns: int
    expires_at: datetime
    review_text: str
    policy: str = POLICY

    def check_fresh(self) -> None:
        now, ns = _clock()
        elapsed = ns - self.earliest_ns
        require(
            self.latest <= now < self.expires_at
            and ns >= self.latest_ns
            and elapsed < _nanoseconds(self.expires_at - self.earliest)
            and abs(elapsed - _nanoseconds(now - self.earliest)) <= 1_000_000_000,
            "pilot_expired_or_clock_disagreement",
        )

    def check_snapshot(self, summaries: dict, position_count: int, open_order_count: int) -> None:
        self.check_fresh()
        _zero(position_count)
        _zero(open_order_count)
        require(
            summaries
            == {"AvailableFunds": self.available_funds, "TotalCashValue": self.total_cash_value}
            and all(type(v) is Decimal for v in summaries.values()),
            "pilot_native_funds_changed",
        )


def _read_at(directory, name, limit, *, native_save_times=None):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) in {0o400, 0o600}
            and 0 < info.st_size <= limit,
            "pilot_private_file",
        )
        raw = stream.read(info.st_size + 1)
        after = os.fstat(fd)
        require(
            len(raw) == info.st_size == after.st_size and info.st_ctime_ns == after.st_ctime_ns,
            "pilot_changed_packet",
        )
        if native_save_times is not None and name in (
            "activity.pdf",
            "positions.csv",
            "activity-before.pdf",
            "activity-baseline.json",
        ):
            native_save_times[name] = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(
                microseconds=info.st_mtime_ns // 1000
            )
        return raw


def _unique(items):
    result = dict(items)
    require(len(result) == len(items), "pilot_duplicate_key")
    return result


def _originals(directory, artifacts, *, retain=False):
    require(type(artifacts) is dict and 1 <= len(artifacts) <= 96, "pilot_original_inventory")
    require(
        set(os.listdir(directory)) == set(artifacts) | {"receipt.json"},
        "pilot_original_inventory",
    )
    retained, native_save_times = {}, {}
    remaining = MAX_BYTES
    for name, pin in artifacts.items():
        require(
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", name)
            and name not in {"receipt.json", "receipt.sig"},
            "pilot_original_name",
        )
        raw = _read_at(
            directory, name, remaining, native_save_times=native_save_times if retain else None
        )
        require(_sha(raw) == _hex(pin), "pilot_original_changed")
        remaining -= len(raw)
        if retain:
            retained[name] = raw
    return retained, native_save_times


def _interval(times):
    _shape(times, "first last expires_at")
    points = []
    boot = _boot_id()
    for point in (times["first"], times["last"]):
        _shape(point, "boot_id utc monotonic_ns")
        ns = point["monotonic_ns"]
        require(point["boot_id"] == boot and type(ns) is int and ns >= 0, "pilot_clock_domain")
        points.append((_timestamp(point["utc"]), ns))
    (first, first_ns), (last, last_ns) = points
    end = _timestamp(times["expires_at"])
    require(
        first <= last < end <= first + timedelta(minutes=15)
        and first_ns <= last_ns
        and abs(last_ns - first_ns - _nanoseconds(last - first)) <= 1_000_000_000,
        "pilot_cutoff_interval",
    )
    return first, last, first_ns, last_ns, end


def _inventory(owner, client_id, original):
    inventory = {}
    for source in _rows(owner["inventory"], 64):
        _shape(source, "issuer user client_id channel writer_state original")
        issuer = _text(source["issuer"])
        _text(source["user"])
        require(
            issuer not in inventory
            and source["channel"] in CHANNELS
            and (
                (type(source["client_id"]) is int and 0 <= source["client_id"] < 2**31)
                if source["channel"] == "API" and source["writer_state"] != "NO_CONFIGURED_ISSUER"
                else source["client_id"] is None
            )
            and source["writer_state"]
            in {"EXCLUSIVE_OWNER", "CONTROLLED_DISABLED", "NO_CONFIGURED_ISSUER"},
            "pilot_issuer_inventory",
        )
        if source["writer_state"] == "EXCLUSIVE_OWNER":
            # A scheduled or competing API writer can act independently of an interactive Owner.
            require(
                source["channel"] != "SCHEDULED"
                and (source["channel"] != "API" or source["client_id"] == client_id),
                "pilot_competing_writer",
            )
        original(source["original"])
        inventory[issuer] = source
    require({s["channel"] for s in inventory.values()} == CHANNELS, "pilot_missing_channel")

    require(
        any(s["channel"] == "API" and s["client_id"] == client_id for s in inventory.values()),
        "pilot_session_client_missing_from_inventory",
    )

    return inventory


def _scope(m, first, last):
    originals = m["originals"]
    referenced = set()

    def original(name):
        require(type(name) is str and name in originals, "pilot_required_original")
        referenced.add(name)

    def independent_original(name):
        original(name)
        require(originals[name] != originals[owner["original"]], "pilot_owner_only_evidence")

    account, login = m["account"], _text(m["login"])
    owner = m["owner"]
    _shape(owner, "attestation original inventory custody handoff")
    original(owner["original"])
    require(
        owner["attestation"] == "ALL_KNOWN_ISSUERS_INVENTORIED_NO_UNEXPLAINED_ACTIVITY"
        and owner["custody"] == "EXCLUSIVE_FROM_FIRST_OBSERVATION_THROUGH_SESSION_CLOSE",
        "pilot_owner_custody",
    )
    inventory = _inventory(owner, m["client_id"], original)

    seen, views, observed = set(), {}, []
    for view in _rows(m["working_views"], 64):
        _shape(
            view,
            "id account login broker_surface filters pages_complete pages working_count "
            "source_time original observed_at issuers",
        )
        identifier = _text(view["id"])
        require(
            identifier not in views
            and view["account"] == account
            and view["login"] == login
            and view["broker_surface"]
            in {"TWS_ACTIVITY", "CLIENT_PORTAL", "MOBILE_ORDERS", "BROKER_EXPORT"}
            and view["pages_complete"] is True
            and type(view["pages"]) is int
            and view["pages"] >= 1,
            "pilot_independent_working_view",
        )
        _text(
            view["source_time"]
        )  # Include broker time/zone where shown, else record unavailability.
        independent_original(view["original"])
        _zero(view["working_count"])
        at = _timestamp(view["observed_at"])
        observed.append(at)
        filters = view["filters"]
        _shape(filters, "users clients instruments order_states")
        users, clients = filters["users"], filters["clients"]
        require(
            filters["instruments"] == SCOPE["instruments"]
            and filters["order_states"] == SCOPE["order_states"],
            "pilot_working_filters",
        )
        if users != "ALL":
            require(
                all(_text(user) for user in _rows(users, 64)) and len(set(users)) == len(users),
                "pilot_user_filter",
            )
        if clients != "ALL":
            require(
                all(type(i) is int and 0 <= i < 2**31 for i in _rows(clients, 64))
                and len(set(clients)) == len(clients),
                "pilot_client_filter",
            )
        views[identifier] = (at, users == clients == "ALL")
        for issuer in _rows(view["issuers"], 64):
            require(issuer in inventory, "pilot_unknown_issuer")
            source = inventory[issuer]
            require(
                source["writer_state"] != "NO_CONFIGURED_ISSUER"
                and (users == "ALL" or source["user"] in users)
                and (clients == "ALL" or source["client_id"] in clients),
                "pilot_filtered_out_issuer",
            )
            seen.add(issuer)
    exclusions = m["source_exclusions"]
    require(type(exclusions) is list and len(exclusions) <= 64, "pilot_source_exclusion")
    for item in exclusions:
        _shape(item, "issuer finding original observed_at")
        require(
            item["issuer"] in inventory
            and item["issuer"] not in seen
            and item["finding"] == "CANNOT_CONTRIBUTE_OUTSTANDING_OR_FUTURE_INSTRUCTIONS",
            "pilot_source_exclusion",
        )
        independent_original(item["original"])
        observed.append(_timestamp(item["observed_at"]))
        seen.add(item["issuer"])
    require(seen == set(inventory), "pilot_unmapped_issuer")

    snapshot = m["snapshot"]
    _shape(
        snapshot,
        "account login currency positions_at funds_at positions_original funds_original "
        "position_count available_funds total_cash_value",
    )
    require(
        (snapshot["account"], snapshot["login"], snapshot["currency"]) == (account, login, "USD"),
        "pilot_balance_scope",
    )
    _zero(snapshot["position_count"])
    observed += [_timestamp(snapshot["positions_at"]), _timestamp(snapshot["funds_at"])]
    independent_original(snapshot["positions_original"])
    independent_original(snapshot["funds_original"])

    activity = m["activity"]
    _shape(
        activity,
        "account from through original unexplained_count untransmitted_count "
        "scheduled_pending_count intervening_executions",
    )
    activity_through = _timestamp(activity["through"])
    require(
        activity["account"] == account
        and _timestamp(activity["from"]) <= first
        and first <= activity_through <= last,
        "pilot_activity_interval",
    )
    for key in (
        "unexplained_count",
        "untransmitted_count",
        "scheduled_pending_count",
        "intervening_executions",
    ):
        _zero(activity[key])
    independent_original(activity["original"])
    handoff = owner["handoff"]
    _shape(handoff, "from through finding original")
    require(
        _timestamp(handoff["from"]) == activity_through
        and _timestamp(handoff["through"]) == last
        and handoff["finding"] == "CONTINUOUS_EXCLUSIVE_CUSTODY_NO_ACTIVITY",
        "pilot_uncontrolled_handoff",
    )
    original(handoff["original"])
    require(first <= min(observed) <= max(observed) <= last, "pilot_observation_interval")

    coverage = m["account_wide"]
    grade = coverage["grade"]
    if grade == "VERIFIED":
        _shape(coverage, "grade broker_scope_original instant view")
        independent_original(coverage["broker_scope_original"])
        require(
            coverage["view"] in views
            and views[coverage["view"]] == (_timestamp(coverage["instant"]), True),
            "pilot_account_wide_instant",
        )
    else:
        _shape(coverage, "grade")
        require(grade == "UNVERIFIED", "pilot_account_wide_grade")
    require(referenced == set(originals), "pilot_unscoped_original")
    return grade, _money(snapshot["available_funds"]), _money(snapshot["total_cash_value"])


def _cash_deployment(source):
    # This is the CashReadOnlyV1 producer's deployment identity. The execution
    # register uses a different identity for its own deployment.
    from alphaforge.ibkr.live_quote_probe import digest
    from alphaforge.ibkr.paper_buy_workflow import default_sdk_source

    return digest(
        {
            "root": str(Path(__file__).resolve().parents[3]),
            "source": source,
            "interpreter": str(Path(sys.executable).resolve()),
            "sdk_source": str(default_sdk_source().resolve()),
        }
    )


def _capture_window(capture, interval):
    first, last, first_ns, last_ns, _ = interval
    require(
        first <= capture.started_at <= capture.completed_at <= last
        and first_ns <= capture.started_ns <= capture.completed_ns <= last_ns
        and all(
            abs(_nanoseconds(at - first) - (ns - first_ns)) <= 1_000_000_000
            for at, ns in (
                (capture.started_at, capture.started_ns),
                (capture.completed_at, capture.completed_ns),
            )
        ),
        "pilot_capture_outside_clock_window",
    )


def _paired_activity(m, originals, file_times, interval, account, selected_day):
    from alphaforge.ibkr.paper_cutoff_activity import read_paired_cutoff_activity

    source = m["sources"]["activity"]
    manifest = json.loads(originals["activity-baseline.json"], object_pairs_hook=_unique)
    _shape(manifest, "selected_day baseline_sha256 observed")
    require(manifest["selected_day"] == selected_day.isoformat(), "pilot_baseline_report_day")
    require(
        _hex(manifest["baseline_sha256"]) == m["originals"]["activity-before.pdf"],
        "pilot_baseline_digest",
    )
    first, last, first_ns, _, _ = interval
    observed = manifest["observed"]
    _shape(observed, "boot_id utc monotonic_ns")
    observed_at, observed_ns = _timestamp(observed["utc"]), observed["monotonic_ns"]
    require(
        observed["boot_id"] == m["times"]["first"]["boot_id"]
        and type(observed_ns) is int
        and 0 <= observed_ns < first_ns
        and abs(first_ns - observed_ns - _nanoseconds(first - observed_at)) <= 1_000_000_000,
        "pilot_baseline_clock",
    )
    baseline_saved = _timestamp(source["baseline_saved_at"])
    require(baseline_saved == file_times["activity-before.pdf"], "pilot_baseline_save_time_changed")
    require(
        first - timedelta(minutes=15)
        <= baseline_saved
        <= observed_at
        <= file_times["activity-baseline.json"]
        < first,
        "pilot_baseline_outside_window",
    )
    activity = read_paired_cutoff_activity(
        originals["activity-before.pdf"],
        originals["activity.pdf"],
        account=account,
        selected_day=selected_day,
        window_start=first,
        window_end=last,
        baseline_saved_at=baseline_saved,
        activity_saved_at=file_times["activity.pdf"],
    )
    require(
        observed_at - timedelta(minutes=15) <= activity.baseline_generated_at,
        "activity_baseline_generation_order",
    )
    return activity


def _scoped_sources(m, originals, native_save_times, packet, interval, sdk):
    from alphaforge.ibkr.paper_cutoff_account import read_cutoff_cash
    from alphaforge.ibkr.paper_cutoff_activity import read_cutoff_activity
    from alphaforge.ibkr.paper_cutoff_orders import read_scoped_orders
    from alphaforge.ibkr.paper_cutoff_positions import read_scoped_positions

    require(sdk is not None, "pilot_verified_sdk_required")
    account, login = m["account"], _text(m["login"])
    require(login.casefold() != account.casefold(), "pilot_login_is_account_number")
    require(m["account_wide"] == {"grade": "UNVERIFIED"}, "pilot_limited_scope_required")
    owner = m["owner"]
    _shape(owner, "original inventory")
    require(owner["original"] == "owner.txt", "pilot_owner_source")

    def owner_note(name):
        require(name == owner["original"], "pilot_inventory_requires_owner_note")

    _inventory(owner, m["client_id"], owner_note)
    sources = m["sources"]
    _shape(sources, "orders activity positions cash config_original")
    activity_source, positions_source = sources["activity"], sources["positions"]
    paired = m["policy"] == POLICY_PAIRED_OWNER
    activity_fields = "original selected_day saved_at"
    baseline_files = set()
    if paired:
        activity_fields += " baseline_original baseline_manifest baseline_saved_at"
        require(
            type(activity_source) is dict
            and activity_source.get("baseline_original") == "activity-before.pdf"
            and activity_source.get("baseline_manifest") == "activity-baseline.json",
            "pilot_baseline_original_roles",
        )
        baseline_files = {"activity-before.pdf", "activity-baseline.json"}
    _shape(activity_source, activity_fields)
    _shape(positions_source, "original saved_at")
    cash_files = {role: f"{role}.json" for role in ("intent", "approval", "raw", "result")}
    require(
        sources["orders"] == {"original": "orders.json"}
        and activity_source["original"] == "activity.pdf"
        and positions_source["original"] == "positions.csv"
        and sources["config_original"] == "config.txt"
        and sources["cash"] == cash_files
        and set(originals)
        == {
            "owner.txt",
            "config.txt",
            "orders.json",
            "activity.pdf",
            "positions.csv",
            *cash_files.values(),
            *baseline_files,
        }
        and len(set(m["originals"].values())) == len(originals),
        "pilot_scoped_original_roles",
    )
    first, last = interval[:2]
    activity_saved = _timestamp(activity_source["saved_at"])
    positions_saved = _timestamp(positions_source["saved_at"])
    require(
        first <= activity_saved <= last and first <= positions_saved <= last,
        "pilot_native_save_outside_window",
    )
    require(
        activity_saved == native_save_times["activity.pdf"]
        and positions_saved == native_save_times["positions.csv"],
        "pilot_native_save_time_changed",
    )
    selected_day = date.fromisoformat(activity_source["selected_day"])
    require(selected_day.isoformat() == activity_source["selected_day"], "pilot_activity_date")
    orders = read_scoped_orders(
        originals["orders.json"], sdk=sdk, account=account, source_sha256=m["source_sha256"]
    )
    cash = read_cutoff_cash(sdk, packet, account=account)
    _capture_window(orders, interval)
    _capture_window(cash, interval)
    require(
        orders.account == cash.account == account
        and orders.source_sha256 == cash.source_sha256 == m["source_sha256"]
        and cash.deployment_sha256 == _cash_deployment(m["source_sha256"])
        and cash.cleanup_detail_available
        and orders.grade == "UNVERIFIED"
        and all(
            getattr(cash, role + "_sha256") == m["originals"][name]
            for role, name in cash_files.items()
        ),
        "pilot_scoped_capture_binding",
    )
    _zero(orders.working_count)
    if paired:
        activity = _paired_activity(
            m, originals, native_save_times, interval, account, selected_day
        )
    else:
        activity = read_cutoff_activity(
            originals["activity.pdf"],
            account=account,
            selected_day=selected_day,
            window_start=first,
            window_end=last,
        )
    require(activity.last_event_at <= activity_saved, "pilot_activity_after_save")
    _zero(activity.window_messages)
    positions = read_scoped_positions(originals["positions.csv"])
    _zero(positions.position_count)
    # Raw packet hashes bind the exact reviewed bytes. Only Owner supervision
    # binds the export choices, selected login, local save times and local activity.
    review = {
        "api_visible_working_orders": orders.working_count,
        "orders_observer_client_id": orders.client_id,
        "orders_query_started_at": orders.query_started_at.isoformat(),
        "orders_completed_at": orders.completed_at.isoformat(),
        "portfolio_security_rows": positions.position_count,
        "portfolio_cash_rows": positions.cash_rows,
        "local_tws_report_date": selected_day.isoformat(),
        "visible_report_messages": activity.total_messages,
        "account_tagged_report_messages": activity.account_tagged_messages,
        "visible_window_messages": activity.window_messages,
        "visible_window_new_executions": activity.window_new_executions,
        "broker_certified_activity_through": None,
        "cash_observer_client_id": cash.client_id,
        "cash_capture_session": cash.session,
        "cash_started_at": cash.started_at.isoformat(),
        "cash_completed_at": cash.completed_at.isoformat(),
        "available_funds_usd": str(cash.available_funds),
        "total_cash_value_usd": str(cash.total_cash_value),
        "account_wide_scope": "UNVERIFIED",
    }
    if paired:
        review["baseline_pdf_generated_at"] = activity.baseline_generated_at.isoformat()
        review["activity_pdf_generated_at"] = activity.activity_generated_at.isoformat()
        review["baseline_saved_at"] = activity_source["baseline_saved_at"]
        review["activity_saved_at"] = activity_source["saved_at"]
    return cash.available_funds, cash.total_cash_value, review


@decimal_math
def read_pilot_evidence(
    packet: Path,
    *,
    account: str,
    client_id: int,
    source_sha256: str,
    deployment_sha256: str,
    history_sha256: str,
    register_sha256: str,
    sdk=None,
) -> PilotEvidence:
    """Validate the complete draft and rehash the originals on every read, before TTY consent."""
    require(os.getuid() != 0 and os.geteuid() == os.getuid(), "pilot_unprivileged_user_required")
    require(packet == packet.resolve(strict=True), "pilot_packet_redirected")
    directory = _private_directory(packet)
    try:
        raw = _read_at(directory, "receipt.json", 128 * 1024)
        m = json.loads(raw, object_pairs_hook=_unique)
        require(type(m) is dict, "pilot_evidence_shape")
        scoped = m.get("policy") in SCOPED_POLICIES
        _shape(
            m,
            "policy pilot_id account login client_id source_sha256 "
            "deployment_sha256 history_sha256 register_sha256 terms limit fee_budget ceiling "
            "times originals owner account_wide "
            + ("sources" if scoped else "working_views source_exclusions activity snapshot"),
        )
        require(m["policy"] in (POLICY, *SCOPED_POLICIES), "pilot_policy")
        _binding(account, client_id)
        _binding(m["account"], m["client_id"])
        require(
            (m["account"], m["client_id"]) == (account, client_id),
            "pilot_identity",
        )
        for name, expected in (
            ("source_sha256", source_sha256),
            ("deployment_sha256", deployment_sha256),
            ("history_sha256", history_sha256),
            ("register_sha256", register_sha256),
        ):
            require(m[name] == _hex(expected), "pilot_binding_changed")
        pilot_id = _hex(m["pilot_id"], 32)
        require(
            m["terms"] == TERMS and type(m["terms"][6]) is int and type(m["terms"][2]) is int,
            "pilot_exact_order",
        )
        limit, fee, ceiling = (_money(m[k], cents=True) for k in ("limit", "fee_budget", "ceiling"))
        require(limit + fee <= ceiling <= Decimal(2000), "pilot_trial_ceiling")
        interval = _interval(m["times"])
        originals, saved_at = _originals(directory, m["originals"], retain=scoped)
        presentation = m
        if scoped:
            funds, cash, summary = _scoped_sources(m, originals, saved_at, packet, interval, sdk)
            grade = "UNVERIFIED"
            presentation = {"receipt": m, "scoped_observations": summary}
        else:
            grade, funds, cash = _scope(m, *interval[:2])
        verified_at = _timestamp(m["account_wide"]["instant"]) if grade == "VERIFIED" else None
        # The schema includes each original reference (role) and the digest of each file.
        # JSON escaping keeps terminal control sequences out of the display. Fail closed
        # on oversized presentations so the Owner always receives the complete draft.
        review_text = json.dumps(
            presentation, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False
        )
        require(len(review_text) <= MAX_REVIEW_BYTES, "pilot_review_too_large")
        evidence = PilotEvidence(
            _sha(raw),
            pilot_id,
            grade,
            m["login"],
            verified_at,
            limit,
            fee,
            ceiling,
            funds,
            cash,
            *interval,
            review_text,
            m["policy"],
        )
        evidence.check_fresh()
        return evidence
    finally:
        os.close(directory)
