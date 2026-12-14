import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree as ET

from scripts.check_public_build import check
from scripts.prepare_public_metadata import prepare
from scripts.public_company_pages import company_entries, company_path, slug

URL = "https://job-tracker-public.pages.dev"
TEMPLATE = '<html><head><meta name="robots" content="noindex,nofollow"/><link href="/assets/main.css"/></head><body><div id="root"></div></body></html>'


class CompanyPageTests(TestCase):
    def test_all_pages_use_catalog_and_opt_in_indexing(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "assets").mkdir()
            for name in ("_headers", "assets/main.js", "assets/main.css", "manifest.webmanifest", "icon-192.png", "icon-512.png"):
                (root / name).write_text("fixture")
            (root / "jobs.json").write_text(json.dumps({"version":1,"generated_at":None,"jobs":[]}))
            for indexing in (False, True):
                (root / "index.html").write_text(TEMPLATE)
                prepare(root, URL, indexing)
                entries = company_entries()
                self.assertEqual(len(entries), 50)
                self.assertEqual(slug("Hims & Hers"), "hims-and-hers")
                self.assertEqual(slug("Lowe's"), "lowes")
                for key, entry in entries:
                    path = company_path(key)
                    body = (root / path.strip("/") / "index.html").read_text()
                    self.assertIn("Visit official careers", body)
                    self.assertIn('href="/assets/main.css"', body)
                    self.assertNotIn("JobPosting", body)
                    self.assertNotIn("<script", body)
                    self.assertIn(path, (root / "index.html").read_text())
                    self.assertEqual('rel="canonical"' in body, indexing)
                    self.assertIn('content="index,follow"' if indexing else 'content="noindex,nofollow"', body)
                if indexing:
                    locs = [n.text for n in ET.parse(root / "sitemap.xml").iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
                    self.assertEqual(set(locs), {URL+"/", *(URL+company_path(key) for key,_ in entries)})
                check(root)
            page = root / "companies/walmart/index.html"
            original = page.read_text()
            page.write_text(original + "private data")
            with self.assertRaises(ValueError):
                check(root)
            page.write_text(original)
            page.unlink()
            with self.assertRaises(ValueError):
                check(root)
