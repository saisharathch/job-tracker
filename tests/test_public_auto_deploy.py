"""Public deployment triggers and release marker regression tests; no secrets/network."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.check_public_build import check
from scripts.public_deployment import verification_files, DeploymentError
from scripts.public_release import stamp, validate_release
from scripts.prepare_public_metadata import prepare

ROOT = Path(__file__).resolve().parents[1]
AUTO = (ROOT / ".github/workflows/public-board-directory-auto.yml").read_text()
PUBLISH = (ROOT / ".github/workflows/public-board-publish.yml").read_text()
COLLECTOR = (ROOT / ".github/workflows/ats.yml").read_text()


class PublicAutoDeployTests(unittest.TestCase):
    def test_public_push_only_and_no_private_secrets(self):
        trigger, job = AUTO.split("permissions:", 1)
        self.assertIn("push:", trigger)
        self.assertIn("branches: [main]", trigger)
        self.assertIn("'website/frontend/public-board/**'", trigger)
        self.assertIn("'.github/workflows/public-board-directory-auto.yml'", trigger)
        for unwanted in ("pull_request:", "schedule:", "'website/frontend/**'", "'tracker/**'", "'README.md'"):
            self.assertNotIn(unwanted, trigger)
        self.assertIn("contents: read", job)
        self.assertIn("vars.PUBLIC_BOARD_ENABLED == 'true'", job)
        self.assertIn("vars.PUBLIC_BOARD_LISTINGS_ENABLED != 'true'", job)
        self.assertIn("vars.PUBLIC_BOARD_AUTO_DEPLOY != 'false'", job)
        self.assertIn("directory_auto: true", job)
        self.assertIn("uses: ./.github/workflows/public-board-publish.yml", job)
        self.assertNotIn("SHEET_ID", AUTO)
        self.assertNotIn("GOOGLE_CREDENTIALS", AUTO)
        self.assertNotIn("secrets: inherit", AUTO)
        self.assertIn("PUBLIC_BOARD_CLOUDFLARE_TOKEN", AUTO)

    def test_reuses_serialized_preflight_and_keeps_collector_gate(self):
        self.assertIn("group: public-job-board-publish", PUBLISH)
        self.assertIn("cancel-in-progress: false", PUBLISH)
        self.assertIn("github.ref == 'refs/heads/main'", PUBLISH)
        self.assertIn("inputs.directory_auto == true && 'refs/heads/main' || github.sha", PUBLISH)
        self.assertIn("persist-credentials: false", PUBLISH)
        self.assertIn("DIRECTORY_AUTO: ${{ inputs.directory_auto == true }}", PUBLISH)
        self.assertIn("SHEET_ID:\n        required: false", PUBLISH)
        self.assertIn("GOOGLE_CREDENTIALS:\n        required: false", PUBLISH)
        export = PUBLISH.split("name: Export only approved fresh listings", 1)[1].split("- name:", 1)[0]
        self.assertIn("inputs.directory_auto != true", export)
        self.assertIn('python -m scripts.public_release "$(git rev-parse HEAD)"', PUBLISH)
        self.assertLess(PUBLISH.index("Check public deployment readiness"), PUBLISH.index("Deploy only public output"))
        self.assertLess(PUBLISH.index("Stamp verified checkout revision"), PUBLISH.index("Check public build boundary"))
        self.assertLess(PUBLISH.index("Check public build boundary"), PUBLISH.index("Deploy only public output"))
        self.assertLess(PUBLISH.index("Deploy only public output"), PUBLISH.index("Verify production public website"))
        self.assertIn("wrangler pages deploy public-board/dist --project-name job-tracker-public --branch main", PUBLISH)
        collector = COLLECTOR.split("\n  public_board:", 1)[1]
        self.assertIn("needs: run", collector)
        self.assertIn("success()", collector)
        self.assertIn("vars.PUBLIC_BOARD_LISTINGS_ENABLED == 'true'", collector)

    def test_release_marker_is_exact_and_mode_checked(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "assets").mkdir()
            for filename in ("index.html", "_headers", "robots.txt", "manifest.webmanifest",
                             "icon-192.png", "icon-512.png", "assets/main.js"):
                (root / filename).write_text("test")
            (root / "jobs.json").write_text('{"version":1,"generated_at":null,"jobs":[]}')
            check(root)  # PR builds need no production stamp.
            with self.assertRaises(DeploymentError):
                verification_files(root)
            template = '<head><meta name="robots" content="noindex,nofollow"/></head>'
            (root / "index.html").write_text(template)
            prepare(root, "https://job-tracker-public.pages.dev", False)
            marker = stamp(root, "a"*40, False, False)
            self.assertEqual(marker, {"version":1,"revision":"a"*40,"mode":"directory","indexing":False})
            self.assertEqual(json.loads((root / "release.json").read_text()), marker)
            self.assertIn(("release.json", "/release.json"), verification_files(root))
            for invalid in (dict(marker, revision="private note"), dict(marker, token="secret"), dict(marker, indexing=1)):
                with self.assertRaises(ValueError):
                    validate_release(invalid)
            for mode, indexing in ((True, False), (False, True)):
                with self.assertRaises(ValueError):
                    stamp(root, "a"*40, mode, indexing)
            (root / "release.json").write_text(json.dumps(dict(marker, mode="listings")))
            with self.assertRaises(ValueError):
                check(root)
            (root / "index.html").write_text(template)
            prepare(root, "https://job-tracker-public.pages.dev", True)
            (root / "jobs.json").write_text('{"version":2,"generated_at":"2026-12-13T21:00:00Z","jobs":[]}')
            self.assertEqual(stamp(root, "b"*40, True, True)["mode"], "listings")
            check(root)

    def test_marker_cache_and_indexing_protection(self):
        headers = (ROOT / "website/frontend/public-board/public/_headers").read_text()
        release = headers.split("/release.json",1)[1]
        self.assertIn("Cache-Control: no-cache, must-revalidate", release)
        self.assertIn("X-Robots-Tag: noindex", release)


if __name__ == "__main__":
    unittest.main()
