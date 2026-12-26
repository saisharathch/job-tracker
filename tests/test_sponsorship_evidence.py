import unittest

from tracker.filters import sponsorship_status, no_sponsorship


class SponsorshipEvidenceTests(unittest.TestCase):
    def test_conditional_statements_are_not_positive(self):
        for text in (
            "Visa sponsorship is available only for certain roles.",
            "We offer visa sponsorship for eligible candidates.",
            "Visa sponsorship is available for select candidates.",
            "We offer employment visa sponsorship unless restrictions apply.",
            "Visa sponsorship is available. This is subject to approval.",
            "Visa sponsorship is available. Visa sponsorship is limited to some roles.",
            "We may offer visa sponsorship.",
            "Is visa sponsorship available?",
        ):
            self.assertEqual(sponsorship_status(text), "Not specified", text)

    def test_explicit_statements_and_unrelated_eligibility(self):
        for text in ("Visa sponsorship is available.", "We offer visa sponsorship.",
                     "Visa sponsorship is available. Employees are eligible for health benefits."):
            self.assertEqual(sponsorship_status(text), "Available (stated)", text)

    def test_negative_precedence_and_private_exclusion_preserved(self):
        text = "Visa sponsorship is available. We cannot offer visa sponsorship."
        self.assertTrue(no_sponsorship(text))
        self.assertEqual(sponsorship_status(text), "Not available")
        self.assertEqual(sponsorship_status("No visa sponsorship."), "Not available")

    def test_marketing_and_missing_evidence_unconfirmed(self):
        for text in ("Marketing sponsorship", "Work authorization required.", "", "We sponsor conferences."):
            self.assertEqual(sponsorship_status(text), "Not specified")


if __name__ == "__main__":
    unittest.main()
