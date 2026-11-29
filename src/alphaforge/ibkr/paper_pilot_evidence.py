"""Authenticate a privately retained prospective Paper cutoff under a separate reviewer's key."""

import base64
import hashlib
import json
import os
import re
import stat
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.activation_io import _private_directory
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_execution_register import _binding

POLICY = "alphaforge-paper-pilot-cutoff-v1"
ANCHOR = Path("/private/etc/alphaforge-paper-pilot/reviewer.pub")
CHANNELS = {"MANUAL_TWS", "MANUAL_WEB", "MOBILE", "API", "SCHEDULED", "LOCAL_UNTRANSMITTED"}
TERMS = ["BUY", "SPY", 756733, "STK", "SMART", "USD", 1, "LMT", "DAY", "RTH", "NO_REPLACE"]
OWNER_LIMITED = "ACCEPT_ONE_BUY_WITH_ACCOUNT_WIDE_WORKING_ORDER_COVERAGE_UNVERIFIED"
OWNER_VERIFIED = "ACCEPT_ONE_BUY_AT_VERIFIED_INSTANT"
SCOPE = {
    "users": "ALL",
    "clients": "ALL",
    "instruments": "ALL",
    "order_states": "ALL_WORKING_HELD_CONDITIONAL_ATTACHED",
}
MAX_BYTES = 32 * 1024 * 1024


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


def _command(args, **kwargs):
    return subprocess.run(
        args, env={"LC_ALL": "C"}, cwd="/", capture_output=True, timeout=3, check=True, **kwargs
    )


def _trusted_key():
    # The operational user cannot select or modify either the key or a path component.
    require(os.getuid() != 0 and os.geteuid() == os.getuid(), "pilot_unprivileged_user_required")
    paths = (*reversed(ANCHOR.parents), ANCHOR)
    for path in paths:
        info = path.lstat()
        require(
            info.st_uid == 0
            and not info.st_mode & 0o022
            and not os.access(path, os.W_OK)
            and (stat.S_ISREG(info.st_mode) if path == ANCHOR else stat.S_ISDIR(info.st_mode)),
            "pilot_untrusted_reviewer_anchor",
        )
    # macOS ACL grants can override POSIX mode bits, including directory delete_child.
    listing = _command(["/bin/ls", "-lde", *map(str, paths)]).stdout
    read_only = {
        b"read",
        b"list",
        b"execute",
        b"search",
        b"readattr",
        b"readextattr",
        b"readsecurity",
        b"synchronize",
    }
    for permissions in re.findall(rb"(?m)^\s*\d+:.*?\ballow\s+([^\r\n]+)$", listing):
        require(set(permissions.strip().split(b",")) <= read_only, "pilot_anchor_acl")
    with ANCHOR.open("rb") as stream:
        info = os.fstat(stream.fileno())
        require(info.st_nlink == 1 and 0 < info.st_size <= 1024, "pilot_reviewer_key")
        raw = stream.read(1025)
    return _public_key(raw)


def _public_key(raw):
    line = re.fullmatch(rb"ssh-ed25519 ([A-Za-z0-9+/=]+)(?: [^\r\n]+)?\n?", raw)
    require(line is not None, "pilot_reviewer_key")
    blob = base64.b64decode(line[1], validate=True)
    prefix = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20"
    require(blob.startswith(prefix) and len(blob) == len(prefix) + 32, "pilot_reviewer_key")
    return b"ssh-ed25519 " + base64.b64encode(blob)


@contextmanager
def _sealed_input(data):
    # Hand OpenSSH a read-only pipe with no surviving writer or mutable file in TMPDIR.
    reader, writer = os.pipe()
    with os.fdopen(reader, "rb") as stream:
        with os.fdopen(writer, "wb") as out:
            out.write(data)
        yield stream.fileno()


def _verify_signature(key, message, signature):
    with (
        _sealed_input(b"independent-reviewer " + key + b"\n") as signer,
        _sealed_input(signature) as sig,
    ):
        fds = (signer, sig)
        args = [
            "/usr/bin/ssh-keygen",
            "-Y",
            "verify",
            "-f",
            f"/dev/fd/{fds[0]}",
            "-I",
            "independent-reviewer",
            "-n",
            POLICY,
            "-s",
            f"/dev/fd/{fds[1]}",
        ]
        try:
            _command(args, input=message, pass_fds=fds)
        except subprocess.CalledProcessError:
            raise ValueError("pilot_independent_signature_required") from None


def _boot_id():
    value = _command(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"]).stdout.decode().strip()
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


def _read_at(directory, name, limit):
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
        return raw


def _unique(items):
    result = dict(items)
    require(len(result) == len(items), "pilot_duplicate_key")
    return result


def _originals(directory, artifacts):
    require(type(artifacts) is dict and 1 <= len(artifacts) <= 96, "pilot_original_inventory")
    require(
        set(os.listdir(directory)) == set(artifacts) | {"receipt.json", "receipt.sig"},
        "pilot_original_inventory",
    )
    remaining = MAX_BYTES
    for name, pin in artifacts.items():
        require(
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", name)
            and name not in {"receipt.json", "receipt.sig"},
            "pilot_original_name",
        )
        raw = _read_at(directory, name, remaining)
        require(_sha(raw) == _hex(pin), "pilot_original_changed")
        remaining -= len(raw)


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
    owner, review = m["owner"], m["review"]
    _shape(owner, "attestation original inventory custody coverage_disposition handoff")
    original(owner["original"])
    require(
        owner["attestation"] == "ALL_KNOWN_ISSUERS_INVENTORIED_NO_UNEXPLAINED_ACTIVITY"
        and owner["custody"] == "EXCLUSIVE_FROM_FIRST_OBSERVATION_THROUGH_SESSION_CLOSE",
        "pilot_owner_custody",
    )
    _shape(review, "independent_risk_review known_source_coverage financial_reconciliation")
    require(
        review
        == {
            "independent_risk_review": "APPROVE_ONE_BUY",
            "known_source_coverage": "EACH_KNOWN_SOURCE_ACCOUNTED_FOR",
            "financial_reconciliation": "NO_UNEXPLAINED_OBLIGATION_OR_ACTIVITY",
        },
        "pilot_independent_review",
    )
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
                and (source["channel"] != "API" or source["client_id"] == m["client_id"]),
                "pilot_competing_writer",
            )
        original(source["original"])
        inventory[issuer] = source
    require({s["channel"] for s in inventory.values()} == CHANNELS, "pilot_missing_channel")

    require(
        any(s["channel"] == "API" and s["client_id"] == m["client_id"] for s in inventory.values()),
        "pilot_session_client_missing_from_inventory",
    )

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
            and views[coverage["view"]] == (_timestamp(coverage["instant"]), True)
            and owner["coverage_disposition"] == OWNER_VERIFIED,
            "pilot_account_wide_instant",
        )
    else:
        _shape(coverage, "grade")
        require(
            grade == "UNVERIFIED" and owner["coverage_disposition"] == OWNER_LIMITED,
            "pilot_limited_risk_disposition",
        )
    require(referenced == set(originals), "pilot_unscoped_original")
    return grade, _money(snapshot["available_funds"]), _money(snapshot["total_cash_value"])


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
) -> PilotEvidence:
    """Verify all signed fields and actual originals anew. This read grants no issuer authority."""
    require(packet == packet.resolve(strict=True), "pilot_packet_redirected")
    key = _trusted_key()
    directory = _private_directory(packet)
    try:
        raw = _read_at(directory, "receipt.json", 128 * 1024)
        _verify_signature(key, raw, _read_at(directory, "receipt.sig", 4096))
        m = json.loads(raw, object_pairs_hook=_unique)
        _shape(
            m,
            "policy reviewer_key_sha256 pilot_id account login client_id source_sha256 "
            "deployment_sha256 history_sha256 register_sha256 terms limit fee_budget ceiling "
            "times originals owner review working_views source_exclusions activity snapshot "
            "account_wide",
        )
        _binding(account, client_id)
        _binding(m["account"], m["client_id"])
        require(
            (m["policy"], m["account"], m["client_id"], m["reviewer_key_sha256"])
            == (POLICY, account, client_id, _sha(key)),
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
        _originals(directory, m["originals"])
        grade, funds, cash = _scope(m, *interval[:2])
        verified_at = _timestamp(m["account_wide"]["instant"]) if grade == "VERIFIED" else None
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
        )
        evidence.check_fresh()
        return evidence
    finally:
        os.close(directory)
