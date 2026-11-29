"""Isolated Git fixtures for the protected-source guard. All file contents are synthetic."""

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

from dashboard.scripts import check_protected as guard


def git(repo: Path, *args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-C", repo, *args], input=data, stdout=subprocess.PIPE, check=True
    ).stdout


@pytest.fixture
def synthetic_repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Synthetic Test")
    git(tmp_path, "config", "user.email", "synthetic@example.invalid")
    git(tmp_path, "config", "commit.gpgsign", "false")
    for name in (
        "src/core.py",
        "src/nested/sample.py",
        "tools/check.py",
        "uv.lock",
        "pyproject.toml",
        guard.BEFORE,
        guard.AFTER,
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# Synthetic fixture: {name}\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "Synthetic historical base")
    (tmp_path / "tools/new_main.py").write_text("# Synthetic main addition\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "Synthetic main")
    git(tmp_path, "tag", "synthetic-main")
    return tmp_path


def verify(repo: Path) -> None:
    guard.check_repository(repo)
    guard.validate_integration(repo, guard.git_inventory(repo, "synthetic-main"))


def test_matching_baseline(synthetic_repo: Path) -> None:
    verify(synthetic_repo)


@pytest.mark.parametrize(
    ("original", "new_name", "missing"),
    [
        ("pyproject.toml", "PYPROJECT.TOML", "pyproject.toml"),
        ("uv.lock", "UV.LOCK", "uv.lock"),
        ("src", "SRC", "src/core.py"),
        ("tools", "TOOLS", "tools/check.py"),
        ("src/nested", "Nested", "src/nested/sample.py"),
        ("src/core.py", "Core.py", "src/core.py"),
        ("src/core.py", "core.PY", "src/core.py"),
        ("dashboard", "Dashboard", guard.BEFORE),
        ("dashboard/docs", "Docs", guard.BEFORE),
        (guard.BEFORE, "PROTECTED-before.json", guard.BEFORE),
    ],
)
def test_reject_case_only_rename(
    synthetic_repo: Path, original: str, new_name: str, missing: str
) -> None:
    source = synthetic_repo / original
    source.rename(source.with_name(new_name))
    names = os.listdir(source.parent)
    assert new_name in names and source.name not in names
    with pytest.raises(ValueError, match="Worktree mismatch") as error:
        verify(synthetic_repo)
    assert missing in str(error.value)


@pytest.mark.parametrize("name", ["tools/unexpected.py", "src/nested/extra.py", "pyproject.toml"])
def test_reject_directory_at_file_path(synthetic_repo: Path, name: str) -> None:
    path = synthetic_repo / name
    path.unlink(missing_ok=True)
    path.mkdir()
    with pytest.raises(ValueError, match="Expected regular file") as error:
        verify(synthetic_repo)
    assert name in str(error.value)


def test_reject_fifo(synthetic_repo: Path) -> None:
    os.mkfifo(synthetic_repo / "tools/unexpected.py")
    with pytest.raises(ValueError, match="Expected regular file: tools/unexpected.py"):
        verify(synthetic_repo)


@pytest.mark.parametrize("name", ["src", "src/nested", "dashboard/docs"])
def test_reject_directory_symlink(synthetic_repo: Path, name: str) -> None:
    path = synthetic_repo / name
    target = synthetic_repo / "unprotected-directory"
    path.rename(target)
    path.symlink_to(target, target_is_directory=True)
    with pytest.raises(OSError):
        verify(synthetic_repo)


@pytest.mark.parametrize("change", ["modify", "add", "delete", "lock", "new_main"])
def test_reject_protected_delta(synthetic_repo: Path, change: str) -> None:
    if change == "delete":
        (synthetic_repo / "src/core.py").unlink()
    else:
        name = {
            "modify": "src/core.py",
            "add": "tools/new.py",
            "lock": "uv.lock",
            "new_main": "tools/new_main.py",
        }[change]
        (synthetic_repo / name).write_text("# Synthetic replacement\n")
    with pytest.raises(ValueError, match="Worktree mismatch"):
        verify(synthetic_repo)


def test_dashboard_is_outside_protected_scope(synthetic_repo: Path) -> None:
    (synthetic_repo / "dashboard/display.py").write_text("# Synthetic display fixture\n")
    (synthetic_repo / "dashboard/docs/unrelated.py").mkdir()
    verify(synthetic_repo)


def test_reject_staged_only_addition(synthetic_repo: Path) -> None:
    path = synthetic_repo / "tools/staged.py"
    path.write_text("# Synthetic staged fixture\n")
    git(synthetic_repo, "add", "tools/staged.py")
    path.unlink()
    with pytest.raises(ValueError, match="Index mismatch.*tools/staged.py"):
        verify(synthetic_repo)


@pytest.mark.parametrize("layer", ["HEAD", "Index", "Worktree"])
def test_reject_single_layer_replacement(synthetic_repo: Path, layer: str) -> None:
    path = synthetic_repo / "tools/new_main.py"
    original = path.read_bytes()
    path.write_text("# Synthetic revision\n")
    if layer != "Worktree":
        git(synthetic_repo, "add", "tools/new_main.py")
        if layer == "HEAD":
            git(synthetic_repo, "commit", "-qm", "Synthetic revision")
            git(
                synthetic_repo,
                "restore",
                "--source=synthetic-main",
                "--staged",
                "--worktree",
                "--",
                "tools/new_main.py",
            )
        else:
            path.write_bytes(original)
    assert bool(git(synthetic_repo, "diff", "--name-only", "synthetic-main", "HEAD")) == (
        layer == "HEAD"
    )
    assert bool(git(synthetic_repo, "diff", "--name-only", "--cached", "synthetic-main")) == (
        layer == "Index"
    )
    assert (path.read_bytes() != original) == (layer == "Worktree")
    with pytest.raises(ValueError, match=rf"{layer} mismatch.*tools/new_main.py"):
        verify(synthetic_repo)


def test_reject_mode_change(synthetic_repo: Path) -> None:
    git(synthetic_repo, "config", "core.filemode", "false")
    (synthetic_repo / "src/core.py").chmod(0o755)
    with pytest.raises(ValueError, match="Worktree mismatch.*src/core.py"):
        verify(synthetic_repo)


@pytest.mark.parametrize("staged", [False, True])
def test_reject_same_content_symlink(synthetic_repo: Path, staged: bool) -> None:
    path = synthetic_repo / "src/core.py"
    target = synthetic_repo / "synthetic.txt"
    path.rename(target)
    path.symlink_to(target)
    if staged:
        git(synthetic_repo, "add", "src/core.py")
        path.unlink()
        path.write_bytes(target.read_bytes())
        with pytest.raises(ValueError, match="Invalid protected file type"):
            verify(synthetic_repo)
    else:
        with pytest.raises(ValueError, match="Expected regular file: src/core.py"):
            verify(synthetic_repo)


@pytest.mark.parametrize("name", [guard.BEFORE, guard.AFTER])
def test_reject_tampered_historical_manifest(synthetic_repo: Path, name: str) -> None:
    (synthetic_repo / name).write_text('{"file_count": 161, "file_count": 147}\n')
    with pytest.raises(ValueError, match=rf"Worktree mismatch.*{name}"):
        verify(synthetic_repo)


@pytest.mark.parametrize("commit", [guard.TARGET_MAIN, guard.ORIGINAL_BASE])
def test_missing_pinned_object_fails_closed(synthetic_repo: Path, commit: str) -> None:
    with pytest.raises(subprocess.CalledProcessError):
        guard.git_inventory(synthetic_repo, commit)


def test_reject_replace_ref_and_read_original_object(synthetic_repo: Path) -> None:
    # A replacement is present in this disposable repo only.
    git(synthetic_repo, "replace", "synthetic-main", "synthetic-main^")
    assert "tools/new_main.py" in guard.git_inventory(synthetic_repo, "synthetic-main")
    with pytest.raises(ValueError, match="replacement refs"):
        verify(synthetic_repo)


def test_reject_unresolved_index(synthetic_repo: Path) -> None:
    oid = git(synthetic_repo, "rev-parse", "HEAD:src/core.py").strip()
    git(synthetic_repo, "update-index", "--force-remove", "src/core.py")
    git(
        synthetic_repo, "update-index", "--index-info", data=b"100644 " + oid + b" 2\tsrc/core.py\n"
    )
    with pytest.raises(ValueError, match="Unresolved index entry"):
        verify(synthetic_repo)


def test_reject_alternate_index(synthetic_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_INDEX_FILE", str(synthetic_repo / "other-index"))
    with pytest.raises(ValueError, match="repository override"):
        verify(synthetic_repo)


def test_reject_intent_to_add_for_tracked_empty_blob(synthetic_repo: Path) -> None:
    path = synthetic_repo / "src/empty.py"
    path.touch()
    git(synthetic_repo, "add", "src/empty.py")
    git(synthetic_repo, "commit", "-qm", "Synthetic empty module")
    expected = guard.git_inventory(synthetic_repo, "HEAD")
    git(synthetic_repo, "rm", "--cached", "src/empty.py")
    git(synthetic_repo, "add", "--intent-to-add", "src/empty.py")
    with pytest.raises(ValueError, match="Index differs.*src/empty.py"):
        guard.validate_integration(synthetic_repo, expected)


def test_reject_incomplete_repository_operation(synthetic_repo: Path) -> None:
    (synthetic_repo / ".git/index.lock").touch()
    with pytest.raises(ValueError, match="Unfinished Git operation"):
        verify(synthetic_repo)


def test_sell_manifest_only_admits_reviewed_delta(synthetic_repo: Path, monkeypatch) -> None:
    import json

    baseline = guard.git_inventory(synthetic_repo, "synthetic-main")
    path = "src/new_sell.py"
    (synthetic_repo / path).write_text("# explicitly reviewed synthetic SELL file\n")
    git(synthetic_repo, "add", path)
    added = guard.git_inventory(synthetic_repo, None)[path]
    current = guard.content_hashes(
        synthetic_repo, {p: v for p, v in (baseline | {path: added}).items() if guard.protected(p)}
    )
    manifest = json.dumps(
        {
            "base": guard.SELL_BASE,
            "base_source_sha256": guard.MAIN_DIGEST,
            "files": current,
            "source_sha256": guard.compact_digest(current),
            "delta": {path: {"before": None, "after": added}},
        }
    ).encode()
    inventory = synthetic_repo / guard.SELL_MANIFEST
    inventory.parent.mkdir(exist_ok=True)
    inventory.write_bytes(manifest)
    git(synthetic_repo, "add", guard.SELL_MANIFEST)
    git(synthetic_repo, "commit", "-qm", "Reviewed fictional delta")
    with pytest.raises(ValueError, match="Unreviewed SELL"):
        guard.sell_inventory(synthetic_repo, baseline)
    monkeypatch.setattr(guard, "SELL_MANIFEST_SHA256", hashlib.sha256(manifest).hexdigest())
    assert guard.sell_inventory(synthetic_repo, baseline)[path] == added
    (synthetic_repo / "src/core.py").write_text("# unreviewed change\n")
    with pytest.raises(ValueError, match="Worktree mismatch"):
        guard.sell_inventory(synthetic_repo, baseline)


def test_v11_requires_exact_source_digest_and_predecessor(tmp_path, monkeypatch):
    previous = {
        path: ("100644", "old")
        for path in (
            "src/alphaforge/ibkr/bootstrap.py",
            "src/alphaforge/ibkr/paper_buy_runtime.py",
            "src/alphaforge/ibkr/paper_sell.py",
            "src/alphaforge/ibkr/paper_sell_runtime.py",
            "tools/ibkr_paper_sell_once.py",
        )
    }
    head = dict.fromkeys(previous, ("100644", "new"))
    monkeypatch.setattr(guard, "git_inventory", lambda root, revision: head)
    monkeypatch.setattr(
        guard, "validate_integration", lambda root, expected: {"file": "unreviewed"}
    )
    with pytest.raises(ValueError, match="source digest"):
        guard.sell_v11_inventory(tmp_path, previous)
    head[next(iter(previous))] = ("100755", "new")
    with pytest.raises(ValueError, match="file mode"):
        guard.sell_v11_inventory(tmp_path, previous)
    head["src/unreviewed.py"] = ("100644", "new")
    with pytest.raises(ValueError, match="inventory delta"):
        guard.sell_v11_inventory(tmp_path, previous)


def test_operational_checkpoint_rejects_changed_digest(synthetic_repo, monkeypatch):
    previous = guard.git_inventory(synthetic_repo, "HEAD")
    for name in (
        "src/alphaforge/ibkr/paper_buy_runtime.py",
        "src/alphaforge/ibkr/paper_sell.py",
        "src/alphaforge/ibkr/paper_sell_runtime.py",
        "src/alphaforge/ibkr/paper_execution.py",
        "src/alphaforge/ibkr/paper_execution_register.py",
        "src/alphaforge/ibkr/paper_operational.py",
        "src/alphaforge/ibkr/paper_operational_history.py",
        "src/alphaforge/ibkr/wire_transport.py",
        "tools/ibkr_paper_operational.py",
        "tools/verify_ibkr_supervised_lifecycle.py",
    ):
        path = synthetic_repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# Synthetic checkpoint: {name}\n")
    git(synthetic_repo, "add", ".")
    git(synthetic_repo, "commit", "-qm", "Synthetic operational checkpoint")
    monkeypatch.setattr(
        guard, "OBSERVER_BASE", git(synthetic_repo, "rev-parse", "HEAD").decode().strip()
    )
    (synthetic_repo / "tools/later.py").touch()
    git(synthetic_repo, "add", ".")
    git(synthetic_repo, "commit", "-qm", "Synthetic later addition")
    with pytest.raises(ValueError, match="Unreviewed operational Paper source digest"):
        guard.operational_inventory(synthetic_repo, previous)


@pytest.fixture
def observer_repo(synthetic_repo, monkeypatch):
    previous = guard.git_inventory(synthetic_repo, "HEAD")
    pins = {}
    for name in guard.OBSERVER_FILES:
        path = synthetic_repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = f"# Synthetic observer fixture: {name}\n".encode()
        path.write_bytes(data)
        pins[name] = ("100644", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(guard, "OBSERVER_FILES", pins)
    git(synthetic_repo, "add", ".")
    git(synthetic_repo, "commit", "-qm", "Synthetic reviewed observer")
    return synthetic_repo, previous


@pytest.mark.parametrize("name", guard.OBSERVER_FILES)
@pytest.mark.parametrize("change", ["content", "mode", "delete"])
def test_observer_rejects_committed_delta(observer_repo, name, change):
    repo, previous = observer_repo
    path = repo / name
    if change == "content":
        path.write_text("# Synthetic replacement\n")
    elif change == "mode":
        path.chmod(0o755)
        git(repo, "update-index", "--chmod=+x", name)
    else:
        path.unlink()
    git(repo, "add", "-u")
    git(repo, "commit", "-qm", "Synthetic unreviewed observer change")
    with pytest.raises(ValueError, match="Observer mismatch|Unreviewed observer inventory delta"):
        guard.observer_inventory(repo, previous)


@pytest.mark.parametrize(
    ("name", "error"),
    [
        ("tools/unexpected.py", "Unreviewed observer inventory delta"),
        ("src/core.py", "HEAD mismatch"),
        (guard.BEFORE, "HEAD mismatch"),
    ],
)
def test_observer_rejects_changes_outside_reviewed_additions(observer_repo, name, error):
    repo, previous = observer_repo
    (repo / name).write_text("# Synthetic unreviewed change\n")
    git(repo, "add", name)
    git(repo, "commit", "-qm", "Synthetic unrelated change")
    with pytest.raises(ValueError, match=error):
        guard.observer_inventory(repo, previous)


@pytest.mark.parametrize("layer", ["Index", "Worktree"])
def test_observer_checks_uncommitted_layers(observer_repo, layer):
    repo, previous = observer_repo
    name = "tools/ibkr_active_orders_once.py"
    path = repo / name
    original = path.read_bytes()
    path.write_text("# Synthetic revision\n")
    if layer == "Index":
        git(repo, "add", name)
        path.write_bytes(original)
    with pytest.raises(ValueError, match=rf"{layer} mismatch.*{name}"):
        guard.observer_inventory(repo, previous)


def test_revision_requires_declared_additions_and_exact_pins(observer_repo):
    repo, previous = observer_repo
    additions = frozenset(guard.OBSERVER_FILES)
    with pytest.raises(ValueError, match="Unreviewed protected revision delta"):
        guard.revision_inventory(repo, previous, guard.OBSERVER_FILES)
    head = guard.revision_inventory(repo, previous, guard.OBSERVER_FILES, additions=additions)
    assert head == guard.git_inventory(repo, "HEAD")
    with pytest.raises(ValueError, match="Unreviewed protected revision delta"):
        guard.revision_inventory(repo, head, guard.OBSERVER_FILES, additions=additions)
    with pytest.raises(ValueError, match="Revision mismatch"):
        guard.revision_inventory(repo, previous, guard.REFUSAL_FILES, additions=additions)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "final_reader",
        "historical_pin",
        "head_content",
        "head_mode",
        "historical_evidence",
        "extra",
        "index",
        "worktree",
    ],
)
def test_revision_inventory_preserves_reviewed_predecessor(observer_repo, monkeypatch, fault):
    repo, operational = observer_repo
    checkpoint = git(repo, "rev-parse", "HEAD").decode().strip()
    pins = {}
    for name in guard.OBSERVER_FILES:
        data = f"# Reviewed synthetic diagnostics: {name}\n".encode()
        (repo / name).write_bytes(data)
        pins[name] = ("100644", hashlib.sha256(data).hexdigest())
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "Synthetic refusal diagnostics")
    if fault == "historical_pin":
        monkeypatch.setattr(guard, "OBSERVER_FILES", pins)
        with pytest.raises(ValueError, match="Observer mismatch"):
            guard.observer_inventory(repo, operational, historical_commit=checkpoint)
        return
    previous = guard.observer_inventory(repo, operational, historical_commit=checkpoint)
    if fault in {"none", "final_reader"}:
        reviewed = guard.git_inventory(repo, "HEAD")
        revision = git(repo, "rev-parse", "HEAD").decode().strip()
        assert guard.revision_inventory(repo, previous, pins) == reviewed
        observer = "src/alphaforge/ibkr/active_order_observer.py"
        cleanup = b"# Synthetic cleanup revision\n"
        (repo / observer).write_bytes(cleanup)
        git(repo, "commit", "-qam", "Synthetic later HEAD")
        assert (
            guard.revision_inventory(repo, previous, pins, historical_commit=revision) == reviewed
        )
        with pytest.raises(ValueError, match="Revision mismatch"):
            guard.revision_inventory(
                repo, previous, guard.OBSERVER_FILES, historical_commit=revision
            )
        layer = guard.FINAL_READER_FILES if fault == "final_reader" else guard.CLEANUP_FILES
        cleanup_pins = layer.copy()
        cleanup_pins[observer] = (cleanup_pins[observer][0], hashlib.sha256(cleanup).hexdigest())
        assert guard.revision_inventory(repo, reviewed, cleanup_pins) == guard.git_inventory(
            repo, "HEAD"
        )
        (repo / "tools/ibkr_active_orders_once.py").write_text("# Unreviewed launcher revision\n")
        git(repo, "commit", "-qam", "Synthetic out-of-scope change")
        with pytest.raises(ValueError, match="Unreviewed protected revision delta"):
            guard.revision_inventory(repo, reviewed, cleanup_pins)
        return
    name = next(iter(pins))
    path = repo / name
    if fault == "head_mode":
        path.chmod(0o755)
        git(repo, "update-index", "--chmod=+x", name)
    elif fault == "historical_evidence":
        (repo / guard.BEFORE).write_text("changed")
    elif fault == "extra":
        (repo / "tools/extra.py").touch()
    else:
        path.write_bytes(b"changed")
    if fault != "worktree":
        git(repo, "add", ".")
        if fault == "index":
            git(repo, "restore", "--source=HEAD", "--worktree", name)
        else:
            git(repo, "commit", "-qm", "Unreviewed synthetic change")
    with pytest.raises(ValueError, match="mismatch|Unreviewed protected revision"):
        guard.revision_inventory(repo, previous, pins)
