#!/usr/bin/env python3
"""Read the single native bundle version and expose it to CI."""
import os
from pathlib import Path
import re


def read_version(path):
    version = Path(path).read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", version):
        raise ValueError("gdal-native.version must contain one GDAL_VERSION.N bundle version")
    return version


if __name__ == "__main__":
    version = read_version(Path(__file__).resolve().parent.parent / "gdal-native.version")
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
        env.write("BUNDLE_VERSION=" + version + "\n")
    print("Native bundle version:", version)
