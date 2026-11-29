#!/usr/bin/env python3
"""Fetch a native bundle in the CI step that holds GitHub credentials."""
import json
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent.parent
version = os.environ.get("BUNDLE_VERSION", "")
run = os.environ.get("BUNDLE_RUN_ID", "")
if not version:
    raise SystemExit("Set NATIVE_BUNDLE_VERSION or the bundle_version workflow input")
source = ["--run", run] if run else ["--release", version.removesuffix("-SNAPSHOT")]
subprocess.run([sys.executable, "scripts/bundle.py", *source, "--rid", os.environ["BUNDLE_RID"],
                "--output", "build/bundle"], cwd=root, check=True)
manifest = json.loads((root / "build/bundle/manifest.json").read_text())
if manifest["version"] != version.removesuffix("-SNAPSHOT"):
    raise SystemExit("bundle version does not match BUNDLE_VERSION")
