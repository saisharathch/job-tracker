import unittest
from types import SimpleNamespace
from tracker.onboard import BATCH, pending_rows, onboard

class Sheet:
    def __init__(self): self.rows = []
    def append_rows(self, rows, **kwargs): self.rows.extend(rows)

class BatchTests(unittest.TestCase):
    def test_ten_unique(self):
        self.assertEqual(len(BATCH), 10)
        self.assertEqual(len({n.casefold() for n,t in BATCH}), 10)
        self.assertEqual(len({t.casefold() for n,t in BATCH}), 10)
    def test_preserve_existing_disabled_and_alias(self):
        existing = [{"company":"DOORDASH","ats_type":"greenhouse","board_token":"old","enabled":False},
                    {"company":"Alias","ats_type":"greenhouse","board_token":"stockx"}]
        self.assertEqual(len(pending_rows(existing)),8)
    def test_only_complete_boards_enabled(self):
        ws=Sheet()
        def fetch(ats,token,name):
            if name=="StockX": raise RuntimeError("network")
            return [SimpleNamespace(id="1",title="Engineer",url="https://example.com",description="" if name=="Faire" else "Full JD")]
        result=onboard(ws,fetch,[])
        self.assertEqual(len(result),7)
        self.assertEqual(len(ws.rows),7)
        # Upgrade is held for source migration, even if the old adapter succeeds.
        self.assertNotIn("Upgrade",result)
        self.assertNotIn("StockX",result)
        self.assertNotIn("Faire",result)
        existing=[{"company":r[0],"ats_type":r[2],"board_token":r[3]} for r in ws.rows]
        self.assertEqual(len(pending_rows(existing)),3)

if __name__ == "__main__": unittest.main()
