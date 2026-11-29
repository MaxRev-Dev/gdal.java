#!/usr/bin/env python3
"""Build one native classifier using a release or workflow artifact."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parent.parent
for variable in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "GDAL_DATA", "PROJ_DATA", "PROJ_LIB"):
    os.environ.pop(variable, None)
rid = os.environ["BUNDLE_RID"]
expected = os.environ["BUNDLE_VERSION"]
classifiers = {"linux-x64": "linux-x86_64", "linux-arm64": "linux-aarch64", "osx-x64": "osx-x86_64",
               "osx-arm64": "osx-aarch64", "win-x64": "windows-x86_64"}


def run(*args):
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run(list(map(str, args)), cwd=root, check=True)


manifest = json.loads((root / "build/bundle/manifest.json").read_text())
if manifest["version"] != expected.removesuffix("-SNAPSHOT"):
    raise ValueError("bundle version does not match BUNDLE_VERSION")
if manifest["rid"] != rid:
    raise ValueError("bundle RID does not match BUNDLE_RID")
run(sys.executable, "scripts/build.py", "--bundle", "build/bundle", "--build", "build/native")
pattern = "gdalalljni.dll" if rid.startswith("win") else "libgdalalljni.dylib" if rid.startswith("osx") else "libgdalalljni.so"
jni = list((root / "build/native/cmake").rglob(pattern))
if len(jni) != 1:
    raise ValueError("expected exactly one JNI library: " + str(jni))
bootstrap_args = []
if rid.startswith("win"):
    bootstrap = list((root / "build/native/cmake").rglob("gdalbootstrap.dll"))
    if len(bootstrap) != 1:
        raise ValueError("expected exactly one DLL search bootstrap: " + str(bootstrap))
    bootstrap_args = ["--bootstrap", bootstrap[0]]
run(sys.executable, "scripts/package.py", "--bundle", "build/bundle", "--jni", jni[0],
    *bootstrap_args, "--output", "build/native/resources")
gradle = "gradlew.bat" if os.name == "nt" else "./gradlew"
run(gradle, ":gdal:test", ":gdal-natives:nativeJar", ":gdal-natives:publish", ":gdal:publish", ":gdal-all:publish",
    "-PbundleVersion=" + expected, "-Pclassifier=" + classifiers[rid], "--no-daemon")
staged = root / "build/native-jar"
staged.mkdir(parents=True, exist_ok=True)
shutil.copy2(root / f"gdal-natives/build/libs/gdal-natives-{expected}-{classifiers[rid]}.jar", staged)
