"""Fixed-location R1 bootstrap candidate; no installation or acceptance is supplied.

Install ONLY after independent acceptance of this code, image and host policy.
The root-controlled installation is the external trust anchor, not a JSON hash.
No arguments, environment enable switch, arbitrary command or fallback exists.
"""

import ctypes
import hashlib
import json
import os
import signal
import stat
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic_ns

INSTALL = Path("/Library/AlphaForge/R1")
IMAGE = INSTALL / "image"
RECORD_FIELDS = {
    "schema_version",
    "uid",
    "reviewer",
    "deployment_id",
    "attempt_id",
    "accepted_at",
    "expires_at",
    "review_sha256",
    "image_manifest_sha256",
    "artifact_sha256",
    "claims_sha256",
    "ingress_rules_sha256",
    "localhost_evidence_sha256",
    "entrypoint_acceptance_sha256",
    "preflight",
    "evidence_root",
    "revoked",
}


def require(value: object, code: str) -> None:
    if not value:
        raise ValueError(code)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def protected(path: Path, *, directory: bool = False) -> None:
    """Root-owned canonical installation, including its replacement-controlling parents."""
    require(path.is_absolute() and path == path.resolve(strict=True), "bootstrap_path")
    for current in (path, *path.parents):
        info = current.lstat()
        require(
            info.st_uid == 0 and not info.st_mode & 0o022 and not stat.S_ISLNK(info.st_mode),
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


def profile(evidence: Path, preflight: Path, uid: int) -> str:
    """Fixed operations; no shell/Python re-exec can inherit this process's exception.

    This confines the accepted process and descendants, not unrelated host processes.
    Independent host entrypoint/other-client enforcement is a separate prerequisite.
    """
    for path in (evidence, preflight):
        require(path == path.resolve(strict=True), "bootstrap_private_path")
    for directory in (evidence, preflight.parent):
        info = directory.stat()
        require(
            stat.S_ISDIR(info.st_mode)
            and info.st_uid == uid
            and stat.S_IMODE(info.st_mode) == 0o700
            and not any((p / ".git").exists() for p in (directory, *directory.parents)),
            "bootstrap_private_directory",
        )
    info = preflight.stat()
    require(
        stat.S_ISREG(info.st_mode)
        and info.st_uid == uid
        and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_nlink == 1
        and not preflight.is_relative_to(evidence),
        "bootstrap_preflight_file",
    )
    return f"""(version 1)
(allow default)
(deny network-inbound)
(deny network-bind)
(deny network-outbound (require-not (remote tcp "localhost:7497")))
(deny process-exec (require-all
 (require-not (literal "/bin/ps"))
 (require-not (literal "/usr/sbin/lsof"))
 (require-not (literal "/usr/bin/sudo"))
 (require-not (literal "/sbin/pfctl"))))
(deny file-read-data
 (require-all (subpath "/Users")
  (require-not (subpath {json.dumps(str(evidence))}))
  (require-not (literal {json.dumps(str(preflight))})))
 (subpath "/private/var/folders"))
(deny file-write* (require-all
 (require-not (subpath {json.dumps(str(evidence))}))
 (require-not (subpath "/private/tmp/alphaforge-ibkr-runtime-{uid}"))
 (require-not (regex #"^/private/tmp/alphaforge-approved-sdk-[a-z0-9_]+(/|$)"))
 (require-not (literal "/dev/tty"))
 (require-not (literal "/dev/null"))))
"""


def confine(policy: str) -> None:
    """Fail closed on unsupported/deprecated Seatbelt interface or nested sandbox.

    Custom-profile sandbox_init is platform-specific and requires independent host
    acceptance. A successful call is not evidence of machine-wide client exclusion.
    """
    library = ctypes.CDLL("/usr/lib/libsandbox.1.dylib")
    library.sandbox_init.argtypes = [
        ctypes.c_char_p,
        ctypes.c_uint64,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    library.sandbox_init.restype = ctypes.c_int
    library.sandbox_free_error.argtypes = [ctypes.c_void_p]
    error = ctypes.c_void_p()
    result = library.sandbox_init(policy.encode(), 0, ctypes.byref(error))
    if error.value:
        library.sandbox_free_error(error)
    require(result == 0, "bootstrap_confinement_failed")


def main() -> int:
    try:
        require(len(sys.argv) == 1 and sys.platform == "darwin", "bootstrap_invocation")
        require(
            sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,
            "bootstrap_python_flags",
        )
        require(sys.version_info[:3] == (3, 12, 16), "bootstrap_python_version")
        require(os.getuid() == os.geteuid() != 0, "bootstrap_run_as_tws_owner")
        require(Path(__file__) == INSTALL / "bootstrap.py", "bootstrap_entrypoint")
        protected(INSTALL / "bootstrap.py")
        protected(IMAGE, directory=True)
        require(os.statvfs(IMAGE).f_flag & os.ST_RDONLY, "bootstrap_readonly_mount")
        require(
            Path(sys.executable).resolve() == IMAGE / "python/bin/python3.12",
            "bootstrap_interpreter",
        )
        record = json.loads(
            read_protected(INSTALL / "installation.json", 16384), object_pairs_hook=pairs
        )
        require(type(record) is dict and set(record) == RECORD_FIELDS, "bootstrap_record_fields")
        require(type(record["uid"]) is int and record["uid"] == os.getuid(), "bootstrap_uid")
        require(record["schema_version"] == 1 and record["revoked"] is False, "bootstrap_record")
        for filename, key in (
            ("review.txt", "review_sha256"),
            ("entrypoint-acceptance.txt", "entrypoint_acceptance_sha256"),
            ("localhost-evidence.bin", "localhost_evidence_sha256"),
        ):
            require(
                sha(read_protected(INSTALL / filename, 1048576)) == record[key],
                "bootstrap_review_binding",
            )
        manifest_bytes = read_protected(INSTALL / "image-manifest.json", 4194304)
        require(
            sha(manifest_bytes) == record["image_manifest_sha256"], "bootstrap_manifest_binding"
        )
        manifest = json.loads(manifest_bytes, object_pairs_hook=pairs)
        verify_image(manifest, IMAGE)
        require(
            sha(read_protected(INSTALL / "bootstrap.py", 65536))
            == manifest["artifact/tools/ibkr_bootstrap_once.py"]["sha256"],
            "bootstrap_self_correspondence",
        )
        evidence, preflight = Path(record["evidence_root"]), Path(record["preflight"])
        os.environ.clear()
        os.environ.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", LC_ALL="C", TZ="UTC")
        confine(profile(evidence, preflight, os.getuid()))
        sys.path[:0] = [str(IMAGE / "artifact/src"), str(IMAGE / "dependencies")]
        from alphaforge.ibkr import config_readback_gate as gate

        issuer = gate._ReviewedIssuer(record["review_sha256"], str(evidence))
        deployment = gate._AcceptedDeployment(
            record["deployment_id"],
            record["reviewer"],
            issuer.digest(),
            str(IMAGE / "artifact"),
            record["artifact_sha256"],
            record["claims_sha256"],
            record["attempt_id"],
            datetime.fromisoformat(record["accepted_at"]),
            datetime.fromisoformat(record["expires_at"]),
            ingress_rules_sha256=record["ingress_rules_sha256"],
            localhost_evidence_sha256=record["localhost_evidence_sha256"],
        )
        deployment.content()
        require(
            deployment.accepted_at <= datetime.now(UTC) < deployment.expires_at, "bootstrap_expired"
        )
        require(gate._artifact_digest() == deployment.artifact_sha256, "bootstrap_artifact")
        # Prove host inspection is usable BEFORE installing either trust anchor.
        # This fails on the current Mac (setuid ps/sudo under Seatbelt); never
        # escape the sandbox or accept a saved pf.conf as a workaround.
        for value in (deployment.ingress_rules_sha256, deployment.localhost_evidence_sha256):
            gate._hash(value)
        claims = gate._parse_claims(gate.read_preflight(preflight))
        require(gate._claims_identity(claims) == deployment.claims_sha256, "bootstrap_claims")
        deadline = monotonic_ns() + 5_000_000_000
        gate._command(("/bin/ps", "-p", str(os.getpid()), "-o", "pid="), deadline)
        gate.verify_ingress(gate._command, deadline, deployment.ingress_rules_sha256)
        require(datetime.now(UTC) < deployment.expires_at, "bootstrap_expired")
        with gate._DEPLOYMENT_LOCK:
            require(
                gate._APPROVED_ISSUER is None and gate._ACCEPTED_DEPLOYMENT is None,
                "bootstrap_reinstall",
            )
            gate._APPROVED_ISSUER, gate._ACCEPTED_DEPLOYMENT = issuer, deployment

        def revoke(_signal: int, _frame: object) -> None:
            # Local process delivery, not editing a document. An already-entered
            # syscall cannot be recalled; subsequent authorization must reject.
            with gate._DEPLOYMENT_LOCK:
                if gate._ACCEPTED_DEPLOYMENT is deployment:
                    gate._ACCEPTED_DEPLOYMENT = replace(deployment, revoked=True)
            raise KeyboardInterrupt

        previous = signal.signal(signal.SIGTERM, revoke)
        try:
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
            signal.signal(signal.SIGTERM, previous)
            with gate._DEPLOYMENT_LOCK:
                gate._APPROVED_ISSUER = gate._ACCEPTED_DEPLOYMENT = None
    except (Exception, KeyboardInterrupt):
        print('{"status":"BLOCKED","reason":"accepted_bootstrap_unavailable_or_failed"}')
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
