import json
from datetime import date
from pathlib import Path
import unittest
from scripts import coursera_source_probe as probe

TODAY = date(2026, 12, 25)
ALLOW = "User-agent: *\nDisallow:\n"
DETAIL = probe.ORIGIN + "/jobs/engineer-us"


def posting(**kwargs):
    return {"@type": "JobPosting", "hiringOrganization": {"name": "Coursera"},
            "identifier": {"value": "req-1"}, "title": "Engineer", "description": "Example description",
            "url": DETAIL, "validThrough": "2027-01-01", **kwargs}


def html(data):
    return '<script type="application/ld+json">' + json.dumps(data) + '</script>'


class Fake:
    def __init__(self, robots=(200, "text/plain", ALLOW), pages=None):
        self.calls = []
        self.responses = {probe.ROBOTS: robots, **(pages or {})}

    def __call__(self, url):
        self.calls.append(url)
        return self.responses.get(url, (404, "", ""))


class CourseraProbeTests(unittest.TestCase):
    def test_canonical_only(self):
        self.assertEqual(probe.detail_url("/jobs/engineer-us?utm_source=x", probe.ORIGIN), DETAIL)
        for path in ("https://careers.coursera.com.evil/jobs/engineer-us",
                     "https://evil@careers.coursera.com/jobs/engineer-us",
                     "http://careers.coursera.com/jobs/engineer-us", "/jobs/search", "/jobs/search/careers",
                     "/jobs/engineer-us#fragment", "/jobs/engineer%2fus", "/jobs/apply",
                     "https://careers.coursera.com:443/jobs/engineer-us", "mailto:test@example.org"):
            self.assertIsNone(probe.detail_url(path, probe.ORIGIN), path)

    def test_robots_failure_stops_all_network(self):
        for response in ((403, "", ""), (404, "", ""), (200, "text/html", ALLOW),
                         (200, "text/plain", "error"), (302, "", "")):
            fake = Fake(robots=response)
            report = probe.run_probe(fake, TODAY)
            self.assertEqual(fake.calls, [probe.ROBOTS])
            self.assertEqual(report["state"], "blocked")

    def test_robots_denial_and_rate_limits(self):
        for policy in ("User-agent: *\nDisallow: /jobs", ALLOW + "Crawl-delay: 5\n",
                       ALLOW + "Request-rate: 1/20\n"):
            fake = Fake(robots=(200, "text/plain", policy))
            self.assertEqual(probe.run_probe(fake, TODAY)["state"], "blocked")
            self.assertEqual(fake.calls, [probe.ROBOTS])

    def test_empty_results_not_success(self):
        fake = Fake(pages={p: (200, "text/html", "No results found") for p in probe.SEARCH_PAGES})
        report = probe.run_probe(fake, TODAY)
        self.assertEqual(report["state"], "blocked")
        self.assertEqual(report["requests"], 3)
        self.assertEqual(report["candidate_links"], 0)

    def test_bounded_sample_and_no_external_navigation(self):
        links = "".join(f'<a href="/jobs/test-{i:02}">Job</a>' for i in range(20))
        links += '<a href="https://other.example/jobs/test-0">Other</a>'
        pages = {p: (200, "text/html", links) for p in probe.SEARCH_PAGES}
        for i in range(4):
            url = probe.ORIGIN + f"/jobs/test-{i:02}"
            pages[url] = (200, "text/html", html(posting(url=url)))
        fake = Fake(pages=pages)
        report = probe.run_probe(fake, TODAY)
        self.assertEqual(report["candidate_links"], 20)
        self.assertEqual(report["details_sampled"], 4)
        self.assertEqual(report["requests"], 7)
        self.assertEqual(report["state"], "sample evidence only")
        self.assertIn("No complete coverage", probe.render(report))

    def test_details_denied_by_robots(self):
        fake = Fake(robots=(200, "text/plain", ALLOW+"Disallow: /jobs/engineer-us\n"),
                    pages={p: (200, "text/html", '<a href="/jobs/engineer-us">Job</a>') for p in probe.SEARCH_PAGES})
        report = probe.run_probe(fake, TODAY)
        self.assertNotIn(DETAIL, fake.calls)
        self.assertEqual(report["state"], "blocked")

    def test_structured_sample_validation(self):
        for data, expected in (
            (posting(hiringOrganization={"name": "Other"}), "Employer identity unconfirmed"),
            (posting(identifier=None), "Requisition identity missing"),
            (posting(description=""), "Required fields missing"),
            (posting(url="https://evil.example/jobs/engineer-us"), "Listing URL mismatch"),
            (posting(validThrough="2026-12-24"), "Expired structured posting"),
            (posting(validThrough="unknown"), "Invalid expiration date"),
            ([posting(), posting()], "No unique JobPosting"),
            (posting(), "Structured sample only"),
        ):
            self.assertEqual(probe.sample_status(probe.Page(html(data), DETAIL), DETAIL, TODAY), expected)

    def test_no_partial_success_if_search_error(self):
        fake = Fake(pages={probe.SEARCH_PAGES[0]: (200, "text/html", '<a href="/jobs/engineer-us">Job</a>'),
                           DETAIL: (200, "text/html", html(posting()))})
        report = probe.run_probe(fake, TODAY)
        self.assertEqual(report["state"], "blocked")
        self.assertEqual(report["outcomes"]["Structured sample only"], 1)

    def test_workflow_secret_free_and_live_main_only(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/coursera-source-recovery.yml"
        workflow = path.read_text()
        self.assertNotIn("secrets.", workflow)
        self.assertIn("contents: read", workflow)
        self.assertIn("github.ref == 'refs/heads/main' && inputs.live == true", workflow)
        self.assertIn("default: false", workflow)
        self.assertNotIn("continue-on-error", workflow)


if __name__ == "__main__":
    unittest.main()
