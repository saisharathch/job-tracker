"""Keep company links aligned with known tracker source URLs."""
import json
import re
import unittest
from pathlib import Path
from tracker import catalog, config, bulk_index, workday

def normalize(name):
    return re.sub(r"[^a-z0-9]", "", name.lower().replace("&", "and"))

class CareerCatalogTests(unittest.TestCase):
    def test_all_configured_source_names_have_career_links(self):
        path = Path(__file__).resolve().parents[1] / "frontend/src/career-links.ts"
        data = path.read_text().split("export const careerPages:Record<string,string> = ", 1)[1].split(";\n", 1)[0]
        pages = json.loads(data)
        names = {r[0] for r in catalog.rows() if r[1]}
        names.update(r[0] for r in config.SEED_COMPANIES)
        names.update(r[0] for r in bulk_index.COMPANIES)
        names.update(workday.PILOT)
        self.assertFalse(sorted(n for n in names if normalize(n) not in pages))
        self.assertTrue(all(v.startswith("https://") for v in pages.values()))
