import hashlib
import http.server
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import zipfile

from scripts.central import create_bundle, expected_artifacts, validate_bundle, validate_repository
import scripts.central as central
from scripts.verify_ci_run import validate_ci_run


class CentralBundleTest(unittest.TestCase):
    def test_transient_status_connection_failures_are_retried(self):
        responses = [urllib.error.URLError("temporary outage"),
                     io.BytesIO(b'{"deploymentState":"VALIDATED"}')]
        with patch.object(central.urllib.request, "urlopen", side_effect=responses), \
                patch.object(central.time, "sleep") as sleep:
            central.wait_for_deployment("11111111-1111-1111-1111-111111111111", "test-token", (), True)
        sleep.assert_called_once_with(2)

    def test_slow_publish_is_not_reported_as_failed(self):
        clock = iter([0, 0, 1801])
        with patch.object(central.urllib.request, "urlopen", return_value=io.BytesIO(b'{"deploymentState":"PUBLISHING"}')), \
                patch.object(central.time, "monotonic", side_effect=lambda: next(clock)), \
                patch.object(central.time, "sleep"):
            central.wait_for_deployment("11111111-1111-1111-1111-111111111111", "test-token", (), False,
                                        accept_publishing=True)

    def test_upload_still_times_out_while_publishing(self):
        clock = iter([0, 0, 1801])
        with patch.object(central.urllib.request, "urlopen", return_value=io.BytesIO(b'{"deploymentState":"PUBLISHING"}')), \
                patch.object(central.time, "monotonic", side_effect=lambda: next(clock)), \
                patch.object(central.time, "sleep"), \
                self.assertRaises(TimeoutError):
            central.wait_for_deployment("11111111-1111-1111-1111-111111111111", "test-token", (), False)

    def test_already_published_deployment_is_not_published_again(self):
        requests = []

        def urlopen(request, timeout):
            requests.append(request.full_url)
            return io.BytesIO(b'{"deploymentState":"PUBLISHED"}')

        with patch.object(central.urllib.request, "urlopen", side_effect=urlopen), \
                patch.dict("os.environ", {"MAVEN_CENTRAL_USERNAME": "u", "MAVEN_CENTRAL_PASSWORD": "p"}):
            central.publish_deployment("11111111-1111-1111-1111-111111111111")
        self.assertEqual(1, len(requests))
        self.assertIn("/status?", requests[0])

    def test_release_accepts_only_successful_same_commit_ci_runs(self):
        run = {"repository": {"full_name": "MaxRev-Dev/gdal.java"},
               "head_repository": {"full_name": "MaxRev-Dev/gdal.java"},
               "head_sha": "abc123", "head_branch": "main", "path": ".github/workflows/ci.yml",
               "event": "push", "status": "completed", "conclusion": "success"}
        validate_ci_run(run, "MaxRev-Dev/gdal.java", "abc123")
        validate_ci_run(dict(run, event="workflow_dispatch"), "MaxRev-Dev/gdal.java", "abc123")
        for field, value in (("head_sha", "other"), ("path", ".github/workflows/release.yml"),
                             ("event", "pull_request"), ("status", "in_progress"), ("conclusion", "failure"),
                             ("head_repository", {"full_name": "attacker/fork"}), ("head_branch", "feature")):
            bad = dict(run, **{field: value})
            with self.assertRaises(ValueError, msg=field):
                validate_ci_run(bad, "MaxRev-Dev/gdal.java", "abc123")

    def test_rejects_missing_or_modified_publication_files(self):
        version = "3.13.3.637"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = expected_artifacts(version)
            for relative in paths:
                file = root / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                if file.suffix == ".jar":
                    with zipfile.ZipFile(file, "w") as jar:
                        jar.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\n")
                else:
                    artifact = file.name.removesuffix("-" + version + ".pom")
                    file.write_text(f"<project><groupId>io.github.maxrev-dev</groupId><artifactId>{artifact}</artifactId>"
                                    f"<version>{version}</version><name>GDAL</name><description>GDAL</description>"
                                    "<url>https://example.invalid</url><licenses><license><name>MIT</name></license></licenses>"
                                    "<developers><developer><id>developer</id></developer></developers>"
                                    "<scm><url>https://example.invalid</url></scm></project>")
                for algorithm in ("md5", "sha1", "sha256"):
                    Path(str(file) + "." + algorithm).write_text(hashlib.new(algorithm, file.read_bytes()).hexdigest())
            validate_repository(root, version, signed=False)
            for relative in paths:
                Path(str(root / relative) + ".asc").write_text("-----BEGIN PGP SIGNATURE-----\ntest\n")
            archive = root / "central.zip"
            create_bundle(root, version, archive)
            validate_bundle(archive, version)
            requests = []
            state = {"status_calls": 0, "fail_upload": False}

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_POST(self):
                    requests.append((self.path, self.headers.get("Authorization"), self.headers.get("Content-Type")))
                    self.rfile.read(int(self.headers.get("Content-Length", "0")))
                    if self.path.startswith("/upload?") and state["fail_upload"]:
                        self.send_response(400)
                        self.end_headers()
                        self.wfile.write(b"quota exceeded test_secret_pass dGVzdF91c2VyOnRlc3Rfc2VjcmV0X3Bhc3M=")
                        return
                    if self.path.startswith("/status?"):
                        state["status_calls"] += 1
                        if state["status_calls"] == 1:
                            self.send_response(503)
                            self.end_headers()
                            return
                    self.send_response(201 if self.path.startswith("/upload?") else 200)
                    self.end_headers()
                    if self.path.startswith("/upload?"):
                        self.wfile.write(b"11111111-1111-1111-1111-111111111111")
                    elif self.path.startswith("/status?"):
                        self.wfile.write(json.dumps({"deploymentState": "VALIDATED" if state["status_calls"] in (2, 3) else "PUBLISHED"}).encode())

                def log_message(self, *args):
                    pass

            server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                with patch.object(central, "PORTAL", f"http://127.0.0.1:{server.server_port}"), \
                        patch.dict("os.environ", {"MAVEN_CENTRAL_USERNAME": "test_user", "MAVEN_CENTRAL_PASSWORD": "test_secret_pass"}), \
                        patch.object(central.time, "sleep"):
                    central.upload(archive, version)
                    self.assertEqual(3, len(requests))
                    self.assertIn("publishingType=USER_MANAGED", requests[0][0])
                    self.assertEqual("Bearer dGVzdF91c2VyOnRlc3Rfc2VjcmV0X3Bhc3M=", requests[0][1])
                    self.assertTrue(requests[0][2].startswith("multipart/form-data;"))
                    central.publish_deployment("11111111-1111-1111-1111-111111111111")
                    self.assertTrue(requests[3][0].startswith("/status?"))
                    self.assertTrue(requests[4][0].startswith("/deployment/11111111-"))
                    with self.assertRaises(ValueError):
                        central.publish_deployment("../bad")
                    state["fail_upload"] = True
                    with self.assertRaisesRegex(RuntimeError, "quota exceeded") as caught:
                        central.upload(archive, version, "AUTOMATIC")
                    self.assertIn("publishingType=AUTOMATIC", requests[-1][0])
                    self.assertNotIn("test_secret_pass", str(caught.exception))
                    self.assertNotIn("dGVzdF91c2VyOnRlc3Rfc2VjcmV0X3Bhc3M=", str(caught.exception))
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
            with zipfile.ZipFile(archive, "a") as zip_file:
                zip_file.writestr("unexpected", b"extra")
            with self.assertRaisesRegex(ValueError, "contents"):
                validate_bundle(archive, version)
            first = root / paths[0]
            first.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "checksum"):
                validate_repository(root, version, signed=False)
            first.unlink()
            with self.assertRaisesRegex(ValueError, "missing"):
                validate_repository(root, version, signed=False)


if __name__ == "__main__":
    unittest.main()
