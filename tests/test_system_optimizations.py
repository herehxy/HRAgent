# -*- coding: utf-8 -*-
"""系统性能优化与边界契约的回归测试。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest import mock

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from app import db, search  # noqa: E402


class SystemOptimizationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sys-opt-")
        self.db_path = os.path.join(self.tmp, "t.db")
        self.conn = db.connect(self.db_path)

    def tearDown(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def test_list_candidates_limit_applies_after_univ_filter(self):
        """limit 不能先于 Python 侧院校筛选截断，否则会漏掉命中的老候选人。"""
        c_old = db.insert_candidate(self.conn, {
            "identity_key": "lim-old", "name": "甲",
            "school": "西安交通大学", "edu_level": "硕士"})
        c_new = db.insert_candidate(self.conn, {
            "identity_key": "lim-new", "name": "乙",
            "school": "某某职业技术学院", "edu_level": "硕士"})
        self.conn.execute("UPDATE candidates SET last_active_at=? WHERE id=?",
                          ("2026-01-01 00:00:00", c_old))
        self.conn.execute("UPDATE candidates SET last_active_at=? WHERE id=?",
                          ("2026-12-01 00:00:00", c_new))
        self.conn.commit()
        rows = db.list_candidates(self.conn, univ="985", limit=1)
        self.assertEqual([r["id"] for r in rows], [c_old])

    def test_profile_texts_batch_matches_single(self):
        cid = db.insert_candidate(self.conn, {
            "identity_key": "batch-1", "name": "张三",
            "edu_level": "硕士", "school": "西北工业大学",
            "major": "材料科学与工程", "years_exp": 2,
            "current_org": "某研究院"})
        db.insert_application(self.conn, {
            "candidate_id": cid, "channel": "测试", "job_id": None})
        sk = db.upsert_skill(self.conn, "金相分析")
        db.link_skill(self.conn, cid, sk, evidence="金相分析")
        single = search.profile_text(self.conn, cid)
        batch = search.profile_texts_batch(self.conn, [cid]).get(cid, "")
        self.assertEqual(batch, single)
        self.assertTrue(single)

    def test_build_index_probes_effective_model_once(self):
        cid = db.insert_candidate(self.conn, {
            "identity_key": "idx-1", "name": "李四",
            "edu_level": "本科", "school": "西安电子科技大学",
            "major": "软件工程"})
        fake = "fake-embed"
        cfg = {"model": fake, "enabled": True}
        with mock.patch.object(search, "embed",
                               return_value=([[0.1, 0.2]], search._HASH_MODEL, None)):
            # 首次没有索引：不探测，直接 embed 入库
            r1 = search.build_index(self.db_path, cfg=cfg)
        self.assertEqual(r1.get("indexed"), 1)
        with mock.patch.object(search, "effective_model",
                               return_value=search._HASH_MODEL) as probe:
            r2 = search.build_index(self.db_path, cfg=cfg)
        self.assertEqual(r2.get("indexed"), 0)
        self.assertEqual(probe.call_count, 1)
        self.assertIsNotNone(cid)

    def test_export_preview_payload_truncates_rows(self):
        from app import export
        p = export.preview_payload(["姓名", "岗位"], [["甲", "工艺"], ["乙", "科研"], ["丙", "检验"]],
                                   max_rows=2, title="名单")
        self.assertEqual(p["total"], 3)
        self.assertTrue(p["truncated"])
        self.assertEqual(len(p["rows"]), 2)
        self.assertEqual(p["rows"][0], ["甲", "工艺"])
        self.assertEqual(p["title"], "名单")



if __name__ == "__main__":
    unittest.main()
