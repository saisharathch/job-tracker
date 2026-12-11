import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from tracker import link_health as health

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)
URL = "https://job-boards.greenhouse.io/acme/jobs/123"


class Response:
    def __init__(self, status, content=b""):
        self.status_code = status
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, size):
        yield self.content


class LinkHealthTests(unittest.TestCase):
    def test_native_identity_and_tracking(self):
        for key, url in [
            ("greenhouse:acme:123", URL),
            ("lever:acme:abc-123", "https://jobs.lever.co/acme/abc-123"),
            ("ashby:acme.io:abc-123", "https://jobs.ashbyhq.com/acme.io/abc-123"),
            ("smartrecruiters:Acme:123", "https://jobs.smartrecruiters.com/Acme/123"),
        ]:
            self.assertEqual(health.listing_url({"job_key": key, "job_url": url + "?utm_source=test"}), url)

    def test_reject_unsafe_or_different_listing(self):
        for url in [URL + "?redirect=https://other.example", URL + "/apply",
                    URL.replace("123", "456"), URL.replace("/acme/", "/other/"),
                    URL.replace("https:", "http:"), URL.replace(".io/", ".io.evil/"),
                    URL.replace(".io/", ".io:443/"), URL.replace(".io/", ".io@evil/"),
                    URL.replace("/acme/", "/%2e%2e/"), URL + "#fragment",
                    "https://careers.walmart.com/us/en/job/123", URL + "\\x"]:
            self.assertEqual(health.listing_url({"job_key": "greenhouse:acme:123", "job_url": url}), "", url)

    def test_repeated_missing_requires_separate_observations(self):
        first = health.record("k", "Acme", URL, "Missing HTTP 404/410", None, NOW)
        early = health.record("k", "Acme", URL, "Missing HTTP 404/410", first, NOW + timedelta(hours=1))
        self.assertEqual(early[5], 1)
        second = health.record("k", "Acme", URL, "Missing HTTP 404/410", first, NOW + timedelta(hours=6))
        self.assertEqual(second[4], "Review repeated missing")
        recovered = health.record("k", "Acme", URL, "Reachable (not vacancy proof)", second, NOW)
        self.assertEqual(recovered[5], 0)
        changed = health.record("k", "Acme", URL + "/", "Missing HTTP 404/410", second, NOW + timedelta(days=1))
        self.assertEqual(changed[5], 1)

    def test_robots_and_redirects_never_followed(self):
        get = Mock(side_effect=[Response(200, b"User-agent: *\nDisallow: /acme/jobs/123"),
                                Response(302)])
        auditor = health.Auditor(get, pause=lambda _: None)
        self.assertEqual(auditor.check(URL), "Robots disallowed")
        self.assertEqual(auditor.check(URL.replace("123", "456")), "Redirect review")
        self.assertEqual(get.call_count, 2)
        self.assertTrue(all(not call.kwargs["allow_redirects"] for call in get.call_args_list))

    def test_429_blocks_host_and_never_marks_missing(self):
        get = Mock(side_effect=[Response(404), Response(429)])
        auditor = health.Auditor(get, pause=lambda _: None)
        self.assertEqual(auditor.check(URL), "Access temporarily deferred")
        self.assertIsNone(auditor.check(URL.replace("123", "456")))
        self.assertEqual(get.call_count, 2)

    def test_host_and_global_budget(self):
        get = Mock(side_effect=[Response(404)] + [Response(200)] * 3)
        auditor = health.Auditor(get, pause=lambda _: None)
        for _ in range(health.HOST_CAP):
            self.assertEqual(auditor.check(URL), "Reachable (not vacancy proof)")
        self.assertIsNone(auditor.check(URL))
        auditor.http_count = health.MAX_HTTP - 1
        self.assertIsNone(auditor.check("https://jobs.lever.co/acme/123"))
        self.assertEqual(get.call_count, 4)

    def test_due_rotation_and_prune_changed_identity(self):
        prior = {"a": health.record("a", "Acme", URL, "Reachable (not vacancy proof)", None, NOW),
                 "obsolete": health.record("obsolete", "Acme", URL, "Missing HTTP 404/410", None, NOW)}
        candidates = {"a": ("Acme", URL), "b": ("Acme", URL.replace("123", "456"))}
        auditor = Mock()
        auditor.check.return_value = "Missing HTTP 404/410"
        state, checked, deferred, counts = health.audit(candidates, prior, NOW, auditor)
        self.assertEqual((checked, deferred), (1, 0))
        self.assertEqual(set(state), {"a", "b"})
        self.assertEqual(counts["Missing HTTP 404/410"], 1)
        auditor.check.assert_called_once_with(candidates["b"][1])
        self.assertEqual(prior["a"], state["a"])

    def test_due_missing_recheck_gets_priority(self):
        first = health.record("z", "Acme", URL, "Missing HTTP 404/410", None, NOW)
        candidates = {"a": ("Acme", URL), "z": ("Acme", URL)}
        self.assertEqual(health.due_jobs(candidates, {"z": first}, NOW + timedelta(hours=6))[0][0], "z")

    def test_network_failure_does_not_claim_missing(self):
        auditor = health.Auditor(Mock(side_effect=OSError()), pause=lambda _: None)
        self.assertEqual(auditor.check(URL), "Temporary connection failure")
        self.assertIsNone(auditor.check(URL))


if __name__ == "__main__":
    unittest.main()
