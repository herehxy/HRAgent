"""新版本简历刷新建议档位时，必须保留真实抽取通道。"""
from __future__ import annotations

import json
import os
import tempfile
import unittest

from app import db, ingest


class RegradeKeepsExtractModeTest(unittest.TestCase):
    def test_heuristic_mode_is_preserved(self):
        path = os.path.join(tempfile.mkdtemp(prefix="hra-regrade-"), "t.db")
        conn = db.connect(path)
        try:
            cid = db.insert_candidate(conn, {"identity_key": "k1", "name": "张三"})
            aid = db.insert_application(conn, {
                "candidate_id": cid, "stage": "新投递",
                "extract_mode": "llm", "confidence": 0.9,
                "tier_suggested": "B",
            })
            app = db.get_application(conn, aid)
            g = {
                "score": 66, "tier_suggested": "A", "needs_review": True,
                "reasons": [], "risks": [], "hit": [], "miss": [],
                "preferred_hit": [], "breakdown": {},
            }
            self.assertTrue(ingest._regrade_if_unconfirmed(
                conn, app, g, {"extract_mode": "heuristic", "confidence": 0.4}))
            row = conn.execute(
                "SELECT extract_mode, confidence FROM applications WHERE id=?",
                (aid,)).fetchone()
            self.assertEqual(row["extract_mode"], "heuristic")
            self.assertAlmostEqual(row["confidence"], 0.4, places=3)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
