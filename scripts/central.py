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
import urllib.error
import uuid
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


def portal_credentials():
    user, password = os.environ.get("MAVEN_CENTRAL_USERNAME"), os.environ.get("MAVEN_CENTRAL_PASSWORD")
    if not user or not password:
        raise ValueError("Maven Central user token is missing")
    token = base64.b64encode((user + ":" + password).encode()).decode("ascii")
    return token, (token, user, password)


def redact(value, secrets):
    for secret in sorted(secrets, key=len, reverse=True):
        if secret:
            value = value.replace(secret, "[redacted]")
    return value


def validate_deployment_id(deployment):
    try:
        if str(uuid.UUID(deployment)) != deployment.lower():
            raise ValueError("noncanonical UUID")
    except (ValueError, AttributeError):
        raise ValueError("Invalid Central Portal deployment ID") from None
    return deployment


def wait_for_deployment(deployment, token, secrets, stop_at_validated, accept_publishing=False):
    deadline = time.monotonic() + 1800
    retry_delay = 2
    state = None
    while time.monotonic() < deadline:
        url = PORTAL + "/status?" + urllib.parse.urlencode({"id": deployment})
        request = urllib.request.Request(url, data=b"", headers={"Authorization": "Bearer " + token}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                status = json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != 429 and not 500 <= error.code < 600:
                body = redact(error.read(1024 * 1024).decode("utf-8", errors="replace"), secrets)[:10000]
                raise RuntimeError(f"Central Portal status failed for {deployment} (HTTP {error.code}): {body}") from None
            print(f"Central Portal status HTTP {error.code}; retrying", flush=True)
            time.sleep(retry_delay)
            retry_delay = min(retry_delay * 2, 60)
            continue
        except (urllib.error.URLError, TimeoutError, OSError):
            print("Central Portal status connection failed; retrying", flush=True)
            time.sleep(retry_delay)
            retry_delay = min(retry_delay * 2, 60)
            continue
        retry_delay = 2
        state = status.get("deploymentState")
        safe_state = redact(str(state), secrets)
        print("Central Portal state:", safe_state, flush=True)
        if state == "PUBLISHED":
            return
        if state == "VALIDATED" and stop_at_validated:
            print("Validated deployment awaiting manual publication:", deployment, flush=True)
            return
        if state == "FAILED":
            raise RuntimeError("Central Portal rejected deployment " + deployment + ": " + redact(str(status.get("errors")), secrets))
        if state not in ("PENDING", "VALIDATING", "VALIDATED", "PUBLISHING"):
            raise RuntimeError("Unexpected Central Portal state for " + deployment + ": " + safe_state)
        time.sleep(15)
    if accept_publishing and state == "PUBLISHING":
        # Central accepted the publish and cannot take it back; it can take well over
        # 30 minutes to reach PUBLISHED, so don't report a successful release as failed.
        print("::warning::Central Portal is still publishing deployment " + deployment
              + "; check Maven Central later instead of publishing it again", flush=True)
        return
    raise TimeoutError("Central Portal status timed out; inspect deployment " + deployment + " before retrying")


def deployment_state(deployment, token, secrets):
    url = PORTAL + "/status?" + urllib.parse.urlencode({"id": deployment})
    request = urllib.request.Request(url, data=b"", headers={"Authorization": "Bearer " + token}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response).get("deploymentState")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def upload(bundle, version, publishing_type="USER_MANAGED"):
    validate_bundle(bundle, version)
    if publishing_type not in ("USER_MANAGED", "AUTOMATIC"):
        raise ValueError("Invalid Central Portal publishing type")
    token, secrets = portal_credentials()
    query = urllib.parse.urlencode({"name": "gdal-java-" + version, "publishingType": publishing_type})
    # Supplying the authorization header through stdin avoids exposing it in argv.
    result = subprocess.run(["curl", "--fail-with-body", "--silent", "--show-error", "--config", "-",
                             "--form", "bundle=@" + str(Path(bundle).resolve()), "--url", PORTAL + "/upload?" + query],
                            input='header = "Authorization: Bearer ' + token + '"\n',
                            text=True, capture_output=True)
    if result.returncode:
        detail = redact((result.stdout + "\n" + result.stderr).strip(), secrets)[:10000]
        raise RuntimeError("Central Portal upload did not return a deployment ID; check the Portal before retrying: " + detail)
    deployment = result.stdout.strip()
    try:
        validate_deployment_id(deployment)
    except ValueError:
        raise RuntimeError("Unexpected Central Portal deployment ID; inspect the Portal before retrying") from None
    print("Central Portal deployment:", deployment, flush=True)
    wait_for_deployment(deployment, token, secrets, stop_at_validated=publishing_type == "USER_MANAGED")


def publish_deployment(deployment):
    validate_deployment_id(deployment)
    token, secrets = portal_credentials()
    state = deployment_state(deployment, token, secrets)
    if state == "PUBLISHED":
        print("Central Portal deployment already published:", deployment, flush=True)
        return
    if state == "PUBLISHING":
        print("Central Portal deployment already publishing:", deployment, flush=True)
        wait_for_deployment(deployment, token, secrets, stop_at_validated=False, accept_publishing=True)
        return
    request = urllib.request.Request(PORTAL + "/deployment/" + deployment, data=b"",
                                     headers={"Authorization": "Bearer " + token}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=60):
            pass
    except urllib.error.HTTPError as error:
        body = redact(error.read(1024 * 1024).decode("utf-8", errors="replace"), secrets)[:10000]
        raise RuntimeError(f"Central Portal publish failed for {deployment} (HTTP {error.code}): {body}") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise RuntimeError("Central Portal publish request failed; inspect deployment " + deployment + " before retrying") from None
    print("Central Portal publish requested:", deployment, flush=True)
    wait_for_deployment(deployment, token, secrets, stop_at_validated=False, accept_publishing=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("validate", "verify-signatures", "bundle", "upload", "publish-deployment"))
    parser.add_argument("--repo", type=Path, default=Path("build/repo"))
    parser.add_argument("--version")
    parser.add_argument("--bundle", type=Path, default=Path("build/central-bundle.zip"))
    parser.add_argument("--signed", action="store_true")
    parser.add_argument("--publishing-type", choices=("USER_MANAGED", "AUTOMATIC"), default="USER_MANAGED")
    parser.add_argument("--deployment-id")
    args = parser.parse_args()
    if args.command == "publish-deployment":
        if not args.deployment_id:
            parser.error("publish-deployment requires --deployment-id")
        publish_deployment(args.deployment_id)
        return
    if not args.version:
        parser.error(args.command + " requires --version")
    if args.command == "validate":
        print("Validated", len(validate_repository(args.repo, args.version, args.signed)), "publication artifacts")
    elif args.command == "verify-signatures":
        verify_signatures(args.repo, args.version, os.environ.get("SIGNING_KEY"))
        print("Verified all publication signatures")
    elif args.command == "bundle":
        create_bundle(args.repo, args.version, args.bundle)
        print("Created", args.bundle)
    else:
        upload(args.bundle, args.version, args.publishing_type)


if __name__ == "__main__":
    main()
