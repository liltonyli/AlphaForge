"""Assemble a prospective Owner review from retained originals without opening a session."""

import json
import os
import re
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alphaforge.ibkr.activation_io import _private_directory
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_pilot_evidence import (
    MAX_BYTES,
    POLICY,
    POLICY_PAIRED_OWNER,
    _hex,
    _sha,
    _shape,
    _timestamp,
    _unique,
    read_pilot_evidence,
)


def read_private_export(path: Path, *, limit: int, native: bool = False) -> tuple[bytes, int]:
    """Read stable bytes and their local filesystem save time under an owned 0700 parent."""
    require(path.is_absolute() and path == path.resolve(strict=True), "scoped_source_redirected")
    directory = _private_directory(path.parent)
    try:
        fd = os.open(
            path.name, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory
        )
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(fd)
            modes = {0o400, 0o600, 0o444, 0o644} if native else {0o400, 0o600}
            require(
                stat.S_ISREG(before.st_mode)
                and before.st_uid == os.getuid()
                and before.st_nlink == 1
                and stat.S_IMODE(before.st_mode) in modes
                and 0 < before.st_size <= limit,
                "scoped_source_file",
            )
            data = stream.read(before.st_size + 1)
            after = os.fstat(fd)
            named = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
            require(
                os.path.samestat(before, named)
                and before.st_size == after.st_size == len(data)
                and before.st_ctime_ns == after.st_ctime_ns == named.st_ctime_ns
                and before.st_mtime_ns == after.st_mtime_ns == named.st_mtime_ns,
                "scoped_source_changed",
            )
            return data, before.st_mtime_ns
    finally:
        os.close(directory)


def _read_json(path, limit):
    return json.loads(read_private_export(path, limit=limit)[0], object_pairs_hook=_unique)


def _write_copy(directory, name, data, mtime_ns=None):
    fd = os.open(
        name,
        os.O_WRONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_CREAT | os.O_EXCL,
        0o600,
        dir_fd=directory,
    )
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        if mtime_ns is not None:
            os.utime(fd, ns=(mtime_ns, mtime_ns))
        os.fsync(fd)


def build_scoped_packet(
    sdk,
    *,
    workspace: Path,
    draft_path: Path,
    binding: dict,
    cash_root: Path,
    cash_capture: str,
    t0_path: Path,
    activity_pdf: Path,
    portfolio_csv: Path,
    owner_original: Path,
    config_original: Path,
    destination: Path,
) -> Path:
    """Return a new, checked packet for the separate on-site TTY review.

    A failed assembly may leave private diagnostic inputs. A pre-existing destination
    is never reused. Only `receipt.json`, written last, is an input to admission.
    """
    require(
        workspace == workspace.resolve(strict=True)
        and destination.parent == workspace
        and destination.name not in {"", ".", ".."},
        "scoped_packet_destination",
    )
    _shape(
        binding, "account client_id source_sha256 deployment_sha256 history_sha256 register_sha256"
    )
    draft = _read_json(draft_path, 131_072)
    require(
        draft["policy"] == POLICY
        and all(draft[key] == binding[key] for key in ("account", "client_id", "history_sha256"))
        and type(draft["client_id"]) is int
        and draft["account_wide"] == {"grade": "UNVERIFIED"},
        "scoped_review_binding",
    )
    owner = draft["owner"]
    owner_name = owner["original"]
    require(
        owner_original.name == owner_name
        and owner_name in draft["originals"]
        and all(item["original"] == owner_name for item in owner["inventory"]),
        "scoped_owner_original",
    )
    first = _read_json(workspace / "first.json", 2048)
    last = _read_json(workspace / "last.json", 2048)
    start = _timestamp(first["utc"])
    prior_times = draft["times"]
    prior_first = prior_times["first"]["utc"]
    prior_last = prior_times["last"]["utc"]
    if prior_first is not None:
        prior_first = _timestamp(prior_first)
        require(prior_first < start, "scoped_prior_cutoff")
    if prior_last is not None:
        prior_last = _timestamp(prior_last)
        require(
            prior_first is not None and prior_first <= prior_last < start, "scoped_prior_cutoff"
        )
    budget = timedelta(minutes=15)
    if prior_times["expires_at"] is not None:
        expiry = _timestamp(prior_times["expires_at"])
        require(
            prior_first is not None and (prior_last is None or prior_last < expiry),
            "scoped_prior_cutoff_budget",
        )
        budget = expiry - prior_first
        require(timedelta(0) < budget <= timedelta(minutes=15), "scoped_prior_cutoff_budget")
    require(
        re.fullmatch(r"[0-9a-f]{32}", cash_capture)
        and activity_pdf.suffix.casefold() == ".pdf"
        and portfolio_csv.suffix.casefold() == ".csv",
        "scoped_source_selection",
    )

    require(
        (workspace / "activity-baseline.json").is_file()
        and (workspace / "activity-before.pdf").is_file(),
        "scoped_activity_baseline_missing",
    )
    sources = {
        "orders": {"original": "orders.json"},
        "activity": {
            "original": "activity.pdf",
            "baseline_original": "activity-before.pdf",
            "baseline_manifest": "activity-baseline.json",
        },
        "positions": {"original": "positions.csv"},
        "cash": {stem: stem + ".json" for stem in ("intent", "approval", "raw", "result")},
        "config_original": "config.txt",
    }
    inputs = {
        "owner.txt": (owner_original, 131_072),
        "config.txt": (config_original, 131_072),
        "orders.json": (t0_path, 4_194_304),
        "activity.pdf": (activity_pdf, MAX_BYTES),
        "activity-before.pdf": (workspace / "activity-before.pdf", MAX_BYTES),
        "activity-baseline.json": (workspace / "activity-baseline.json", 2048),
        "positions.csv": (portfolio_csv, MAX_BYTES),
    }
    for stem, name in sources["cash"].items():
        inputs[name] = (cash_root / cash_capture / name, 16_777_216 if stem == "raw" else 131_072)
    originals = {}
    remaining = MAX_BYTES
    for name, (path, limit) in inputs.items():
        native = name in {"activity.pdf", "activity-before.pdf", "positions.csv"}
        data, mtime = read_private_export(path, limit=min(limit, remaining), native=native)
        originals[name] = (data, mtime)
        remaining -= len(data)
        if native:
            # This is the local filesystem timestamp, subject to the Owner's review
            # of direct export and session identity. TWS does not sign that time.
            saved = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=mtime // 1000)
            role = "positions" if name == "positions.csv" else "activity"
            key = "baseline_saved_at" if name == "activity-before.pdf" else "saved_at"
            sources[role][key] = saved.isoformat()

    manifest = json.loads(originals["activity-baseline.json"][0], object_pairs_hook=_unique)
    _shape(manifest, "selected_day baseline_sha256 observed")
    sources["activity"]["selected_day"] = manifest["selected_day"]
    pins = {name: _sha(data) for name, (data, _) in originals.items()}
    prior_pin = draft["originals"][owner_name]
    require(prior_pin is None or _hex(prior_pin) == pins["owner.txt"], "scoped_owner_changed")
    receipt = {
        **binding,
        **{
            k: draft[k]
            for k in (
                "pilot_id",
                "login",
                "terms",
                "limit",
                "fee_budget",
                "ceiling",
                "account_wide",
            )
        },
        "policy": POLICY_PAIRED_OWNER,
        "times": {
            "first": first,
            "last": last,
            "expires_at": (start + budget).isoformat(),
        },
        "owner": {
            "original": "owner.txt",
            "inventory": [s | {"original": "owner.txt"} for s in owner["inventory"]],
        },
        "sources": sources,
        "originals": pins,
    }
    parent = _private_directory(workspace)
    try:
        os.mkdir(destination.name, mode=0o700, dir_fd=parent)
        os.fsync(parent)
        directory = os.open(
            destination.name, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent
        )
        try:
            for name, (data, mtime) in originals.items():
                _write_copy(directory, name, data, mtime)
            _write_copy(
                directory,
                "receipt.json",
                (json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(),
            )
            os.fsync(directory)
            read_pilot_evidence(destination, sdk=sdk, **binding)
            require(
                os.path.samestat(os.fstat(directory), destination.lstat()), "scoped_packet_changed"
            )
        finally:
            os.close(directory)
    finally:
        os.close(parent)
    return destination
