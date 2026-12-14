"""Configuration-only backup checks: synthetic values, no production access."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BackupConfigTests(unittest.TestCase):
    def test_readiness_reports_missing_and_malformed_without_values(self):
        with TemporaryDirectory(dir=ROOT) as folder:
            summary = Path(folder) / "summary"
            url = "postgresql://synthetic.invalid/test"
            key = "a" * 64
            for db, secret, expected in ((url, "", "BACKUP_ENCRYPTION_KEY is not configured"),
                                          (url, "invalid", "must be 64 hexadecimal characters"),
                                          ("", key, "DATABASE_URL is not configured"),
                                          (url, key, "No database connection")):
                result = run(["bash", str(ROOT / "scripts/backup_config.sh")],
                             env={"DATABASE_URL": db, "BACKUP_ENCRYPTION_KEY": secret,
                                  "GITHUB_STEP_SUMMARY": str(summary)}, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0 if db and secret == key else 1)
                self.assertIn(expected, result.stdout)
                self.assertNotIn(url, result.stdout)
                self.assertNotIn(key, result.stdout)
            self.assertIn("No database connection", summary.read_text())

    def test_workflow_configuration_only_skips_dump_and_upload(self):
        workflow = (ROOT / ".github/workflows/database-backup.yml").read_text()
        for name in ("Stream private schema into authenticated encryption", "Upload encrypted backup only"):
            step = workflow.split("- name: " + name, 1)[1].split("- name:", 1)[0]
            self.assertIn("inputs.configuration_only != true", step)
        self.assertIn("No backup created or restored", workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
