import hashlib
import http.server
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

from scripts.central import create_bundle, expected_artifacts, validate_bundle, validate_repository
import scripts.central as central
from scripts.verify_ci_run import validate_ci_run


class CentralBundleTest(unittest.TestCase):
    def test_release_accepts_only_successful_same_commit_ci_runs(self):
        run = {"repository": {"full_name": "MaxRev-Dev/gdal.java"},
               "head_repository": {"full_name": "MaxRev-Dev/gdal.java"},
               "head_sha": "abc123", "path": ".github/workflows/ci.yml",
               "event": "push", "status": "completed", "conclusion": "success"}
        validate_ci_run(run, "MaxRev-Dev/gdal.java", "abc123")
        for field, value in (("head_sha", "other"), ("path", ".github/workflows/release.yml"),
                             ("event", "pull_request"), ("status", "in_progress"), ("conclusion", "failure"),
                             ("head_repository", {"full_name": "attacker/fork"})):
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

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_POST(self):
                    requests.append((self.path, self.headers.get("Authorization"), self.headers.get("Content-Type")))
                    self.rfile.read(int(self.headers.get("Content-Length", "0")))
                    self.send_response(201 if self.path.startswith("/upload?") else 200)
                    self.end_headers()
                    if self.path.startswith("/upload?"):
                        self.wfile.write(b"11111111-1111-1111-1111-111111111111")
                    else:
                        self.wfile.write(json.dumps({"deploymentState": "PUBLISHED"}).encode())

                def log_message(self, *args):
                    pass

            server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                with patch.object(central, "PORTAL", f"http://127.0.0.1:{server.server_port}"), \
                        patch.dict("os.environ", {"MAVEN_CENTRAL_USERNAME": "user", "MAVEN_CENTRAL_PASSWORD": "pass"}):
                    central.upload(archive, version)
                self.assertEqual(2, len(requests))
                self.assertIn("publishingType=AUTOMATIC", requests[0][0])
                self.assertEqual("Bearer dXNlcjpwYXNz", requests[0][1])
                self.assertTrue(requests[0][2].startswith("multipart/form-data;"))
                self.assertEqual("Bearer dXNlcjpwYXNz", requests[1][1])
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
