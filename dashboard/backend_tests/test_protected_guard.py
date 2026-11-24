"""Synthetic Git repository regressions for integration inventory reconciliation."""

import subprocess
from pathlib import Path

import pytest

from dashboard.scripts.check_protected import (
    compare,
    git_inventory,
    validate_integration,
    working_inventory,
)


@pytest.fixture
def synthetic_repo(tmp_path: Path) -> Path:
    for path in ("src/core.py", "tools/check.py", "uv.lock", "pyproject.toml"):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# Explicitly synthetic fixture\n")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=Synthetic Test",
            "-c",
            "user.email=synthetic@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "Synthetic baseline",
        ],
        check=True,
    )
    return tmp_path


def test_matching_baseline(synthetic_repo: Path) -> None:
    compare(git_inventory(synthetic_repo, "HEAD"), working_inventory(synthetic_repo))


@pytest.mark.parametrize("change", ["modify", "add", "delete", "lock"])
def test_reject_protected_delta(synthetic_repo: Path, change: str) -> None:
    expected = git_inventory(synthetic_repo, "HEAD")
    if change == "delete":
        (synthetic_repo / "src/core.py").unlink()
    else:
        path = {"modify": "src/core.py", "add": "tools/new.py", "lock": "uv.lock"}[change]
        (synthetic_repo / path).write_text("# Synthetic unauthorized delta\n")
    with pytest.raises(ValueError, match="Protected mismatch"):
        compare(expected, working_inventory(synthetic_repo))


def test_dashboard_is_outside_protected_scope(synthetic_repo: Path) -> None:
    (synthetic_repo / "dashboard").mkdir()
    (synthetic_repo / "dashboard/display.py").write_text("# Synthetic display fixture\n")
    compare(git_inventory(synthetic_repo, "HEAD"), working_inventory(synthetic_repo))


def test_reject_staged_only_addition(synthetic_repo: Path) -> None:
    path = synthetic_repo / "tools/staged.py"
    path.write_text("# Synthetic staged fixture\n")
    subprocess.run(["git", "-C", str(synthetic_repo), "add", "tools/staged.py"], check=True)
    path.unlink()
    with pytest.raises(ValueError, match="Git tree/index"):
        validate_integration(synthetic_repo, "HEAD")


def test_reject_mode_change(synthetic_repo: Path) -> None:
    (synthetic_repo / "src/core.py").chmod(0o755)
    with pytest.raises(ValueError, match="Git tree/index"):
        validate_integration(synthetic_repo, "HEAD")
