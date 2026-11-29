#!/usr/bin/env python3
"""Build one native classifier using a release or workflow artifact."""
import json
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent.parent
rid = os.environ["BUNDLE_RID"]
expected = os.environ["BUNDLE_VERSION"]
source = ["--run", os.environ["BUNDLE_RUN_ID"]] if os.environ.get("BUNDLE_RUN_ID") else ["--release", expected]
classifiers = {"linux-x64": "linux-x86_64", "linux-arm64": "linux-aarch64", "osx-x64": "osx-x86_64",
               "osx-arm64": "osx-aarch64", "win-x64": "windows-x86_64"}


def run(*args):
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run(list(map(str, args)), cwd=root, check=True)


run(sys.executable, "scripts/bundle.py", *source, "--rid", rid, "--output", "build/bundle")
manifest = json.loads((root / "build/bundle/manifest.json").read_text())
if manifest["version"] != expected.removesuffix("-SNAPSHOT"):
    raise ValueError("bundle version does not match BUNDLE_VERSION")
run(sys.executable, "scripts/build.py", "--bundle", "build/bundle", "--build", "build/native")
pattern = "gdalalljni.dll" if rid.startswith("win") else "libgdalalljni.dylib" if rid.startswith("osx") else "libgdalalljni.so"
jni = list((root / "build/native/cmake").rglob(pattern))
if len(jni) != 1:
    raise ValueError("expected exactly one JNI library: " + str(jni))
run(sys.executable, "scripts/package.py", "--bundle", "build/bundle", "--jni", jni[0], "--output", "build/native/resources")
gradle = "gradlew.bat" if os.name == "nt" else "./gradlew"
run(gradle, ":gdal:test", ":gdal-natives:publish", ":gdal:publish", ":gdal-all:publish",
    "-PbundleVersion=" + expected, "-Pclassifier=" + classifiers[rid], "--no-daemon")
