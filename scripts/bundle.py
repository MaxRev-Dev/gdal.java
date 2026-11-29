#!/usr/bin/env python3
"""Fetch and verify a gdal.netcore native SDK without building GDAL."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
import tempfile
import urllib.request

try:
    from .bundle_pins import RIDS, parse_sha256sums, verify_archive
except ImportError:
    from bundle_pins import RIDS, parse_sha256sums, verify_archive

LOCK_FILE = Path(__file__).resolve().parent.parent / "gdal-native.sha256"


def release_url(version, rid):
    if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", version) or rid not in RIDS:
        raise ValueError("invalid release version or RID")
    filename = f"gdal-native-{version}-{rid}.tar.gz"
    return f"https://github.com/MaxRev-Dev/gdal.netcore/releases/download/native-v{version}/{filename}"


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
                archive = temp / "bundle.tar.gz"
                pins = parse_sha256sums(args.release, LOCK_FILE.read_text(encoding="ascii"))
                urllib.request.urlretrieve(release_url(args.release, args.rid), archive)
                verify_archive(archive, pins[args.rid])
            extract(archive, bundle)
        manifest = validate_bundle(bundle, args.rid)
        if args.release and manifest["version"] != args.release:
            raise ValueError("release version does not match bundle manifest")
        if args.output.exists():
            shutil.rmtree(args.output)
        os.replace(bundle, args.output)
        print(f"Verified {manifest['version']} {args.rid} at {args.output}")


if __name__ == "__main__":
    main()
