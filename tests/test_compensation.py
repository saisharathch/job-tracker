import unittest
from tracker.compensation import employment_type, find_salary, structured_salary
from website.salary import parse_salary

class CompensationTests(unittest.TestCase):
    def test_official_pay_text(self):
        for text, expected, period in (
            ("The base salary range is $120,000 to $185,000 per year.", "$120,000 to $185,000 per year", "annual"),
            ("Hourly pay: $45.50–$62.75", "$45.50–$62.75/hour", "hourly"),
            ("Annual base salary: $120k-$150k", "$120k-$150k/year", "annual"),
            ("Salary: $125,000", "$125,000", "unspecified"),
            ("$100k-$150k", "$100k-$150k", "unspecified"),
        ):
            with self.subTest(text=text):
                self.assertEqual(find_salary(text), expected)
                self.assertEqual(parse_salary(expected)[2], period)

    def test_no_fabricated_pay(self):
        for text in ("Sign-on bonus: $50,000", "CAD $100k-$150k/year",
                     "Salary: $100,000–€120,000/year", "Salary: $5,000/month",
                     "Salary: up to $120k/year", "Salary: $100k-$120k/year\nSalary: $140k-$160k/year",
                     "We raised $100 million", "Equity and bonus: $50k/year"):
            with self.subTest(text=text):
                self.assertEqual(find_salary(text), "")

    def test_structured_pay(self):
        def structured(value, currency="USD"):
            return structured_salary({"currency":currency,"value":value})
        self.assertEqual(structured({"minValue":45.5,"maxValue":62.75,"unitText":"HOUR"}), "$45.50-$62.75/hour")
        self.assertEqual(structured({"value":120000,"unitText":"YEAR"}), "$120,000/year")
        self.assertIsNone(parse_salary(structured({"minValue":100000,"unitText":"YEAR"})))
        self.assertIsNone(parse_salary(structured({"value":120000},"CAD")))
        self.assertEqual(structured({"value":120000},""), "")
        self.assertEqual(structured({"minValue":150000,"maxValue":100000}), "")
        self.assertEqual(structured({"value":"NaN"}), "")
    
    def test_employment_only_explicit(self):
        self.assertEqual(employment_type("FullTime"), "full-time")
        self.assertEqual(employment_type(["FULL_TIME","FULL_TIME"]), "full-time")
        self.assertEqual(employment_type(["FULL_TIME","PART_TIME"]), "")
        self.assertEqual(employment_type({"name":"Part-time"}), "part-time")
        self.assertEqual(employment_type(description="Benefits for full-time employees"), "")
        self.assertEqual(employment_type(description="Employment type: Contract\nBenefits available"), "contract")
        self.assertEqual(employment_type(description="Job type: Full-time\nJob type: Part-time"), "")
        self.assertEqual(employment_type(title="Software Engineer (Full-time)"), "full-time")
        self.assertEqual(employment_type(title="Software Engineer"), "")
