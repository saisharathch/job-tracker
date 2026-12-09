"""Audit all repository-defined employer entries, not just screenshots."""
import json
import re
import unittest
from pathlib import Path
from tracker import catalog, config, expansion, bulk_index, workday


class BrandCatalogTests(unittest.TestCase):
    def test_all_catalog_and_onboard_names_have_explicit_domains(self):
        file=Path(__file__).resolve().parents[1]/"frontend/src/brand-domains.ts"
        domains=json.loads(file.read_text().split("=",1)[1].strip().rstrip(";"))
        normalize=lambda name:re.sub(r"[^a-z0-9]","",name.strip().lower().replace("&","and"))
        names={r[0] for r in catalog.rows()} | {r[0] for r in config.SEED_COMPANIES}
        names|={r[0] for r in expansion.CANDIDATES} | {r[0] for r in bulk_index.COMPANIES} | set(workday.PILOT)
        missing=sorted(n for n in names if normalize(n) not in domains)
        self.assertEqual(missing,[])
        for name,domain in domains.items():
            self.assertRegex(domain,r"^[a-z0-9-]+(?:\.[a-z0-9-]+)+$")
            self.assertNotIn("myworkdayjobs.com",domain)
            self.assertNotIn("greenhouse.io",domain)
        self.assertEqual(domains["cvshealth"],"cvshealth.com")
        self.assertEqual(domains["braze"],"braze.com")
