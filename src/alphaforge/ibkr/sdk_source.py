"""Pinned SDK source provisioning; no installation, broker or credential access."""

import hashlib
import importlib
import importlib.metadata
import json
import os
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from itertools import islice
from pathlib import Path

from alphaforge.ibkr.observations import require
from alphaforge.ibkr.wire import SDKBindings

# Same 235-file manifest/setup pins as the audited opt-in SDK verifiers.
SOURCE_HASH = "247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee"
SETUP_HASH = "ef55192032fa02225870cbc335cb91c10cf7ed037537d976a9a1164e69a267a4"


_STAGED = ContextVar("staged_paper_sdk", default=None)


@contextmanager
def archive_sdk(sdk):
    from alphaforge.ibkr.paper_buy_workflow import default_sdk_source

    current = sdk if sdk is not None else _STAGED.get()
    if current is None:
        with stage_sdk(default_sdk_source()) as verified:
            yield verified
    else:
        yield current


def _source_bytes(root: Path) -> dict[str, bytes]:
    root = root.resolve(strict=True)
    paths = sorted(islice((root / "ibapi").rglob("*.py"), 236))
    require(len(paths) == 235, "sdk_source_count")
    result = {}
    for path in [root / "setup.py", *paths]:
        require(not path.is_symlink() and path.resolve().is_relative_to(root), "sdk_source_path")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as source:
            data = source.read(2_097_153)
        require(len(data) <= 2_097_152, "sdk_source_bound")
        require(sum(map(len, result.values())) + len(data) <= 16_777_216, "sdk_source_bound")
        result[path.relative_to(root).as_posix()] = data
    require(hashlib.sha256(result.pop("setup.py")).hexdigest() == SETUP_HASH, "sdk_setup_hash")
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in result.items()}
    manifest = (json.dumps(hashes, sort_keys=True, indent=2) + "\n").encode()
    require(hashlib.sha256(manifest).hexdigest() == SOURCE_HASH, "sdk_source_hash")
    return result


@contextmanager
def stage_sdk(source: Path) -> Iterator[SDKBindings]:
    """Production launch uses isolated Python and pristine pinned imports."""
    require(sys.flags.isolated == 1 and sys.platform == "darwin", "isolated_mac_required")
    require(sys.version_info[:3] == (3, 12, 16), "python_version")
    require(importlib.metadata.version("protobuf") == "7.36.2", "protobuf_version")
    require(
        not any(n == "ibapi" or n.startswith("ibapi.") for n in sys.modules), "sdk_already_imported"
    )
    sources = _source_bytes(source)
    old_path = sys.path.copy()
    with tempfile.TemporaryDirectory(prefix="alphaforge-approved-sdk-", dir="/tmp") as temporary:
        root = Path(temporary).resolve()
        for name, data in sources.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            require(path.read_bytes() == data, "sdk_stage_integrity")
        sys.path.insert(0, str(root))
        try:
            ibapi = importlib.import_module("ibapi")
            protobuf = importlib.import_module("google.protobuf")
            require(
                ibapi.__version__ == "1052.1" and protobuf.__version__ == "7.36.2",
                "sdk_runtime_version",
            )
            require(Path(ibapi.__file__).resolve().parent == root / "ibapi", "sdk_import_origin")
            client = importlib.import_module("ibapi.client")
            wrapper = importlib.import_module("ibapi.wrapper")
            reader = importlib.import_module("ibapi.reader")
            decoder = importlib.import_module("ibapi.decoder")
            comm = importlib.import_module("ibapi.comm")
            versions = importlib.import_module("ibapi.server_versions")
            sdk = SDKBindings(
                client.EClient,
                wrapper.EWrapper,
                reader.EReader,
                decoder.Decoder,
                comm,
                versions.MIN_CLIENT_VER,
                versions.MAX_CLIENT_VER,
            )
            token = _STAGED.set(sdk)
            try:
                yield sdk
            finally:
                _STAGED.reset(token)
        finally:
            sys.path[:] = old_path
            for name in tuple(sys.modules):
                if name == "ibapi" or name.startswith("ibapi."):
                    del sys.modules[name]
