import hashlib
import http.server
import json
import tempfile
import threading
import tarfile
import unittest
from unittest.mock import patch
from pathlib import Path, PureWindowsPath

from scripts.bundle import validate_bundle, release_url
import scripts.bundle as bundle
from scripts.bundle_pins import parse_sha256sums, verify_archive
from scripts.update_bundle_lock import write_release_pins
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build import cmake_paths, verify_source_archive
from version import read_version


class BundleTest(unittest.TestCase):
    def test_cmake_definitions_use_forward_slashes_for_windows_paths(self):
        bundle = PureWindowsPath(r"D:\a\gdal.java\build\bundle")
        generated = PureWindowsPath(r"D:\a\gdal.java\build\native\generated")
        library = bundle / "lib" / "gdal.lib"
        self.assertEqual([
            "-DGDAL_BUNDLE:PATH=D:/a/gdal.java/build/bundle",
            "-DGDAL_GENERATED:PATH=D:/a/gdal.java/build/native/generated",
            "-DGDAL_LIBRARY:FILEPATH=D:/a/gdal.java/build/bundle/lib/gdal.lib",
        ], cmake_paths(bundle, generated, library))
        spaced = PureWindowsPath(r"D:\build folder\bundle")
        self.assertEqual("-DGDAL_BUNDLE:PATH=D:/build folder/bundle", cmake_paths(spaced, generated, library)[0])

    def test_release_pin_update_requires_all_five_valid_hashes(self):
        version = "3.13.3.637"
        lines = "\n".join("a" * 64 + "  gdal-native-" + version + "-" + rid + ".tar.gz" for rid in bundle.RIDS)
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "gdal-native.sha256"
            write_release_pins(version, lines, target)
            original = target.read_text()
            self.assertEqual(5, len(original.splitlines()))
            with self.assertRaisesRegex(ValueError, "missing"):
                write_release_pins(version, lines.splitlines()[0], target)
            self.assertEqual(original, target.read_text())

    def test_asset_pins_cover_all_rids_and_reject_changed_archives(self):
        version = "3.13.3.637"
        digest = hashlib.sha256(b"archive").hexdigest()
        lines = "\n".join(digest + "  gdal-native-" + version + "-" + rid + ".tar.gz" for rid in bundle.RIDS)
        pins = parse_sha256sums(version, lines)
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary) / "archive.tar.gz"
            archive.write_bytes(b"archive")
            verify_archive(archive, pins["linux-x64"])
            archive.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "checksum"):
                verify_archive(archive, pins["linux-x64"])
        with self.assertRaisesRegex(ValueError, "missing"):
            parse_sha256sums(version, lines.splitlines()[0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse_sha256sums(version, lines + "\n" + lines.splitlines()[0])

    def test_release_download_uses_no_github_credentials(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            files = {
                "include/gdal.h": b"header", "share/gdal/data": b"gdal",
                "share/proj/proj.db": b"proj", "lib/gdal.so": b"library",
                "lib/proj.so": b"dependency",
            }
            for name, content in files.items():
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            manifest = {"bundleFormat": 1, "version": "3.13.3.637", "rid": "linux-x64",
                        "gdalVersion": "3.13.3", "linkNames": {"gdal": "gdal.so", "proj": "proj.so"},
                        "files": {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}}
            (source / "manifest.json").write_text(json.dumps(manifest))
            archive = root / "bundle.tar.gz"
            with tarfile.open(archive, "w:gz") as tar:
                for path in source.rglob("*"):
                    if path.is_file():
                        tar.add(path, arcname=path.relative_to(source).as_posix())
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            lock = root / "gdal-native.sha256"
            lock.write_text("\n".join(digest + "  gdal-native-3.13.3.637-" + rid + ".tar.gz" for rid in bundle.RIDS))
            received = []

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_GET(self):
                    received.append(self.headers.get("Authorization"))
                    content = archive.read_bytes()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(content)

                def log_message(self, *args):
                    pass

            server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/bundle.tar.gz"
                args = ["bundle.py", "--release", "3.13.3.637", "--rid", "linux-x64", "--output", str(root / "output")]
                with patch.object(bundle, "release_url", return_value=url), patch.object(bundle, "LOCK_FILE", lock), patch.object(sys, "argv", args), \
                        patch.dict("os.environ", {"GH_TOKEN": "do-not-send"}):
                    bundle.main()
                self.assertEqual([None], received)
                self.assertEqual(b"proj", (root / "output/share/proj/proj.db").read_bytes())
                lock.write_text("\n".join("0" * 64 + "  gdal-native-3.13.3.637-" + rid + ".tar.gz" for rid in bundle.RIDS))
                with patch.object(bundle, "release_url", return_value=url), patch.object(bundle, "LOCK_FILE", lock), \
                        patch.object(sys, "argv", args), patch.object(bundle, "extract") as extract:
                    with self.assertRaisesRegex(ValueError, "checksum"):
                        bundle.main()
                    extract.assert_not_called()
            finally:
                server.shutdown()
                thread.join()
                server.server_close()

    def test_version_file_requires_exactly_one_bundle_version(self):
        with tempfile.TemporaryDirectory() as temporary:
            version_file = Path(temporary) / "gdal-native.version"
            version_file.write_text("3.13.3.637\n")
            self.assertEqual("3.13.3.637", read_version(version_file))
            for invalid in ("", "3.13.3.637-SNAPSHOT", "3.13.3.637\n3.13.3.638"):
                version_file.write_text(invalid)
                with self.assertRaises(ValueError):
                    read_version(version_file)

    def test_release_url_uses_public_immutable_version_and_rid(self):
        self.assertEqual(
            "https://github.com/MaxRev-Dev/gdal.netcore/releases/download/"
            "native-v3.13.3.637/gdal-native-3.13.3.637-osx-arm64.tar.gz",
            release_url("3.13.3.637", "osx-arm64"),
        )
        for version in ("3.13.3.637/../other", "3.13.3.637-SNAPSHOT", ""):
            with self.assertRaises(ValueError):
                release_url(version, "osx-arm64")
        with self.assertRaises(ValueError):
            release_url("3.13.3.637", "../win-x64")

    def test_source_archive_must_match_locked_version_and_digest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / "source.tar.gz"
            archive.write_bytes(b"trusted")
            lock = root / "source.lock"
            lock.write_text("3.13.3 " + hashlib.sha256(b"trusted").hexdigest() + "\n")
            verify_source_archive(archive, "3.13.3", lock)
            archive.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "checksum"):
                verify_source_archive(archive, "3.13.3", lock)
            with self.assertRaisesRegex(ValueError, "not pinned"):
                verify_source_archive(archive, "3.14.0", lock)

    def test_rejects_corrupted_bundle_before_build(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "lib").mkdir()
            (root / "lib/gdal.so").write_bytes(b"wrong")
            (root / "manifest.json").write_text(json.dumps({
                "bundleFormat": 1, "version": "3.13.3.1", "rid": "linux-x64",
                "gdalVersion": "3.13.3", "linkNames": {"gdal": "gdal.so"},
                "files": {"lib/gdal.so": hashlib.sha256(b"right").hexdigest()},
            }))
            with self.assertRaisesRegex(ValueError, "checksum"):
                validate_bundle(root, "linux-x64")


if __name__ == "__main__":
    unittest.main()
