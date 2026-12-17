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

from app import actions, crypto, db, server  # noqa: E402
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

    def test_manage_candidate_set_outcome_tolerates_missing_stage_and_aliases(self):
        """模型通过 manage_candidate 打面试结论时，省去 stage、传 name/JSON 字符串或同义结论词都应成功生成提案。"""
        from app.agent import tools as agent_tools
        conn = db.connect(self.db_path)
        try:
            conn.execute("UPDATE applications SET stage='已面试' WHERE id=?", (self.aid,))
            conn.commit()
        finally:
            conn.close()
        ctx = agent_tools.ToolCtx(db_path=self.db_path, session_id="t-mc", operator="HR", role="hr")
        res1 = json.loads(agent_tools.execute(
            "manage_candidate",
            {"action": "set_outcome", "payload": json.dumps({"name": "林知远", "outcome": "通过"}, ensure_ascii=False)},
            ctx,
        ))
        self.assertEqual(res1.get("status"), "pending_confirmation", res1)
        self.assertIn("拟录用", res1.get("summary", ""))
        self.assertIn("已面试", res1.get("summary", ""))

        res2 = json.loads(agent_tools.execute(
            "manage_candidate",
            {"action": "set_stage", "candidate": "林知远", "outcome": "淘汰"},
            ctx,
        ))
        self.assertEqual(res2.get("status"), "pending_confirmation", res2)
        self.assertIn("不录用", res2.get("summary", ""))

    def test_router_and_universal_tool_tolerance_and_inbox_tool(self):
        """路由覆盖面、全写工具参数别名容错、list_inbox_mails 联动、llm base_url 友好报错回归。"""
        from app.agent import router, tools as agent_tools
        self.assertEqual(router.missing_tools(), [])

        for q, expected in [
            ("给李四打个标签叫重点跟进", "manage_candidate"),
            ("整理一下赵海的面评记录", "manage_candidate"),
            ("帮我看看最近收到的重要邮件", "list_inbox_mails"),
        ]:
            specs, _ = router.route_tools(q)
            names = [s["function"]["name"] for s in specs]
            self.assertIn(expected, names, f"Query={q} -> {names}")

        # add_note 用 name + content，add_tag 用 candidate + tags 均应成功出提案
        ctx = agent_tools.ToolCtx(db_path=self.db_path, session_id="t-tol", operator="HR", role="hr")
        r_note = json.loads(agent_tools.execute(
            "manage_candidate",
            {"action": "add_note", "payload": {"name": "林知远", "content": "技术基础扎实，建议复试"}},
            ctx,
        ))
        self.assertEqual(r_note.get("status"), "pending_confirmation", r_note)

        r_tag = json.loads(agent_tools.execute(
            "manage_candidate",
            {"action": "add_tag", "payload": {"candidate": "林知远", "tags": ["重点跟进"]}},
            ctx,
        ))
        self.assertEqual(r_tag.get("status"), "pending_confirmation", r_tag)

        # list_inbox_mails 应能查到邮件 Agent 分类后的高优来信
        conn = db.connect(self.db_path)
        try:
            with mock.patch.object(llm, "chat_json", side_effect=RuntimeError("offline")):
                mail_agent.classify_one(conn, "<reply-reschedule-1@example.com>", create_todo=False, auto=True)
        finally:
            conn.close()
        r_in = json.loads(agent_tools.execute("list_inbox_mails", {"intent": "important"}, ctx))
        self.assertEqual(r_in.get("count"), 1, r_in)
        self.assertEqual(r_in["items"][0]["intent"], "reschedule")
        self.assertEqual(r_in["items"][0]["candidate_name"], "林知远")

        # 缺失 base_url 不再抛裸 KeyError
        with self.assertRaises(ValueError):
            llm._require_base_url({})

    def test_proactive_noise_suppression_and_offer_sign_proposal_and_multi_app_hint(self):
        """proactive 不扫新投递缺联系方式；Offer 接受来信直接出 set_sign_status 提案；一人多投报错带岗位与阶段。"""
        from app.agent import proactive, tools as agent_tools
        conn = db.connect(self.db_path)
        try:
            # 1) 新投递缺联系方式不应生成提案；待面试缺联系方式应生成提案
            c_new = db.insert_candidate(conn, {"identity_key": "mc-new", "name": "无联系新投"})
            a_new = db.insert_application(conn, {"candidate_id": c_new, "job_id": self.jid, "stage": "新投递"})
            c_act = db.insert_candidate(conn, {"identity_key": "mc-act", "name": "无联系待面"})
            a_act = db.insert_application(conn, {"candidate_id": c_act, "job_id": self.jid, "stage": "待面试"})
            # 预插一条旧的新投递 missing_contact 提案，验证扫描会自动清理
            old_pid = db.create_proposal(
                conn, "auto", "add_note", {"application_id": a_new, "note": "old"},
                "旧低价值提醒", "低", source="agent_auto", dedup_key=f"missing_contact:app#{a_new}",
            )
            conn.commit()
            proactive.scan_and_propose(conn, stuck_days=7, max_per_run=20)
            st_old = conn.execute("SELECT status FROM proposals WHERE id=?", (old_pid,)).fetchone()["status"]
            self.assertEqual(st_old, "已拒绝")
            st_act = conn.execute(
                "SELECT COUNT(*) AS n FROM proposals WHERE dedup_key=? AND status='待确认'",
                (f"missing_contact:app#{a_act}",),
            ).fetchone()["n"]
            self.assertEqual(st_act, 1)

            # 2) 已发放offer 候选人回信确认接受 Offer → 生成 set_sign_status 提案
            conn.execute("UPDATE applications SET stage='已发放offer' WHERE id=?", (self.aid,))
            db.record_email(conn, {
                "message_id": "<offer-accept-1@example.com>",
                "from_addr": f"Candidate <{self.email}>",
                "subject": "Re: 录用通知",
                "received_at": "2026-12-17 09:00:00",
                "body_text": "感谢贵单位录用，我确认接受Offer并按期签约入职！",
                "has_attachment": 0,
                "processed": 1,
            })
            conn.commit()
            with mock.patch.object(llm, "chat_json", side_effect=RuntimeError("offline")):
                r_oa = mail_agent.classify_one(conn, "<offer-accept-1@example.com>", create_todo=True, auto=True)
            self.assertEqual(r_oa["intent"], "offer_accept")
            prow = db.get_proposal(conn, r_oa["proposal_id"])
            self.assertEqual(prow["tool"], "set_sign_status")
            self.assertEqual((prow.get("args") or {}).get("status"), "已签约")
            # 确认提案必须能真正执行（本轮修复：原先传 sign_status 键导致确认必失败）
            r_apply = actions.apply_proposal(self.db_path, r_oa["proposal_id"], "approve", "HR", "hr")
            self.assertTrue(r_apply.get("ok"), r_apply)
            arow = conn.execute("SELECT sign_status, signed_at FROM applications WHERE id=?",
                                (self.aid,)).fetchone()
            self.assertEqual(arow["sign_status"], "已签约")
            self.assertTrue(arow["signed_at"])

            # 3) 一人多投调 set_stage 时，报错应列明每条投递的岗位与阶段
            jid2 = db.upsert_job(conn, {"code": "J-MAIL-2", "min_edu": "本科"}, title="材料研发岗")
            db.insert_application(conn, {"candidate_id": self.cid, "job_id": jid2, "stage": "新投递"})
            conn.commit()
        finally:
            conn.close()

        ctx = agent_tools.ToolCtx(db_path=self.db_path, session_id="t-multi", operator="HR", role="hr")
        err_res = json.loads(agent_tools.execute(
            "manage_candidate",
            {"action": "set_stage", "payload": {"name": "林知远", "stage": "已面试"}},
            ctx,
        ))
        self.assertIn("待入职", err_res.get("error", ""))
        self.assertIn("材料研发岗", err_res.get("error", ""))

    def test_export_roster_tier_scope_cids_and_no_fake_proposal_false_positive(self):
        """export_roster 必须按 tier / scope 里的档位 / candidate_ids 过滤，且导出回复不被假提案护栏误杀。"""
        from app.agent import loop as agent_loop, tools as agent_tools
        conn = db.connect(self.db_path)
        try:
            # 插入一个 B 档候选人（初始 self.cid 是 A 档）
            cid_b = db.insert_candidate(conn, {"identity_key": "exp-b", "name": "乙档人", "edu_level": "本科"})
            db.insert_application(conn, {"candidate_id": cid_b, "job_id": self.jid, "stage": "新投递", "tier_suggested": "B"})
            conn.commit()
        finally:
            conn.close()

        ctx = agent_tools.ToolCtx(db_path=self.db_path, session_id="t-exp", operator="HR", role="hr")
        r1 = json.loads(agent_tools.execute("export_roster", {"tier": "A"}, ctx))
        self.assertEqual(r1.get("count"), 1, r1)
        self.assertIn("tier=A", r1.get("download_url", ""))

        # 真实下载接口 /api/export/roster?tier=A&format=csv 也只导出 A 档（不含乙档人）
        st_csv, csv_txt = _asgi(server.app, "GET", "/api/export/roster?tier=A&format=csv")
        self.assertEqual(st_csv, 200)
        self.assertIn("林知远", csv_txt)
        self.assertNotIn("乙档人", csv_txt)

        # 漏传 tier 但 scope 写了「A档名单」，也必须自动按 A 档过滤，绝不导出全库
        r2 = json.loads(agent_tools.execute("export_roster", {"scope": "A档名单"}, ctx))
        self.assertEqual(r2.get("count"), 1, r2)
        self.assertIn("tier=A", r2.get("download_url", ""))

        # 负向 / 范围 scope 不能猜成单档（非A档、A-D档、A档以外、B档以下）
        for _neg_scope in ("非A档名单", "A-D档名单", "A档以外", "B档以下"):
            _rn = json.loads(agent_tools.execute("export_roster", {"scope": _neg_scope}, ctx))
            self.assertEqual(_rn.get("count"), 2, (_neg_scope, _rn))
            self.assertNotIn("tier=", _rn.get("download_url", ""), _neg_scope)

        # 指定 candidate_ids（按姓名，list / 字符串两种形式）只导出指定人
        r3 = json.loads(agent_tools.execute("export_roster", {"candidate_ids": ["乙档人"]}, ctx))
        self.assertEqual(r3.get("count"), 1, r3)
        self.assertIn("candidate_ids=", r3.get("download_url", ""))
        r3s = json.loads(agent_tools.execute("export_roster", {"candidate_ids": "乙档人"}, ctx))
        self.assertEqual(r3s.get("count"), 1, r3s)
        self.assertIn("candidate_ids=", r3s.get("download_url", ""))
        r3bad = json.loads(agent_tools.execute(
            "export_roster", {"candidate_ids": ["绝对不存在的人XYZ"]}, ctx))
        self.assertIn("未能解析", r3bad.get("error", ""))

        # kw 别名必须真正按 keyword 过滤，而不是被放行后静默忽略
        r_kw = json.loads(agent_tools.execute("export_roster", {"kw": "乙档人"}, ctx))
        self.assertEqual(r_kw.get("count"), 1, r_kw)
        self.assertIn("kw=", r_kw.get("download_url", ""))

        # 未知筛选参数必须拦截报错，严禁静默导出全库
        r_unk = json.loads(agent_tools.execute("export_roster", {"min_years": 5}, ctx))
        self.assertIn("不支持参数", r_unk.get("error", ""))

        # 导出接口对非法 candidate_ids 必须 400，绝不退化成导出全库
        st_bad, txt_bad = _asgi(server.app, "GET", "/api/export/roster?candidate_ids=abc&format=csv")
        self.assertEqual(st_bad, 400, txt_bad[:200])
        self.assertNotIn("林知远", txt_bad)
        st_bad2, _ = _asgi(server.app, "GET", "/api/export/roster?candidate_ids=1,abc&format=csv")
        self.assertEqual(st_bad2, 400)
        st_bad3, _ = _asgi(server.app, "GET", "/api/export/resume-bundle?candidate_ids=abc")
        self.assertEqual(st_bad3, 400)

        # export_resume_bundle / export_resumes 的 names/candidates 别名不能被未知参数拦截误伤
        r_bundle = json.loads(agent_tools.execute("export_resume_bundle", {"names": ["林知远"]}, ctx))
        self.assertNotIn("不支持参数", json.dumps(r_bundle, ensure_ascii=False))

        # export_interview_schedule 支持按 interview_unit 过滤
        r_iv1 = json.loads(agent_tools.execute("export_interview_schedule", {"interview_unit": "工艺研究所"}, ctx))
        self.assertEqual(r_iv1.get("count"), 1, r_iv1)
        r_iv0 = json.loads(agent_tools.execute("export_interview_schedule", {"interview_unit": "不存在单位"}, ctx))
        self.assertEqual(r_iv0.get("count"), 0, r_iv0)

        # 导出成功后回复「已为您生成完整 Excel 表格（含档位、阶段…）」不得触发假提案拦截
        trace = [{"tool": "export_roster", "write": False, "ok": True}]
        self.assertFalse(agent_loop._looks_like_fake_proposal(
            "已为您生成完整 A 档名单 Excel 表格，包含姓名、学校、学历、档位、阶段等信息。", trace
        ))
        # 同一句里混合「导出 + 完成态写操作声明」仍必须按假提案拦截
        self.assertTrue(agent_loop._looks_like_fake_proposal(
            "已为您修改候选人档位并导出名单。", trace))
        self.assertTrue(agent_loop._looks_like_fake_proposal(
            "已为您将候选人阶段推进到待入职，并已导出名单。", trace))

    def test_guopin_zip_upload_and_recursive_dir_ingest(self):
        """支持直接上传国聘 .zip 批量包：自动安全解压嵌套目录、跳过 __MACOSX、防路径穿越、自动标渠道「国聘」。"""
        import io
        import zipfile
        from urllib.parse import quote
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("国聘简历/工艺研究所/周明轩_简历.txt",
                        "姓名：周明轩\n学历：硕士\n毕业院校：哈尔滨工业大学\n专业：材料加工工程\n电话：13800138999\n邮箱：zhoumx@example.com\n")
            zf.writestr("__MACOSX/._周明轩_简历.txt", "junk")
            zf.writestr("../../outside_escape.txt",
                        "姓名：越权测试\n学历：本科\n电话：13900139000\n")
            zf.writestr("/abs/path.txt",
                        "姓名：绝对路径\n学历：本科\n电话：13900139001\n")
            zf.writestr("C:/evil/drive.txt",
                        "姓名：盘符穿越\n学历：本科\n电话：13900139002\n")
        st, txt = _asgi(
            server.app, "POST",
            f"/api/upload?name={quote('国聘_2027届简历导出.zip')}",
            {"Content-Type": "application/octet-stream"},
            buf.getvalue(),
        )
        self.assertEqual(st, 200, txt)
        res = json.loads(txt)
        self.assertTrue(res.get("ok"), res)
        conn = db.connect(self.db_path)
        try:
            row = conn.execute(
                "SELECT c.name, a.channel FROM candidates c "
                "JOIN applications a ON a.candidate_id = c.id "
                "WHERE c.name = '周明轩' LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(row, "ZIP 嵌套目录里的周明轩应已成功入库")
            self.assertEqual(row["channel"], "国聘")
            leaked = conn.execute(
                "SELECT COUNT(*) AS n FROM candidates WHERE name IN ('越权测试','绝对路径','盘符穿越')"
            ).fetchone()["n"]
            self.assertEqual(leaked, 0, "路径穿越/绝对路径 ZIP 条目不应被解压入库")
        finally:
            conn.close()

    def test_recursive_folder_zip_ingest_and_channel_detection(self):
        """文件夹递归扫描 + 文件夹内 ZIP 安全解压 + 渠道自动识别。"""
        import shutil
        import tempfile
        import zipfile
        from unittest import mock
        from app import ingest as ingest_mod
        tmp = tempfile.mkdtemp(prefix="recursive-ingest-")
        self.addCleanup(shutil.rmtree, tmp, True)
        folder = os.path.join(tmp, "resumes")
        nested = os.path.join(folder, "智联招聘", "子目录")
        os.makedirs(nested)
        with open(os.path.join(nested, "李四_简历.txt"), "w", encoding="utf-8") as fh:
            fh.write("姓名：李四\n学历：本科\n电话：13800138888\n邮箱：lisi@example.com\n")
        with zipfile.ZipFile(os.path.join(folder, "国聘导出.zip"), "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("国聘简历/王五_简历.txt",
                        "姓名：王五\n学历：硕士\n电话：13800138889\n邮箱：wangwu@example.com\n")
            zf.writestr("../escape.txt", "姓名：越权测试\n学历：本科\n")
        dbp = os.path.join(tmp, "rec.db")
        with mock.patch.object(ingest_mod, "spawn_auto_analysis"):
            rep = ingest_mod.ingest_dir(folder, {}, {}, dbp,
                                        cfg={"max_attachment_mb": 20}, job_id=None)
        self.assertEqual(rep.get("added"), 2, rep)
        self.assertEqual(rep.get("zips_unpacked"), 1, rep)
        conn = db.connect(dbp)
        try:
            rows = {r["name"]: r["channel"] for r in conn.execute(
                "SELECT c.name, a.channel FROM candidates c "
                "JOIN applications a ON a.candidate_id = c.id").fetchall()}
        finally:
            conn.close()
        self.assertEqual(rows.get("李四"), "智联招聘")
        self.assertEqual(rows.get("王五"), "国聘")
        self.assertNotIn("越权测试", rows)

    def test_avatar_exif_transpose_fixes_upside_down_photo(self):
        """带 EXIF Orientation=3（180° 倒置）的照片经 _open_rgb 解码后必须自动转正。"""
        import io
        from PIL import Image
        from app import avatar
        im = Image.new("RGB", (100, 120), (255, 255, 255))
        # 顶部涂红，底部涂蓝；标上 EXIF Orientation=3 后转正应变成顶部蓝、底部红
        for y in range(60):
            for x in range(100):
                im.putpixel((x, y), (220, 20, 20))
        for y in range(60, 120):
            for x in range(100):
                im.putpixel((x, y), (20, 20, 220))
        exif = im.getexif()
        exif[274] = 3  # Orientation = 180 deg
        buf = io.BytesIO()
        im.save(buf, format="JPEG", exif=exif.tobytes())
        out = avatar._open_rgb(buf.getvalue())
        self.assertIsNotNone(out)
        top_px = out.getpixel((50, 10))
        bot_px = out.getpixel((50, 110))
        self.assertGreater(top_px[2], top_px[0], f"顶部应转为蓝色，实际 {top_px}")
        self.assertGreater(bot_px[0], bot_px[2], f"底部应转为红色，实际 {bot_px}")

    def test_avatar_version_bump_resets_only_auto_avatars(self):
        """算法升级重抽只重置自动抽取的旧头像；人工上传 / 人工去掉 / 失败标记保持原样。"""
        from app import avatar
        self.assertEqual(avatar.EXTRACT_VERSION, "4")
        conn = db.connect(self.db_path)
        try:
            conn.execute("UPDATE candidates SET avatar_path = ? WHERE id = ?",
                         ("data/avatars/1_auto.jpg", self.cid))
            cid_manual = db.insert_candidate(conn, {
                "identity_key": "av-manual", "name": "人工头像", "edu_level": "本科"})
            conn.execute("UPDATE candidates SET avatar_path = ? WHERE id = ?",
                         ("data/avatars/2.jpg", cid_manual))
            db.add_audit(conn, "candidate", str(cid_manual), "avatar_upload",
                         "", "上传证件照", "HR", "hr")
            cid_cleared = db.insert_candidate(conn, {
                "identity_key": "av-clear", "name": "去掉头像", "edu_level": "本科"})
            conn.execute("UPDATE candidates SET avatar_path = '-' WHERE id = ?", (cid_cleared,))
            db.add_audit(conn, "candidate", str(cid_cleared), "avatar_clear",
                         "", "去掉证件照", "HR", "hr")
            cid_failed = db.insert_candidate(conn, {
                "identity_key": "av-fail", "name": "抽取失败", "edu_level": "本科"})
            conn.execute("UPDATE candidates SET avatar_path = '-' WHERE id = ?", (cid_failed,))
            conn.commit()
            changed = avatar._reset_auto_avatars(conn)
            self.assertEqual(changed, 1)
            rows = {int(r["id"]): r["avatar_path"] for r in conn.execute(
                "SELECT id, avatar_path FROM candidates WHERE id IN (?,?,?,?)",
                (self.cid, cid_manual, cid_cleared, cid_failed)).fetchall()}
        finally:
            conn.close()
        self.assertIsNone(rows[self.cid])
        self.assertEqual(rows[cid_manual], "data/avatars/2.jpg")
        self.assertEqual(rows[cid_cleared], "-")
        self.assertEqual(rows[cid_failed], "-")

    def test_brief_v5_separates_important_and_minor_todos(self):
        conn = db.connect(self.db_path)
        try:
            # 陈年新投递（非 A 档）进 new_backlog，不进 stuck
            cid2 = db.insert_candidate(conn, {"identity_key": "old-b", "name": "陈年乙", "edu_level": "本科"})
            aid2 = db.insert_application(conn, {"candidate_id": cid2, "job_id": self.jid, "stage": "新投递", "tier_suggested": "B"})
            conn.execute("UPDATE applications SET applied_at='2026-09-01 10:00:00', stage_changed_at='2026-09-01 10:00:00' WHERE id=?", (aid2,))
            conn.commit()
            out = brief.build(conn, stuck_days=7, use_llm=False)
            self.assertEqual(out["brief_version"], 6)
            cats = {p["category"]: p for p in out["priorities"]}
            self.assertNotIn("tier_a", cats)   # 首页不再展示 A 档推荐提醒
            self.assertIn("new_backlog", cats)
            self.assertEqual(cats["new_backlog"]["priority"], "normal")
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
