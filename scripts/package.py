#!/usr/bin/env python3
"""Stage a verified bundle and JNI library as one classifier's resources."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

from bundle import validate_bundle

CLASSIFIERS = {"linux-x64": "linux-x86_64", "linux-arm64": "linux-aarch64",
               "osx-x64": "osx-x86_64", "osx-arm64": "osx-aarch64", "win-x64": "windows-x86_64"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--jni", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.bundle / "manifest.json").read_text())
    validate_bundle(args.bundle, manifest["rid"])
    root = args.output / "META-INF/gdal-java" / manifest["version"] / CLASSIFIERS[manifest["rid"]]
    if args.output.exists():
        shutil.rmtree(args.output)
    for name in ("lib", "share"):
        shutil.copytree(args.bundle / name, root / name)
    shutil.copyfile(args.bundle / "manifest.json", root / "manifest.json")
    shutil.copyfile(args.jni, root / "lib" / args.jni.name)
    lines = ["# load lib/" + args.jni.name]
    files = sorted(root.rglob("*"), key=lambda p: (p == root / "lib" / args.jni.name, p.as_posix()))
    for file in files:
        if file.is_file():
            lines.append(hashlib.sha256(file.read_bytes()).hexdigest() + "  " + file.relative_to(root).as_posix())
    (root / "index.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
