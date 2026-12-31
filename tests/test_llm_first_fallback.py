# -*- coding: utf-8 -*-
"""有 LLM 时所有信息以 LLM 为准，规则只做兜底。"""
from __future__ import annotations

import json
import unittest
from unittest import mock

from app.agent import llm
from app.pipeline import extract as extract_mod


class LlmFirstFallbackTest(unittest.TestCase):
    def setUp(self):
        extract_mod._LLM_CACHE.clear()

    def tearDown(self):
        extract_mod._LLM_CACHE.clear()

    def _run(self, text, payload, conf=None, jd=None, filename=None):
        conf = conf or {"api_key": "test-key",
                        "base_url": "https://api.example.com/v1",
                        "model": "test-model"}
        with mock.patch.object(extract_mod, "extract_llm",
                               return_value=payload) as mocked:
            out = extract_mod.extract(text, jd or {}, use_llm=True,
                                      llm_conf=conf, filename=filename)
        return out, mocked

    def test_llm_contact_wins_when_verified_against_text(self):
        text = ("姓名：张三\n手机：13800138000\n备用电话：13900139000\n"
                "邮箱：zhangsan@example.com\n备用邮箱：llm@example.com\n")
        out, _ = self._run(text, {
            "name": "张三",
            "contact": {"phone": "13900139000", "email": "llm@example.com"},
            "contact_evidence": {"phone": "备用电话：13900139000",
                                 "email": "备用邮箱：llm@example.com"},
        })
        self.assertEqual(out["extract_mode"], "llm")
        self.assertEqual(out["contact"].get("phone"), "13900139000")
        self.assertEqual(out["contact"].get("email"), "llm@example.com")

    def test_llm_contact_without_evidence_accepts_candidate_labeled_line(self):
        text = "姓名：张三\n手机：13800138000\n备用手机：13900139000\n"
        out, _ = self._run(text, {
            "name": "张三",
            "contact": {"phone": "13900139000"},
        })
        self.assertEqual(out["contact"].get("phone"), "13900139000")

    def test_llm_contact_third_party_evidence_rejected(self):
        text = ("姓名：张三\n手机：13800138000\n"
                "推荐人电话：13900139000\n推荐人邮箱：boss@example.com\n")
        out, _ = self._run(text, {
            "name": "张三",
            "contact": {"phone": "13900139000", "email": "boss@example.com"},
            "contact_evidence": {"phone": "推荐人电话：13900139000",
                                 "email": "推荐人邮箱：boss@example.com"},
        })
        # 推荐人的联系方式不能写进求职者档案，退回本人规则值
        self.assertEqual(out["contact"].get("phone"), "13800138000")
        self.assertIsNone(out["contact"].get("email"))
        self.assertIn("phone", out.get("unverified_fields") or [])
        self.assertIn("email", out.get("unverified_fields") or [])

    def test_llm_contact_without_evidence_rejects_third_party_line(self):
        text = ("姓名：张三\n手机：13800138000\n"
                "推荐人电话：13900139000\n")
        out, _ = self._run(text, {
            "name": "张三",
            "contact": {"phone": "13900139000"},
        })
        self.assertEqual(out["contact"].get("phone"), "13800138000")

    def test_rule_contact_skips_third_party_lines(self):
        self.assertEqual(
            extract_mod._find_contact(
                "推荐人电话：13900139000\n手机：13800138000")["phone"],
            "13800138000")
        self.assertEqual(
            extract_mod._find_contact(
                "导师邮箱：prof@example.com\n邮箱：me@example.com")["email"],
            "me@example.com")
        # 求职意向里的 HR 字样不能把本人电话行当第三方过滤掉
        self.assertEqual(
            extract_mod._find_contact(
                "求职意向：HR 电话：13800138000")["phone"],
            "13800138000")

    def test_llm_contact_rejected_by_evidence_falls_back_to_rule(self):
        text = ("姓名：张三\n手机：13800138000\n"
                "邮箱：zhangsan@example.com\n")
        out, _ = self._run(text, {
            "name": "张三",
            "contact": {"phone": "13911112222", "email": "ghost@example.com"},
        })
        self.assertEqual(out["contact"].get("phone"), "13800138000")
        self.assertEqual(out["contact"].get("email"), "zhangsan@example.com")
        self.assertIn("phone", out.get("unverified_fields") or [])
        self.assertIn("email", out.get("unverified_fields") or [])

    def test_llm_contact_missing_falls_back_to_rule(self):
        text = ("姓名：张三\n手机：13800138000\n"
                "邮箱：zhangsan@example.com\n")
        out, _ = self._run(text, {"name": "张三"})
        self.assertEqual(out["contact"].get("phone"), "13800138000")
        self.assertEqual(out["contact"].get("email"), "zhangsan@example.com")

    def test_local_llm_without_api_key_still_uses_llm(self):
        text = "姓名：李雷\n学历：硕士\n电话：13800138000\n"
        captured = {}

        def fake_extract_llm(t, jd, model, base_url, api_key):
            captured.update(model=model, base_url=base_url, api_key=api_key)
            return {"name": "李雷", "education": "硕士",
                    "field_evidence": {"name": "李雷", "education": "学历：硕士"}}

        with mock.patch.object(extract_mod, "extract_llm",
                               side_effect=fake_extract_llm):
            out = extract_mod.extract(
                text, {}, use_llm=True,
                llm_conf={"base_url": "http://127.0.0.1:11434/v1",
                          "model": "qwen2.5:7b"})
        self.assertEqual(out["extract_mode"], "llm")
        self.assertEqual(out["name"], "李雷")
        self.assertEqual(out["education"], "硕士")
        # 模型没给联系方式 → 规则兜底
        self.assertEqual(out["contact"].get("phone"), "13800138000")
        self.assertEqual(captured["model"], "qwen2.5:7b")
        self.assertEqual(captured["base_url"], "http://127.0.0.1:11434/v1")
        self.assertEqual(captured["api_key"], "")

    def test_unconfigured_llm_falls_back_to_heuristic(self):
        text = "姓名：李雷\n学历：硕士\n电话：13800138000\n"
        with mock.patch.object(extract_mod, "extract_llm",
                               side_effect=AssertionError("不应调用模型")) as mocked:
            out = extract_mod.extract(text, {}, use_llm=True,
                                      llm_conf={"model": "x"})
        self.assertFalse(mocked.called)
        self.assertEqual(out["extract_mode"], "heuristic")
        self.assertEqual(out["name"], "李雷")

    def test_disabled_llm_falls_back_to_heuristic(self):
        text = "姓名：李雷\n电话：13800138000\n"
        with mock.patch.object(extract_mod, "extract_llm") as mocked:
            out = extract_mod.extract(
                text, {}, use_llm=True,
                llm_conf={"enabled": False,
                          "base_url": "http://127.0.0.1:11434/v1",
                          "model": "m"})
        self.assertFalse(mocked.called)
        self.assertEqual(out["extract_mode"], "heuristic")

    def test_extract_llm_omits_authorization_header_without_key(self):
        captured = {}

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps({"choices": [{"message": {
                    "content": "{\"name\":\"李雷\"}"}}]}).encode("utf-8")

        def fake_urlopen(req, timeout=0):
            captured["req"] = req
            return _Resp()

        with mock.patch.object(extract_mod.net, "urlopen",
                               side_effect=fake_urlopen):
            out = extract_mod.extract_llm(
                "姓名：李雷", {}, "qwen2.5:7b",
                "http://127.0.0.1:11434/v1", "")
        self.assertEqual(out.get("name"), "李雷")
        self.assertIsNone(captured["req"].get_header("Authorization"))

    def test_llm_school_is_not_rewritten_by_rule_expansion(self):
        text = "2018.09-2022.06 中国石油大学（华东） 材料成型及控制工程 本科\n"
        out, _ = self._run(text, {
            "education": "本科",
            "school": "中国石油大学",
            "first_degree_school": "中国石油大学",
            "field_evidence": {
                "education": "本科",
                "school": "中国石油大学（华东）",
                "first_degree_school": "中国石油大学（华东）",
            },
            "education_history": [{
                "degree": "本科", "school": "中国石油大学",
                "major": "材料成型及控制工程",
                "start": "2018.09", "end": "2022.06",
            }],
        })
        self.assertEqual(out["extract_mode"], "llm")
        self.assertEqual(out["school"], "中国石油大学")
        self.assertEqual(out["first_degree_school"], "中国石油大学")
        self.assertEqual(out["education_history"][0]["school"], "中国石油大学")

    def test_llm_joint_school_is_not_rewritten_by_rule(self):
        text = ("2025.6-至今 西安交通大学（联合培养硕士）\n"
                "2024.9-至今 西安科技大学（硕士）\n")
        out, _ = self._run(text, {
            "education": "硕士",
            "school": "西安交通大学",
            "field_evidence": {"education": "硕士", "school": "西安交通大学"},
            "education_history": [
                {"degree": "硕士", "school": "西安交通大学"},
                {"degree": "硕士", "school": "西安科技大学"},
            ],
        })
        self.assertEqual(out["school"], "西安交通大学")
        self.assertNotIn("school_joint", out)

    def test_heuristic_fallback_search_keeps_rules_for_school(self):
        text = ("2025.6-至今 西安交通大学（联合培养硕士）\n"
                "2024.9-至今 西安科技大学（硕士）\n")
        out = extract_mod.extract(text, {}, use_llm=False)
        self.assertEqual(out["extract_mode"], "heuristic")
        self.assertEqual(out["school"], "西安科技大学")

    def test_is_ready_treats_base_url_as_configured(self):
        self.assertTrue(llm.is_ready({"enabled": True,
                                      "base_url": "http://127.0.0.1:11434/v1"}))
        self.assertTrue(llm.is_ready({"enabled": True, "api_key": "k"}))
        self.assertFalse(llm.is_ready({"enabled": True, "model": "m"}))
        self.assertFalse(llm.is_ready({"enabled": True, "base_url": "  "}))
        self.assertFalse(llm.is_ready({"enabled": False,
                                       "base_url": "http://x/v1"}))


if __name__ == "__main__":
    unittest.main()
