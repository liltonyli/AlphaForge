"""Fixed-location R1 bootstrap candidate; no installation or acceptance is supplied.

Install ONLY after independent acceptance of this versioned single-user policy.
The trusted owner authenticates the review and fixes the exact read-only image.
A local review hash is correspondence, NOT proof that independent review occurred.
No arguments, environment enable switch, arbitrary command or fallback exists.
"""

import hashlib
import json
import os
import pwd
import signal
import stat
import sys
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
    "reviewer",
    "decision",
    "review_sha256",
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


def record(filename: str, expected: set[str]) -> dict:
    value = json.loads(read_protected(INSTALL / filename, 16384), object_pairs_hook=pairs)
    require(type(value) is dict and set(value) == expected, "bootstrap_record_fields")
    require(
        type(value["schema_version"]) is int
        and value["schema_version"] == 1
        and value["policy"] == POLICY,
        "bootstrap_policy",
    )
    return value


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
        release = record("accepted-release.json", RELEASE_FIELDS)
        attempt = record("attempt.json", ATTEMPT_FIELDS)
        require(type(release["uid"]) is int and release["uid"] == os.getuid(), "bootstrap_uid")
        require(
            release["decision"] == "ACCEPTED" and attempt["revoked"] is False,
            "bootstrap_not_accepted_or_revoked",
        )
        require(
            sha(read_protected(INSTALL / "review.txt", 1048576)) == release["review_sha256"],
            "bootstrap_review_binding",
        )
        manifest_bytes = read_protected(INSTALL / "image-manifest.json", 4194304)
        require(
            sha(manifest_bytes) == release["image_manifest_sha256"], "bootstrap_manifest_binding"
        )
        manifest = json.loads(manifest_bytes, object_pairs_hook=pairs)
        verify_image(manifest, IMAGE)
        require(
            sha(read_protected(INSTALL / "bootstrap.py", 65536))
            == manifest["artifact/tools/ibkr_account_positions_once.py"]["sha256"],
            "bootstrap_self_correspondence",
        )
        evidence, preflight = INSTALL / "evidence", INSTALL / "private/preflight.json"
        private_inputs(evidence, preflight)
        os.environ.clear()
        os.environ.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", LC_ALL="C", TZ="UTC")
        sys.path[:0] = [str(IMAGE / "artifact/src"), str(IMAGE / "dependencies")]
        from alphaforge.ibkr import account_positions_gate as gate

        issuer = gate._ReviewedIssuer(release["review_sha256"], str(evidence))
        deployment = gate._AcceptedDeployment(
            attempt["deployment_id"],
            release["reviewer"],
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
        # OS-wide exclusivity. The trusted operator authenticates review custody.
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
    raise SystemExit(main())
