"""Owner-operated offline projection. Explicit paths AND preapproved byte hashes required."""

import argparse
import os
import sys
import uuid
from pathlib import Path

from .safeio import Rejected, decode, directory, encode, entries, read_file, require, sha, stamp
from .schema import TRUST, VERSION, hash_value, project_account, project_quote, utc_now


def export_snapshot(destination: Path, sources: dict[str, tuple[Path, str]]) -> None:
    require(destination.name == "dashboard-display-v1" and 1 <= len(sources) <= 2)
    require(set(sources) <= {"account", "quote"})
    now = utc_now()
    snapshot = {
        "schema_version": VERSION,
        "exported_at": now.isoformat(),
        "trust": TRUST,
        "source_sha256": {"account": None, "quote": None},
        "account": None,
        "quote": None,
    }
    # Keep all handles alive until the entire source set has passed a second read.
    from contextlib import ExitStack

    with ExitStack() as stack:
        retained = []
        for kind, (path, approved_hash) in sources.items():
            require(path.name == "result.json")
            hash_value(approved_hash)
            fd = stack.enter_context(directory(path.parent))
            before = stamp(os.fstat(fd))
            data = read_file(fd, path.name)
            require(sha(data) == approved_hash)
            snapshot["source_sha256"][kind] = approved_hash
            record = decode(data)
            snapshot[kind] = (
                project_account(record) if kind == "account" else project_quote(record, now)
            )
            retained.append((path, fd, before, data))
        for path, fd, before, data in retained:
            require(read_file(fd, path.name) == data and stamp(os.fstat(fd)) == before)
            with directory(path.parent) as current:
                require(stamp(os.fstat(current)) == before)
        payload = encode(snapshot)
        with directory(destination.parent) as parent:
            try:
                os.mkdir(destination.name, mode=0o700, dir_fd=parent)
            except FileExistsError:
                pass
        with directory(destination, private=True) as out:
            # This is a dedicated directory, never an evidence directory.
            require(set(entries(out, 1)) <= {"snapshot.json"})
            if "snapshot.json" in entries(out, 1):
                read_file(out, "snapshot.json", private=True)
            temporary = f"staging-{uuid.uuid4().hex}.json"
            handle = os.open(
                temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=out
            )
            try:
                with os.fdopen(handle, "wb") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, "snapshot.json", src_dir_fd=out, dst_dir_fd=out)
                os.fsync(out)
            finally:
                try:
                    os.unlink(temporary, dir_fd=out)
                except FileNotFoundError:
                    pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--display-dir", required=True, type=Path)
    for kind in ("account", "quote"):
        parser.add_argument(f"--{kind}-result", type=Path)
        parser.add_argument(f"--approve-{kind}-sha256")
    args = parser.parse_args()
    try:
        sources = {}
        for kind in ("account", "quote"):
            path = getattr(args, f"{kind}_result")
            digest = getattr(args, f"approve_{kind}_sha256")
            require((path is None) == (digest is None))
            if path is not None:
                sources[kind] = (path, digest)
        export_snapshot(args.display_dir, sources)
    except (Rejected, OSError, ValueError, TypeError, KeyError):
        print("EXPORT_REJECTED", file=sys.stderr)
        return 1
    print("DISPLAY_SNAPSHOT_PUBLISHED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
