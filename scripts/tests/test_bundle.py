import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.bundle import validate_bundle
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build import verify_source_archive


class BundleTest(unittest.TestCase):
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
