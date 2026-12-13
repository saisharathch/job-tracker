import json
import tempfile
import unittest
from pathlib import Path
from scripts.check_public_build import check


class PublicLaunchBoundaryTests(unittest.TestCase):
    def test_build_allowlist_rejects_private_assets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "assets").mkdir()
            for name in ("index.html", "robots.txt", "_headers", "assets/main.js", "manifest.webmanifest", "icon-192.png", "icon-512.png"):
                (root / name).write_text("test")
            (root / "jobs.json").write_text(json.dumps({"version": 1, "generated_at": None, "jobs": []}))
            check(root)
            (root / "private.json").write_text("{}")
            with self.assertRaises(ValueError):
                check(root)
            (root / "private.json").unlink()
            (root / "jobs.json").write_text(json.dumps({"version": 1, "generated_at": None, "jobs": [{"notes": "private"}]}))
            with self.assertRaises(ValueError):
                check(root)
