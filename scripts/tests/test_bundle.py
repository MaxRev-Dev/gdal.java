import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.bundle import validate_bundle


class BundleTest(unittest.TestCase):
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
