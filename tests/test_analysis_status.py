# -*- coding: utf-8 -*-
"""v6.6.11：归岗后自动重算档位 + 「待分析」判定口径的回归测试。

用户明确的两条口径：
  1. **只有从没进过大模型分析的人**才显示「待分析」；
     早就分析过的人，归岗/改岗位/取消归岗后不能被当成"从没分析过"。
  2. 归岗/改岗位要**自动触发**按新岗位 JD 的模型分析，不能只跑规则通道。
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from app import db, ingest, regrade  # noqa: E402
import update_agent  # noqa: E402

JD = {"role": "数字化工程师",
      "must": {"education_min": "本科", "skills_required": ["Python"]}}


class AnalysisStatusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="analysis-status-")
        self.path = os.path.join(self.tmp, "t.db")
        self.conn = db.connect(self.path)
        self.jid = db.create_job(self.conn, "数字化工程师", jd=JD, operator="t")
        self.cid = db.insert_candidate(
            self.conn, {"identity_key": "as-1", "name": "张三",
                        "edu_level": "硕士", "years_exp": 3})
        self.doc = db.insert_document(self.conn, {
            "file_hash": "hash-1", "candidate_id": self.cid,
            "file_name": "张三-简历.txt",
            "raw_text": "张三 硕士 3年 Python 开发经验\n联系电话 13800000000",
            "parse_ok": True, "kind": "resume"})
        self.aid = db.insert_application(self.conn, {
            "candidate_id": self.cid, "channel": "测试",
            "resume_doc_id": self.doc, "stage": "新投递"})

    def tearDown(self):
        self.conn.close()

    def _status(self) -> tuple[str, str]:
        row = self.conn.execute("SELECT * FROM applications WHERE id = ?",
                                (self.aid,)).fetchone()
        return db.app_status_display(dict(row))

    # ---------- 状态口径 ----------

    def test_never_analyzed_is_pending(self):
        """从没进过大模型 → 待分析（这是唯一应该显示待分析的情形）。"""
        self.conn.execute("UPDATE applications SET job_id = ? WHERE id = ?",
                          (self.jid, self.aid))
        self.conn.commit()
        self.assertEqual(self._status()[0], "待分析")

    def test_analyzed_but_no_tier_is_not_pending(self):
        """分析过、但换岗后档位暂时为空 → 待重算，绝不能显示待分析。"""
        self.conn.execute(
            "UPDATE applications SET job_id = ?, insight_at = ? WHERE id = ?",
            (self.jid, db.now(), self.aid))
        self.conn.commit()
        self.assertEqual(self._status()[0], "待重算")

    def test_queued_analysis_shows_running(self):
        self.conn.execute(
            "UPDATE applications SET job_id = ?, insight_state = 'queued' WHERE id = ?",
            (self.jid, self.aid))
        self.conn.commit()
        self.assertEqual(self._status()[0], "分析中")

    def test_unassigned_is_always_unassigned(self):
        self.assertEqual(self._status()[0], "待归岗")

    # ---------- 归岗自动分析 ----------

    def test_list_candidates_carries_analysis_state(self):
        """列表接口必须带出 insight_at/insight_state —— 否则状态判定在列表里失效。"""
        self.conn.execute(
            "UPDATE applications SET job_id = ?, insight_at = ? WHERE id = ?",
            (self.jid, db.now(), self.aid))
        self.conn.commit()
        rows = db.list_candidates(self.conn, keyword="张三")
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].get("insight_at"))
        self.assertEqual(rows[0]["status_display"], "待重算")

    def test_candidate_level_history_counts_as_analyzed(self):
        """本人另一条投递分析过：这条新投递也不能显示「待分析」（按人算）。"""
        other = db.insert_application(self.conn, {
            "candidate_id": self.cid, "channel": "测试", "stage": "新投递",
            "applied_at": "2020-01-01 00:00:00"})
        self.conn.execute(
            "INSERT INTO candidate_insights (candidate_id, application_id, summary, "
            "source, model, created_at) VALUES (?,?,?,?,?,?)",
            (self.cid, other, "旧分析", "auto_ingest", "fake-model", db.now()))
        self.conn.execute("UPDATE applications SET job_id = ? WHERE id = ?",
                          (self.jid, self.aid))
        self.conn.commit()
        rows = db.list_candidates(self.conn, keyword="张三")
        self.assertEqual(rows[0]["status_display"], "待重算")
        d = db.candidate_detail(self.conn, self.cid)
        row = [a for a in d["applications"] if a["id"] == self.aid][0]
        self.assertEqual(row["status_display"], "待重算")

    def test_assign_job_queues_analysis(self):
        """归岗（有 JD、有原文）必须把这条投递排进自动分析队列。"""
        q: list[dict] = []
        r = regrade.assign_job(self.conn, self.aid, self.jid, JD, {},
                               "t", "hr", analysis_queue=q)
        self.assertTrue(r.get("ok"))
        self.assertEqual(len(q), 1)
        self.assertEqual(q[0]["application_id"], self.aid)
        self.assertEqual(q[0]["job_id"], self.jid)

    def test_assign_job_keeps_analysis_history(self):
        """取消归岗再归岗：insight_at（分析过）不能被清掉。"""
        self.conn.execute("UPDATE applications SET insight_at = ? WHERE id = ?",
                          (db.now(), self.aid))
        self.conn.commit()
        regrade.unassign_job(self.conn, self.aid, "t", "hr")
        row = self.conn.execute(
            "SELECT insight_at FROM applications WHERE id = ?", (self.aid,)).fetchone()
        self.assertTrue(row["insight_at"])
        q: list[dict] = []
        regrade.assign_job(self.conn, self.aid, self.jid, JD, {}, "t", "hr",
                           analysis_queue=q)
        # 规则通道只判学历门槛：学历达标 → 建议档为空，但状态是「待重算」
        self.assertEqual(self._status()[0], "待重算")
        self.assertEqual(len(q), 1)

    def test_bulk_assign_spawns_once(self):
        """批量归岗：收集后只排一次后台分析，不逐人起线程。"""
        q: list[dict] = []
        with patch.object(ingest, "spawn_assign_analysis", return_value=1) as spy:
            # 直接验证批量入口的收集与一次性派发
            self.conn.execute("UPDATE applications SET job_id = NULL WHERE id = ?",
                              (self.aid,))
            self.conn.commit()
            out = regrade.bulk_assign_job(self.conn, [self.cid], self.jid, {},
                                          "t", "hr")
        self.assertEqual(out.get("assigned"), 1)
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(out.get("analysis_queued"), 1)

    def test_analyze_one_marks_insight_at(self):
        """模型真的给出结论后：insight_at 落库、状态 done、建议档更新。"""
        self.conn.execute("UPDATE applications SET job_id = ? WHERE id = ?",
                          (self.jid, self.aid))
        self.conn.commit()
        fake = {"summary": "画像", "reasons": ["r"], "risks": [],
                "evidence": [], "source": "auto_ingest", "model": "fake-model",
                "suggested_tier": "A", "confidence": 0.8,
                "business_direction": None, "edu_gate": None}
        with patch("app.pipeline.analyze.auto_insight", return_value=fake):
            ins = ingest.analyze_one(self.conn, self.cid, self.aid,
                                     job_id=self.jid)
        self.assertIsNotNone(ins)
        row = self.conn.execute(
            "SELECT insight_at, insight_state, tier_suggested FROM applications "
            "WHERE id = ?", (self.aid,)).fetchone()
        self.assertTrue(row["insight_at"])
        self.assertEqual(row["insight_state"], "done")
        self.assertEqual(row["tier_suggested"], "A")

    def test_rule_fallback_does_not_mark_analyzed(self):
        """模型不可用的规则降级不能算"分析过"（否则会掩盖模型没跑）。"""
        self.conn.execute("UPDATE applications SET job_id = ? WHERE id = ?",
                          (self.jid, self.aid))
        self.conn.commit()
        fake = {"summary": "规则通道初判", "reasons": [], "risks": [],
                "evidence": [], "source": "rule_fallback", "model": "",
                "suggested_tier": None, "confidence": None,
                "business_direction": None, "edu_gate": None}
        with patch("app.pipeline.analyze.auto_insight", return_value=fake):
            ingest.analyze_one(self.conn, self.cid, self.aid, job_id=self.jid)
        row = self.conn.execute(
            "SELECT insight_at, insight_state FROM applications WHERE id = ?",
            (self.aid,)).fetchone()
        self.assertFalse(row["insight_at"])
        self.assertEqual(row["insight_state"], "failed")
        self.assertEqual(self._status()[0], "待分析")


class UpdateRetryTest(unittest.TestCase):
    def test_replace_retries_transient_permission_error(self):
        """Defender 短暂占用时 os.replace 会报 WinError 5：必须重试而不是直接失败。"""
        calls = []

        def fake(src, dst):
            calls.append((src, dst))
            if len(calls) < 3:
                raise PermissionError("拒绝访问")

        with patch("update_agent.os.replace", side_effect=fake), \
                patch("update_agent.time.sleep", return_value=None):
            update_agent._replace_retry("a", "b", attempts=5)
        self.assertEqual(len(calls), 3)


class ConfirmationRoutingTest(unittest.TestCase):
    """用户连续回「继续」时，写工具不能从路由里消失（2026-11-30 截图）。"""

    def test_confirmation_keeps_write_tools_after_repeated_continues(self):
        from app.agent import router
        hist = [
            {"role": "user", "content": "筛选未归岗的硕士且会 Python 的人，归岗到数字化工程师"},
            {"role": "assistant", "content": "我将提交归岗提案。请确认是否继续？"},
            {"role": "user", "content": "继续"},
            {"role": "assistant", "content": "我将提交归岗提案。请确认是否继续？"},
            {"role": "user", "content": "继续"},
        ]
        names = {s["function"]["name"] for s in router.route_tools("继续", hist)[0]}
        self.assertIn("manage_candidate", names)

    def test_confirmation_without_history_still_offers_domain_entries(self):
        from app.agent import router
        names = {s["function"]["name"] for s in router.route_tools("确认", [])[0]}
        for n in ("manage_candidate", "manage_job", "manage_mail"):
            self.assertIn(n, names)

    def test_plain_short_message_does_not_add_write_tools(self):
        from app.agent import router
        names = {s["function"]["name"] for s in router.route_tools("那然后呢", [])[0]}
        self.assertNotIn("manage_candidate", names)

    def test_confirmation_detector(self):
        from app.agent import router
        for t in ("继续", "确认", "好的", "全部同意", "OK"):
            self.assertTrue(router._is_followup_confirmation(t), t)
        for t in ("继续筛选会 Java 的人并归岗", "那这个岗位呢"):
            self.assertFalse(router._is_followup_confirmation(t), t)


class JobArgCompatibilityTest(unittest.TestCase):
    """模型传 job_id / job_title 时，归岗工具也必须能找到岗位（2026-11-30）。"""

    def setUp(self):
        from app.agent import tools
        self.tools = tools
        self.tmp = tempfile.mkdtemp(prefix="job-arg-")
        self.path = os.path.join(self.tmp, "t.db")
        self.conn = db.connect(self.path)
        self.jid = db.create_job(self.conn, "数字化工程师", jd=JD, operator="t")
        self.cid = db.insert_candidate(
            self.conn, {"identity_key": "ja-1", "name": "李四"})
        db.insert_application(self.conn, {"candidate_id": self.cid,
                                          "stage": "新投递"})
        self.ctx = tools.ToolCtx(db_path=self.path, role="hr",
                                 cfg={"local": True})

    def tearDown(self):
        self.conn.close()

    def test_bulk_assign_accepts_job_id(self):
        import json
        out = json.loads(self.tools.execute(
            "manage_candidate",
            {"action": "bulk_assign_job",
             "payload": {"candidate_ids": ["李四"], "job_id": self.jid}},
            self.ctx))
        self.assertEqual(out.get("status"), "pending_confirmation", out)
        self.assertTrue(out.get("proposal_id"))

    def test_assign_accepts_job_title(self):
        import json
        out = json.loads(self.tools.execute(
            "manage_candidate",
            {"action": "assign_job",
             "payload": {"candidate_id": "李四", "job_title": "数字化工程师"}},
            self.ctx))
        self.assertEqual(out.get("status"), "pending_confirmation", out)
        self.assertTrue(out.get("proposal_id"))


class OnboardingAutoStageTest(unittest.TestCase):
    """签约时间 / 入职期限一填 → 自动进入「待入职」；毁约停在当前阶段。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="onboard-stage-")
        self.conn = db.connect(os.path.join(self.tmp, "t.db"))
        self.cid = db.insert_candidate(
            self.conn, {"identity_key": "onb-1", "name": "王五"})

    def tearDown(self):
        self.conn.close()

    def _app(self, stage):
        return db.insert_application(
            self.conn, {"candidate_id": self.cid, "stage": stage})

    def _stage(self, aid):
        return (db.get_application(self.conn, aid) or {}).get("stage")

    def test_signed_at_promotes_to_onboarding(self):
        aid = self._app("已发放offer")
        db.update_application_fields(self.conn, aid, operator="t", role="hr",
                                     signed_at="2026-12-01")
        self.assertEqual(self._stage(aid), "待入职")

    def test_onboard_deadline_promotes_from_any_earlier_stage(self):
        aid = self._app("已面试")
        db.update_application_fields(self.conn, aid, operator="t", role="hr",
                                     onboard_deadline="2027-07-01")
        self.assertEqual(self._stage(aid), "待入职")

    def test_sign_status_signed_promotes(self):
        aid = self._app("已发放offer")
        db.update_application_fields(self.conn, aid, operator="t", role="hr",
                                     sign_status="已签约")
        self.assertEqual(self._stage(aid), "待入职")

    def test_breach_keeps_current_stage(self):
        aid = self._app("待入职")
        db.update_application_fields(self.conn, aid, operator="t", role="hr",
                                     sign_status="毁约")
        self.assertEqual(self._stage(aid), "待入职")

    def test_offer_sent_at_stored_as_date_only(self):
        aid = self._app("已发放offer")
        db.update_application_fields(self.conn, aid, operator="t", role="hr",
                                     offer_sent_at="2026-12-01 10:30:00")
        app = db.get_application(self.conn, aid)
        self.assertEqual(app.get("offer_sent_at"), "2026-12-01")

    def test_ended_stage_is_not_revived(self):
        aid = self._app("已结束")
        db.update_application_fields(self.conn, aid, operator="t", role="hr",
                                     signed_at="2026-12-01")
        self.assertEqual(self._stage(aid), "已结束")


class DetailFieldControlsTest(unittest.TestCase):
    """面试时间 / 录用单位只保留一个输入控件，录用函只到日期。"""

    def setUp(self):
        from app import ui_v2_js
        self.js = ui_v2_js._JS

    def test_no_duplicate_select_controls(self):
        self.assertNotIn("ivSlotSel", self.js)
        self.assertNotIn("obHireUnitSel", self.js)
        self.assertIn('id="ivSlot" list="dlIvSlot"', self.js)
        self.assertIn('id="obHireUnit" list="dlHireUnit"', self.js)

    def test_offer_date_before_hire_unit(self):
        self.assertLess(self.js.index('id="obOffer" type="date"'),
                        self.js.index('id="obHireUnit"'))
        self.assertIn('id="obOffer" type="date"', self.js)


if __name__ == "__main__":
    unittest.main()
