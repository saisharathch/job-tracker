import unittest
from unittest.mock import patch
from tracker import adapters
from tracker.board_integrity import complete_board


class AdapterIntegrityTests(unittest.TestCase):
    @patch("tracker.adapters._get_json")
    def test_greenhouse_inconsistent_total_retains_valid_record(self, get):
        get.return_value = {"jobs":[{"id":1,"title":"Software Engineer","location":{"name":"Austin, TX"},
                                     "content":"Build Python services","absolute_url":"https://example.com/1"},
                                    {"id":2,"title":"Engineer","content":""}],
                            "meta":{"total":4}}
        batch = adapters.fetch_greenhouse("example","Example")
        self.assertEqual([j.id for j in batch], ["1"])
        self.assertFalse(complete_board(batch))
        self.assertEqual(batch.issues["reported_total_mismatch"],1)

    @patch("tracker.adapters._get_json")
    def test_ashby_unlisted_and_duplicate_are_distinguished(self, get):
        valid = {"id":"a","title":"Engineer","descriptionPlain":"Build software",
                 "location":"Austin, TX","jobUrl":"https://example.com/a"}
        get.return_value = {"jobs":[valid,{"isListed":False}]}
        self.assertTrue(complete_board(adapters.fetch_ashby("example","Example")))
        get.return_value["jobs"].append({**valid,"descriptionPlain":"No visa sponsorship"})
        batch = adapters.fetch_ashby("example","Example")
        self.assertFalse(complete_board(batch))
        self.assertEqual(len(batch),2)
        self.assertEqual(batch.issues["duplicate_identity"],1)
        get.return_value = {"error":"temporarily unavailable"}
        with self.assertRaises(ValueError):
            adapters.fetch_ashby("example","Example")

    @patch("tracker.adapters._get_json")
    def test_lever_malformed_rows_do_not_discard_good_peers(self, get):
        valid = {"id":"a","text":"Engineer","descriptionPlain":"Build software",
                 "categories":{"location":"Austin, TX"},"hostedUrl":"https://example.com/a"}
        get.return_value = [valid,{"id":"b","lists":[42]}, {"id":None}, {"id":"c","text":"Engineer","hostedUrl":"https://example.com/c"}]
        batch = adapters.fetch_lever("example","Example")
        self.assertEqual([j.id for j in batch],["a"])
        self.assertFalse(complete_board(batch))
        self.assertEqual(batch.issues["malformed_record"],1)
        self.assertEqual(batch.issues["missing_identity"],1)
        self.assertEqual(batch.issues["incomplete_record"],1)


if __name__ == "__main__":
    unittest.main()
