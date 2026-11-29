#!/usr/bin/env python3
"""Fetch an unauthenticated native bundle from a public release."""
import json
import os
from pathlib import Path
import subprocess
import sys
from version import read_version

root = Path(__file__).resolve().parent.parent
version = read_version(root / "gdal-native.version")
subprocess.run([sys.executable, "scripts/bundle.py", "--release", version, "--rid", os.environ["BUNDLE_RID"],
                "--output", "build/bundle"], cwd=root, check=True)
manifest = json.loads((root / "build/bundle/manifest.json").read_text())
if manifest["version"] != version:
    raise SystemExit("bundle version does not match gdal-native.version")
