import unittest
import datetime as dt
import json
import re
import subprocess
from pathlib import Path
from weekly_delivery_gate import check, paths, next_week, digest, verify_receipt

class WeeklyDeliveryGateTest(unittest.TestCase):
    def setUp(self):
        self.prev="2026-W44";self.week="2026-W45"
        self.current={p:p.encode() for p in paths(self.prev)}
        self.staged={p:p.encode() for p in paths(self.week)}
        self.receipts={p:{"source_file":p,"edition":e,"message_id":7,"content_sha256":digest(self.current[p])}
                       for p,e in zip(paths(self.prev)[2:],("RU","EN"))}
    def run_gate(self,w=None):
        return check(w or self.week,set(self.current),self.current.__getitem__,self.staged.__getitem__,self.receipts.__getitem__)
    def test_next(self):
        self.assertEqual(self.run_gate(),"new-exact-sequential")
    def test_skip_week(self):
        with self.assertRaisesRegex(ValueError,"non-contiguous"):self.run_gate("2026-W52")
    def test_missing_previous_file(self):
        del self.current[paths(self.prev)[3]]
        with self.assertRaisesRegex(ValueError,"partial"):self.run_gate()
    def test_wrong_receipt(self):
        self.receipts[paths(self.prev)[2]]["content_sha256"]="wrong"
        with self.assertRaisesRegex(ValueError,"unverified"):self.run_gate()
    def test_partial_or_conflicting_existing(self):
        self.current[paths(self.week)[0]]=b"conflict"
        with self.assertRaisesRegex(ValueError,"partial"):self.run_gate()
        self.current.update(self.staged);self.current[paths(self.week)[0]]=b"conflict"
        with self.assertRaisesRegex(ValueError,"conflicting"):self.run_gate()
    def test_already_exact(self):
        self.current.update(self.staged)
        self.assertEqual(self.run_gate(),"already-exact")
    def test_year_boundary(self):
        self.assertEqual(next_week("2026-W53"),"2027-W01")
    def test_invalid_receipt_id(self):
        p=paths(self.prev)[2]
        for n in (True,0,-1,"1",1.5):
            item=dict(self.receipts[p],message_id=n)
            self.assertFalse(verify_receipt(item,p,self.current[p],"RU"))
    def test_workflow_has_weekly_only_durable_reservation_before_send(self):
        source=(Path(__file__).resolve().parents[1]/".github/workflows/telegram.yml").read_text(encoding="utf-8")
        start=source.index("# Weekly uses a durable intent")
        reserve=source.index('git -C "${STATE_WORKTREE}" push origin "HEAD:${STATE_BRANCH}"'.replace("\\$","$"),start)
        send=source.index('telegram_call sendMessage',start)
        self.assertLess(reserve,send)
        self.assertIn('Weekly send outcome unknown',source[start:reserve])
        self.assertIn('Exact Weekly receipt already recorded',source[start:reserve])
        self.assertIn('if [[ "${FILE}" == _telegram/weekly/* || "${FILE}" == _telegram/en/weekly/* ]]'.replace("\\$","$"),source[start:reserve])
    def test_publisher_checks_before_checkout(self):
        source=(Path(__file__).resolve().parents[1]/".github/workflows/publish-radar-staging.yml").read_text(encoding="utf-8")
        self.assertLess(source.index("python scripts/weekly_delivery_gate.py"),source.index('git checkout "${VERIFIED_SHA}"'.replace("\\$","$")))
if __name__=="__main__":unittest.main()
