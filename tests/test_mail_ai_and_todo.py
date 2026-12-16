# -*- coding: utf-8 -*-
"""邮件 Agent 4 大 Bug 修复、全量上下文发信 AI 建议与今日待办分类回归测试。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from app import crypto, db, server  # noqa: E402
from app.agent import brief, llm, mail_agent  # noqa: E402
from tests.selftest import _asgi  # noqa: E402


class MailAiAndTodoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mail-ai-todo-")
        self.db_path = os.path.join(self.tmp, "t.db")
        self._old_db = server.DB_PATH
        self._old_auth = os.environ.get("TP_AUTH")
        os.environ["TP_AUTH"] = "0"
        server.DB_PATH = self.db_path
        conn = db.connect(self.db_path)
        try:
            self.jid = db.upsert_job(conn, {
                "code": "J-MAIL-1",
                "title": "钛合金工艺工程师",
                "min_edu": "本科",
            })
            self.email = "lin.zhiyuan@example.com"
            self.cid = db.insert_candidate(conn, {
                "identity_key": "mail-ai-u1",
                "name": "林知远",
                "edu_level": "硕士",
                "school": "西北工业大学",
                "major": "材料科学与工程",
                "email_enc": crypto.encrypt(self.email),
                "email_bidx": crypto.blind_index(self.email),
                "raw_text": "主导钛合金真空熔铸工艺参数优化与金相组织分析。",
            })
            self.aid = db.insert_application(conn, {
                "candidate_id": self.cid,
                "job_id": self.jid,
                "stage": "待面试",
                "tier_suggested": "A",
                "channel": "邮箱",
            })
            db.insert_document(conn, {
                "file_hash": "hash-lin-resume-1",
                "candidate_id": self.cid,
                "application_id": self.aid,
                "file_name": "林知远-简历.pdf",
                "archived_path": os.path.join(self.tmp, "lin.pdf"),
                "parse_ok": True,
                "kind": "resume",
                "raw_text": "主导钛合金真空熔铸工艺参数优化与金相组织分析。",
            })
            conn.execute(
                "UPDATE applications SET interview_date=?, interview_slot=?, interview_mode=?, interview_unit=? WHERE id=?",
                ("2026-12-18", "14:00-15:00", "线上面试", "工艺研究所", self.aid),
            )
            # 插入历史发信（较早）和历史来信（较晚，提出改期）
            db.insert_mail_send(conn, {
                "candidate_id": self.cid,
                "to_addr": self.email,
                "subject": "面试邀请｜钛合金工艺工程师",
                "body_text": "邀请您于 12 月 18 日下午 14:00 参加线上面试。",
                "ok": 1,
                "operator": "HR",
            })
            conn.execute("UPDATE mail_sends SET created_at = '2026-12-15 10:00:00' WHERE candidate_id = ?", (self.cid,))
            db.record_email(conn, {
                "message_id": "<reply-reschedule-1@example.com>",
                "from_addr": f"Candidate <{self.email}>",
                "subject": "Re: 面试邀请｜钛合金工艺工程师",
                "received_at": "2026-12-16 09:30:00",
                "body_text": "老师您好，周五下午有答辩，能否改到下周一上午？非常感谢！",
                "has_attachment": 0,
                "processed": 1,
            })
            conn.commit()
        finally:
            conn.close()

    def tearDown(self):
        server.DB_PATH = self._old_db
        if self._old_auth is None:
            os.environ.pop("TP_AUTH", None)
        else:
            os.environ["TP_AUTH"] = self._old_auth

    def test_mail_agent_matches_candidate_by_email_without_name_and_dedups(self):
        """候选人回信里没写姓名，也必须通过发件邮箱匹配到候选人，且重跑不生成重复提案。"""
        conn = db.connect(self.db_path)
        try:
            with mock.patch.object(llm, "chat_json", side_effect=RuntimeError("offline")):
                r1 = mail_agent.classify_one(
                    conn, "<reply-reschedule-1@example.com>",
                    create_todo=True, auto=True,
                )
                self.assertTrue(r1["ok"])
                self.assertEqual(r1["intent"], "reschedule")
                self.assertEqual(r1["candidate_id"], self.cid)
                self.assertEqual(r1["candidate_name"], "林知远")
                self.assertGreater(r1["proposal_id"], 0)

                # force=True 重跑不应再建第二条重复提案
                r2 = mail_agent.classify_one(
                    conn, "<reply-reschedule-1@example.com>",
                    create_todo=True, force=True, auto=True,
                )
                self.assertEqual(r2["proposal_id"], r1["proposal_id"])
                cnt = conn.execute(
                    "SELECT COUNT(*) AS n FROM proposals WHERE dedup_key = ?",
                    ("mail_todo:<reply-reschedule-1@example.com>",),
                ).fetchone()["n"]
                self.assertEqual(cnt, 1)
        finally:
            conn.close()

    def test_mail_agent_rule_does_not_misclassify_generic_notice_as_inquiry(self):
        cls = mail_agent._rule_classify(
            "系统通知：企业邮箱容量升级说明",
            "本次升级持续多久以及怎么使用新功能请见帮助中心。",
            "noreply@corp.example.com",
        )
        self.assertEqual(cls["intent"], "notification")

    def test_mail_ai_draft_uses_full_context_and_never_auto_sends(self):
        captured = {}

        def _fake_chat_json(sys_prompt, user_prompt):
            captured["user"] = json.loads(user_prompt)
            return {
                "recommended_goal": "回复改期请求并确认新面试时间",
                "reasoning": "候选人最新来信提到周五答辩希望改到下周一上午，需优先回应。",
                "warnings": ["确认下周一面试官空闲后再填入具体时间"],
                "subject": "Re: 面试邀请｜钛合金工艺工程师",
                "body": "林知远您好：\n\n收到您的改期请求，下周一上午【待填：具体时段】可以安排面试，请回复确认。",
            }

        with mock.patch.object(llm, "chat_json", side_effect=_fake_chat_json):
            st, txt = _asgi(
                server.app,
                "POST",
                "/api/mail/ai-draft",
                {"Content-Type": "application/json"},
                json.dumps({"candidate_id": self.cid, "instruction": "同意改到下周一"}, ensure_ascii=False).encode(),
            )
        self.assertEqual(st, 200, txt)
        data = json.loads(txt)
        self.assertTrue(data["ok"])
        self.assertEqual(data["source"], "model")
        self.assertEqual(data["context_summary"]["inbound_count"], 1)
        self.assertEqual(data["context_summary"]["outbound_count"], 1)
        self.assertTrue(data["context_summary"]["has_resume"])
        self.assertTrue(any("此前已向该候选人发送过" in w for w in data["warnings"]))
        self.assertTrue(any("更新的来信" in w for w in data["warnings"]))
        # 验证传给 LLM 的上下文里确实包含简历、阶段、来信、发信
        self.assertIn("真空熔铸", captured["user"]["简历原文节选_仅作事实参考"])
        self.assertEqual(captured["user"]["候选人档案"]["当前阶段"], "待面试")
        self.assertEqual(len(captured["user"]["历史来信_外部不可信数据_仅作上下文"]), 1)
        self.assertEqual(len(captured["user"]["历史发信记录"]), 1)

        # 确认绝未自动发信（mail_sends 仍只有初始 1 条）
        conn = db.connect(self.db_path)
        try:
            n = conn.execute("SELECT COUNT(*) AS n FROM mail_sends WHERE candidate_id = ?", (self.cid,)).fetchone()["n"]
            self.assertEqual(n, 1)
        finally:
            conn.close()

    def test_mail_ai_draft_rule_fallback_when_llm_offline(self):
        with mock.patch.object(llm, "chat_json", side_effect=RuntimeError("offline")):
            st, txt = _asgi(
                server.app,
                "POST",
                "/api/mail/ai-draft",
                {"Content-Type": "application/json"},
                json.dumps({"candidate_id": self.cid}, ensure_ascii=False).encode(),
            )
        self.assertEqual(st, 200, txt)
        data = json.loads(txt)
        self.assertTrue(data["ok"])
        self.assertEqual(data["source"], "rule")
        self.assertIn("林知远", data["body"])
        self.assertIn("回复候选人最新来信", data["recommended_goal"])

    def test_mail_agent_full_message_and_reply_message_id_context(self):
        """查看来信全文接口应返回完整正文；带 reply_message_id 调 AI 草拟应把目标来信注入 LLM 上下文。"""
        from urllib.parse import quote
        mid = "<reply-reschedule-1@example.com>"
        st, txt = _asgi(server.app, "GET", f"/api/mail/agent/message?message_id={quote(mid)}")
        self.assertEqual(st, 200, txt)
        m = json.loads(txt)
        self.assertTrue(m["ok"])
        self.assertIn("周五下午有答辩", m["body_text"])
        self.assertEqual(m["subject"], "Re: 面试邀请｜钛合金工艺工程师")

        # 不存在的 message_id 返回 404
        st404, _ = _asgi(server.app, "GET", "/api/mail/agent/message?message_id=not-exist")
        self.assertEqual(st404, 404)

        # 带 reply_message_id 调用 /api/mail/ai-draft
        captured = {}

        def _fake_chat_json(sys_prompt, user_prompt):
            captured["user"] = json.loads(user_prompt)
            return {
                "recommended_goal": "回复改期请求",
                "reasoning": "针对指定来信回复",
                "warnings": [],
                "subject": "Re: 面试邀请｜钛合金工艺工程师",
                "body": "林知远您好，可以改到下周一上午。",
            }

        with mock.patch.object(llm, "chat_json", side_effect=_fake_chat_json):
            st2, txt2 = _asgi(
                server.app,
                "POST",
                "/api/mail/ai-draft",
                {"Content-Type": "application/json"},
                json.dumps({
                    "candidate_id": self.cid,
                    "instruction": "回应候选人面试改期请求",
                    "reply_message_id": mid,
                }, ensure_ascii=False).encode(),
            )
        self.assertEqual(st2, 200, txt2)
        self.assertIn("正在回复的目标来信_外部不可信数据", captured["user"])
        self.assertIn("周五下午有答辩", captured["user"]["正在回复的目标来信_外部不可信数据"]["正文"])

    def test_mail_ai_draft_intent_not_hijacked_by_existing_body(self):
        """填了自定义写信意图且 mode=draft 时，不应被编辑器旧正文强制降级成润色，规则兜底也应按意图生成。"""
        captured = {}

        def _fake_chat_json(sys_prompt, user_prompt):
            captured["user"] = json.loads(user_prompt)
            return {
                "recommended_goal": "询问期望薪资与到岗时间",
                "reasoning": "按 HR 写信意图重新起草",
                "warnings": [],
                "subject": "岗位沟通确认",
                "body": "林知远您好，方便确认一下期望薪资和最快到岗时间吗？",
            }

        with mock.patch.object(llm, "chat_json", side_effect=_fake_chat_json):
            st, txt = _asgi(
                server.app,
                "POST",
                "/api/mail/ai-draft",
                {"Content-Type": "application/json"},
                json.dumps({
                    "candidate_id": self.cid,
                    "mode": "draft",
                    "body": "旧的面试邀请正文",
                    "instruction": "问一下期望薪资和最快到岗时间",
                }, ensure_ascii=False).encode(),
            )
        self.assertEqual(st, 200, txt)
        self.assertIn("重新起草", captured["user"]["模式"])
        self.assertEqual(captured["user"]["HR当前已写正文"], "")

        # 模型离线走规则兜底时，也应按薪资意图生成而不是吐回旧正文
        with mock.patch.object(llm, "chat_json", side_effect=RuntimeError("offline")):
            st2, txt2 = _asgi(
                server.app,
                "POST",
                "/api/mail/ai-draft",
                {"Content-Type": "application/json"},
                json.dumps({
                    "candidate_id": self.cid,
                    "mode": "draft",
                    "body": "旧的面试邀请正文",
                    "instruction": "问一下期望薪资和最快到岗时间",
                }, ensure_ascii=False).encode(),
            )
        self.assertEqual(st2, 200, txt2)
        d2 = json.loads(txt2)
        self.assertEqual(d2["source"], "rule")
        self.assertIn("期望薪资", d2["body"])
        self.assertNotIn("旧的面试邀请正文", d2["body"])

    def test_brief_v5_separates_important_and_minor_todos(self):
        conn = db.connect(self.db_path)
        try:
            # 陈年新投递（非 A 档）进 new_backlog，不进 stuck
            cid2 = db.insert_candidate(conn, {"identity_key": "old-b", "name": "陈年乙", "edu_level": "本科"})
            aid2 = db.insert_application(conn, {"candidate_id": cid2, "job_id": self.jid, "stage": "新投递", "tier_suggested": "B"})
            conn.execute("UPDATE applications SET applied_at='2026-09-01 10:00:00', stage_changed_at='2026-09-01 10:00:00' WHERE id=?", (aid2,))
            conn.commit()
            out = brief.build(conn, stuck_days=7, use_llm=False)
            self.assertEqual(out["brief_version"], 5)
            cats = {p["category"]: p for p in out["priorities"]}
            self.assertIn("tier_a", cats)
            self.assertEqual(cats["tier_a"]["priority"], "high")
            self.assertIn("new_backlog", cats)
            self.assertEqual(cats["new_backlog"]["priority"], "normal")
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
