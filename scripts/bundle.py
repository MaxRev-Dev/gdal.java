#!/usr/bin/env python3
"""Fetch and verify a gdal.netcore native SDK without building GDAL."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile

RIDS = ("win-x64", "linux-x64", "linux-arm64", "osx-x64", "osx-arm64")


def validate_bundle(root, rid):
    root = Path(root)
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest.get("bundleFormat") != 1 or manifest.get("rid") != rid:
        raise ValueError("unsupported bundle format or wrong RID")
    for name, expected in manifest["files"].items():
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name:
            raise ValueError(f"unsafe bundle path: {name}")
        actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"checksum mismatch: {name}")
    for key in ("version", "gdalVersion", "linkNames"):
        if not manifest.get(key):
            raise ValueError(f"missing {key}")
    if not re.fullmatch(r"\d+\.\d+\.\d+", manifest["gdalVersion"]) or not re.fullmatch(
            re.escape(manifest["gdalVersion"]) + r"\.\d+", manifest["version"]):
        raise ValueError("bundle version must be GDAL_VERSION.N")
    for key in ("gdal", "proj"):
        name = manifest["linkNames"].get(key, "")
        if not name or PurePosixPath(name).name != name or "\\" in name or "lib/" + name not in manifest["files"]:
            raise ValueError(f"invalid {key} link name")
    actual_files = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
    if actual_files != set(manifest["files"]) | {"manifest.json"}:
        raise ValueError("bundle inventory does not match its files")
    for name in ("include/gdal.h", "share/proj/proj.db", "share/gdal"):
        if not (root / name).exists():
            raise ValueError(f"missing {name}")
    return manifest


def extract(archive, output):
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar.getmembers():
            path = PurePosixPath(member.name)
            if not member.isfile() or path.is_absolute() or ".." in path.parts or "\\" in member.name:
                raise ValueError(f"unsafe archive member: {member.name}")
        tar.extractall(output)


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--local", type=Path, help="extracted bundle directory or tar.gz")
    source.add_argument("--release", help="bundle version, e.g. 3.13.3.637")
    source.add_argument("--run", help="gdal.netcore GitHub Actions run ID")
    parser.add_argument("--rid", required=True, choices=RIDS)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temporary:
        temp = Path(temporary)
        bundle = temp / "bundle"
        bundle.mkdir()
        if args.local and args.local.is_dir():
            shutil.copytree(args.local, bundle, dirs_exist_ok=True)
        else:
            if args.local:
                archive = args.local
            else:
                download = temp / "download"
                download.mkdir()
                if args.release:
                    subprocess.run(["gh", "release", "download", "native-v" + args.release,
                                    "--repo", "MaxRev-Dev/gdal.netcore", "--pattern",
                                    f"gdal-native-{args.release}-{args.rid}.tar.gz", "--dir", str(download)], check=True)
                else:
                    subprocess.run(["gh", "run", "download", args.run, "--repo", "MaxRev-Dev/gdal.netcore",
                                    "--name", "native-bundle-" + args.rid, "--dir", str(download)], check=True)
                matches = list(download.glob("*.tar.gz"))
                if len(matches) != 1:
                    raise ValueError(f"expected one bundle archive, found {len(matches)}")
                archive = matches[0]
            extract(archive, bundle)
        manifest = validate_bundle(bundle, args.rid)
        if args.output.exists():
            shutil.rmtree(args.output)
        os.replace(bundle, args.output)
        print(f"Verified {manifest['version']} {args.rid} at {args.output}")


if __name__ == "__main__":
    main()
