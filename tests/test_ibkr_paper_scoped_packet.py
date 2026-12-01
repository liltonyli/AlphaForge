"""Permissions and link checks for native exports under a private directory."""

import os

import pytest

from alphaforge.ibkr.paper_scoped_packet import read_private_export


@pytest.mark.parametrize(
    "fault", ["symlink", "hardlink", "writable_by_others", "public_parent", "wide_local_file"]
)
def test_export_reader_rejects_unsafe_sources(tmp_path, fault):
    root = tmp_path.resolve()
    source = root / "original.csv"
    source.write_bytes(b"synthetic")
    source.chmod(0o644)
    if fault == "symlink":
        link = root / "link.csv"
        link.symlink_to(source)
        source = link
    elif fault == "hardlink":
        os.link(source, root / "other.csv")
    elif fault == "writable_by_others":
        source.chmod(0o666)
    elif fault == "public_parent":
        root.chmod(0o755)
    with pytest.raises((ValueError, OSError)):
        read_private_export(source, limit=1024, native=fault != "wide_local_file")
