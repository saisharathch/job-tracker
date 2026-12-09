"""Phase 35 compensation parser: only bounded, comparable source evidence."""
import unittest
from decimal import Decimal
from website.salary import parse_salary, salary_overlaps

class SalaryTests(unittest.TestCase):
    def test_source_formats_and_periods(self):
        cases = {
            "$120,000–$150,000/year": (120000, 150000, "annual"),
            "USD 125k to USD 175k per year": (125000, 175000, "annual"),
            "US$100K - $142.5K annually": (100000, 142500, "annual"),
            "$45.50-$72.25/hour": (Decimal("45.50"), Decimal("72.25"), "hourly"),
            "$50/hr": (50, 50, "hourly"),
            "$120,000–$150,000": (120000, 150000, "unspecified"),
            "$120,000": (120000, 120000, "unspecified"),
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(parse_salary(raw), expected)

    def test_reject_ambiguous_or_malformed_pay(self):
        for raw in (None, "", "not specified", "120000", "CAD $120k-$150k/year",
                    "$120k-€150k", "£100k-£150k", "$150k-$120k", "$12,00",
                    "$120k-$150k/month", "$0", "$10000001", "$50/hr-$120k/year",
                    "$120k-$150k plus equity", "$100k-$200k AUD", "$100k+",
                    "$100k-$200k (depending on location)", "9"*201):
            with self.subTest(raw=raw):
                self.assertIsNone(parse_salary(raw))

    def test_overlap_and_period_isolation(self):
        stated = parse_salary("$120k-$150k/year")
        self.assertTrue(salary_overlaps(stated, "annual", 150000, 180000))
        self.assertTrue(salary_overlaps(stated, "annual", None, 120000))
        self.assertFalse(salary_overlaps(stated, "annual", 150001))
        self.assertFalse(salary_overlaps(stated, "annual", None, 119999))
        self.assertFalse(salary_overlaps(stated, "hourly", 50))
        self.assertFalse(salary_overlaps(parse_salary("$125k"), "annual", 100000))
        self.assertFalse(salary_overlaps(None, "annual", 100000))
        self.assertTrue(salary_overlaps(None, ""))
