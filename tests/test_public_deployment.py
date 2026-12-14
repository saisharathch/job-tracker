import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from scripts import public_deployment as d
from scripts.prepare_public_metadata import prepare

URL = "https://job-tracker-public-abc.pages.dev"
ACCOUNT = "a" * 32
TOKEN = "synthetic-token"
ENV = {"PUBLIC_ENABLED": "true", "CLOUDFLARE_ACCOUNT_ID": ACCOUNT,
       "CLOUDFLARE_API_TOKEN": TOKEN}


def project(**changes):
    result = {"name": d.PROJECT, "production_branch": "main", "source": None,
              "subdomain": URL[8:]}
    result.update(changes)
    return json.dumps({"success": True, "result": result}).encode(), {}


class PublicDeploymentTests(unittest.TestCase):
    def test_disabled_and_dry_run(self):
        fetch = Mock(return_value=project())
        self.assertEqual(d.preflight({}, fetch)[:2], (False, ""))
        fetch.assert_not_called()
        self.assertEqual(d.preflight(dict(ENV, PUBLIC_ENABLED="false", DRY_RUN="true"), fetch)[:2], (False, URL))
        self.assertEqual(d.preflight(ENV, fetch)[:2], (True, URL))
        self.assertEqual(fetch.call_args.kwargs, {"token": TOKEN})

    def test_reject_wrong_project_branch_or_host(self):
        for patch in ({"name": "private-job-tracker"}, {"production_branch": "preview"},
                      {"subdomain": "private-job-tracker.pages.dev"},
                      {"subdomain": URL[8:] + ".evil.example"}, {"source": {"type": "github"}}):
            with self.subTest(patch=patch):
                with self.assertRaises(d.DeploymentError):
                    d.project_url(ACCOUNT, TOKEN, Mock(return_value=project(**patch)))
        fetch = Mock()
        with self.assertRaises(d.DeploymentError):
            d.project_url("invalid", TOKEN, fetch)
        fetch.assert_not_called()

    def test_auto_directory_never_reads_or_publishes_listing_mode(self):
        fetch = Mock()
        self.assertEqual(d.preflight(dict(ENV, DIRECTORY_AUTO="true", LISTINGS_ENABLED="true"), fetch)[:2], (False, ""))
        fetch.assert_not_called()
        fetch.return_value = project()
        self.assertEqual(d.preflight(dict(ENV, DIRECTORY_AUTO="true"), fetch)[:2], (True, URL))

    def test_listing_mode_fails_before_network_without_approvals(self):
        fetch = Mock()
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "sources.json"
            p.write_text('{"sources":[]}')
            with self.assertRaises(d.DeploymentError):
                d.preflight(dict(ENV, LISTINGS_ENABLED="true", SHEETS_CONFIGURED="true"), fetch, p)
        fetch.assert_not_called()

    def test_verify_matches_bytes_and_checks_header_without_credentials(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "assets").mkdir()
            for name in ("index.html", "robots.txt", "_headers", "assets/main.js", "manifest.webmanifest", "icon-192.png", "icon-512.png"):
                (root / name).write_text(name)
            (root / "jobs.json").write_text('{"version":1,"generated_at":null,"jobs":[]}')
            (root / "release.json").write_text(json.dumps({"version":1,"revision":"a"*40,"mode":"directory","indexing":False}))
            (root / "index.html").write_text('<head><meta name="robots" content="noindex,nofollow"/></head>')
            prepare(root, URL, False)
            headers = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "frame-ancestors 'none'"}
            def serve(url):
                path = url.removeprefix(URL).split("?")[0]
                return (root / (path.removeprefix("/") + "index.html" if path.endswith("/") else path.removeprefix("/"))).read_bytes(), headers
            fetch = Mock(side_effect=serve)
            self.assertEqual(d.verify(URL, root, fetch, lambda _: None), 58)
            self.assertTrue(any("/companies/walmart/?release=" in call.args[0] for call in fetch.call_args_list))
            self.assertTrue(all(not call.kwargs for call in fetch.call_args_list))
            self.assertTrue(any("/release.json?release=" in call.args[0] for call in fetch.call_args_list))
            bad = Mock(return_value=(b"not deployed", headers))
            pause = Mock()
            with self.assertRaises(d.DeploymentError):
                d.verify(URL, root, bad, pause)
            self.assertEqual(bad.call_count, d.ATTEMPTS)
            self.assertEqual(pause.call_count, d.ATTEMPTS - 1)
            with self.assertRaises(d.DeploymentError):
                d.verify("https://private-job-tracker.pages.dev", root, bad, pause)
            # An enabled auth release must also read back the exact generated
            # CSP and popup-compatible COOP, rather than merely frame-ancestors.
            auth_policy = "default-src 'self'; frame-ancestors 'none'; frame-src https://public-test-project.firebaseapp.com"
            (root / "_headers").write_text("/*\n  Content-Security-Policy: " + auth_policy + "\n")
            headers["Content-Security-Policy"] = auth_policy
            headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
            self.assertEqual(d.verify(URL, root, fetch, lambda _: None), 58)
            headers["Cross-Origin-Opener-Policy"] = "same-origin"
            with self.assertRaises(d.DeploymentError):
                d.verify(URL, root, fetch, lambda _: None)
            headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
            headers["Content-Security-Policy"] = auth_policy + "; script-src *"
            with self.assertRaises(d.DeploymentError):
                d.verify(URL, root, fetch, lambda _: None)
            no_headers = Mock(side_effect=lambda url: (serve(url)[0], {}))
            with self.assertRaises(d.DeploymentError):
                d.verify(URL, root, no_headers, lambda _: None)


if __name__ == "__main__":
    unittest.main()
