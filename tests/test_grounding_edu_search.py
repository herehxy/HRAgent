"""反幻觉与完整教育经历检索回归测试。

事故复盘（2026-12-21）：库内候选人吴辰辰本科材料成型及控制工程、硕士软件工程，
但 list_candidates 的专业/院校筛选只看最高学历列，搜「材料」查不到他；搜索摘要
_brief 也不返回 edu_history，模型看不到本科专业；随后模型在 0 次工具调用的轮次
里编造了「西安交通大学计算机技术」等完全错误的信息。
"""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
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


_EDU = [
    {"degree": "本科", "school": "中国石油大学（华东）",
     "major": "材料成型及控制工程", "start": "2019.09", "end": "2023.06"},
    {"degree": "硕士", "school": "中国科学技术大学",
     "major": "软件工程", "start": "2024.09", "end": "2027.06"},
]


class EducationHistorySearchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dbp = os.path.join(self.tmp.name, "workbench.db")
        self.addCleanup(_close_pool_path, self.dbp)
        self.conn = db.connect(self.dbp)
        self.addCleanup(self.conn.close)
        self.cid = db.insert_candidate(self.conn, {
            "identity_key": "wu-chenchen",
            "name": "吴辰辰", "gender": "男", "edu_level": "硕士",
            "school": "中国科学技术大学", "major": "软件工程",
            "first_degree_school": "中国石油大学（华东）",
            "edu_history": json.dumps(_EDU, ensure_ascii=False),
        })
        self.other = db.insert_candidate(self.conn, {
            "identity_key": "other-person", "name": "张三",
            "edu_level": "本科", "school": "北京大学", "major": "历史学",
            "edu_history": json.dumps([
                {"degree": "本科", "school": "北京大学", "major": "历史学",
                 "start": "2018.09", "end": "2022.06"}], ensure_ascii=False),
        })

    def _names(self, rows):
        return [r.get("name") for r in rows]

    def test_major_filter_matches_bachelor_education_history(self):
        rows = db.list_candidates(self.conn, major="材料成型及控制工程")
        self.assertIn(self.cid, [r["id"] for r in rows])
        self.assertNotIn(self.other, [r["id"] for r in rows])
        # 宽泛关键词（「材料」）同样应该通过本科专业命中
        rows2 = db.list_candidates(self.conn, major="材料")
        self.assertIn(self.cid, [r["id"] for r in rows2])

    def test_school_filter_and_keyword_match_first_degree_and_history(self):
        rows = db.list_candidates(self.conn, school="中国石油大学")
        self.assertIn(self.cid, [r["id"] for r in rows])
        # 关键词本身就是校名时走院校特判，也必须覆盖第一学历院校/教育经历
        kw = db.list_candidates(self.conn, keyword="中国石油大学")
        self.assertIn(self.cid, [r["id"] for r in kw])
        kw2 = db.list_candidates(self.conn, keyword="材料成型及控制工程")
        self.assertIn(self.cid, [r["id"] for r in kw2])

    def test_search_candidates_brief_and_agent_tool_include_edu_history(self):
        ctx = ToolCtx(db_path=self.dbp, session_id="edu-search",
                      operator="HR", role="hr", cfg={"local": True})
        raw = tools.execute("search_candidates", {"major": "材料", "limit": 10}, ctx)
        out = json.loads(raw)
        hit = next((x for x in out.get("candidates") or []
                    if x.get("candidate_id") == self.cid), None)
        self.assertIsNotNone(hit, out)
        self.assertEqual(hit.get("first_degree_school"), "中国石油大学（华东）")
        edu = hit.get("edu_history") or []
        self.assertEqual(len(edu), 2, edu)
        self.assertEqual(edu[0].get("major"), "材料成型及控制工程")
        self.assertEqual(edu[1].get("major"), "软件工程")
        # 摘要不要带上详情专用的重字段
        for e in edu:
            self.assertNotIn("subjects", e)


class GroundingGuardTest(unittest.TestCase):
    def setUp(self):
        llm.reset_circuit()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dbp = os.path.join(self.tmp.name, "workbench.db")
        self.addCleanup(_close_pool_path, self.dbp)
        conn = db.connect(self.dbp)
        self.cid = db.insert_candidate(conn, {
            "identity_key": "wu-grounding", "name": "吴辰辰",
            "gender": "男", "edu_level": "硕士",
            "school": "中国科学技术大学", "major": "软件工程",
            "first_degree_school": "中国石油大学（华东）",
            "edu_history": json.dumps(_EDU, ensure_ascii=False),
        })
        conn.close()

    def tearDown(self):
        llm.reset_circuit()

    def _run(self, replies, question, history=None, images=None):
        ctx = ToolCtx(db_path=self.dbp, session_id="grounding-test",
                      operator="HR", role="hr", cfg={"local": True})
        specs = [s for s in tools.TOOL_SPECS
                 if s["function"]["name"] in
                 ("get_candidate", "get_candidates", "search_candidates",
                  "get_document_text", "pool_stats")]
        seq = list(replies)
        seen = []

        def _fake_chat(messages, tools=None, cfg=None, **kw):
            seen.append(list(messages))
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
                                  return_value=(specs, ["test"])), \
                mock.patch.object(loop, "match_skill", return_value=None), \
                mock.patch.object(loop.llm, "chat", side_effect=_fake_chat):
            out = loop.run_agent(question, ctx, history=history, images=images)
        return out, seen

    def test_no_tool_fake_answer_is_nudged_then_real_tool_answer_accepted(self):
        fake = {"content": "吴辰辰 id:100，本科 2018.09–2022.06 西安交通大学 材料科学与工程，"
                           "硕士 2023.09–至今 西安交通大学 计算机技术，会 Java/Spring Boot。",
                "tool_calls": [], "_reasoning": ""}
        call = {"content": "", "tool_calls": [{
            "id": "c1", "type": "function",
            "function": {"name": "get_candidate",
                         "arguments": json.dumps({"candidate_id": "吴辰辰"},
                                                 ensure_ascii=False)}}],
            "_reasoning": ""}
        real_ans = {"content": f"吴辰辰（id {self.cid}）：本科 中国石油大学（华东） "
                               "材料成型及控制工程（2019.09–2023.06）；硕士 "
                               "中国科学技术大学 软件工程（2024.09–2027.06）。",
                    "tool_calls": [], "_reasoning": ""}
        out, seen = self._run([fake, call, real_ans], "吴辰辰呢？")
        self.assertEqual(len(seen), 3, "首次编造必须被拦截并要求重新调用工具")
        self.assertIn("系统事实核验", str(seen[1][-1].get("content") or ""))
        self.assertEqual(out.get("answer"), real_ans["content"])
        self.assertNotIn("西安交通", out.get("answer") or "")
        self.assertTrue((out.get("metrics") or {}).get("grounding_nudged"))
        # 工具结果中带出了真实候选人，trace 里有 get_candidate
        self.assertTrue(any(t.get("tool") == "get_candidate"
                            for t in out.get("trace") or []))

    def test_followup_question_also_requires_lookup_of_named_candidate(self):
        fake = {"content": "吴辰辰本科是 2018–2022 西安交通大学材料科学与工程。",
                "tool_calls": [], "_reasoning": ""}
        out, seen = self._run([fake, fake], "本科专业呢",
                              history=[{"role": "user", "content": "吴辰辰呢？"},
                                       {"role": "assistant", "content": "（上一轮乱答）"}])
        self.assertEqual(len(seen), 2, "追问也必须被核验，不能沿用历史乱答")
        self.assertNotIn("西安交通", out.get("answer") or "")
        self.assertIn("中国石油大学", out.get("answer") or "")
        self.assertIn("材料成型及控制工程", out.get("answer") or "")
        self.assertIn("中国科学技术大学", out.get("answer") or "")
        self.assertIn("软件工程", out.get("answer") or "")
        self.assertTrue((out.get("metrics") or {}).get("grounding_blocked"))

    def test_general_data_claim_without_tools_is_blocked(self):
        fake = {"content": "按专业字段严格筛，库里没有同时学过计算机和材料的人，共 0 人。",
                "tool_calls": [], "_reasoning": ""}
        out, seen = self._run([fake, fake], "有没有学过计算机和材料的候选人？")
        self.assertEqual(len(seen), 2)
        self.assertEqual(out.get("answer"), loop._GROUNDING_BLOCK_TEXT)
        self.assertTrue((out.get("metrics") or {}).get("grounding_blocked"))

    def test_name_only_fabricated_list_without_tools_is_blocked(self):
        fake = {"content": "有，吴辰辰学过材料，可以重点跟进。",
                "tool_calls": [], "_reasoning": ""}
        out, seen = self._run([fake, fake], "适合 AI+新材料的人有哪些？")
        self.assertEqual(len(seen), 2)
        self.assertIn("中国石油大学", out.get("answer") or "")
        self.assertTrue((out.get("metrics") or {}).get("grounding_blocked"))

    def test_uploaded_image_answer_is_not_blocked(self):
        ans = {"content": "图片里的档案显示：吴辰辰，本科 中国石油大学（华东）材料成型及控制工程。",
               "tool_calls": [], "_reasoning": ""}
        out, seen = self._run([ans], "请查看我上传的文件",
                              images=[{"data_url": "data:image/png;base64,AAAA"}])
        self.assertEqual(len(seen), 1)
        self.assertEqual(out.get("answer"), ans["content"])


class ConversationMemoryGroundingTest(unittest.TestCase):
    def test_unverified_answer_not_injected_into_memory(self):
        with tempfile.TemporaryDirectory() as d:
            conn = db.connect(os.path.join(d, "workbench.db"))
            try:
                db.ensure_conversation(conn, "mem-test", "HR", "q", "2026-12-21 10:00:00")
                db._append_conversation_memory(
                    conn, "mem-test", "HR", "吴辰辰呢？",
                    "吴辰辰是西安交通大学计算机技术硕士。", [], "2026-12-21 10:01:00")
                mem = db.conversation_memory(conn, "mem-test", "HR",
                                             skip_recent=0, limit=6)
                self.assertIn("吴辰辰呢", mem)
                self.assertNotIn("西安交通大学", mem)
                self.assertIn("未调用工具", mem)
                db._append_conversation_memory(
                    conn, "mem-test", "HR", "查吴辰辰",
                    "吴辰辰：硕士 中国科学技术大学 软件工程。",
                    [{"tool": "get_candidate"}], "2026-12-21 10:02:00")
                mem2 = db.conversation_memory(conn, "mem-test", "HR",
                                              skip_recent=0, limit=6)
                self.assertIn("中国科学技术大学", mem2)
            finally:
                conn.close()
                _close_pool_path(os.path.join(d, "workbench.db"))


if __name__ == "__main__":
    unittest.main()
