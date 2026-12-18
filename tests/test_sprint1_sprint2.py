# -*- coding: utf-8 -*-
"""Sprint 1 + Sprint 2 回归测试：发信防呆、自动收信脉搏、副驾多轮记忆与动作芯片。"""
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
from tests.selftest import _asgi  # noqa: E402


class Sprint1Sprint2Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sprint12-")
        self.db_path = os.path.join(self.tmp, "t.db")
        self._old_db = server.DB_PATH
        self._old_auth = os.environ.get("TP_AUTH")
        os.environ["TP_AUTH"] = "0"
        server.DB_PATH = self.db_path
        conn = db.connect(self.db_path)
        try:
            self.jid1 = db.upsert_job(conn, {"role": "钛合金工艺工程师", "min_edu": "本科"}, title="钛合金工艺工程师")
            self.jid2 = db.upsert_job(conn, {"role": "超导材料研发工程师", "min_edu": "硕士"}, title="超导材料研发工程师")
            self.email = "lin.s12@example.com"
            self.cid = db.insert_candidate(conn, {
                "identity_key": "s12-u1",
                "name": "林知远",
                "edu_level": "硕士",
                "school": "西北工业大学",
                "email_enc": crypto.encrypt(self.email),
                "email_bidx": crypto.blind_index(self.email),
            })
            self.aid = db.insert_application(conn, {
                "candidate_id": self.cid,
                "job_id": self.jid1,
                "stage": "待面试",
                "tier_suggested": "A",
                "channel": "测试",
            })
            conn.execute("UPDATE applications SET interview_date='2026-12-20' WHERE id=?", (self.aid,))
            db.insert_document(conn, {
                "file_hash": "hash-s12-1",
                "candidate_id": self.cid,
                "application_id": self.aid,
                "file_name": "林知远.pdf",
                "archived_path": os.path.join(self.tmp, "lin.pdf"),
                "parse_ok": True,
                "kind": "resume",
                "raw_text": "具备钛合金真空熔铸经验。",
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

    def _call(self, method: str, url: str, payload: dict | None = None) -> tuple[int, dict]:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else b""
        st, txt = _asgi(server.app, method, url, {"Content-Type": "application/json"}, raw)
        return st, json.loads(txt)

    def test_mail_precheck_detects_blockers_and_warnings(self):
        # 1) 占位符强拦截
        st, d = self._call("POST", "/api/mail/precheck", {
            "candidate_id": self.cid, "to": self.email,
            "subject": "面试邀请", "body": "林知远您好，请于【待填：日期】参加面试。",
            "attachment_count": 0,
        })
        self.assertEqual(st, 200)
        self.assertFalse(d["passed"])
        self.assertTrue(d["blockers"])

        # 2) 称呼错人 + 漏附件 + 面试日期不符 + 提错岗位
        st, d2 = self._call("POST", "/api/mail/precheck", {
            "candidate_id": self.cid, "to": self.email,
            "subject": "面试邀请｜超导材料研发工程师",
            "body": "张伟您好：\n请于 2026-12-25 参加超导材料研发工程师面试，详见附件日程表。",
            "attachment_count": 0,
        })
        self.assertEqual(st, 200)
        self.assertEqual(d2["blockers"], [])
        ws = " ".join(d2["warnings"])
        self.assertIn("附件", ws)
        self.assertIn("张伟", ws)
        self.assertIn("2026-12-20", ws)
        self.assertIn("超导材料研发工程师", ws)

        # 3) 完全正常 → 无警告放行
        st, d3 = self._call("POST", "/api/mail/precheck", {
            "candidate_id": self.cid, "to": self.email,
            "subject": "面试邀请｜钛合金工艺工程师",
            "body": "林知远您好：\n请于 2026-12-20 参加钛合金工艺工程师面试，详见附件。",
            "attachment_count": 1,
        })
        self.assertEqual(st, 200)
        self.assertTrue(d3["passed"])

    def test_agent_pulse_and_auto_mail_min_interval_validation(self):
        # 按分钟 < 5 应返回 422（不再静默截断）
        st, _ = self._call("POST", "/api/settings", {
            "auto_ingest_mail": True, "auto_ingest_unit": "minute", "auto_ingest_every": 2,
        })
        self.assertEqual(st, 422)

        # 记录一次失败状态后，pulse 应清晰暴露错误
        server._set_auto_mail_status({"state": "error", "last_error": "IMAP 认证失败"})
        st, p = self._call("GET", "/api/agent/pulse")
        self.assertEqual(st, 200)
        self.assertEqual(p["auto_mail"]["state"], "error")
        self.assertIn("IMAP", p["auto_mail"]["last_error"])

    def test_copilot_multi_turn_history_confidence_and_suggested_actions(self):
        captured = {}

        def _fake_run(prompt, ctx, history, extra_context=None):
            captured["sid"] = ctx.session_id
            captured["history"] = history
            return {"answer": "建议重点考察熔铸工艺参数控制。", "mode": "model", "tools": []}

        with mock.patch.object(server, "run_agent", side_effect=_fake_run):
            st, data = self._call("POST", f"/api/agent/candidate/{self.cid}/copilot", {
                "action": "custom",
                "question": "那面试重点问什么？",
                "session_id": "copilot-multi-1",
                "history": [
                    {"role": "user", "content": "总结一下这位候选人"},
                    {"role": "assistant", "content": "有钛合金真空熔铸经验"},
                ],
            })
        self.assertEqual(st, 200)
        self.assertEqual(captured["sid"], "copilot-multi-1")
        self.assertEqual(len(captured["history"]), 2)
        self.assertIn(data["confidence"], ("high", "medium", "low"))
        self.assertNotIn("raw_text", data["candidate"])
        act_types = [a["type"] for a in data["suggested_actions"]]
        self.assertIn("outline", act_types)
        self.assertIn("mail", act_types)

    def test_copilot_passes_proposals_and_ui_renders_confirm_cards(self):
        """候选人助手（AI 副驾）生成提案/草稿时：接口带回，前端必须渲染确认按钮。"""
        from app import ui_v2_js
        fake_out = {
            "answer": "已提交 2 条待确认提案，请点下方确认按钮：",
            "mode": "model",
            "tools": [],
            "pending_proposals": [
                {"proposal_id": 446, "tool": "set_interview_info",
                 "tool_label": "面试信息登记", "summary": "登记面试信息",
                 "risk": "中", "status": "待确认", "candidate_id": self.cid,
                 "candidate_name": "林知远", "changes": [], "current_turn": True},
                {"proposal_id": 447, "tool": "set_stage",
                 "tool_label": "推进阶段", "summary": "初筛通过 → 待面试",
                 "risk": "中", "status": "待确认", "candidate_id": self.cid,
                 "candidate_name": "林知远", "changes": [], "current_turn": True},
            ],
            "drafts": [{"candidate_id": self.cid, "subject": "面试邀请",
                        "body": "面试通知正文"}],
        }

        def _fake_run(prompt, ctx, history, extra_context=None):
            return dict(fake_out)

        with mock.patch.object(server, "run_agent", side_effect=_fake_run):
            st, data = self._call("POST", f"/api/agent/candidate/{self.cid}/copilot", {
                "action": "custom", "question": "安排面试并推进阶段",
                "session_id": "copilot-proposal-1",
            })
        self.assertEqual(st, 200)
        self.assertEqual(len(data.get("pending_proposals") or []), 2)
        self.assertEqual(len(data.get("drafts") or []), 1)

        js = ui_v2_js._JS
        self.assertIn("renderProposalCards(_cpCards, final.pending_proposals", js)
        self.assertIn("renderDraftCards(_cpCards, final.drafts)", js)
        self.assertIn("bindProposalCards(thread)", js)
        self.assertIn("bindDraftCards(thread)", js)
        self.assertIn("hideCand: true", js)


if __name__ == "__main__":
    unittest.main()
