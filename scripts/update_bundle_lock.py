#!/usr/bin/env python3
"""Regenerate reviewed native archive pins from a public release SHA256SUMS."""
from pathlib import Path
import os
import tempfile
import urllib.request

try:
    from .bundle_pins import RIDS, parse_sha256sums
    from .version import read_version
except ImportError:
    from bundle_pins import RIDS, parse_sha256sums
    from version import read_version


def write_release_pins(version, text, target):
    pins = parse_sha256sums(version, text)
    target = Path(target)
    lines = [f"{pins[rid]}  gdal-native-{version}-{rid}.tar.gz" for rid in sorted(RIDS)]
    descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".")
    try:
        with os.fdopen(descriptor, "w", encoding="ascii") as output:
            output.write("\n".join(lines) + "\n")
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main():
    root = Path(__file__).resolve().parent.parent
    version = read_version(root / "gdal-native.version")
    url = f"https://github.com/MaxRev-Dev/gdal.netcore/releases/download/native-v{version}/SHA256SUMS"
    with urllib.request.urlopen(url, timeout=60) as response:
        write_release_pins(version, response.read().decode("ascii"), root / "gdal-native.sha256")
    print(f"Updated gdal-native.sha256 for {version}; review the changes before committing")


if __name__ == "__main__":
    main()
