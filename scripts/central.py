#!/usr/bin/env python3
"""Validate, bundle, and upload a Maven repository to Central Portal."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

CLASSIFIERS = ("linux-x86_64", "linux-aarch64", "osx-x86_64", "osx-aarch64", "windows-x86_64")
GROUP = Path("io/github/maxrev-dev")
PORTAL = "https://central.sonatype.com/api/v1/publisher"


def expected_artifacts(version):
    if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", version):
        raise ValueError("Central releases require a GDAL_VERSION.N version")
    result = []
    for name in ("gdal", "gdal-natives", "gdal-all"):
        base = GROUP / name / version
        result.extend(base / f"{name}-{version}{suffix}" for suffix in
                      (".pom", ".jar", "-sources.jar", "-javadoc.jar"))
        if name == "gdal-natives":
            result.extend(base / f"{name}-{version}-{classifier}.jar" for classifier in CLASSIFIERS)
    return result


def validate_repository(repo, version, signed=False):
    repo = Path(repo)
    paths = expected_artifacts(version)
    for relative in paths:
        file = repo / relative
        if not file.is_file() or file.is_symlink():
            raise ValueError("missing publication artifact: " + str(relative))
        digests = {name: hashlib.new(name) for name in ("md5", "sha1", "sha256")}
        with file.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                for digest in digests.values():
                    digest.update(block)
        for name, digest in digests.items():
            checksum = Path(str(file) + "." + name)
            if not checksum.is_file() or checksum.read_text().strip().lower() != digest.hexdigest():
                raise ValueError("checksum mismatch or missing checksum: " + str(checksum))
        if file.suffix == ".jar":
            with zipfile.ZipFile(file) as jar:
                if jar.testzip() is not None:
                    raise ValueError("invalid JAR: " + str(relative))
        else:
            pom = ET.parse(file).getroot()
            tag = lambda name: pom.findtext("{*}" + name)
            if tag("groupId") != "io.github.maxrev-dev" or tag("version") != version or tag("artifactId") != relative.parts[-3]:
                raise ValueError("unexpected POM coordinates: " + str(relative))
            if not all(tag(field) for field in ("name", "description", "url")) or any(
                    pom.find("{*}" + field) is None for field in ("licenses", "developers", "scm")):
                raise ValueError("missing required POM metadata: " + str(relative))
        if signed:
            signature = Path(str(file) + ".asc")
            if not signature.is_file() or not signature.read_text().startswith("-----BEGIN PGP SIGNATURE-----"):
                raise ValueError("missing armored signature: " + str(relative))
    return paths


def create_bundle(repo, version, output):
    repo = Path(repo)
    paths = validate_repository(repo, version, signed=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        for relative in paths:
            for suffix in ("", ".md5", ".sha1", ".sha256", ".asc"):
                entry = Path(str(relative) + suffix)
                archive.write(repo / entry, entry.as_posix())
    if Path(output).stat().st_size >= 1_000_000_000:
        raise ValueError("Central Portal bundle exceeds the 1 GB upload limit")
    validate_bundle(output, version)


def validate_bundle(path, version):
    paths = expected_artifacts(version)
    names = {str(item).replace(os.sep, "/") + suffix for item in paths
             for suffix in ("", ".md5", ".sha1", ".sha256", ".asc")}
    path = Path(path)
    if not path.is_file() or path.stat().st_size >= 1_000_000_000:
        raise ValueError("missing or oversized Central Portal bundle")
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) != len(names) or {entry.filename for entry in entries} != names:
            raise ValueError("Central Portal bundle contents do not match the expected publication")
        if any(entry.compress_type != zipfile.ZIP_STORED for entry in entries):
            raise ValueError("Central Portal bundle must use uncompressed entries")
        for relative in paths:
            name = relative.as_posix()
            digests = {algorithm: hashlib.new(algorithm) for algorithm in ("md5", "sha1", "sha256")}
            with archive.open(name) as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    for digest in digests.values():
                        digest.update(block)
            for algorithm, digest in digests.items():
                if archive.read(name + "." + algorithm).decode("ascii").strip().lower() != digest.hexdigest():
                    raise ValueError("bundle checksum mismatch: " + name)
            if not archive.read(name + ".asc").startswith(b"-----BEGIN PGP SIGNATURE-----"):
                raise ValueError("bundle signature missing: " + name)


def verify_signatures(repo, version, signing_key, temporary_root="/dev/shm", require_memory=True):
    paths = validate_repository(repo, version, signed=True)
    if not signing_key:
        raise ValueError("SIGNING_KEY is required for signature verification")
    if require_memory:
        filesystem = subprocess.check_output(["stat", "-f", "-c", "%T", temporary_root], text=True).strip()
        if filesystem != "tmpfs":
            raise ValueError("GPG verification requires a memory-backed temporary directory")
    with tempfile.TemporaryDirectory(prefix="gdal-signatures-", dir=temporary_root) as temporary:
        os.chmod(temporary, 0o700)
        try:
            imported = subprocess.run(["gpg", "--batch", "--no-tty", "--homedir", temporary, "--import"],
                                      input=signing_key, text=True, capture_output=True)
            if imported.returncode:
                raise ValueError("Unable to import signing key into the temporary in-memory keyring")
            for relative in paths:
                file = Path(repo) / relative
                verified = subprocess.run(["gpg", "--batch", "--no-tty", "--homedir", temporary,
                                           "--verify", str(file) + ".asc", str(file)], capture_output=True)
                if verified.returncode:
                    raise ValueError("signature verification failed: " + str(relative))
        finally:
            subprocess.run(["gpgconf", "--homedir", temporary, "--kill", "all"], capture_output=True)


def upload(bundle, version):
    validate_bundle(bundle, version)
    user, password = os.environ.get("MAVEN_CENTRAL_USERNAME"), os.environ.get("MAVEN_CENTRAL_PASSWORD")
    if not user or not password:
        raise ValueError("Maven Central user token is missing")
    token = base64.b64encode((user + ":" + password).encode()).decode("ascii")
    query = urllib.parse.urlencode({"name": "gdal-java-" + version, "publishingType": "AUTOMATIC"})
    # Supplying the authorization header through stdin avoids exposing it in argv.
    result = subprocess.run(["curl", "--fail-with-body", "--silent", "--show-error", "--config", "-",
                             "--form", "bundle=@" + str(Path(bundle).resolve()), "--url", PORTAL + "/upload?" + query],
                            input='header = "Authorization: Bearer ' + token + '"\n',
                            text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError("Central Portal upload did not return a deployment ID; check the Portal before retrying: " + result.stderr.strip())
    deployment = result.stdout.strip()
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", deployment):
        raise RuntimeError("Unexpected Central Portal deployment ID")
    print("Central Portal deployment:", deployment, flush=True)
    deadline = time.monotonic() + 1800
    while time.monotonic() < deadline:
        url = PORTAL + "/status?" + urllib.parse.urlencode({"id": deployment})
        request = urllib.request.Request(url, data=b"", headers={"Authorization": "Bearer " + token}, method="POST")
        with urllib.request.urlopen(request, timeout=60) as response:
            status = json.load(response)
        state = status.get("deploymentState")
        print("Central Portal state:", state, flush=True)
        if state == "PUBLISHED":
            return
        if state == "FAILED":
            raise RuntimeError("Central Portal rejected deployment " + deployment + ": " + str(status.get("errors")))
        if state not in ("PENDING", "VALIDATING", "VALIDATED", "PUBLISHING"):
            raise RuntimeError("Unexpected Central Portal state for " + deployment + ": " + str(state))
        time.sleep(15)
    raise TimeoutError("Central Portal status timed out; inspect deployment " + deployment + " before retrying")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("validate", "verify-signatures", "bundle", "upload"))
    parser.add_argument("--repo", type=Path, default=Path("build/repo"))
    parser.add_argument("--version", required=True)
    parser.add_argument("--bundle", type=Path, default=Path("build/central-bundle.zip"))
    parser.add_argument("--signed", action="store_true")
    args = parser.parse_args()
    if args.command == "validate":
        print("Validated", len(validate_repository(args.repo, args.version, args.signed)), "publication artifacts")
    elif args.command == "verify-signatures":
        verify_signatures(args.repo, args.version, os.environ.get("SIGNING_KEY"))
        print("Verified all publication signatures")
    elif args.command == "bundle":
        create_bundle(args.repo, args.version, args.bundle)
        print("Created", args.bundle)
    else:
        upload(args.bundle, args.version)


if __name__ == "__main__":
    main()
