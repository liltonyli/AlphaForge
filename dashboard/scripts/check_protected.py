"""Validate historical audit evidence and the exact pinned main integration target.

Read Git blobs directly; never import or execute protected financial-core code.
"""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL_BASE = "025cbb534304ad25c1a4bd7c25b5a8b7da356d65"
AUDITED_HEAD = "27174ead11d94f105dab83f016a1b0970ef54c40"
TARGET_MAIN = "f49f53b8baff704a7cba732a1c14200580175ed7"


def protected(path: str) -> bool:
    return (path.startswith(("src/", "tools/")) and path.endswith(".py")) or path in {
        "uv.lock",
        "pyproject.toml",
    }


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(root), *args])


def git_inventory(root: Path, commit: str) -> dict[str, str]:
    paths = git(root, "ls-tree", "-rz", "--name-only", commit).decode().split("\0")
    return {
        path: hashlib.sha256(git(root, "show", f"{commit}:{path}")).hexdigest()
        for path in sorted(paths)
        if protected(path)
    }


def working_inventory(root: Path) -> dict[str, str]:
    paths = [*root.glob("src/**/*.py"), *root.glob("tools/**/*.py")]
    paths += [root / name for name in ("uv.lock", "pyproject.toml") if (root / name).exists()]
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(paths)
    }


def compare(expected: dict[str, str], actual: dict[str, str]) -> None:
    added = sorted(actual.keys() - expected.keys())
    deleted = sorted(expected.keys() - actual.keys())
    modified = sorted(
        path for path in expected.keys() & actual.keys() if expected[path] != actual[path]
    )
    if added or deleted or modified:
        raise ValueError(
            f"Protected mismatch: added={added}, deleted={deleted}, modified={modified}"
        )


def validate_history() -> None:
    before = json.loads((ROOT / "dashboard/docs/protected-before.json").read_text())
    after = json.loads((ROOT / "dashboard/docs/protected-after.json").read_text())
    if before["baseline"] != ORIGINAL_BASE or before["file_count"] != 147:
        raise ValueError("Historical baseline identity changed")
    inventory = git_inventory(ROOT, ORIGINAL_BASE)
    compare(inventory, git_inventory(ROOT, AUDITED_HEAD))
    compare(inventory, before["inventory"])
    for evidence in (before, after):
        compact = hashlib.sha256(
            json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        spaced = hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()
        if (
            evidence["file_count"] != len(inventory)
            or evidence["buy_probe_sha256"] != compact
            or evidence["account_artifact_sha256"] != spaced
        ):
            raise ValueError("Historical audit digest changed")
    print(f"PASS: historical {len(inventory)} files; {ORIGINAL_BASE} -> {AUDITED_HEAD}.")


def validate_integration(root: Path, target: str) -> int:
    expected = git_inventory(root, target)
    compare(expected, working_inventory(root))
    # Inspect every Git delta, including staged-only additions and file mode changes.
    for flags in ((), ("--cached",)):
        changed = git(root, "diff", *flags, "--name-only", "-z", target).decode().split("\0")
        if any(protected(path) for path in changed):
            raise ValueError("Protected Git tree/index differs from pinned main")
    return len(expected)


def main() -> None:
    validate_history()
    count = validate_integration(ROOT, TARGET_MAIN)
    print(f"PASS: current integration {count} files exactly match main {TARGET_MAIN}.")
    print("Deployment authorization NOT assessed; no protected code executed.")


if __name__ == "__main__":
    main()
