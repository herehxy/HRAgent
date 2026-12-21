"""Agent 稳定性与成本优化回归测试：熔断、规则兜底禁写、工具缓存、停止中断。"""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

from app import db
from app.agent import llm, loop, tools
from app.agent.tools import ToolCtx


def _close_pool_path(path: str) -> None:
    pool = getattr(db._db_pool_local, "by_key", None)
    if not pool:
        return
    for key in list(pool.keys()):
        if key and os.path.abspath(str(key[0])) == os.path.abspath(path):
            conn = pool.pop(key, None)
            if conn is not None:
                try:
                    sqlite3.Connection.close(conn)
                except Exception:                            # noqa: BLE001
                    pass


class CircuitBreakerTest(unittest.TestCase):
    def setUp(self):
        llm.reset_circuit()

    def tearDown(self):
        llm.reset_circuit()

    def test_consecutive_unavailable_errors_open_circuit(self):
        cfg = {"base_url": "http://127.0.0.1:9/v1", "model": "m", "api_key": "k",
               "timeout": 1}
        with mock.patch.object(llm, "_post",
                               side_effect=urllib.error.URLError("down")):
            for _ in range(llm._CIRCUIT_THRESHOLD):
                with self.assertRaises(Exception):
                    llm.chat([{"role": "user", "content": "hi"}], cfg=cfg)
        self.assertTrue(llm.circuit_state(cfg).get("open"))
        called = []
        with mock.patch.object(llm, "_post",
                               side_effect=lambda *a, **k: called.append(1) or {}):
            with self.assertRaises(llm.ModelCircuitOpen):
                llm.chat([{"role": "user", "content": "hi"}], cfg=cfg)
        self.assertEqual(called, [], "熔断期间不应再发起模型请求")

    def test_bad_request_does_not_count_towards_circuit(self):
        cfg = {"base_url": "http://127.0.0.1:9/v1", "model": "m", "api_key": "k"}
        err = urllib.error.HTTPError(cfg["base_url"], 400, "bad", {}, None)
        with mock.patch.object(llm, "_post", side_effect=err):
            for _ in range(llm._CIRCUIT_THRESHOLD + 1):
                with self.assertRaises(Exception):
                    llm.chat([{"role": "user", "content": "hi"}], cfg=cfg)
        self.assertFalse(llm.circuit_state(cfg).get("open"))


class RuleFallbackNoSideEffectTest(unittest.TestCase):
    def test_rule_answer_does_not_ingest_or_call_write_tools(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                ctx = ToolCtx(db_path=dbp, session_id="rule-test",
                              operator="HR", role="hr", cfg={"local": True})
                called = []

                def _fake_exec(name, args, ctx2, progress=None):
                    called.append(name)
                    self.assertIn(
                        name, tools.READ_TOOLS | tools.COMPUTE_TOOLS,
                        f"规则兜底不应调用非只读工具：{name}")
                    return json.dumps({"count": 0, "items": []}, ensure_ascii=False)

                with mock.patch.object(loop, "execute", side_effect=_fake_exec):
                    ans = loop._rule_answer("帮我收取邮箱简历", ctx)
                self.assertIn("收取邮箱简历", ans)
                self.assertNotIn("ingest_resumes", called)
            finally:
                conn.close()
                _close_pool_path(dbp)


class ToolCacheAndCancelTest(unittest.TestCase):
    def setUp(self):
        llm.reset_circuit()

    def tearDown(self):
        llm.reset_circuit()

    def _run_with_llm_replies(self, replies, should_stop=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dbp = os.path.join(tmp.name, "workbench.db")
        self.addCleanup(_close_pool_path, dbp)
        ctx = ToolCtx(db_path=dbp, session_id="cache-test", operator="HR",
                      role="hr", cfg={"local": True})
        spec = next(s for s in tools.TOOL_SPECS
                    if s["function"]["name"] == "pool_stats")
        calls = {"n": 0}

        def _fake_exec(name, args, ctx2, progress=None):
            calls["n"] += 1
            return json.dumps({"people": 1, "calls": calls["n"]},
                              ensure_ascii=False)

        seq = list(replies)

        def _fake_chat(messages, tools=None, cfg=None, **kw):
            return seq.pop(0)

        cfg = {"enabled": True, "base_url": "http://127.0.0.1:9/v1",
               "model": "m", "api_key": "k", "temperature": 0}
        with mock.patch.object(loop.llm, "load_cfg", return_value=cfg), \
                mock.patch.object(loop.llm, "circuit_state",
                                  return_value={"open": False}), \
                mock.patch.object(loop.llm, "model_context_window",
                                  return_value=(128000, "test")), \
                mock.patch.object(loop.llm, "model_parameter_count",
                                  return_value=""), \
                mock.patch.object(loop, "route_tools",
                                  return_value=([spec], ["test"])), \
                mock.patch.object(loop, "match_skill", return_value=None), \
                mock.patch.object(loop, "execute", side_effect=_fake_exec), \
                mock.patch.object(loop.llm, "chat", side_effect=_fake_chat):
            out = loop.run_agent("统计一下人才库", ctx, should_stop=should_stop)
        return out, calls["n"]

    def _call(self, cid):
        return {"content": "", "tool_calls": [{
            "id": cid, "type": "function",
            "function": {"name": "pool_stats", "arguments": "{}"}}],
            "_reasoning": ""}

    def test_duplicate_and_repeated_read_tool_uses_cache(self):
        replies = [
            {"content": "", "tool_calls": [
                {"id": "c1", "type": "function",
                 "function": {"name": "pool_stats", "arguments": "{}"}},
                {"id": "c2", "type": "function",
                 "function": {"name": "pool_stats", "arguments": "{}"}}],
             "_reasoning": ""},
            self._call("c3"),          # 下一轮再次调用同一只读工具 → 命中缓存
            {"content": "统计完成", "tool_calls": [], "_reasoning": ""},
        ]
        out, exec_count = self._run_with_llm_replies(replies)
        self.assertEqual(out.get("answer"), "统计完成")
        self.assertEqual(exec_count, 1, "相同只读工具只应真正执行一次")
        cached_flags = [t.get("cached") for t in out.get("trace") or []]
        self.assertEqual(len(cached_flags), 3)
        self.assertEqual(cached_flags, [False, True, True])

    def test_cancel_returns_stopped_without_model_call(self):
        with mock.patch.object(loop.llm, "load_cfg",
                               return_value={"enabled": True}), \
                mock.patch.object(loop.llm, "circuit_state",
                                  return_value={"open": False}), \
                mock.patch.object(loop.llm, "chat",
                                  side_effect=AssertionError("不应调用模型")):
            with tempfile.TemporaryDirectory() as d:
                dbp = os.path.join(d, "workbench.db")
                conn = db.connect(dbp)
                try:
                    ctx = ToolCtx(db_path=dbp, session_id="stop-test",
                                  operator="HR", role="hr", cfg={"local": True})
                    out = loop.run_agent("统计一下人才库", ctx,
                                         should_stop=lambda: True)
                finally:
                    conn.close()
                    _close_pool_path(dbp)
        self.assertEqual(out.get("mode"), "stopped")

    def test_llm_cancelled_error_not_treated_as_rule_fallback(self):
        with mock.patch.object(loop.llm, "load_cfg",
                               return_value={"enabled": True}), \
                mock.patch.object(loop.llm, "circuit_state",
                                  return_value={"open": False}), \
                mock.patch.object(loop.llm, "model_context_window",
                                  return_value=(128000, "test")), \
                mock.patch.object(loop.llm, "model_parameter_count",
                                  return_value=""), \
                mock.patch.object(loop, "route_tools",
                                  return_value=([], ["test"])), \
                mock.patch.object(loop, "match_skill", return_value=None), \
                mock.patch.object(loop.llm, "chat",
                                  side_effect=llm.LLMCancelled("stop")), \
                mock.patch.object(loop, "_rule_answer",
                                  side_effect=AssertionError("取消不应走规则兜底")):
            with tempfile.TemporaryDirectory() as d:
                dbp = os.path.join(d, "workbench.db")
                conn = db.connect(dbp)
                try:
                    ctx = ToolCtx(db_path=dbp, session_id="cancel-test",
                                  operator="HR", role="hr", cfg={"local": True})
                    out = loop.run_agent("统计一下人才库", ctx)
                finally:
                    conn.close()
                    _close_pool_path(dbp)
        self.assertEqual(out.get("mode"), "stopped")

    def test_calls_signature_normalizes_full_document_max_chars(self):
        def _call(cid, max_chars, full=True):
            return {"id": "c1", "type": "function",
                    "function": {"name": "get_document_text",
                                 "arguments": json.dumps(
                                     {"candidate_id": cid, "full": full,
                                      "max_chars": max_chars})}}
        a = loop._calls_signature([_call("1120", 4000)])
        b = loop._calls_signature([_call("1120", 6000)])
        c = loop._calls_signature([_call("1120", 4000, full=False)])
        self.assertEqual(a, b, "full=true 时 max_chars 语义相同，签名必须一致")
        self.assertNotEqual(a, c)

    def test_repeated_document_read_cycle_stops_without_extra_rounds(self):
        """A→B→A 循环/重复读同一份原文时立即收敛，不再跑满 40 轮。"""
        llm.reset_circuit()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dbp = os.path.join(tmp.name, "workbench.db")
        self.addCleanup(_close_pool_path, dbp)
        conn = db.connect(dbp)
        conn.close()
        ctx = ToolCtx(db_path=dbp, session_id="cycle-test", operator="HR",
                      role="hr", cfg={"local": True})
        spec = next(s for s in tools.TOOL_SPECS
                    if s["function"]["name"] == "get_document_text")
        executed = []

        def _fake_exec(name, args, ctx2, progress=None):
            executed.append((name, dict(args)))
            return json.dumps({"file": "简历.pdf", "text": "原文内容"},
                              ensure_ascii=False)

        def _tc(cid, cid_arg, max_chars):
            return {"id": cid, "type": "function",
                    "function": {"name": "get_document_text",
                                 "arguments": json.dumps(
                                     {"candidate_id": cid_arg, "full": True,
                                      "max_chars": max_chars})}}
        replies = [
            {"content": "", "tool_calls": [_tc("c1", "1120", 4000)],
             "_reasoning": ""},
            {"content": "", "tool_calls": [_tc("c2", "984", 4000)],
             "_reasoning": ""},
            # 同一份原文换 max_chars 再来一次 → 必须识别为重复并收敛
            {"content": "", "tool_calls": [_tc("c3", "1120", 6000)],
             "_reasoning": ""},
            {"content": "基于已读简历给出的结论", "tool_calls": [],
             "_reasoning": ""},
        ]
        seq = list(replies)

        def _fake_chat(messages, tools=None, cfg=None, **kw):
            return seq.pop(0)

        cfg = {"enabled": True, "base_url": "http://127.0.0.1:9/v1",
               "model": "m", "api_key": "k", "temperature": 0}
        with mock.patch.object(loop.llm, "load_cfg", return_value=cfg), \
                mock.patch.object(loop.llm, "circuit_state",
                                  return_value={"open": False}), \
                mock.patch.object(loop.llm, "model_context_window",
                                  return_value=(128000, "test")), \
                mock.patch.object(loop.llm, "model_parameter_count",
                                  return_value=""), \
                mock.patch.object(loop, "route_tools",
                                  return_value=([spec], ["test"])), \
                mock.patch.object(loop, "match_skill", return_value=None), \
                mock.patch.object(loop, "execute", side_effect=_fake_exec), \
                mock.patch.object(loop.llm, "chat", side_effect=_fake_chat):
            out = loop.run_agent("筛选材料+AI 候选人", ctx)
        self.assertEqual(len(executed), 2, "重复读同一份原文不应真正执行第 3 次")
        self.assertEqual(out.get("answer"), "基于已读简历给出的结论")
        self.assertEqual(out.get("stop_reason"), "no_progress")
        self.assertEqual(len(out.get("trace") or []), 2)

    def test_get_document_text_batch_candidate_ids(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                c1 = db.insert_candidate(conn, {"identity_key": "doc-b1", "name": "甲"})
                c2 = db.insert_candidate(conn, {"identity_key": "doc-b2", "name": "乙"})
                for i, (cid, txt) in enumerate(((c1, "甲简历正文"), (c2, "乙简历正文")), 1):
                    db.insert_document(conn, {
                        "file_hash": f"doc-batch-{i}", "candidate_id": cid,
                        "file_name": f"简历{i}.pdf", "raw_text": txt,
                        "parse_engine": "pymupdf", "parse_ok": True,
                        "kind": "resume"})
                ctx = ToolCtx(db_path=dbp, session_id="doc-batch", operator="HR",
                              role="hr", cfg={"local": True})
                raw = tools.execute("get_document_text",
                                    {"candidate_ids": [str(c1), "乙"], "full": True}, ctx)
                out = json.loads(raw)
                self.assertEqual(out.get("count"), 2, out)
                got = {x["candidate_id"]: x["text"] for x in out.get("items") or []}
                self.assertEqual(got.get(c1), "甲简历正文")
                self.assertEqual(got.get(c2), "乙简历正文")
            finally:
                conn.close()
                _close_pool_path(dbp)

    def test_tool_execute_honours_cancel_check(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                ctx = ToolCtx(db_path=dbp, session_id="cancel-tool",
                              operator="HR", role="hr", cfg={"local": True},
                              cancel_check=lambda: True)
                raw = tools.execute("pool_stats", {}, ctx)
                self.assertIn("停止", raw)
            finally:
                conn.close()
                _close_pool_path(dbp)


class MailAssignTest(unittest.TestCase):
    def test_assign_candidate_creates_todo_proposal(self):
        from app.agent import mail_agent
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                cid = db.insert_candidate(conn, {"identity_key": "assign-1",
                                                 "name": "张三"})
                db.insert_application(conn, {"candidate_id": cid, "channel": "测试",
                                             "stage": "待面试"})
                db.record_email(conn, {
                    "message_id": "m-assign-1", "from_addr": "unknown@example.com",
                    "subject": "面试改期申请",
                    "body_text": "老师您好，我想申请改期，调整到下周可以吗？",
                    "received_at": db.now()})
                rule = mail_agent._rule_classify(
                    "面试改期申请", "老师您好，我想申请改期，调整到下周可以吗？",
                    "unknown@example.com")
                with mock.patch.object(mail_agent, "classify_fields",
                                       return_value=rule):
                    out = mail_agent.classify_one(
                        conn, "m-assign-1", create_todo=False, force=True,
                        operator="HR", role="hr")
                self.assertEqual(out.get("intent"), "reschedule")
                self.assertEqual(int(out.get("candidate_id") or 0), 0,
                                 "无姓名/邮箱匹配时不应自动归属")
                res = mail_agent.assign_candidate(
                    conn, "m-assign-1", cid, operator="HR", role="hr")
                self.assertTrue(res.get("ok"), res)
                pid = int(res.get("proposal_id") or 0)
                self.assertTrue(pid)
                row = conn.execute(
                    "SELECT candidate_id, proposal_id FROM mail_agent_analysis "
                    "WHERE message_id = 'm-assign-1'").fetchone()
                self.assertEqual(int(row["candidate_id"]), cid)
                self.assertEqual(int(row["proposal_id"]), pid)
                p = db.get_proposal(conn, pid)
                self.assertEqual(p["tool"], "add_note")
                self.assertEqual(p["status"], "待确认")
            finally:
                conn.close()
                _close_pool_path(dbp)


class MailInboxQueryTest(unittest.TestCase):
    def test_search_and_pagination(self):
        from app.agent import mail_agent
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                for i in range(15):
                    db.record_email(conn, {
                        "message_id": f"m-inbox-{i}",
                        "from_addr": f"user{i}@example.com",
                        "subject": f"测试来信 {i}",
                        "body_text": ("包含特殊关键词" if i == 7 else "普通内容") + f" #{i}",
                        "received_at": db.now()})
                conn.commit()
                r1 = mail_agent.query_inbox(conn, page=1, page_size=5)
                self.assertEqual(r1["total"], 15)
                self.assertEqual(r1["total_pages"], 3)
                self.assertEqual(len(r1["items"]), 5)
                self.assertEqual(r1["items"][0]["message_id"], "m-inbox-14")
                r2 = mail_agent.query_inbox(conn, page=2, page_size=5)
                self.assertEqual(len(r2["items"]), 5)
                self.assertEqual(r2["items"][0]["message_id"], "m-inbox-9")
                rq = mail_agent.query_inbox(conn, q="特殊关键词", page=1, page_size=5)
                self.assertEqual(rq["total"], 1)
                self.assertEqual(rq["items"][0]["message_id"], "m-inbox-7")
            finally:
                conn.close()
                _close_pool_path(dbp)


if __name__ == "__main__":
    unittest.main()
