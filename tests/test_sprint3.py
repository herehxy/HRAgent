# -*- coding: utf-8 -*-
"""Sprint 3 回归测试：岗位级偏好记忆隔离与注入、反馈采纳率、面试全链路闭环。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from app import db, server  # noqa: E402
from app.agent import llm  # noqa: E402
from tests.selftest import _asgi  # noqa: E402


class Sprint3Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sprint3-")
        self.db_path = os.path.join(self.tmp, "t.db")
        self._old_db = server.DB_PATH
        self._old_auth = os.environ.get("TP_AUTH")
        os.environ["TP_AUTH"] = "0"
        server.DB_PATH = self.db_path
        conn = db.connect(self.db_path)
        try:
            self.jid = db.upsert_job(
                conn,
                {"role": "钛合金工艺工程师", "min_edu": "硕士", "must_skills": ["真空熔铸", "金相分析"]},
                title="钛合金工艺工程师",
            )
            self.cid = db.insert_candidate(conn, {
                "identity_key": "s3-u1",
                "name": "陈明远",
                "edu_level": "硕士",
                "school": "哈尔滨工业大学",
                "major": "材料加工工程",
            })
            self.aid = db.insert_application(conn, {
                "candidate_id": self.cid,
                "job_id": self.jid,
                "stage": "待面试",
                "channel": "测试",
            })
            # 写入全局偏好 + 本岗偏好 + 其他岗偏好（应隔离不污染本岗）
            db.set_user_memory(conn, "HR", [
                "邮件语气简洁专业",
                "[岗位:钛合金工艺工程师] 更看重真空熔铸现场实操，不唯论文数量",
                "[岗位:软件开发工程师] 必须熟悉 Go 与分布式系统",
            ])
            conn.commit()
        finally:
            conn.close()

    def tearDown(self):
        server.DB_PATH = self._old_db
        if self._old_auth is None:
            os.environ.pop("TP_AUTH", None)
        else:
            os.environ["TP_AUTH"] = self._old_auth

    def _call(self, method: str, url: str, payload: dict | None = None) -> tuple[int, dict]:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else b""
        st, txt = _asgi(server.app, method, url, {"Content-Type": "application/json"}, raw)
        return st, json.loads(txt)

    def test_effective_preferences_isolate_job_scope(self):
        conn = db.connect(self.db_path)
        try:
            prefs = db.get_effective_preferences(conn, "HR", "钛合金工艺工程师")
            joined = " ".join(prefs)
            self.assertIn("真空熔铸现场实操", joined)
            self.assertIn("邮件语气简洁专业", joined)
            self.assertNotIn("分布式系统", joined)
            # 岗位级偏好排在全局偏好前面
            self.assertIn("钛合金工艺工程师", prefs[0])
        finally:
            conn.close()

    def test_feedback_acceptance_rate(self):
        self._call("POST", "/api/agent/feedback", {"rating": 1, "action": "summary", "candidate_id": self.cid})
        self._call("POST", "/api/agent/feedback", {"rating": 1, "action": "summary", "candidate_id": self.cid})
        self._call("POST", "/api/agent/feedback", {"rating": -1, "action": "summary", "candidate_id": self.cid, "note": "太长了"})
        st, fb = self._call("GET", "/api/agent/feedback")
        self.assertEqual(st, 200)
        self.assertEqual(fb["total"], 3)
        self.assertEqual(fb["acceptance_rate"], 67)
        self.assertEqual(fb["recent"][0]["note"], "太长了")

    def test_interview_review_aligns_jd_prefs_and_returns_linked_actions(self):
        captured = {}

        def _fake_chat_json(sys_prompt, user_prompt):
            captured["payload"] = json.loads(user_prompt)
            return {
                "summary": "具备扎实的真空熔铸项目经验，现场问题排查能力强，与岗位高度匹配。",
                "dimensions": [
                    {"name": "专业能力", "level": "强", "comment": "熟悉 VAR 真空熔铸工艺"},
                    {"name": "项目落地", "level": "强", "comment": "主导过产线良率提升"},
                ],
                "strengths": ["真空熔铸实操经验丰富"],
                "concerns": ["到岗时间需再确认"],
                "next_step": "推进拟录用并沟通薪资与到岗时间",
                "recommendation": "推荐录用",
                "mail_goal": "通知面试通过并确认入职时间",
            }

        with mock.patch.object(llm, "chat_json", side_effect=_fake_chat_json):
            st, data = self._call("POST", f"/api/candidates/{self.cid}/interview-review", {
                "notes": "面试表现优秀，有 2 年真空熔铸车间实操，建议录用。",
                "save_note": False,
            })
        self.assertEqual(st, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["application_id"], self.aid)
        self.assertEqual(data["suggested_outcome"], "拟录用")
        self.assertEqual(len(data["dimensions"]), 2)
        self.assertIn("通过", data["mail_goal"])
        # 验证 JD 与岗位偏好已注入 prompt，且无关岗位偏好未泄露
        self.assertIn("真空熔铸", captured["payload"]["岗位JD要求"]["核心技能"])
        pref_str = " ".join(captured["payload"]["HR偏好参考"])
        self.assertIn("真空熔铸现场实操", pref_str)
        self.assertNotIn("分布式系统", pref_str)


if __name__ == "__main__":
    unittest.main()
