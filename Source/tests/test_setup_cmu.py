"""Offline checks for the optional motion downloader. Uses no model files."""
import hashlib
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "Engine"))
import setup_cmu as cmu


class Response(io.BytesIO):
    status = 200

    def __init__(self, url, content):
        super().__init__(content)
        self.url = url

    def geturl(self):
        return self.url


class SetupCMU(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(dir=SOURCE)
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.folder = self.root / "Motion/CMU"
        self.enterContext(patch.object(cmu, "ROOT", self.root))
        self.opener = self.enterContext(patch.object(cmu, "build_opener")).return_value
        self.opener.open.side_effect = lambda url, timeout: Response(url, Path(url).stem.encode())

    def small_catalog(self):
        entries = {name: {"title": "Test", "sha256": hashlib.sha256(name.encode()).hexdigest()}
                   for name in ("02_01", "15_12")}
        self.enterContext(patch.object(cmu, "catalog", return_value=entries))

    def test_manifest_and_offline_check(self):
        (self.root / "Engine").mkdir()
        path = self.root / "Engine/cmu_clips.json"
        path.write_bytes((SOURCE / "Engine/cmu_clips.json").read_bytes())
        self.assertEqual(len(cmu.catalog()), 20)
        self.assertFalse(cmu.ready())
        self.assertFalse(self.folder.parent.exists())
        path.write_text("{}", encoding="utf8")
        with self.assertRaises(ValueError):
            cmu.install()
        self.opener.open.assert_not_called()

    def test_verify_repair_and_reuse(self):
        self.small_catalog()
        cmu.install()
        self.assertEqual([call.args[0] for call in self.opener.open.call_args_list],
                         [cmu.BASE + "/002/02_01.bvh", cmu.BASE + "/015/15_12.bvh"])
        self.assertTrue(cmu.ready())
        cmu.install()
        self.assertEqual(self.opener.open.call_count, 2)
        (self.folder / "15_12.bvh").write_bytes(b"bad")
        self.assertFalse(cmu.ready())
        cmu.install()
        self.assertEqual(self.opener.open.call_count, 3)
        self.assertTrue(cmu.ready())

    def test_failed_transfer_preserves_existing_bank(self):
        self.small_catalog()
        self.folder.mkdir(parents=True)
        unrelated = self.folder / "custom.bvh"
        unrelated.write_bytes(b"untouched")
        bank = self.folder.parent / "studio-r12.bin"
        bank.write_bytes(b"offline")
        self.opener.open.side_effect = lambda url, timeout: Response(
            url, b"02_01" if url.endswith("02_01.bvh") else b"truncated")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            cmu.install()
        self.assertFalse(cmu.ready())
        self.assertEqual(list(self.folder.iterdir()), [unrelated])
        self.assertEqual(unrelated.read_bytes(), b"untouched")
        self.assertEqual(bank.read_bytes(), b"offline")
        self.assertEqual(set(self.folder.parent.iterdir()), {bank, self.folder})

    def test_redirect_and_oversize_rejected(self):
        self.small_catalog()
        self.opener.open.side_effect = lambda url, timeout: Response("http://unexpected.invalid/", b"02_01")
        with self.assertRaisesRegex(ValueError, "Unexpected response"):
            cmu.install()
        self.opener.open.side_effect = lambda url, timeout: Response(url, b"02_01")
        with patch.object(cmu, "MAX_FILE", 4), self.assertRaisesRegex(ValueError, "too large"):
            cmu.install()
        self.assertFalse(self.folder.exists())


if __name__ == "__main__":
    unittest.main()
