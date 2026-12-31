"""分校/校区校名与院系名的解析：不截断括号、保留校区、正确匹配层次/排名/学科。"""
from __future__ import annotations

import json
import os
import tempfile
import unittest

from app import db, school_subjects, univ
from app.pipeline import extract


class SchoolBranchOptimizationTest(unittest.TestCase):
    def test_clean_school_name_preserves_and_repairs_branch_brackets(self):
        self.assertEqual(univ.clean_school_name("中国石油大学（华东）"), "中国石油大学（华东）")
        self.assertEqual(univ.clean_school_name("中国石油大学（华东"), "中国石油大学（华东）")
        self.assertEqual(univ.clean_school_name("中国石油大学（华东））"), "中国石油大学（华东）")
        self.assertEqual(univ.clean_school_name("北京大学)"), "北京大学")
        self.assertEqual(univ.clean_school_name("（中国石油大学）"), "中国石油大学")
        self.assertEqual(univ.clean_school_name("（中国石油大学（华东））"), "中国石油大学（华东）")
        self.assertEqual(univ.clean_school_name("（中国石油大学（华东）"), "中国石油大学（华东）")
        self.assertEqual(univ.clean_school_name("清华大学（深圳研究生院）"), "清华大学（深圳研究生院）")
        self.assertEqual(univ.clean_school_name("本硕太原理工大学"), "太原理工大学")
        # 幂等
        once = univ.clean_school_name("中国石油大学（华东）")
        self.assertEqual(univ.clean_school_name(once), once)

    def test_branch_school_tier_rank_and_band(self):
        self.assertEqual(univ.uni_tier("中国石油大学（华东）"), "211")
        self.assertEqual(univ.school_rank("中国石油大学（华东）"), 67)
        self.assertEqual(univ.school_band("中国石油大学（华东）"), ("C", 67))
        self.assertEqual(univ.uni_tier("中国石油大学（北京）"), "211")
        self.assertEqual(univ.school_rank("中国石油大学（北京）"), 49)
        self.assertEqual(univ.school_band("中国石油大学（北京）"), ("B", 49))
        self.assertEqual(univ.uni_tier("哈尔滨工业大学（深圳）"), "985")
        self.assertEqual(univ.school_rank("哈尔滨工业大学（深圳）"), 14)
        self.assertEqual(univ.uni_tier("东北大学秦皇岛分校"), "985")
        self.assertEqual(univ.uni_tier("大连理工大学盘锦校区"), "985")
        self.assertEqual(univ.uni_tier("北京师范大学（珠海校区）"), "985")
        self.assertEqual(univ.uni_tier("中国石油大学（北京）克拉玛依校区"), "211")

    def test_extraction_keeps_branch_campus_and_rejects_faculty_as_school(self):
        cases = [
            ("2018.09-2022.06 中国石油大学（华东） 材料成型及控制工程 本科",
             "中国石油大学（华东）", "材料成型及控制工程"),
            ("2019.09-2022.06 哈尔滨工业大学（深圳） 计算机科学与技术 硕士",
             "哈尔滨工业大学（深圳）", "计算机科学与技术"),
            ("2016.09-2020.06 东北大学秦皇岛分校 自动化 本科",
             "东北大学秦皇岛分校", "自动化"),
            ("2016.09-2020.06 兰州大学 经济管理学院 会计学 本科",
             "兰州大学", "会计学"),
            ("2016.09-2020.06 中国石油大学（华东）经济管理学院 会计学 本科",
             "中国石油大学（华东）", "会计学"),
            ("2016.09-2020.06 兰州大学经济管理学院 会计学 本科",
             "兰州大学", "会计学"),
            ("2019.09-2022.06 西安交通大学（联合培养硕士） 材料工程 硕士",
             "西安交通大学", "材料工程"),
            ("2018.09-2022.06 西安电子科技大学（中外合作办学） 通信工程 本科",
             "西安电子科技大学", "通信工程"),
            ("2016.09-2020.06 太原理工大学现代科技学院 会计学 本科",
             "太原理工大学现代科技学院", "会计学"),
        ]
        for line, school, major in cases:
            entries = extract._structured_edu_entries(line)
            self.assertEqual(len(entries), 1, line)
            self.assertEqual(entries[0]["school"], school, line)
            self.assertEqual(entries[0]["major"], major, line)

    def test_first_degree_school_keeps_branch_campus(self):
        text = ("2016.09-2020.06 中国石油大学（华东） 会计学 本科\n"
                "2020.09-2023.06 哈尔滨工业大学（深圳） 管理科学与工程 硕士")
        self.assertEqual(extract._find_first_degree_school(text), "中国石油大学（华东）")
        self.assertEqual(extract._find_school(text), "哈尔滨工业大学（深圳）")

    def test_prefer_independent_college_expands_to_branch(self):
        self.assertEqual(
            extract._prefer_independent_college(
                "中国石油大学", "2018.09-2022.06 中国石油大学（华东） 材料成型及控制工程 本科"),
            "中国石油大学（华东）")

    def test_school_subjects_fall_back_to_base_university_for_branch(self):
        subs = school_subjects.subjects_for_major("中国石油大学（华东）", "石油工程")
        self.assertTrue(any(s.get("discipline") == "石油与天然气工程" for s in subs), subs)
        subs2 = school_subjects.subjects_for_major("哈尔滨工业大学（深圳）", "计算机科学与技术")
        self.assertTrue(any(s.get("discipline") == "计算机科学与技术" for s in subs2), subs2)
        # 北京校区表里有单独条目，优先精确匹配
        subs3 = school_subjects.subjects_for_major("中国石油大学（北京）", "石油工程")
        self.assertTrue(any(s.get("discipline") == "石油与天然气工程" for s in subs3), subs3)

    def test_llm_edu_history_matches_across_full_half_width_parens(self):
        entries = extract._edu_history_from_llm(
            [{"degree": "本科", "school": "中国石油大学（华东）",
              "major": "材料成型及控制工程", "start": "2018.09", "end": "2022.06"}],
            "2018.09-2022.06 中国石油大学(华东) 材料成型及控制工程 本科")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["school"], "中国石油大学（华东）")
        self.assertEqual(entries[0]["major"], "材料成型及控制工程")

    def test_major_rejects_cet_certificate_tokens(self):
        entries = extract._structured_edu_entries(
            "2018.09-2022.06 某某大学 本科 英语六级 通过")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["major"], "")
        entries2 = extract._structured_edu_entries(
            "2018.09-2022.06 某某大学（卓越工程师班） 软件工程 本科")
        self.assertEqual(entries2[0]["school"], "某某大学")
        self.assertEqual(entries2[0]["major"], "软件工程")

    def test_llm_prompt_requires_full_campus_name(self):
        self.assertIn("保留分校/校区后缀", extract._LLM_SYSTEM)
        self.assertIn("中国石油大学（华东）", extract._LLM_SYSTEM)
        self.assertNotEqual(extract._LLM_PROMPT_VERSION, "2026-11-13")

    def test_same_school_name_loose(self):
        self.assertTrue(univ.same_school_name("中国石油大学（华东）", "中国石油大学"))
        self.assertTrue(univ.same_school_name("哈尔滨工业大学（深圳）", "哈尔滨工业大学"))
        self.assertTrue(univ.same_school_name("东北大学秦皇岛分校", "东北大学"))
        self.assertTrue(univ.same_school_name("中国石油大学(华东)", "中国石油大学（华东）"))
        self.assertFalse(univ.same_school_name("中国石油大学（北京）", "中国石油大学（华东）"))
        self.assertFalse(univ.same_school_name("", "中国石油大学"))

    def test_edu_history_top_variant_not_dropped_and_variant_duplicate_merged(self):
        raw = json.dumps([
            {"degree": "本科", "school": "中国石油大学（华东）", "major": "材料成型及控制工程"},
            {"degree": "硕士", "school": "中国科学技术大学", "major": "软件工程"},
        ], ensure_ascii=False)
        eh = db._loads_edu_history(raw, top_school="中国石油大学", top_degree="本科")
        self.assertEqual([(h["degree"], h["school"]) for h in eh],
                         [("本科", "中国石油大学（华东）"), ("硕士", "中国科学技术大学")])
        raw2 = json.dumps([
            {"degree": "本科", "school": "中国石油大学（华东）", "major": "a"},
            {"degree": "本科", "school": "中国石油大学", "major": ""},
        ], ensure_ascii=False)
        eh2 = db._loads_edu_history(raw2, top_school="", top_degree="")
        self.assertEqual(len(eh2), 1)

    def test_candidate_detail_cleans_truncated_branch_and_computes_rank(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "t.db")
            conn = db.connect(p)
            try:
                cid = db.insert_candidate(conn, {
                    "identity_key": "branch-1", "name": "分校测试",
                    "school": "中国石油大学（华东", "edu_level": "硕士",
                    "edu_history": json.dumps([
                        {"degree": "本科", "school": "中国石油大学（华东",
                         "major": "材料成型及控制工程"}], ensure_ascii=False),
                })
                d = db.candidate_detail(conn, cid)
                self.assertEqual(d.get("school"), "中国石油大学（华东）")
                self.assertEqual(d.get("uni_tier"), "211")
                self.assertEqual(d.get("uni_rank"), 67)
                eh = db._loads_edu_history(
                    conn.execute("SELECT edu_history FROM candidates WHERE id=?",
                                 (cid,)).fetchone()["edu_history"],
                    top_school=d.get("school"), top_degree=d.get("edu_level"))
                self.assertEqual(eh[0]["school"], "中国石油大学（华东）")
                self.assertEqual(eh[0]["tier"], "211")
            finally:
                conn.close()
                db.close_pool(p)


if __name__ == "__main__":
    unittest.main()
