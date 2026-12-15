# -*- coding: utf-8 -*-
"""语义检索降级：向量服务不可用时不能静默返回 0 条。

真实库通常同时存着真模型向量和 local-hash-v1 兜底向量。查询侧退化后
必须整轮切到哈希索引，否则 384 维查询与 1024 维索引的相似度全是 -1。
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from app import db, search  # noqa: E402

FAKE_MODEL = "fake-embedding"


def _seed(conn, with_hash: bool) -> None:
    for i, name in enumerate(("张三", "李四"), start=1):
        cid = db.insert_candidate(conn, {
            "identity_key": f"sem-{i}", "name": name,
        })
        db.save_embedding(conn, "candidate", cid, FAKE_MODEL,
                          [0.1] * 8, f"fake-{i}")
        if with_hash:
            db.save_embedding(conn, "candidate", cid, search._HASH_MODEL,
                              search.hash_embed("钛合金 材料 研发"),
                              f"hash-{i}")


class SemanticFallbackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sem-fallback-")
        self.conn = db.connect(os.path.join(self.tmp, "t.db"))

    def tearDown(self):
        self.conn.close()

    def test_switches_to_hash_index_when_query_falls_back(self):
        _seed(self.conn, with_hash=True)
        with patch.object(search, "embed_one",
                          return_value=(search.hash_embed("钛合金"),
                                        search._HASH_MODEL,
                                        "embedding 服务不可用")):
            out = search.semantic(self.conn, "钛合金", top_k=3,
                                  cfg={"model": FAKE_MODEL})
        self.assertEqual(out["model"], search._HASH_MODEL)
        self.assertEqual(len(out["results"]), 2)
        self.assertIn("不可用", out["error"] or "")

    def test_reports_reason_when_no_hash_index_exists(self):
        _seed(self.conn, with_hash=False)
        with patch.object(search, "embed_one",
                          return_value=(search.hash_embed("钛合金"),
                                        search._HASH_MODEL,
                                        "embedding 服务不可用")):
            out = search.semantic(self.conn, "钛合金", top_k=3,
                                  cfg={"model": FAKE_MODEL})
        self.assertEqual(out["results"], [])
        self.assertIn("未建哈希索引", out["error"] or "")

    def test_similar_results_carry_education_school_and_major(self):
        '''相似候选人面板要展示学历/院校层次/专业，不能只回姓名和分数。'''
        c1 = db.insert_candidate(self.conn, {
            "identity_key": "sim-a", "name": "甲", "edu_level": "硕士",
            "school": "西安电子科技大学", "major": "材料科学与工程"})
        c2 = db.insert_candidate(self.conn, {
            "identity_key": "sim-b", "name": "乙", "edu_level": "硕士",
            "school": "西安电子科技大学", "major": "材料科学与工程"})
        for cid in (c1, c2):
            db.save_embedding(self.conn, "candidate", cid, search._HASH_MODEL,
                              search.hash_embed("钛合金 材料 研发"), f"h-{cid}")
        out = search.similar_to(self.conn, c1, top_k=3,
                                cfg={"model": FAKE_MODEL})
        row = out["results"][0]
        for k in ("school", "uni_tier", "major", "education", "stage"):
            self.assertIn(k, row)
        self.assertEqual(row["school"], "西安电子科技大学")
        self.assertEqual(row["major"], "材料科学与工程")

    def test_same_school_and_direction_rank_higher(self):
        '''同样向量下，同校同专业的人应排在别的学校前面。'''
        c1 = db.insert_candidate(self.conn, {
            "identity_key": "rank-a", "name": "甲", "edu_level": "硕士",
            "school": "西安电子科技大学", "major": "材料科学与工程"})
        c2 = db.insert_candidate(self.conn, {
            "identity_key": "rank-b", "name": "乙", "edu_level": "硕士",
            "school": "西安电子科技大学", "major": "材料科学与工程"})
        c3 = db.insert_candidate(self.conn, {
            "identity_key": "rank-c", "name": "丙", "edu_level": "硕士",
            "school": "兰州大学", "major": "物理学"})
        vec = [1.0, 0.0, 0.0, 0.0]
        for cid in (c1, c2, c3):
            db.save_embedding(self.conn, "candidate", cid, search._HASH_MODEL,
                              vec, f"r-{cid}")
        out = search.similar_to(self.conn, c1, top_k=2,
                                cfg={"model": FAKE_MODEL})
        self.assertEqual(out["results"][0]["candidate_id"], c2)

    def test_skills_and_ai_conclusion_rank_higher(self):
        '''同校同专业同向量时，技能重合 + AI 业务方向/结论一致的人应排前。'''
        c1 = db.insert_candidate(self.conn, {
            "identity_key": "ai-a", "name": "甲", "edu_level": "硕士",
            "school": "西安电子科技大学", "major": "材料科学与工程"})
        c2 = db.insert_candidate(self.conn, {
            "identity_key": "ai-b", "name": "乙", "edu_level": "硕士",
            "school": "西安电子科技大学", "major": "材料科学与工程"})
        c3 = db.insert_candidate(self.conn, {
            "identity_key": "ai-c", "name": "丙", "edu_level": "硕士",
            "school": "西安电子科技大学", "major": "材料科学与工程"})
        vec = [1.0, 0.0, 0.0, 0.0]
        for cid in (c1, c2, c3):
            db.save_embedding(self.conn, "candidate", cid, search._HASH_MODEL,
                              vec, f"h-{cid}")
        sk1 = db.upsert_skill(self.conn, "金相分析")
        sk2 = db.upsert_skill(self.conn, "X射线衍射")
        for cid in (c1, c2):
            db.link_skill(self.conn, cid, sk1, evidence="金相分析")
            db.link_skill(self.conn, cid, sk2, evidence="X射线衍射")
        for cid, summary, bd in (
            (c1, "材料工艺匹配，金相分析能力强", "金属材料工艺"),
            (c2, "材料工艺匹配，金相分析能力强", "金属材料工艺"),
            (c3, "偏软件测试方向，经历不相关", "软件测试"),
        ):
            aid = db.insert_application(self.conn, {"candidate_id": cid,
                                                    "channel": "测试"})
            db.upsert_insight(self.conn, cid, aid, summary=summary,
                              reasons=[summary], risks=[], business_direction=bd)
        out = search.similar_to(self.conn, c1, top_k=3,
                                cfg={"model": FAKE_MODEL})
        self.assertEqual(out["results"][0]["candidate_id"], c2)
        row = out["results"][0]
        self.assertTrue(any("技能重合" in t for t in row["match_reasons"]))
        self.assertTrue(any("业务方向" in t for t in row["match_reasons"]))
        self.assertTrue(any("AI 结论" in t for t in row["match_reasons"]))

    def test_similar_uses_hash_for_candidate_missing_model_vector(self):
        _seed(self.conn, with_hash=True)
        cid = db.insert_candidate(self.conn, {
            "identity_key": "sem-3", "name": "王五",
        })
        db.save_embedding(self.conn, "candidate", cid, search._HASH_MODEL,
                          search.hash_embed("钛合金 材料 研发"), "hash-3")
        out = search.similar_to(self.conn, cid, top_k=5,
                                cfg={"model": FAKE_MODEL})
        self.assertEqual(out["model"], search._HASH_MODEL)
        self.assertGreater(len(out["results"]), 0)
        self.assertNotIn("尚未建立索引", out.get("note") or "")


if __name__ == "__main__":
    unittest.main()
