"""Verify the fixed historical evidence and protected HEAD, index and worktree entries."""

import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL_BASE = "025cbb534304ad25c1a4bd7c25b5a8b7da356d65"
AUDITED_HEAD = "27174ead11d94f105dab83f016a1b0970ef54c40"
TARGET_MAIN = "f49f53b8baff704a7cba732a1c14200580175ed7"
MAIN_DIGEST = "a1cee8fde7df8953f2c49648033ff26444f273e3bb1e536532872b13cafb8b7b"
BEFORE = "dashboard/docs/protected-before.json"
AFTER = "dashboard/docs/protected-after.json"
ROOT_FILES = ("uv.lock", "pyproject.toml")
SELL_BASE = "c6d6304d322a08a78b0dcad82cfc59f1bf0c5ab6"
SELL_MANIFEST = "docs/IBKR_PAPER_SELL_SOURCE.json"
SELL_MANIFEST_SHA256 = "dfa77e98228ec4912d660c3c05987c74a52cf3d8d68292d18a9d7bc4ed4a9938"
SELL_V11_BASE = "39e64455af9b013f05e1e820e0dc2775022d9bdd"
SELL_V11_DIGEST = "588e91f26a00d18ae1c55f5813a72d519c0c52647c7239af89bf79464b7d86a5"
SELL_V12_BASE = "b0f2389499cc81060a76641310d3cec05d779671"
SELL_V12_DIGEST = "1f3d0704f578e9949658629e8e6db198224a4db13a405ae726692e75f64b6e62"
POSTFILL_BASE = "64adbb417ea04c7f3c4b0e450d4f9278308366b5"
POSTFILL_DIGEST = "5c4b9291c320b8c30d271fe17f51c3004c8e097c8b09e0afd0e0b361db80f1a3"
CALLBACK_BASE = "4d4c0d1aaf2181d6eef5eecf6200c31dbe248a4c"
CALLBACK_DIGEST = "4005b42a2e7c98178c66c399b1ed57bdc90e82b4d4908c479f41eae897e9fcba"
REUSABLE_BASE = "bd426810eb32540c80368fc09a4f0c817822c1aa"
REUSABLE_DIGEST = "6ad026b838f05fe9a2bdc4233fa9f7f3d66259c6427b3968c20ecc3d936cf985"
OPERATIONAL_BASE = "fa0aca7086e7108b94935412e561204fdc3ec1c6"
OPERATIONAL_DIGEST = "e54c0b229e8bff77239599196f35dd71467d8fbcc8d780423a11d83f5ffc0cd1"
OBSERVER_BASE = "c712224ccb2f5717526861909b44f45985585dff"
OBSERVER_FILES = {
    "src/alphaforge/ibkr/active_order_observer.py": (
        "100644",
        "9428cee81ca782ac271e8c8b60361c685c769c63d56eed912da36ffe10101a4b",
    ),
    "tools/ibkr_active_orders_once.py": (
        "100644",
        "59d3027ce25688a2ca917c2cf828421a881888fc226297209c62e3f0c5ab8485",
    ),
}
REFUSAL_BASE = "a78ee5347a722885457e0d7f07dcbecda7c4dbf2"
REFUSAL_FILES = {
    "src/alphaforge/ibkr/active_order_observer.py": (
        "100644",
        "4259083ce9d8963614952291f9f6ff7fb16653f59af40d047f14f0576eb278d0",
    ),
    "tools/ibkr_active_orders_once.py": (
        "100644",
        "41be99712fa6842c2403ed5209116a519ccb5bf955be9c7714f7bc705bbfe0c1",
    ),
}
CATEGORY_BASE = "e19849c3dba94f6646ffea4a80cedd09681aa7e8"
CATEGORY_FILES = {
    "src/alphaforge/ibkr/active_order_observer.py": (
        "100644",
        "4f0e3244ff9cf00a60545a54492947338a15c8ca7b0d42e61f63718a6341d46b",
    ),
    "tools/ibkr_active_orders_once.py": (
        "100644",
        "d890a2bd22fac12ac211832126d39fd58dde1be22a5d0bfe9f4883eadf03ce32",
    ),
}
CLEANUP_BASE = "5263a853ea2a9858612d08f8e6f65270fc6cfc10"
CLEANUP_FILES = {
    "src/alphaforge/ibkr/active_order_observer.py": (
        "100644",
        "9070cc2d04c98528a633b74fdeaa8ed1ad3efbe3b525215d1c494b1dc000f6da",
    ),
}
FINAL_READER_BASE = "c45ba83943b3c2aa67a63d0a4de86e54de3b6d86"
FINAL_READER_FILES = {
    "src/alphaforge/ibkr/active_order_observer.py": (
        "100644",
        "e3dec326d0e31797843ccba65d1339957dd68c53ab745e67eb6510a2e07baf01",
    ),
}
INGRESS_HANDOFF_BASE = "7be8fe26b33dbb26a1689d73692444025b939b33"
INGRESS_HANDOFF_FILES = {
    "src/alphaforge/ibkr/active_order_observer.py": (
        "100644",
        "001a111703e2296cd3cbf97a4f5cfda313c6ef50c3d23a09804dd4221ab0a4cf",
    ),
}
PAPER_READINESS_BASE = "224202fd7606c7b93396fdfafdc93fb69bc7d5c4"
PAPER_READINESS_FILES = {
    "src/alphaforge/ibkr/paper_execution.py": (
        "100644",
        "c487f5c178b65c966045251685cebc3cc80410a78390a3498d1791b9233b64cb",
    ),
    "src/alphaforge/ibkr/paper_execution_classic.py": (
        "100644",
        "9ba9370558b47f1c9507895d34c66dc999f788ef533e4225a1654eed227ea985",
    ),
    "src/alphaforge/ibkr/paper_operational.py": (
        "100644",
        "a0b2d8d6a53085a67b9540c67881027672323e227059491a05be6c07d0a3d206",
    ),
    "tools/ibkr_paper_operational.py": (
        "100644",
        "e19bcd3b1e4c3d8171cd85dc52a6dbc23cee20154fb93ee7663c876b7c083252",
    ),
}
RESEARCH_LINEAGE_BASE = "f87fb6c2da40782d9ee3a7b4fe2fdc7c4303fc0b"
RESEARCH_LINEAGE_FILES = {
    "src/alphaforge/data/storage.py": (
        "100644",
        "f6b31859f9f440b2c2b44f568ecd62f179ca0dd328c88354baaa961ce272f006",
    ),
}
PILOT_BASE = "f97eb462e5a2ef341d795f8a443305d043628d67"
PILOT_FILES = {
    "src/alphaforge/ibkr/paper_execution.py": (
        "100644",
        "cb89daca2dc1dd7e382bd2571d2cf00baf21f15910e942205b812c5db2158466",
    ),
    "src/alphaforge/ibkr/paper_execution_register.py": (
        "100644",
        "b01355f203540cc5fd4e16cf2078b3ef285b1cb82c09f9796bbbb1413e81fc23",
    ),
    "src/alphaforge/ibkr/paper_operational.py": (
        "100644",
        "b9fd989c49fd55c4f94ef724026129e8439c043015d15d75823bc106c47fe547",
    ),
    "src/alphaforge/ibkr/paper_pilot_evidence.py": (
        "100644",
        "df63ba40cdc7a4ba4929dad2f861c6dd87f91f889787b6c81ee12cb603e772a5",
    ),
    "tools/ibkr_paper_operational.py": (
        "100644",
        "ef25c316347084225b78bc9317de087bb91e65a8b1f4d00ed83a8644fb4b76ed",
    ),
    "tools/ibkr_paper_pilot_review.py": (
        "100644",
        "56a585a228f0403769cdd5c8e52b4808d2e4be7730f1a9b1456319432fe4d6ec",
    ),
}
OWNER_REVIEW_BASE = "8865721ac9741e64fb899685619446e87c3d1480"
OWNER_REVIEW_FILES = {
    "src/alphaforge/ibkr/activation_io.py": (
        "100644",
        "dfedb45c1ab456cfb2de60fe1fa85f30373cbd17fe9ffeb4572e149fdfb5522b",
    ),
    "src/alphaforge/ibkr/paper_execution.py": (
        "100644",
        "8f6bcb06b8c6e2058b11f90f6c3523111e204f4864e87bea3f8b4e3e3e0ee0e6",
    ),
    "src/alphaforge/ibkr/paper_execution_register.py": (
        "100644",
        "4cb0ed62661a92c4f7c8d3c7bc0726c298dc1aaba142689e5e03e69b799e5f84",
    ),
    "src/alphaforge/ibkr/paper_operational.py": (
        "100644",
        "e0150680609a626a7908461749ed7c7a22fca4f4b445c5e99e4ca1fa42f1d863",
    ),
    "src/alphaforge/ibkr/paper_pilot_evidence.py": (
        "100644",
        "91f71203f6992960f584da2e43aa2d8bf014e8dc0bee0cac05d3c123aebc516f",
    ),
    "tools/ibkr_paper_operational.py": (
        "100644",
        "ab2316eb4f641b7592c6acec2fea528dd634c04a55927445cee429fd3c70b544",
    ),
    "tools/ibkr_paper_pilot_review.py": (
        "100644",
        "44b7b4c11496237073afb540e89924f4679e5cdce9a44df37b5cbbf3cbb3672e",
    ),
}
SCOPED_INPUTS_BASE = "98d87815b17f222339e0df3458f9f6da8678470a"
SCOPED_INPUTS_FILES = {
    "src/alphaforge/ibkr/active_order_observer.py": (
        "100644",
        "51630b5e4f5f3ef0a673f94b0c19bce4efbf2f8d449804d3f146692e918eca3d",
    ),
    "src/alphaforge/ibkr/paper_cutoff_account.py": (
        "100644",
        "624e9c9be2cab0ce8319aa6d6d63ff1bb2a9d065e591c6b4f9d1827d0c41f60b",
    ),
    "tools/ibkr_active_orders_once.py": (
        "100644",
        "81035e77ecbd2d75d787ec91e6bf95f1a2f4e418e8542d9cf6bb3bc2278c6f45",
    ),
    "tools/ibkr_paper_pilot_review.py": (
        "100644",
        "50bc06459bcfd66648548b2d3eb1aa57adae3e44c53b9e6947a9603ee76f9714",
    ),
    "tools/verify_ibkr_account_updates.py": (
        "100644",
        "3c8d8571382608b52ce053e70c97399bbab9d394a28cabef20d2fa3dc7b4dda4",
    ),
}
SCOPED_OWNER_BASE = "17b39cbdde7e004d9597c6e67ad20b46105897c1"
SCOPED_OWNER_FILES = {
    "src/alphaforge/ibkr/paper_cutoff_activity.py": (
        "100644",
        "13d4952ae47acb315003780e9e84fb51a062dd3fd29e60de9f4c9b3ff64740fa",
    ),
    "src/alphaforge/ibkr/paper_cutoff_orders.py": (
        "100644",
        "55f603653c02f16e623b0e1409d705404254b76a8283b0bbfea2491a6c76b776",
    ),
    "src/alphaforge/ibkr/paper_cutoff_positions.py": (
        "100644",
        "5b71251ee3762ba6bfd7c4b5354dc92f442a7e7e1d955517875026ebbb3d9ca5",
    ),
    "src/alphaforge/ibkr/paper_execution.py": (
        "100644",
        "234648a05749f0fb0c68b8990d092fb02ce4ca180ab55a127b773de7746adca1",
    ),
    "src/alphaforge/ibkr/paper_operational.py": (
        "100644",
        "79425c495cfed81896a5f573b53e943aa30a5dcebfbcfccb3c5b141541aad4e6",
    ),
    "src/alphaforge/ibkr/paper_pilot_evidence.py": (
        "100644",
        "56cefb75e5bb3d8150ebf9a4464695060997d30142c9ea35a17c76bd0eb46efb",
    ),
    "src/alphaforge/ibkr/paper_scoped_packet.py": (
        "100644",
        "2da421793e4eeaa1cbb58742045ddafdae99a0389459483f3882babe62c390c2",
    ),
    "tools/ibkr_paper_pilot_review.py": (
        "100644",
        "0cb4d9aa49654404adaa491482e838710b078efe858ab73ed92ccb4e89daca47",
    ),
    "tools/verify_ibkr_account_updates.py": (
        "100644",
        "ba2d3f8681760a4fb53381efea0a516bab7ecd0565be2d3bd453ae288522fed7",
    ),
}
SCOPED_TEMPORAL_BASE = "685cd18e8eadea97ee821aedcbb1d356a29df9ca"
SCOPED_TEMPORAL_FILES = {
    "src/alphaforge/ibkr/paper_cutoff_activity.py": (
        "100644",
        "7f2471652818735d607e7979ff2bec11735f57c36301fbda017038b41a293210",
    ),
    "src/alphaforge/ibkr/paper_operational.py": (
        "100644",
        "f37dddf82f13b7b8a12404c5e43695fd8e84e628a760ed3b71dd4d42eef564f9",
    ),
    "src/alphaforge/ibkr/paper_pilot_evidence.py": (
        "100644",
        "96c06784f836520c2a644e176541120bfb4029588c62cf7f8d9aa980cea65a04",
    ),
    "src/alphaforge/ibkr/paper_scoped_packet.py": (
        "100644",
        "fb5b3227127b51615ab5a69146297e6c3a4f89ec39a22b216db3133dfffa2d6d",
    ),
    "tools/ibkr_paper_pilot_review.py": (
        "100644",
        "5d2c33853b8f1a1c7f7df13ab51e1b764fc7ac528f904db78dcb34829143f708",
    ),
}
SNAPSHOT_ARCHIVE_BASE = "4e9fd363e464d7b5ba309bbb47422834cafe97fc"
# Protected changes in the audited Snapshot Archive commit 3d9af08d0b4b573ffd6b98972889997c10755fec.
SNAPSHOT_ARCHIVE_FILES = {
    "src/alphaforge/ibkr/activation_io.py": (
        "100644",
        "123831d19a05183deb6e3bb7052a82e55bba2e964f748febdba41d009e5793f3",
    ),
    "src/alphaforge/ibkr/native_persistence.py": (
        "100644",
        "30279490c20deb6456faa5afa0a1f2acb752dbb4d653aba819d46b067f88bd96",
    ),
    "src/alphaforge/ibkr/paper_archive.py": (
        "100644",
        "8ba97185e25dbb7b5434d90842f6458796a9ad624ae7504b9c56bb14c2523081",
    ),
    "src/alphaforge/ibkr/paper_buy_presend_evidence.py": (
        "100644",
        "4c4b7c34abf51495412b010dca87f8b3c56ee9f9dadd045a17be00275a05af64",
    ),
    "src/alphaforge/ibkr/paper_buy_runtime.py": (
        "100644",
        "e6a2c5073f89a2f573cea3de91f0ec448f6af8dacf7adee3ccd8ee4d02d17630",
    ),
    "src/alphaforge/ibkr/paper_execution.py": (
        "100644",
        "686eba1138a24b9f39fa0f9a19d158ad9ed694fc9f8baa58c482fcc07e11a6eb",
    ),
    "src/alphaforge/ibkr/paper_execution_register.py": (
        "100644",
        "17a292f17d0276e7e5caf089feaf3b583ed9413cd4e00e0ee6cd494bb9741f1b",
    ),
    "src/alphaforge/ibkr/paper_operational.py": (
        "100644",
        "7abd3b0729fe6238c853d6ee9eefde6073ae7aed5b9dd2a0204812b23b029ddb",
    ),
    "src/alphaforge/ibkr/paper_sell.py": (
        "100644",
        "dd0c40d35e682566d457a3957ff13a780db08617718369dbd7fae81cd82e09a6",
    ),
    "src/alphaforge/ibkr/paper_sell_recovery.py": (
        "100644",
        "1674e3664454dfdd9845bdf4232f5ec3cfa02393205df485a518ff845965c71f",
    ),
    "src/alphaforge/ibkr/paper_sell_runtime.py": (
        "100644",
        "608bbbe69520309e5f186364f1d797526e97fea5343685569ab9db5a61a87661",
    ),
    "src/alphaforge/ibkr/runtime_lease.py": (
        "100644",
        "0ef9a48e00ddbc388f376d8f60e79ba5c101b0d7fc69dc99ace125a8d80b25ca",
    ),
    "src/alphaforge/ibkr/sdk_source.py": (
        "100644",
        "2ec678dafbe77e0d9d3f3a508713f09157c0604593a8ea81ab7f4ce409b3e5a8",
    ),
    "src/alphaforge/ibkr/wire.py": (
        "100644",
        "915ef3432d83cec0dbae48298a84a631490619406657c2d57a4a90376fd5897e",
    ),
    "src/alphaforge/ibkr/wire_transport.py": (
        "100644",
        "0248f7d2a21dbfbaae308e49726159bfb7a55d64c9c9a5d1c4d1fe844aadc90f",
    ),
    "src/alphaforge/paper/storage.py": (
        "100644",
        "94c07fff0a5429d8aa01ed31854081478104491ce7145c9200f581bc1528eeb3",
    ),
    "tools/ibkr_paper_operational.py": (
        "100644",
        "3d0787c4072560852f25e70184499a672541b67056d02158a1de102d29544c34",
    ),
}
AUDIT_FILES = (BEFORE, AFTER, SELL_MANIFEST)

# Git stores the owner execute bit and the object ID of the unfiltered blob.
type Inventory = dict[str, tuple[str, str]]


def protected(path: str) -> bool:
    return (path.startswith(("src/", "tools/")) and path.endswith(".py")) or path in ROOT_FILES


def git(root: Path, *args: str) -> bytes:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
    return subprocess.check_output(["git", "--no-replace-objects", "-C", root, *args], env=env)


def check_repository(root: Path) -> None:
    if any(
        key in os.environ
        for key in (
            "GIT_DIR",
            "GIT_COMMON_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "GIT_NAMESPACE",
        )
    ):
        raise ValueError("Ambiguous Git repository override")
    if Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel")).rstrip("\n")) != root:
        raise ValueError("Expected the root of a Git worktree")
    if git(root, "for-each-ref", "--format=%(refname)", "refs/replace/"):
        raise ValueError("Git replacement refs present")
    git_dir = Path(os.fsdecode(git(root, "rev-parse", "--absolute-git-dir")).rstrip("\n"))
    for marker in (
        "index.lock",
        "HEAD.lock",
        "MERGE_HEAD",
        "CHERRY_PICK_HEAD",
        "REVERT_HEAD",
        "rebase-merge",
        "rebase-apply",
        "sequencer",
    ):
        if os.path.lexists(git_dir / marker):
            raise ValueError(f"Unfinished Git operation: {marker}")


def git_inventory(root: Path, commit: str | None) -> Inventory:
    """Read raw tree entries, or every index stage when commit is None."""
    if commit is None:
        raw = git(root, "ls-files", "--stage", "-z")
    else:
        if git(root, "cat-file", "-t", commit) != b"commit\n":
            raise ValueError(f"Expected a commit object: {commit}")
        raw = git(root, "ls-tree", "-rz", commit)
    entries: Inventory = {}
    if raw and not raw.endswith(b"\0"):
        raise ValueError("Truncated Git inventory")
    for record in raw.split(b"\0")[:-1]:
        metadata, name = record.split(b"\t", 1)
        mode, middle, last = metadata.decode("ascii").split()
        path = os.fsdecode(name)
        if commit is None and last != "0":
            raise ValueError(f"Unresolved index entry: {path}")
        if not protected(path) and path not in AUDIT_FILES:
            continue
        oid = middle if commit is None else last
        if (commit is not None and middle != "blob") or mode not in ("100644", "100755"):
            raise ValueError(f"Invalid protected file type or mode: {path}")
        if path in entries or not re.fullmatch(r"[a-f0-9]{40}", oid):
            raise ValueError(f"Invalid protected entry: {path}")
        entries[path] = mode, oid
    return entries


def blob_oid(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data, usedforsecurity=False).hexdigest()


def regular_entry(parent_fd: int, name: str) -> tuple[str, str]:
    def open_regular(filename: str, flags: int) -> int:
        return os.open(filename, flags | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)

    with open(name, "rb", opener=open_regular) as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"Expected regular file: {name}")
        return (
            "100755" if info.st_mode & stat.S_IXUSR else "100644",
            hashlib.file_digest(stream, "sha256").hexdigest(),
        )


def working_inventory(root: Path) -> Inventory:
    inventory: Inventory = {}

    def scan(name: str | Path, parent_fd: int | None, prefix: str) -> None:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
        try:
            with os.scandir(fd) as entries:
                for entry in entries:
                    # Only directory entries can supply the spelling of a worktree path.
                    path = prefix + entry.name
                    if protected(path) or path in AUDIT_FILES:
                        if not entry.is_file(follow_symlinks=False):
                            raise ValueError(f"Expected regular file: {path}")
                        inventory[path] = regular_entry(fd, entry.name)
                    elif path in ("dashboard", "dashboard/docs", "docs", "src", "tools") or (
                        prefix.startswith(("src/", "tools/")) and entry.is_dir()
                    ):
                        # A directory symlink is rejected by the no-follow directory open.
                        scan(entry.name, fd, path + "/")
        finally:
            os.close(fd)

    scan(root, None, "")
    return inventory


def compare(expected: Inventory, actual: Inventory, layer: str) -> None:
    added = sorted(actual.keys() - expected.keys())
    deleted = sorted(expected.keys() - actual.keys())
    modified = sorted(p for p in expected.keys() & actual.keys() if expected[p] != actual[p])
    if added or deleted or modified:
        raise ValueError(f"{layer} mismatch: added={added}, deleted={deleted}, modified={modified}")


def content_hashes(root: Path, entries: Inventory) -> dict[str, str]:
    hashes = {}
    for path, (_, oid) in entries.items():
        data = git(root, "cat-file", "blob", oid)
        if blob_oid(data) != oid:
            raise ValueError(f"Invalid Git blob identity: {path}")
        hashes[path] = hashlib.sha256(data).hexdigest()
    return hashes


def compact_digest(hashes: dict[str, str]) -> str:
    return hashlib.sha256(
        json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def historical_evidence(root: Path) -> Inventory:
    original = git_inventory(root, ORIGINAL_BASE)
    audited = git_inventory(root, AUDITED_HEAD)
    records = {p: audited.pop(p) for p in (BEFORE, AFTER)}
    compare(original, audited, "Historical source")
    hashes = content_hashes(root, original)
    if len(hashes) != 147:
        raise ValueError("Historical protected inventory count changed")
    summary = {
        "file_count": 147,
        "buy_probe_sha256": compact_digest(hashes),
        "account_artifact_sha256": hashlib.sha256(
            json.dumps(hashes, sort_keys=True).encode()
        ).hexdigest(),
    }
    for path, expected in (
        (AFTER, summary),
        (BEFORE, {**summary, "baseline": ORIGINAL_BASE, "inventory": hashes}),
    ):
        oid = records[path][1]
        data = git(root, "cat-file", "blob", oid)
        if blob_oid(data) != oid or json.loads(data) != expected:
            raise ValueError(f"Invalid historical audit record: {path}")
    return records


def validate_integration(root: Path, expected: Inventory) -> dict[str, str]:
    compare(expected, git_inventory(root, "HEAD"), "HEAD")
    compare(expected, git_inventory(root, None), "Index")
    # An intent-to-add placeholder can name the same empty blob as a tracked file.
    pending = git(
        root,
        "diff-index",
        "--cached",
        "--ita-invisible-in-index",
        "--no-renames",
        "--name-only",
        "-z",
        "HEAD",
        "--",
    )
    for name in pending.split(b"\0"):
        path = os.fsdecode(name)
        if protected(path) or path in AUDIT_FILES:
            raise ValueError(f"Index differs from verified HEAD: {path}")
    hashes = content_hashes(root, expected)
    expected_files = {p: (mode, hashes[p]) for p, (mode, _) in expected.items()}
    compare(expected_files, working_inventory(root), "Worktree")
    return {p: digest for p, digest in hashes.items() if protected(p)}


def sell_inventory(
    root: Path, baseline: Inventory, *, historical_commit: str | None = None
) -> Inventory:
    """Only the explicitly reviewed SELL delta may extend the frozen main inventory."""
    head = git_inventory(root, historical_commit or "HEAD")
    entry = head[SELL_MANIFEST]
    raw = git(root, "cat-file", "blob", entry[1])
    if entry[0] != "100644" or hashlib.sha256(raw).hexdigest() != SELL_MANIFEST_SHA256:
        raise ValueError("Unreviewed SELL source manifest")
    manifest = json.loads(raw)
    if manifest["base"] != SELL_BASE or manifest["base_source_sha256"] != MAIN_DIGEST:
        raise ValueError("Incorrect SELL source baseline")
    expected = baseline.copy()
    for path, change in manifest["delta"].items():
        previous = list(baseline[path]) if path in baseline else None
        if not protected(path) or change["before"] != previous:
            raise ValueError(f"Incorrect protected predecessor: {path}")
        expected[path] = tuple(change["after"])
    expected[SELL_MANIFEST] = entry
    if historical_commit:
        compare(expected, head, "Historical SELL")
        current = content_hashes(root, {p: v for p, v in expected.items() if protected(p)})
    else:
        current = validate_integration(root, expected)
    if current != manifest["files"] or compact_digest(current) != manifest["source_sha256"]:
        raise ValueError("SELL protected source hashes differ from the reviewed inventory")
    return expected


def sell_v11_inventory(root: Path, previous: Inventory, *, historical_commit=None) -> Inventory:
    head = git_inventory(root, historical_commit or "HEAD")
    changed = {
        "src/alphaforge/ibkr/bootstrap.py",
        "src/alphaforge/ibkr/paper_buy_runtime.py",
        "src/alphaforge/ibkr/paper_sell.py",
        "src/alphaforge/ibkr/paper_sell_runtime.py",
        "tools/ibkr_paper_sell_once.py",
    }
    if set(previous) != set(head) or {p for p in previous if previous[p] != head[p]} != changed:
        raise ValueError("Unreviewed SELL V1.1 inventory delta")
    if any(head[p][0] != previous[p][0] for p in changed):
        raise ValueError("Unreviewed SELL V1.1 file mode")
    hashes = (
        content_hashes(root, {p: v for p, v in head.items() if protected(p)})
        if historical_commit
        else validate_integration(root, head)
    )
    if compact_digest(hashes) != SELL_V11_DIGEST:
        raise ValueError("Unreviewed SELL V1.1 source digest")
    return head


def sell_v12_inventory(root: Path, previous: Inventory) -> Inventory:
    head = git_inventory(root, POSTFILL_BASE)
    changed = {
        "src/alphaforge/ibkr/paper_buy_presend_evidence.py",
        "src/alphaforge/ibkr/paper_sell.py",
        "src/alphaforge/ibkr/paper_sell_runtime.py",
        "src/alphaforge/ibkr/paper_sell_recovery.py",
        "src/alphaforge/ibkr/paper_sell_history.py",
        "src/alphaforge/ibkr/paper_sell_presend.py",
        "tools/ibkr_paper_sell_recovery.py",
    }
    if (
        not previous.keys() <= head.keys()
        or {path for path in head if previous.get(path) != head[path]} != changed
        or any(head[path][0] != "100644" for path in changed)
    ):
        raise ValueError("Unreviewed SELL V1.2 inventory delta")
    hashes = content_hashes(root, {p: v for p, v in head.items() if protected(p)})
    if compact_digest(hashes) != SELL_V12_DIGEST:
        raise ValueError("Unreviewed SELL V1.2 source digest")
    return head


def postfill_inventory(root: Path, previous: Inventory) -> Inventory:
    head = git_inventory(root, CALLBACK_BASE)
    changed = {
        "src/alphaforge/ibkr/paper_sell.py",
        "src/alphaforge/ibkr/paper_sell_history.py",
        "src/alphaforge/ibkr/paper_sell_postfill.py",
        "tools/ibkr_paper_sell_postfill.py",
    }
    if (
        not previous.keys() <= head.keys()
        or {p for p in head if previous.get(p) != head[p]} != changed
        or any(head[p][0] != "100644" for p in changed)
    ):
        raise ValueError("Unreviewed post-fill inventory delta")
    hashes = content_hashes(root, {p: v for p, v in head.items() if protected(p)})
    if compact_digest(hashes) != POSTFILL_DIGEST:
        raise ValueError("Unreviewed post-fill source digest")
    return head


def callback_inventory(root: Path, previous: Inventory) -> Inventory:
    head = git_inventory(root, REUSABLE_BASE)
    changed = {
        "src/alphaforge/ibkr/bootstrap.py",
        "src/alphaforge/ibkr/callback_bridge.py",
        "src/alphaforge/ibkr/native_persistence.py",
        "src/alphaforge/ibkr/native_reconciliation.py",
        "src/alphaforge/ibkr/paper_buy_runtime.py",
        "src/alphaforge/ibkr/paper_sell_callbacks.py",
        "src/alphaforge/ibkr/paper_sell_runtime.py",
    }
    if (
        not previous.keys() <= head.keys()
        or {p for p in head if previous.get(p) != head[p]} != changed
        or any(head[p][0] != "100644" for p in changed)
    ):
        raise ValueError("Unreviewed SELL callback inventory delta")
    hashes = content_hashes(root, {p: v for p, v in head.items() if protected(p)})
    if compact_digest(hashes) != CALLBACK_DIGEST:
        raise ValueError("Unreviewed SELL callback source digest")
    return head


def reusable_inventory(root: Path, previous: Inventory) -> Inventory:
    head = git_inventory(root, OPERATIONAL_BASE)
    changed = {
        "src/alphaforge/ibkr/paper_buy_runtime.py",
        "src/alphaforge/ibkr/paper_execution.py",
        "src/alphaforge/ibkr/paper_execution_register.py",
        "src/alphaforge/ibkr/paper_sell.py",
        "src/alphaforge/ibkr/paper_sell_runtime.py",
        "src/alphaforge/ibkr/synthetic_peer.py",
        "tools/verify_ibkr_wire.py",
    }
    if (
        not previous.keys() <= head.keys()
        or {p for p in head if previous.get(p) != head[p]} != changed
        or any(head[p][0] != "100644" for p in changed)
    ):
        raise ValueError("Unreviewed reusable Paper inventory delta")
    hashes = content_hashes(root, {p: v for p, v in head.items() if protected(p)})
    if compact_digest(hashes) != REUSABLE_DIGEST:
        raise ValueError("Unreviewed reusable Paper source digest")
    return head


def operational_inventory(root: Path, previous: Inventory) -> Inventory:
    head = git_inventory(root, OBSERVER_BASE)
    changes = {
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
    }
    if (
        not previous.keys() <= head.keys()
        or {p for p in head if previous.get(p) != head[p]} != changes
        or any(head[p][0] != "100644" for p in changes)
    ):
        raise ValueError("Unreviewed operational Paper inventory delta")
    hashes = content_hashes(root, {p: v for p, v in head.items() if protected(p)})
    if compact_digest(hashes) != OPERATIONAL_DIGEST:
        raise ValueError("Unreviewed operational Paper source digest")
    return head


def observer_inventory(
    root: Path, previous: Inventory, *, historical_commit: str | None = None
) -> Inventory:
    head = git_inventory(root, historical_commit or "HEAD")
    additions = {p: entry for p, entry in head.items() if p not in previous}
    if additions.keys() != OBSERVER_FILES.keys():
        raise ValueError("Unreviewed observer inventory delta")
    expected = previous | additions
    if historical_commit:
        compare(expected, head, "Historical observer")
        hashes = content_hashes(root, additions)
    else:
        hashes = validate_integration(root, expected)
    reviewed = {p: (mode, hashes[p]) for p, (mode, _) in additions.items()}
    compare(OBSERVER_FILES, reviewed, "Observer")
    return expected


def revision_inventory(
    root: Path,
    previous: Inventory,
    pins: Inventory,
    *,
    additions: frozenset[str] = frozenset(),
    historical_commit: str | None = None,
) -> Inventory:
    head = git_inventory(root, historical_commit or "HEAD")
    if additions.intersection(previous) or head.keys() != previous.keys() | additions:
        raise ValueError("Unreviewed protected revision delta")
    changed = {path: entry for path, entry in head.items() if previous.get(path) != entry}
    if changed.keys() != pins.keys():
        raise ValueError("Unreviewed protected revision delta")
    hashes = (
        content_hashes(root, changed) if historical_commit else validate_integration(root, head)
    )
    compare(pins, {p: (mode, hashes[p]) for p, (mode, _) in changed.items()}, "Revision")
    return head


def main() -> None:
    check_repository(ROOT)
    records = historical_evidence(ROOT)
    baseline = git_inventory(ROOT, TARGET_MAIN) | records
    compare(baseline, git_inventory(ROOT, SELL_BASE), "Integrated main")
    hashes = content_hashes(ROOT, {p: v for p, v in baseline.items() if protected(p)})
    if len(hashes) != 161 or compact_digest(hashes) != MAIN_DIGEST:
        raise ValueError("Pinned main protected inventory differs from the audited baseline")
    for ancestor in (TARGET_MAIN, AUDITED_HEAD, SELL_BASE, SELL_V11_BASE, SELL_V12_BASE):
        git(ROOT, "merge-base", "--is-ancestor", ancestor, "HEAD")
    previous = sell_inventory(ROOT, baseline, historical_commit=SELL_V11_BASE)
    v11 = sell_v11_inventory(ROOT, previous, historical_commit=SELL_V12_BASE)
    git(ROOT, "merge-base", "--is-ancestor", POSTFILL_BASE, "HEAD")
    git(ROOT, "merge-base", "--is-ancestor", CALLBACK_BASE, "HEAD")
    previous = postfill_inventory(ROOT, sell_v12_inventory(ROOT, v11))
    git(ROOT, "merge-base", "--is-ancestor", REUSABLE_BASE, "HEAD")
    git(ROOT, "merge-base", "--is-ancestor", OPERATIONAL_BASE, "HEAD")
    git(ROOT, "merge-base", "--is-ancestor", OBSERVER_BASE, "HEAD")
    operational = operational_inventory(
        ROOT, reusable_inventory(ROOT, callback_inventory(ROOT, previous))
    )
    git(ROOT, "merge-base", "--is-ancestor", REFUSAL_BASE, "HEAD")
    previous = observer_inventory(ROOT, operational, historical_commit=REFUSAL_BASE)
    git(ROOT, "merge-base", "--is-ancestor", CATEGORY_BASE, "HEAD")
    previous = revision_inventory(ROOT, previous, REFUSAL_FILES, historical_commit=CATEGORY_BASE)
    git(ROOT, "merge-base", "--is-ancestor", CLEANUP_BASE, "HEAD")
    previous = revision_inventory(ROOT, previous, CATEGORY_FILES, historical_commit=CLEANUP_BASE)
    git(ROOT, "merge-base", "--is-ancestor", FINAL_READER_BASE, "HEAD")
    previous = revision_inventory(
        ROOT, previous, CLEANUP_FILES, historical_commit=FINAL_READER_BASE
    )
    git(ROOT, "merge-base", "--is-ancestor", INGRESS_HANDOFF_BASE, "HEAD")
    previous = revision_inventory(
        ROOT, previous, FINAL_READER_FILES, historical_commit=INGRESS_HANDOFF_BASE
    )
    git(ROOT, "merge-base", "--is-ancestor", PAPER_READINESS_BASE, "HEAD")
    previous = revision_inventory(
        ROOT, previous, INGRESS_HANDOFF_FILES, historical_commit=PAPER_READINESS_BASE
    )
    git(ROOT, "merge-base", "--is-ancestor", RESEARCH_LINEAGE_BASE, "HEAD")
    previous = revision_inventory(
        ROOT,
        previous,
        PAPER_READINESS_FILES,
        additions=frozenset({"src/alphaforge/ibkr/paper_execution_classic.py"}),
        historical_commit=RESEARCH_LINEAGE_BASE,
    )
    git(ROOT, "merge-base", "--is-ancestor", PILOT_BASE, "HEAD")
    previous = revision_inventory(
        ROOT, previous, RESEARCH_LINEAGE_FILES, historical_commit=PILOT_BASE
    )
    git(ROOT, "merge-base", "--is-ancestor", OWNER_REVIEW_BASE, "HEAD")
    previous = revision_inventory(
        ROOT,
        previous,
        PILOT_FILES,
        additions=frozenset(
            {"src/alphaforge/ibkr/paper_pilot_evidence.py", "tools/ibkr_paper_pilot_review.py"}
        ),
        historical_commit=OWNER_REVIEW_BASE,
    )
    git(ROOT, "merge-base", "--is-ancestor", SCOPED_INPUTS_BASE, "HEAD")
    previous = revision_inventory(
        ROOT, previous, OWNER_REVIEW_FILES, historical_commit=SCOPED_INPUTS_BASE
    )
    git(ROOT, "merge-base", "--is-ancestor", SCOPED_OWNER_BASE, "HEAD")
    previous = revision_inventory(
        ROOT,
        previous,
        SCOPED_INPUTS_FILES,
        additions=frozenset({"src/alphaforge/ibkr/paper_cutoff_account.py"}),
        historical_commit=SCOPED_OWNER_BASE,
    )
    git(ROOT, "merge-base", "--is-ancestor", SCOPED_TEMPORAL_BASE, "HEAD")
    previous = revision_inventory(
        ROOT,
        previous,
        SCOPED_OWNER_FILES,
        historical_commit=SCOPED_TEMPORAL_BASE,
        additions=frozenset(
            {
                "src/alphaforge/ibkr/paper_cutoff_activity.py",
                "src/alphaforge/ibkr/paper_cutoff_orders.py",
                "src/alphaforge/ibkr/paper_cutoff_positions.py",
                "src/alphaforge/ibkr/paper_scoped_packet.py",
            }
        ),
    )
    git(ROOT, "merge-base", "--is-ancestor", SNAPSHOT_ARCHIVE_BASE, "HEAD")
    previous = revision_inventory(
        ROOT, previous, SCOPED_TEMPORAL_FILES, historical_commit=SNAPSHOT_ARCHIVE_BASE
    )
    current = revision_inventory(
        ROOT,
        previous,
        SNAPSHOT_ARCHIVE_FILES,
        additions=frozenset({"src/alphaforge/ibkr/paper_archive.py"}),
    )
    print(f"PASS: historical 147 files and both original audit records at {AUDITED_HEAD}.")
    print(f"PASS: 161 protected files at {SELL_BASE}; historical source digest {MAIN_DIGEST}.")
    print(f"PASS: HEAD, index and worktree match {sum(map(protected, current))} reviewed files.")


if __name__ == "__main__":
    main()
