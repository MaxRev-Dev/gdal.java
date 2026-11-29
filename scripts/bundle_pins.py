"""Parse and enforce pinned SHA-256 sums for the five native archives."""
import hashlib
from pathlib import Path
import re

RIDS = ("win-x64", "linux-x64", "linux-arm64", "osx-x64", "osx-arm64")


def parse_sha256sums(version, text):
    if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", version):
        raise ValueError("invalid bundle version")
    expected = {f"gdal-native-{version}-{rid}.tar.gz": rid for rid in RIDS}
    pins = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]([^/\\]+)", line)
        if not match or match.group(2) not in expected:
            raise ValueError("invalid SHA256SUMS entry: " + line)
        rid = expected[match.group(2)]
        if rid in pins:
            raise ValueError("duplicate SHA256SUMS entry: " + rid)
        pins[rid] = match.group(1).lower()
    missing = set(RIDS) - pins.keys()
    if missing:
        raise ValueError("missing native bundle checksum(s): " + ", ".join(sorted(missing)))
    return pins


def verify_archive(path, expected):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError("native bundle archive checksum mismatch: " + str(path))
