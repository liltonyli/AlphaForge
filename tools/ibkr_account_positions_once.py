"""Fixed-location R1 bootstrap candidate; no installation or acceptance is supplied.

Technical review evidence, owner deployment acceptance and per-attempt approval
are separate. Neither a name nor a local hash authenticates an independent reviewer.
The fixed accept-deployment.py entry records only a real local owner decision;
it never installs in-process anchors, reads Claims or starts the production gate.
No arguments, environment enable switch, arbitrary command or fallback exists.
"""

import hashlib
import json
import os
import pwd
import secrets
import signal
import stat
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

POLICY = "single_user_account_positions_v1"
# System account database, never caller-controlled HOME or an argv/env override.
INSTALL = (
    Path(pwd.getpwuid(os.getuid()).pw_dir)
    / "Library/Application Support/AlphaForge/R1-AccountPositions-V1"
)
IMAGE = INSTALL / "image"
RELEASE_FIELDS = {
    "schema_version",
    "policy",
    "uid",
    "decision",
    "owner_acceptance_sha256",
    "image_manifest_sha256",
    "artifact_sha256",
}
ATTEMPT_FIELDS = {
    "schema_version",
    "policy",
    "deployment_id",
    "attempt_id",
    "not_before",
    "expires_at",
    "claims_sha256",
    "revoked",
}


def require(value: object, code: str) -> None:
    if not value:
        raise ValueError(code)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def protected(path: Path, *, directory: bool = False) -> None:
    """Trusted single-user custody; no defense against that user or root."""
    require(path.is_absolute() and path == path.resolve(strict=True), "bootstrap_path")
    for current in (path, *path.parents):
        info = current.lstat()
        require(
            info.st_uid in {0, os.getuid()}
            and not info.st_mode & 0o022
            and not stat.S_ISLNK(info.st_mode),
            "bootstrap_installation_owner_or_mode",
        )
    info = path.stat()
    require(
        stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode), "bootstrap_type"
    )
    if not directory:
        require(info.st_nlink == 1 and not info.st_mode & 0o222, "bootstrap_mutable_record")


def read_protected(path: Path, limit: int) -> bytes:
    protected(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        require(info.st_ino == path.stat().st_ino and 0 < info.st_size <= limit, "bootstrap_bound")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
        require(len(data) == info.st_size, "bootstrap_changed")
        return data
    finally:
        os.close(fd)


def pairs(items: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in items:
        require(key not in result, "bootstrap_duplicate")
        result[key] = value
    return result


def verify_image(manifest: dict, root: Path) -> None:
    """Correspondence only; trusted mount selection/custody precedes interpreter startup."""
    require(type(manifest) is dict and 0 < len(manifest) <= 20000, "bootstrap_manifest")
    actual = {
        p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() or p.is_symlink()
    }
    require(actual == set(manifest), "bootstrap_image_inventory")
    for name, expected in manifest.items():
        relative = Path(name)
        require(
            not relative.is_absolute() and ".." not in relative.parts, "bootstrap_manifest_path"
        )
        path = root / relative
        require(path.suffix not in {".pyc", ".pth"}, "bootstrap_startup_hook")
        require(type(expected) is dict, "bootstrap_manifest_entry")
        if set(expected) == {"symlink"}:
            require(
                path.is_symlink()
                and str(path.readlink()) == expected["symlink"]
                and path.resolve(strict=True).is_relative_to(root),
                "bootstrap_symlink",
            )
        else:
            require(
                set(expected) == {"sha256"} and not path.is_symlink(), "bootstrap_manifest_entry"
            )
            require(sha(path.read_bytes()) == expected["sha256"], "bootstrap_image_bytes")


def private_inputs(evidence: Path, preflight: Path) -> None:
    for path in (evidence, preflight):
        require(path == path.resolve(strict=True), "bootstrap_private_path")
    for directory in (evidence, preflight.parent):
        info = directory.stat()
        require(
            stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o700
            and not any((p / ".git").exists() for p in (directory, *directory.parents)),
            "bootstrap_private_directory",
        )
    info = preflight.stat()
    require(
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.getuid()
        and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_nlink == 1,
        "bootstrap_preflight_file",
    )


def record(filename: str, expected: set[str], *, version: int = 1) -> dict:
    value = json.loads(read_protected(INSTALL / filename, 16384), object_pairs_hook=pairs)
    require(type(value) is dict and set(value) == expected, "bootstrap_record_fields")
    require(
        type(value["schema_version"]) is int
        and value["schema_version"] == version
        and value["policy"] == POLICY,
        "bootstrap_policy",
    )
    return value


ACCEPTANCE_KIND = "SINGLE_USER_OWNER_ACCEPTED_PAPER_READONLY"
OWNER_STATEMENT = (
    "I am the system owner/custodian. I have examined the listed technical evidence "
    "and its provenance limitations and accept this exact local Paper read-only "
    "deployment. I do not claim to be its independent technical reviewer. This "
    "decision grants no Broker connection, Attempt approval or trading permission."
)
READONLY_SCOPE = {
    "endpoint": "127.0.0.1:7497",
    "profile": "paper_tws",
    "purpose": "account_positions_v1",
    "summary_currency": "USD",
    "allowlist": [
        "Native hello/startApi(empty capabilities, approved nonzero client ID)",
        "reqAccountSummary(approved request ID, All, NetLiquidation)",
        "cancelAccountSummary(same request ID)",
        "reqPositions()",
        "cancelPositions()",
        "Safe local disconnect",
    ],
    "broker_connection_authorized": False,
    "trading_authorized": False,
}


def encoded(value: dict) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def technical_evidence() -> dict:
    """Retain actual reports and honest source descriptions, not identity assertions."""
    raw = read_protected(INSTALL / "deployment-review-evidence.json", 16384)
    index = json.loads(raw, object_pairs_hook=pairs)
    require(
        type(index) is dict and set(index) == {"software", "image", "boundary"},
        "bootstrap_technical_roles",
    )
    for role, item in index.items():
        require(
            type(item) is dict and set(item) == {"sha256", "provenance"},
            "bootstrap_technical_fields",
        )
        require(
            type(item["provenance"]) is str and 0 < len(item["provenance"]) <= 2048,
            "bootstrap_technical_provenance",
        )
        report = read_protected(INSTALL / "deployment-review-evidence" / f"{role}.txt", 1048576)
        require(sha(report) == item["sha256"], "bootstrap_technical_binding")
    return {
        "index_sha256": sha(raw),
        "reports": index,
        "identity_assurance": "RECORDED_PROVENANCE_NOT_IDENTITY_PROOF",
    }


def installation_binding(entry: str) -> dict:
    """No gate import, Claims, Attempt, SDK, socket or runtime trust-anchor write."""
    require(entry in {"bootstrap.py", "accept-deployment.py"}, "bootstrap_entry")
    require(len(sys.argv) == 1 and sys.platform == "darwin", "bootstrap_invocation")
    require(
        sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,
        "bootstrap_python_flags",
    )
    require(sys.version_info[:3] == (3, 12, 16), "bootstrap_python_version")
    require(os.getuid() == os.geteuid() != 0, "bootstrap_run_as_tws_owner")
    require(Path(__file__) == INSTALL / entry, "bootstrap_entrypoint")
    protected(INSTALL, directory=True)
    require(
        INSTALL.stat().st_uid == os.getuid()
        and stat.S_IMODE(INSTALL.stat().st_mode) == 0o700
        and not any((p / ".git").exists() for p in (INSTALL, *INSTALL.parents)),
        "bootstrap_owner_installation",
    )
    protected(IMAGE, directory=True)
    require(os.statvfs(IMAGE).f_flag & os.ST_RDONLY, "bootstrap_readonly_mount")
    require(
        Path(sys.executable).resolve() == IMAGE / "python/bin/python3.12", "bootstrap_interpreter"
    )
    manifest_bytes = read_protected(INSTALL / "image-manifest.json", 4194304)
    manifest = json.loads(manifest_bytes, object_pairs_hook=pairs)
    verify_image(manifest, IMAGE)
    bootstrap_hash = sha(read_protected(INSTALL / "bootstrap.py", 65536))
    require(
        bootstrap_hash
        == sha(read_protected(INSTALL / "accept-deployment.py", 65536))
        == manifest["artifact/tools/ibkr_account_positions_once.py"]["sha256"],
        "bootstrap_self_correspondence",
    )
    source = {
        name.removeprefix("artifact/"): item["sha256"]
        for name, item in manifest.items()
        if name in {"artifact/pyproject.toml", "artifact/uv.lock"}
        or (name.startswith(("artifact/src/", "artifact/tools/")) and name.endswith(".py"))
    }
    require(0 < len(source) <= 1024, "bootstrap_source_inventory")
    dmg = INSTALL / "candidate.dmg"
    protected(dmg)
    require(0 < dmg.stat().st_size <= 2_147_483_648, "bootstrap_dmg_bound")
    with dmg.open("rb") as stream:
        dmg_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "policy": POLICY,
        "uid": os.getuid(),
        "owner_account": pwd.getpwuid(os.getuid()).pw_name,
        "install_root": str(INSTALL),
        "artifact_sha256": sha(json.dumps(source, sort_keys=True).encode()),
        "image_sha256": dmg_hash,
        "image_manifest_sha256": sha(manifest_bytes),
        "bootstrap_sha256": bootstrap_hash,
        "technical_evidence": technical_evidence(),
        "scope": READONLY_SCOPE,
        "launch": "fixed bootstrap.py; installed Python 3.12.16 -I -S -B; no arguments",
    }


def owner_phrase(binding: dict, nonce: str) -> str:
    return f"ACCEPT PAPER READONLY DEPLOYMENT {sha(encoded(binding))} {nonce}"


def validate_owner_acceptance(release: dict, binding: dict) -> dict:
    require(
        type(release["uid"]) is int
        and release["uid"] == os.getuid()
        and release["decision"] == ACCEPTANCE_KIND,
        "bootstrap_owner_decision",
    )
    raw = read_protected(INSTALL / "owner-acceptance.json", 65536)
    require(sha(raw) == release["owner_acceptance_sha256"], "bootstrap_owner_binding")
    value = json.loads(raw, object_pairs_hook=pairs)
    require(
        type(value) is dict
        and set(value)
        == {
            "schema_version",
            "kind",
            "uid",
            "binding",
            "statement",
            "started_at",
            "accepted_at",
            "nonce",
            "tty_response",
            "interaction",
        },
        "bootstrap_owner_fields",
    )
    require(
        type(value["schema_version"]) is int
        and value["schema_version"] == 1
        and value["kind"] == ACCEPTANCE_KIND
        and type(value["uid"]) is int
        and value["uid"] == os.getuid()
        and value["binding"] == binding
        and value["statement"] == OWNER_STATEMENT
        and value["interaction"] == "LOCAL_CONTROLLING_TTY_OWNER_CUSTODY",
        "bootstrap_owner_receipt",
    )
    nonce = value["nonce"]
    require(
        type(nonce) is str and len(nonce) == 32 and all(c in "0123456789abcdef" for c in nonce),
        "bootstrap_owner_nonce",
    )
    require(value["tty_response"] == owner_phrase(binding, nonce), "bootstrap_owner_response")
    started, accepted = (datetime.fromisoformat(value[k]) for k in ("started_at", "accepted_at"))
    require(
        started.tzinfo is UTC
        and accepted.tzinfo is UTC
        and 0 <= (accepted - started).total_seconds() <= 120
        and accepted <= datetime.now(UTC),
        "bootstrap_owner_time",
    )
    require(
        all(release[k] == binding[k] for k in ("artifact_sha256", "image_manifest_sha256")),
        "bootstrap_owner_artifact",
    )
    return value


def write_once(filename: str, data: bytes) -> None:
    """Exclusive durable publication; preserve partial evidence on any failure."""
    path = INSTALL / filename
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(fd, 0o400)
            os.fsync(fd)
    finally:
        os.close(fd)
    directory = os.open(INSTALL, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    require(read_protected(path, 65536) == data, "bootstrap_owner_writeback")


def accept_main() -> int:
    """Owner must type the fresh phrase on /dev/tty. Never calls main/the gate."""
    terminal = None
    try:
        binding = installation_binding("accept-deployment.py")
        require(
            not any(
                (INSTALL / name).exists() or (INSTALL / name).is_symlink()
                for name in ("owner-acceptance.json", "accepted-release.json", "attempt.json")
            ),
            "bootstrap_owner_no_overwrite",
        )
        # Terminal support transitively imports packaged dependencies. Use the
        # same verified image paths as runtime; -I -S must not rely on site state.
        os.environ.clear()
        os.environ.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", LC_ALL="C", TZ="UTC")
        sys.path[:0] = [str(IMAGE / "artifact/src"), str(IMAGE / "dependencies")]
        from alphaforge.ibkr.activation_io import OperatorTerminal

        terminal = OperatorTerminal()
        require(os.tcgetpgrp(terminal._fd) == os.getpgrp(), "bootstrap_owner_foreground_tty")
        # A controlling terminal is necessary, not cryptographic human identity.
        # Same-user automation/forgery is outside this explicitly trusted-owner model.
        nonce = secrets.token_hex(16)
        phrase = owner_phrase(binding, nonce)
        started, start_ns = datetime.now(UTC), time.monotonic_ns()
        response = terminal.read(
            "OWNER DEPLOYMENT ACCEPTANCE ONLY -- NO BROKER CONNECTION\n"
            + encoded(binding).decode()
            + OWNER_STATEMENT
            + "\nType exactly:\n"
            + phrase
            + "\n> ",
            secret=False,
            deadline_ns=start_ns + 120_000_000_000,
        )
        accepted, end_ns = datetime.now(UTC), time.monotonic_ns()
        require(
            response == phrase
            and 0 <= end_ns - start_ns < 120_000_000_000
            and 0 <= (accepted - started).total_seconds() < 120
            and abs((accepted - started).total_seconds() - (end_ns - start_ns) / 1e9) <= 0.25,
            "bootstrap_owner_not_confirmed",
        )
        # Close before publication; failure leaves the release absent.
        terminal.close()
        terminal = None
        require(
            installation_binding("accept-deployment.py") == binding,
            "bootstrap_owner_installation_changed",
        )
        receipt = {
            "schema_version": 1,
            "kind": ACCEPTANCE_KIND,
            "uid": os.getuid(),
            "binding": binding,
            "statement": OWNER_STATEMENT,
            "started_at": started.isoformat(),
            "accepted_at": accepted.isoformat(),
            "nonce": nonce,
            "tty_response": response,
            "interaction": "LOCAL_CONTROLLING_TTY_OWNER_CUSTODY",
        }
        raw = encoded(receipt)
        release = {
            "schema_version": 2,
            "policy": POLICY,
            "uid": os.getuid(),
            "decision": ACCEPTANCE_KIND,
            "owner_acceptance_sha256": sha(raw),
            "image_manifest_sha256": binding["image_manifest_sha256"],
            "artifact_sha256": binding["artifact_sha256"],
        }
        write_once("owner-acceptance.json", raw)
        validate_owner_acceptance(release, binding)
        write_once("accepted-release.json", encoded(release))
        print('{"status":"OWNER_DEPLOYMENT_ACCEPTED","runtime_activation":false}')
        return 0
    except (Exception, KeyboardInterrupt):
        print('{"status":"BLOCKED","reason":"owner_deployment_acceptance_not_completed"}')
        return 1
    finally:
        if terminal is not None:
            try:
                terminal.close()
            except Exception:
                pass  # The release was not published; preserve the original failure.


def main() -> int:
    try:
        binding = installation_binding("bootstrap.py")
        release = record("accepted-release.json", RELEASE_FIELDS, version=2)
        acceptance = validate_owner_acceptance(release, binding)
        attempt = record("attempt.json", ATTEMPT_FIELDS)
        require(attempt["revoked"] is False, "bootstrap_revoked")
        evidence, preflight = INSTALL / "evidence", INSTALL / "private/preflight.json"
        private_inputs(evidence, preflight)
        os.environ.clear()
        os.environ.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", LC_ALL="C", TZ="UTC")
        sys.path[:0] = [str(IMAGE / "artifact/src"), str(IMAGE / "dependencies")]
        from alphaforge.ibkr import account_positions_gate as gate

        issuer = gate._ReviewedIssuer(release["owner_acceptance_sha256"], str(evidence))
        deployment = gate._AcceptedDeployment(
            attempt["deployment_id"],
            f"owner-uid:{acceptance['uid']}",
            issuer.digest(),
            str(IMAGE / "artifact"),
            release["artifact_sha256"],
            attempt["claims_sha256"],
            attempt["attempt_id"],
            datetime.fromisoformat(attempt["not_before"]),
            datetime.fromisoformat(attempt["expires_at"]),
            policy=POLICY,
        )
        deployment.content()
        require(
            deployment.accepted_at <= datetime.now(UTC) < deployment.expires_at, "bootstrap_expired"
        )
        require(gate._artifact_digest() == deployment.artifact_sha256, "bootstrap_artifact")
        require(gate.POLICY == POLICY, "bootstrap_gate_policy")
        claims = gate._parse_claims(gate.read_preflight(preflight))
        require(gate._claims_identity(claims) == deployment.claims_sha256, "bootstrap_claims")
        # The gate performs fresh ps/lsof checks. No sandbox, PF, sudo or claimed
        # OS-wide exclusivity. Owner custody is explicit, not reviewer authentication.
        require(datetime.now(UTC) < deployment.expires_at, "bootstrap_expired")

        def revoke(_signal: int, _frame: object) -> None:
            # Local process delivery, not editing a document. An already-entered
            # syscall cannot be recalled; subsequent authorization must reject.
            with gate._DEPLOYMENT_LOCK:
                if gate._ACCEPTED_DEPLOYMENT is deployment:
                    gate._ACCEPTED_DEPLOYMENT = replace(deployment, revoked=True)
            raise KeyboardInterrupt

        previous = signal.signal(signal.SIGTERM, revoke)
        try:
            with gate._DEPLOYMENT_LOCK:
                require(
                    gate._APPROVED_ISSUER is None and gate._ACCEPTED_DEPLOYMENT is None,
                    "bootstrap_reinstall",
                )
                gate._APPROVED_ISSUER, gate._ACCEPTED_DEPLOYMENT = issuer, deployment
            return gate.main(
                [
                    "--preflight",
                    str(preflight),
                    "--sdk-source",
                    str(IMAGE / "sdk"),
                    "--evidence-dir",
                    str(evidence),
                ]
            )
        finally:
            with gate._DEPLOYMENT_LOCK:
                if gate._APPROVED_ISSUER is issuer:
                    gate._APPROVED_ISSUER = gate._ACCEPTED_DEPLOYMENT = None
            signal.signal(signal.SIGTERM, previous)
    except (Exception, KeyboardInterrupt):
        print('{"status":"BLOCKED","reason":"accepted_bootstrap_unavailable_or_failed"}')
        return 1


if __name__ == "__main__":
    raise SystemExit(
        accept_main() if Path(__file__) == INSTALL / "accept-deployment.py" else main()
    )
