# -*- coding: utf-8 -*-
"""v6.6.0：智能助手能力扩展的回归测试。

重点不是“模型变聪明了”，而是**能力是否真的交到了模型手上**：
  · 导入意图必须路由到 ingest_resumes（2026-11-25 截图的根因）；
  · 导入诊断能在不同故障下给出不同结论；
  · 检索扩展筛选真正下沉到 db 层；
  · get_candidate 能回答“投了几次、是否同一份”。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from app import db, ingest, mailbox as mb, stages  # noqa: E402
from app.agent import loop, router, skills, tools  # noqa: E402


def _route_names(message: str, history: list[dict] | None = None) -> set[str]:
    specs, _groups = router.route_tools(message, history)
    return {s["function"]["name"] for s in specs}


class RoutingTest(unittest.TestCase):
    def test_import_phrase_has_real_import_tool(self):
        # 截图原话：不能再只给 list_source_files。
        names = _route_names("导入邮箱最新简历")
        self.assertIn("ingest_resumes", names)
        self.assertIn("import_diagnostics", names)

    def test_import_phrase_variants(self):
        for q in ("帮我收一下简历", "把文件夹里的简历导进来", "把邮件收一下",
                  "抓取新邮件", "同步一下邮箱简历"):
            self.assertIn("ingest_resumes", _route_names(q), q)

    def test_mail_history_does_not_hide_import_tool(self):
        # 历史里有大量“邮件/模板”关键词时，mail 可能成为主组；
        # mail 组现在也必须带 ingest_resumes。
        hist = [{"role": "user", "content": "有哪些邮件模板？"},
                {"role": "assistant", "content": "系统里有面试邀请模板。"}]
        names = _route_names("导入邮箱最新简历", hist)
        self.assertIn("ingest_resumes", names)

    def test_help_and_daily_brief_routes(self):
        self.assertIn("assistant_capabilities", _route_names("你能做什么"))
        self.assertIn("daily_brief", _route_names("今天先做什么"))

    def test_small_window_keeps_import_action(self):
        specs, _ = router.route_tools("导入邮箱最新简历", max_tools=18)
        names = {s["function"]["name"] for s in specs}
        self.assertIn("ingest_resumes", names)
        self.assertIn("import_diagnostics", names)

    def test_skills_match_import_and_help(self):
        self.assertEqual((skills.match_skill("导入邮箱最新简历") or {}).get("id"),
                         "resume_import")
        self.assertEqual((skills.match_skill("你能做什么") or {}).get("id"),
                         "assistant_help")
        self.assertEqual((skills.match_skill("今天先做什么") or {}).get("id"),
                         "daily_brief")


class SmallModelTest(unittest.TestCase):
    def test_param_parse(self):
        self.assertEqual(loop._param_billions("27B"), 27.0)
        self.assertEqual(loop._param_billions("7b"), 7.0)
        self.assertEqual(loop._param_billions("1.5B"), 1.5)
        self.assertEqual(loop._param_billions(""), 0.0)
        self.assertEqual(loop._param_billions("mimo-v2"), 0.0)

    def test_small_model_prompt_exists(self):
        self.assertIn("小参数模型", loop._SMALL_MODEL_PROMPT)
        self.assertIn("数字必须原样来自工具", loop._SMALL_MODEL_PROMPT)


class SearchFilterTest(unittest.TestCase):
    def test_school_alias_expands(self):
        self.assertEqual(tools._school_terms("西电,北邮"),
                         "西安电子科技大学,北京邮电大学")

    def test_extra_filters(self):
        f = tools._search_extra_filters({
            "school": "西电", "major": "通信工程",
            "cet": "CET-6", "outcome": "拟录用",
            "date_from": "2026-11-01", "archived": "true",
        })
        self.assertEqual(f["school"], "西安电子科技大学")
        self.assertEqual(f["major"], "通信工程")
        self.assertEqual(f["cet"], "CET-6")
        self.assertEqual(f["outcome"], "拟录用")
        self.assertEqual(f["date_from"], "2026-11-01")
        self.assertTrue(f["archived"])

    def test_archived_defaults_to_false(self):
        self.assertFalse(tools._search_extra_filters({})["archived"])

    def test_db_school_filter(self):
        tmp = tempfile.mkdtemp(prefix="agent-filter-")
        conn = db.connect(os.path.join(tmp, "t.db"))
        try:
            db.insert_candidate(conn, {"identity_key": "a1", "name": "张三",
                                       "school": "西安电子科技大学", "edu_level": "硕士"})
            db.insert_candidate(conn, {"identity_key": "a2", "name": "李四",
                                       "school": "北京大学", "edu_level": "本科"})
            rows = db.list_candidates(conn, school="西安电子科技大学")
            self.assertEqual([r["name"] for r in rows], ["张三"])
            rows = db.list_candidates(conn, school="西安电子科技大学,北京大学")
            self.assertEqual(len(rows), 2)
        finally:
            conn.close()


class SubmissionSummaryTest(unittest.TestCase):
    def test_duplicate_submissions(self):
        s = tools._submission_summary([
            {"submitted_at": "2026-11-01 10:00:00", "document_id": 1,
             "duplicate": False},
            {"submitted_at": "2026-11-02 10:00:00", "document_id": 1,
             "duplicate": True},
            {"submitted_at": "2026-11-03 10:00:00", "document_id": 2,
             "duplicate": False},
        ])
        self.assertEqual(s["times"], 3)
        self.assertEqual(s["distinct_documents"], 2)
        self.assertEqual(s["duplicate_times"], 1)
        self.assertEqual(s["first_at"], "2026-11-01 10:00:00")
        self.assertEqual(s["last_at"], "2026-11-03 10:00:00")

    def test_detail_brief_includes_submissions(self):
        d = {"name": "张三", "submissions": [
            {"id": 1, "document_id": 9, "file_name": "张三.pdf",
             "submitted_at": "2026-11-01", "duplicate": 0},
        ]}
        out = tools._detail_brief(1, d)
        self.assertEqual(out["submission_summary"]["times"], 1)
        self.assertEqual(out["submissions"][0]["file"], "张三.pdf")


class ImportDiagnosticsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agent-diag-")
        self.db_path = os.path.join(self.tmp, "t.db")
        self.conn = db.connect(self.db_path)
        self.folder = os.path.join(self.tmp, "resumes")
        os.makedirs(self.folder, exist_ok=True)
        self.secret = os.path.join(self.tmp, "imap.secret")
        with open(self.secret, "w", encoding="utf-8") as fh:
            fh.write("secret")
        self.cfg = {
            "mode": "imap", "folder_dir": self.folder, "max_attachment_mb": 1,
            "eml_dir": os.path.join(self.tmp, "mail_in"),
            "imap": {"host": "imap.example.com", "user": "hr@example.com",
                     "folder": "INBOX", "password_file": self.secret,
                     "readonly": True},
        }
        self.ctx = tools.ToolCtx(db_path=self.db_path, cfg={"local": True},
                                 role="admin")

    def tearDown(self):
        self.conn.close()

    def _diag(self, cfg: dict, args: dict | None = None) -> dict:
        with patch.object(tools, "_read_json_or", return_value=cfg), \
                patch.object(mb, "load_config", return_value=cfg):
            return tools._import_diagnostics(self.conn, self.ctx, args or {})

    def test_normal_mailbox_no_new_mail(self):
        r = self._diag(self.cfg)
        self.assertIn("没有新邮件", r["verdict"])
        checks = {c["key"]: c for c in r["checks"]}
        self.assertTrue(checks["mailbox_mode"]["ok"])
        self.assertTrue(checks["imap_account"]["ok"])
        self.assertTrue(checks["imap_secret"]["ok"])
        self.assertTrue(checks["pending_files"]["ok"])  # 邮箱模式下空文件夹不算错

    def test_mode_off(self):
        cfg = dict(self.cfg)
        cfg["mode"] = "off"
        r = self._diag(cfg)
        self.assertIn("关闭", r["verdict"])
        checks = {c["key"]: c for c in r["checks"]}
        self.assertFalse(checks["mailbox_mode"]["ok"])

    def test_missing_secret(self):
        cfg = dict(self.cfg)
        cfg["imap"] = dict(cfg["imap"])
        cfg["imap"]["password_file"] = os.path.join(self.tmp, "nope.secret")
        with patch.dict(os.environ, {"TP_IMAP_PASSWORD": ""}, clear=False), \
                patch.object(mb, "read_secret", return_value=None):
            r = self._diag(cfg)
        self.assertIn("授权码", r["verdict"])
        checks = {c["key"]: c for c in r["checks"]}
        self.assertFalse(checks["imap_secret"]["ok"])

    def test_oversize_file(self):
        with open(os.path.join(self.folder, "big.pdf"), "wb") as fh:
            fh.write(b"0" * (2 * 1024 * 1024))
        r = self._diag(self.cfg, {"folder": self.folder})
        self.assertIn("超过体积上限", r["verdict"])
        checks = {c["key"]: c for c in r["checks"]}
        self.assertFalse(checks["oversize_files"]["ok"])

    def test_folder_empty(self):
        cfg = dict(self.cfg)
        cfg["mode"] = "off"
        r = self._diag(cfg, {"folder": self.folder})
        self.assertTrue(any("没有可导入" in c["detail"] for c in r["checks"]))


class JobDetailTest(unittest.TestCase):
    def test_job_detail(self):
        tmp = tempfile.mkdtemp(prefix="agent-job-")
        dbp = os.path.join(tmp, "t.db")
        conn = db.connect(dbp)
        try:
            db.upsert_job(conn, {"must": {"education_min": "硕士",
                                          "skills_required": ["通信"]},
                                 "responsibilities": "负责算法"},
                          title="通信算法", dept="数字化中心")
        finally:
            conn.close()
        ctx = tools.ToolCtx(db_path=dbp, cfg={"local": True}, role="admin")
        import json
        d = json.loads(tools.execute("job_detail", {"job": "通信算法"}, ctx))
        self.assertEqual(d["title"], "通信算法")
        self.assertEqual(d["must_skills"], ["通信"])
        self.assertIn("0 条投递", d["summary"])


class IngestPayloadTest(unittest.TestCase):
    def test_folder_payload_summary_and_names(self):
        rep = {
            "scanned": 3, "added": 2, "merged_versions": 1, "skipped_dup": 0,
            "skipped_oversize": 0, "failed": 0, "parse_failed": 0,
            "details": [
                {"file": "张三.pdf", "name": "张三", "candidate_id": 12,
                 "status": "added", "tier": "B", "notes": []},
                {"file": "李四.docx", "name": "李四", "candidate_id": 13,
                 "status": "merged_version", "tier": "A", "notes": []},
                {"file": "王五.pdf", "name": "王五", "candidate_id": 14,
                 "status": "skipped_dup", "notes": ["SHA256 相同"]},
            ],
        }
        p = tools._ingest_payload("folder", rep, folder="D:/resumes")
        self.assertTrue(p["ok"])
        self.assertIn("新增候选人 2 人", p["summary"])
        self.assertIn("同人新版本 1 份", p["summary"])
        self.assertEqual([x["name"] for x in p["new_candidates"]], ["张三", "李四"])
        self.assertEqual(p["skipped"][0]["file"], "王五.pdf")

    def test_mailbox_empty_payload_has_diagnosis(self):
        rep = {"mails": 0, "added": 0, "merged_versions": 0, "skipped_dup": 0,
               "failed": 0, "details": []}
        diag = {"verdict": "邮箱配置正常，最近没有新邮件。",
                "checks": [{"key": "x", "ok": False, "detail": "d", "fix": "f"}],
                "next_actions": ["有新邮件再收"]}
        p = tools._ingest_payload("mailbox", rep, diagnosis=diag)
        self.assertIn("没有拉到新邮件", p["summary"])
        self.assertEqual(p["diagnosis"]["verdict"], diag["verdict"])
        self.assertEqual(p["next_actions"], ["有新邮件再收"])

    def test_capabilities_payload(self):
        p = tools._capabilities_payload()
        self.assertTrue(p["groups"])
        self.assertTrue(any("发送" in x for x in p["limits"]))
        self.assertTrue(any("删除" in x for x in p["limits"]))


class ProgressTest(unittest.TestCase):
    def test_live_trace_carries_progress(self):
        ctx = tools.ToolCtx(db_path=":memory:", session_id="progress-trace",
                            operator="HR")
        try:
            loop._live_update(ctx, [], progress={"phase": "item", "done": 1,
                                                 "total": 3,
                                                 "message": "正在解析 1/3：张三.pdf"})
            t = loop.live_trace("progress-trace", "HR")
            self.assertEqual(t["progress"]["done"], 1)
            self.assertIn("张三.pdf", t["progress"]["message"])
        finally:
            loop._LIVE_TRACES.pop("progress-trace", None)

    def test_progress_event_has_counts_and_recent_files(self):
        rep = {"scanned": 2, "added": 1, "merged_versions": 0,
               "skipped_dup": 1, "skipped_oversize": 0, "failed": 0,
               "details": [
                   {"file": "张三.pdf", "status": "added"},
                   {"file": "李四.docx", "status": "skipped_dup"},
               ]}
        got = []
        ingest._emit_progress(got.append, phase="item", done=2, total=2,
                              message="已处理 2/2 份", report=rep)
        self.assertEqual(got[0]["counts"]["added"], 1)
        self.assertEqual([x["file"] for x in got[0]["items"]],
                         ["张三.pdf", "李四.docx"])
        self.assertEqual(got[0]["done"], 2)
        self.assertEqual(got[0]["total"], 2)

    def test_ingest_dir_emits_file_level_progress(self):
        tmp = tempfile.mkdtemp(prefix="agent-progress-dir-")
        folder = os.path.join(tmp, "resumes")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "超大简历.pdf"), "wb") as fh:
            fh.write(b"0" * (2 * 1024 * 1024))
        got = []
        with patch.object(ingest, "spawn_auto_analysis"):
            rep = ingest.ingest_dir(
                folder, {}, {}, os.path.join(tmp, "t.db"),
                cfg={"max_attachment_mb": 1}, on_progress=got.append)
        phases = [e.get("phase") for e in got]
        self.assertIn("scan", phases)
        self.assertIn("parse", phases)
        self.assertIn("item", phases)
        self.assertEqual(phases[-1], "done")
        items = [x for e in got for x in (e.get("items") or [])
                 if x.get("file") == "超大简历.pdf"]
        self.assertTrue(items)
        self.assertEqual(items[-1]["status"], "skipped_oversize")
        self.assertEqual(rep["skipped_oversize"], 1)

    def test_execute_passes_progress_callback_to_ingest(self):
        tmp = tempfile.mkdtemp(prefix="agent-progress-")
        folder = os.path.join(tmp, "resumes")
        os.makedirs(folder, exist_ok=True)
        ctx = tools.ToolCtx(db_path=os.path.join(tmp, "t.db"),
                            cfg={"local": True}, role="admin")
        got = []
        captured = {}

        def fake_ingest_dir(folder_arg, jd, tiers, db_path, **kw):
            captured.update(kw)
            cb = kw.get("on_progress")
            if cb:
                cb({"phase": "item", "done": 1, "total": 1,
                    "message": "正在解析 1/1：张三.pdf"})
            return {"scanned": 1, "added": 1, "merged_versions": 0,
                    "skipped_dup": 0, "skipped_oversize": 0,
                    "failed": 0, "parse_failed": 0, "details": []}

        with patch.object(mb, "load_config",
                          return_value={"mode": "off", "folder_dir": folder}), \
                patch.object(tools, "_jd_tiers", return_value=({}, {})), \
                patch("app.ingest.ingest_dir", side_effect=fake_ingest_dir):
            tools.execute("ingest_resumes",
                          {"source": "folder", "folder": folder},
                          ctx, progress=got.append)
        self.assertTrue(callable(captured.get("on_progress")))
        self.assertEqual(got[0]["message"], "正在解析 1/1：张三.pdf")


class MailBodyProfileTest(unittest.TestCase):
    def _ingest_one(self, mail: dict) -> tuple[dict, list]:
        tmp = tempfile.mkdtemp(prefix="mail-body-")
        dbp = os.path.join(tmp, "t.db")
        db.connect(dbp).close()
        rep = ingest.ingest_mails([mail], {"max_attachment_mb": 20},
                                  {}, {}, dbp, spawn=False)
        conn = db.connect(dbp)
        try:
            rows = db.list_candidates(conn)
        finally:
            conn.close()
        return rep, rows

    def test_application_without_attachment_creates_profile(self):
        rep, rows = self._ingest_one({
            "message_id": "m-body-1", "uid": "1", "mailbox": "INBOX",
            "from_addr": "zhangsan@example.com",
            "subject": "应聘通信算法-硕士-西安电子科技大学-张三",
            "body_text": ("姓名：张三\n电话：13800138000\n"
                          "应聘通信算法岗位，西安电子科技大学通信工程硕士。"),
            "received_at": db.now(), "attachments": [],
        })
        self.assertEqual(rep["no_attachment"], 1)
        self.assertEqual(rep["from_mail_body"], 1)
        self.assertEqual(rep["added"], 1)
        self.assertEqual([r["name"] for r in rows], ["张三"])

    def test_non_application_without_attachment_is_not_created(self):
        rep, rows = self._ingest_one({
            "message_id": "m-body-2", "uid": "2", "mailbox": "INBOX",
            "from_addr": "notice@example.com",
            "subject": "本周招聘系统维护通知",
            "body_text": "系统将于周六维护，请提前保存工作。",
            "received_at": db.now(), "attachments": [],
        })
        self.assertEqual(rep["no_attachment"], 1)
        self.assertEqual(rep["from_mail_body"], 0)
        self.assertEqual(rows, [])

    def _ingest_zip_mail(self, files: list[tuple[str, str]], subject: str):
        import io
        import zipfile
        tmp = tempfile.mkdtemp(prefix="mail-zip-")
        dbp = os.path.join(tmp, "t.db")
        db.connect(dbp).close()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, text in files:
                zf.writestr(name, text)
        zdata = buf.getvalue()
        mail = {
            "message_id": "<zip-mail-%s@example.com>" % abs(hash(subject)),
            "uid": "7", "mailbox": "INBOX",
            "from_addr": "2798747439@qq.com", "subject": subject,
            "received_at": "2026-12-17 14:16:30", "attachments": [],
            "attachments_skipped": [{
                "filename": "工艺技术_硕士_西安科技大学_材料与化工_翟平_女.zip",
                "mime": "application/zip", "size": len(zdata),
                "reason": "extension_not_allowed", "data": zdata,
            }],
        }
        cfg = {"max_attachment_mb": 20,
               "archive_dir": os.path.join(tmp, "archive")}
        rep = ingest.ingest_mails([mail], cfg, {}, {}, dbp, spawn=False)
        conn = db.connect(dbp)
        try:
            rows = {r["name"]: r for r in db.list_candidates(conn)}
            docs = [dict(r) for r in conn.execute(
                "SELECT kind, candidate_id, file_name FROM documents ORDER BY id")]
        finally:
            conn.close()
        return rep, rows, docs

    def test_zip_attachment_extracts_resume_and_creates_profile(self):
        rep, rows, docs = self._ingest_zip_mail([
            ("工艺技术/翟平_简历.txt",
             "姓名：翟平\n学历：硕士\n毕业院校：西安科技大学\n"
             "专业：材料与化工\n电话：13912345678\n邮箱：zhaiping@example.com\n"),
            ("工艺技术/翟平_成绩单.txt", "姓名：翟平\n成绩单\n高等数学 90\n"),
            ("工艺技术/就业推荐表第一页.png", "dummy"),
            ("__MACOSX/._翟平_简历.txt", "junk"),
            ("../../越权测试.txt", "姓名：越权测试\n学历：本科\n"),
        ], "工艺技术+硕士+西安科技大学+材料与化工+翟平+女")
        self.assertEqual(rep["added"], 1, rep)
        self.assertIn("翟平", rows)
        self.assertNotIn("越权测试", rows)
        zip_docs = [d for d in docs if (d.get("file_name") or "").endswith(".zip")]
        self.assertTrue(zip_docs, docs)
        self.assertEqual(zip_docs[0]["candidate_id"], rows["翟平"]["id"])
        self.assertFalse(any(isinstance(d, dict) and d.get("status") == "other_unassigned"
                             for d in rep.get("details") or []), rep.get("details"))

    def test_zip_attachment_multiple_resumes_do_not_cross_name(self):
        rep, rows, _docs = self._ingest_zip_mail([
            ("国聘/张三_简历.txt",
             "姓名：张三\n学历：硕士\n电话：13900000001\n邮箱：zhangsan@example.com\n"),
            ("国聘/李四_简历.txt",
             "姓名：李四\n学历：硕士\n电话：13900000002\n邮箱：lisi@example.com\n"),
        ], "工艺技术+硕士+西安科技大学+材料与化工+翟平+女")
        self.assertEqual(rep["added"], 2, rep)
        self.assertEqual(set(rows), {"张三", "李四"})

    def test_zip_unparsed_resume_format_still_creates_profile(self):
        """ZIP 里是解析器不支持的简历格式（如 .wps）：仍要建档并保留原件。"""
        rep, rows, docs = self._ingest_zip_mail([
            ("工艺技术/翟平简历.wps", "fake wps resume bytes"),
        ], "工艺技术+硕士+西安科技大学+材料与化工+翟平+女")
        self.assertEqual(rep["added"], 1, rep)
        self.assertIn("翟平", rows)
        self.assertTrue(any(d.get("candidate_id") == rows["翟平"]["id"] for d in docs))

    def test_unknown_attachment_format_with_resume_subject_creates_profile(self):
        """附件是任意未知格式（.ofd），但邮件主题是标准简历格式：仍按邮件信息建档并挂附件。"""
        import tempfile
        tmp = tempfile.mkdtemp(prefix="mail-anyfmt-")
        dbp = os.path.join(tmp, "t.db")
        db.connect(dbp).close()
        mail = {
            "message_id": "<anyfmt-1@example.com>", "uid": "8", "mailbox": "INBOX",
            "from_addr": "2798747439@qq.com",
            "subject": "工艺技术+硕士+西安科技大学+材料与化工+翟平+女",
            "received_at": "2026-12-17 14:16:30", "attachments": [],
            "attachments_skipped": [{
                "filename": "翟平简历.ofd", "mime": "application/ofd",
                "size": 12, "reason": "extension_not_allowed", "data": b"fake ofd doc",
            }],
        }
        cfg = {"max_attachment_mb": 20, "archive_dir": os.path.join(tmp, "archive")}
        rep = ingest.ingest_mails([mail], cfg, {}, {}, dbp, spawn=False)
        conn = db.connect(dbp)
        try:
            rows = {r["name"]: r for r in db.list_candidates(conn)}
            docs = [dict(r) for r in conn.execute(
                "SELECT kind, candidate_id, file_name FROM documents ORDER BY id")]
        finally:
            conn.close()
        self.assertEqual(rep["added"], 1, rep)
        self.assertIn("翟平", rows)
        ofd = [d for d in docs if d["file_name"] == "翟平简历.ofd"]
        self.assertTrue(ofd)
        self.assertEqual(ofd[0]["candidate_id"], rows["翟平"]["id"])
        self.assertFalse(any(isinstance(d, dict) and d.get("status") == "other_unassigned"
                             for d in rep.get("details") or []), rep.get("details"))

    def test_orphan_document_does_not_swallow_resume_or_candidate(self):
        """旧库存在 candidate_id=NULL/悬空的同哈希文档时，再次以简历投递必须补建档。"""
        import hashlib
        tmp = tempfile.mkdtemp(prefix="orphan-doc-")
        dbp = os.path.join(tmp, "t.db")
        cfg = {"max_attachment_mb": 20, "archive_dir": os.path.join(tmp, "archive")}
        os.makedirs(cfg["archive_dir"], exist_ok=True)
        cases = [("张三", None, "13900001111"),
                 ("李四", 999999, "13900002222")]
        conn = db.connect(dbp)
        try:
            for idx, (name, bad_cid, phone) in enumerate(cases, 1):
                text = (f"姓名：{name}\n学历：本科\n电话：{phone}\n"
                        f"邮箱：{name}{idx}@example.com\n")
                data = text.encode("utf-8")
                archived = os.path.join(cfg["archive_dir"], f"orphan_{idx}.txt")
                with open(archived, "wb") as fh:
                    fh.write(data)
                did = db.insert_document(conn, {
                    "file_hash": hashlib.sha256(data).hexdigest(),
                    "candidate_id": bad_cid, "application_id": None,
                    "file_name": f"old_{idx}.txt", "file_path": archived,
                    "archived_path": archived, "mime": "text/plain",
                    "size": len(data), "raw_text": "",
                    "parse_engine": "非简历附件，未解析", "parse_ok": None,
                    "kind": "other",
                })
                r = ingest.ingest_one(
                    conn, cfg, {}, {}, filename=f"{name}-本科-简历.txt", data=data,
                    local_path=None, channel="邮箱", applied_at=db.now(),
                    source_message_id=f"m-orphan-{idx}", job_id=None,
                    use_llm=False, subject_meta=None)
                self.assertEqual(r.get("status"), "added", r)
                self.assertEqual(r.get("name"), name)
                doc = db.get_document(conn, did)
                self.assertEqual(doc["candidate_id"], r.get("candidate_id"))
                self.assertEqual(doc["kind"], "resume")
                self.assertTrue(doc.get("raw_text"))
                self.assertIsNotNone(doc.get("application_id"))
            self.assertEqual({r["name"] for r in db.list_candidates(conn)},
                             {"张三", "李四"})
        finally:
            conn.close()

    def test_resume_filename_alone_can_create_profile_for_unknown_format(self):
        """主题只写“翟平简历”、附件为 .ofd：没有任何主题字段也必须从文件名建档。"""
        tmp = tempfile.mkdtemp(prefix="mail-anyfmt-name-")
        dbp = os.path.join(tmp, "t.db")
        db.connect(dbp).close()
        mail = {
            "message_id": "<anyfmt-name-1@example.com>", "uid": "9",
            "mailbox": "INBOX", "from_addr": "hr@example.com",
            "subject": "翟平简历", "body_text": "",
            "received_at": "2026-12-17 14:20:00", "attachments": [],
            "attachments_skipped": [{
                "filename": "翟平简历.ofd", "mime": "application/ofd",
                "size": 12, "reason": "extension_not_allowed",
                "data": b"fake ofd resume",
            }],
        }
        cfg = {"max_attachment_mb": 20, "archive_dir": os.path.join(tmp, "archive")}
        rep = ingest.ingest_mails([mail], cfg, {}, {}, dbp, spawn=False)
        conn = db.connect(dbp)
        try:
            rows = {r["name"]: r for r in db.list_candidates(conn)}
            docs = [dict(r) for r in conn.execute(
                "SELECT kind, candidate_id, file_name FROM documents ORDER BY id")]
        finally:
            conn.close()
        self.assertEqual(rep["added"], 1, rep)
        self.assertIn("翟平", rows)
        ofd = [d for d in docs if d["file_name"] == "翟平简历.ofd"]
        self.assertTrue(ofd)
        self.assertEqual(ofd[0]["candidate_id"], rows["翟平"]["id"])

    def test_ingest_dir_accepts_unknown_formats_and_zip_inner_formats(self):
        """文件夹/压缩包里的任意格式（.wps/.ofd）也必须建档、保留原件。"""
        import io
        import zipfile
        tmp = tempfile.mkdtemp(prefix="dir-anyfmt-")
        folder = os.path.join(tmp, "resumes")
        os.makedirs(folder)
        with open(os.path.join(folder, "张三-简历.wps"), "wb") as fh:
            fh.write(b"fake wps resume")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("国聘/李四简历.ofd", b"fake ofd resume")
        with open(os.path.join(folder, "国聘导出.zip"), "wb") as fh:
            fh.write(buf.getvalue())
        dbp = os.path.join(tmp, "t.db")
        db.connect(dbp).close()
        cfg = {"max_attachment_mb": 20,
               "archive_dir": os.path.join(tmp, "archive")}
        with patch.object(ingest, "spawn_auto_analysis"):
            rep = ingest.ingest_dir(folder, {}, {}, dbp, cfg=cfg,
                                    channel="文件夹", job_id=None)
        self.assertEqual(rep.get("added"), 2, rep)
        conn = db.connect(dbp)
        try:
            names = {r["name"] for r in db.list_candidates(conn)}
            docs = [dict(r) for r in conn.execute(
                "SELECT kind, candidate_id, file_name FROM documents")]
        finally:
            conn.close()
        self.assertEqual(names, {"张三", "李四"})
        self.assertTrue(docs)
        self.assertTrue(all(d.get("candidate_id") for d in docs), docs)
        self.assertIn("李四简历.ofd", {d.get("file_name") for d in docs})
    def test_upload_keeps_original_file_when_ingest_incomplete(self):
        """上传入库失败/超限时绝不能把 HR 刚上传的原件删掉。"""
        from app import server
        tmp = tempfile.mkdtemp(prefix="upload-keep-")
        udir = os.path.join(tmp, "_upload_test")
        os.makedirs(udir)
        src = os.path.join(udir, "20261217_翟平简历.ofd")
        with open(src, "wb") as fh:
            fh.write(b"resume bytes")
        with patch.object(server, "_save_upload",
                          return_value=(udir, src, os.path.basename(src))), \
                patch.object(server, "_ingest_upload",
                             return_value={"added": 0, "failed": 1}):
            stored, rep = server._store_upload_and_ingest(
                b"resume bytes", "翟平简历.ofd", {}, {}, False, None)
        self.assertTrue(os.path.isfile(src))
        self.assertEqual(stored, os.path.basename(src))
        self.assertEqual(rep.get("kept_upload_dir"), udir)
        self.assertTrue(rep.get("notes"))
    def test_safe_extract_zip_reports_truncation_warning(self):
        import io
        import zipfile
        tmp = tempfile.mkdtemp(prefix="zip-warn-")
        zpath = os.path.join(tmp, "pkg.zip")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("a.txt", "a")
            zf.writestr("b.txt", "b")
        with open(zpath, "wb") as fh:
            fh.write(buf.getvalue())
        warns: list[str] = []
        out = ingest._safe_extract_zip(zpath, tmp, max_files=1, warnings=warns)
        self.assertEqual(len(out), 1)
        self.assertTrue(any("上限" in w for w in warns), warns)


class StageModelTest(unittest.TestCase):
    def test_signed_offer_moves_to_onboarding(self):
        tmp = tempfile.mkdtemp(prefix="stage-onboard-")
        conn = db.connect(os.path.join(tmp, "t.db"))
        try:
            cid = db.insert_candidate(conn, {"identity_key": "stage-1", "name": "张三"})
            aid = db.insert_application(conn, {"candidate_id": cid,
                                               "stage": "已发放offer"})
            r = db.set_application_stage(conn, aid, "待入职", outcome="已签约")
            self.assertEqual(r["stage"], "待入职")
            self.assertEqual(r["sign_status"], "已签约")
        finally:
            conn.close()

    def test_negative_offer_outcome_stays_at_offer(self):
        acts = stages.actions_of("已发放offer")
        targets = {(a.get("outcome"), a.get("to")) for a in acts}
        self.assertIn(("拒签", "已发放offer"), targets)
        self.assertIn(("毁约", "已发放offer"), targets)
        self.assertIn(("已签约", "待入职"), targets)

    def test_interview_rejection_stays_at_interview(self):
        self.assertEqual(stages.auto_advance_stage("待面试", "待面试", "不录用"),
                         "已面试")
        targets = {(a.get("outcome"), a.get("to"))
                   for a in stages.actions_of("已面试")}
        self.assertIn(("不录用", "已面试"), targets)


class ToolExecutionTest(unittest.TestCase):
    """工具必须真的能执行：list_jobs 曾因缺少 if 分支永远报“未知工具”。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tool-exec-")
        self.path = os.path.join(self.tmp, "t.db")
        self.conn = db.connect(self.path)
        self.jid = db.create_job(
            self.conn, "数字化工程师",
            jd={"role": "数字化工程师",
                "must": {"skills_required": ["Python"]}},
            operator="t")
        self.cid = db.insert_candidate(
            self.conn, {"identity_key": "tool-1", "name": "工具甲"})
        db.insert_application(self.conn, {"candidate_id": self.cid,
                                          "channel": "测试", "stage": "新投递"})
        self.ctx = tools.ToolCtx(db_path=self.path, role="hr",
                                 cfg={"local": True})

    def tearDown(self):
        self.conn.close()

    def test_list_jobs_executes(self):
        out = json.loads(tools.execute("list_jobs", {}, self.ctx))
        self.assertEqual(out.get("open_count"), 1)
        self.assertEqual(out["jobs"][0]["title"], "数字化工程师")

    def test_bulk_assign_creates_pending_proposal(self):
        out = json.loads(tools.execute(
            "bulk_assign_job",
            {"candidate_ids": [str(self.cid)], "job": "数字化"},
            self.ctx))
        self.assertEqual(out.get("status"), "pending_confirmation")
        self.assertTrue(out.get("proposal_id"))
        row = self.conn.execute(
            "SELECT tool,status FROM proposals WHERE id=?",
            (out["proposal_id"],)).fetchone()
        self.assertEqual(row["tool"], "bulk_assign_job")
        self.assertEqual(row["status"], "待确认")

    def test_unassign_job_creates_proposal_and_clears_only_job(self):
        from app import actions
        app = self.conn.execute(
            "SELECT id FROM applications WHERE candidate_id=?", (self.cid,)
        ).fetchone()
        self.conn.execute(
            "UPDATE applications SET job_id=?, tier_final='B', updated_at=? WHERE id=?",
            (self.jid, db.now(), app["id"]))
        self.conn.commit()
        out = json.loads(tools.execute(
            "unassign_job", {"application_ids": [app["id"]]}, self.ctx))
        self.assertEqual(out.get("status"), "pending_confirmation")
        r = actions.apply_proposal(self.path, out["proposal_id"], "approve",
                                   "hr", "hr")
        self.assertTrue(r.get("ok"), r)
        row = self.conn.execute(
            "SELECT job_id, tier_final, stage FROM applications WHERE id=?",
            (app["id"],)).fetchone()
        self.assertIsNone(row["job_id"])
        self.assertEqual(row["tier_final"], "B")
        self.assertEqual(row["stage"], "新投递")

    def test_unassign_rejects_ambiguous_candidate(self):
        app = self.conn.execute(
            "SELECT id FROM applications WHERE candidate_id=?", (self.cid,)
        ).fetchone()
        self.conn.execute(
            "UPDATE applications SET job_id=? WHERE id=?", (self.jid, app["id"]))
        db.insert_application(self.conn, {"candidate_id": self.cid,
                                          "channel": "测试2", "stage": "新投递",
                                          "job_id": self.jid})
        self.conn.commit()
        out = json.loads(tools.execute(
            "unassign_job", {"candidate_ids": [str(self.cid)]}, self.ctx))
        self.assertIn("error", out)
        self.assertIn("2 条", out.get("hint", "") + json.dumps(
            out.get("details", []), ensure_ascii=False))


class AgentLoopGuardTest(unittest.TestCase):
    def test_fake_completion_claims_are_detected(self):
        self.assertTrue(loop._looks_like_fake_proposal(
            "已为 13 位候选人提交归岗提案，待您确认。", []))
        self.assertTrue(loop._looks_like_fake_proposal(
            "以上回退提案已提交，请点击下方「确认」按钮完成操作。", []))
        self.assertTrue(loop._looks_like_fake_proposal(
            "已为您生成待确认提案。", []))
        self.assertTrue(loop._looks_like_fake_proposal(
            "已为您生成待确认提案，建议您核对后确认。", []))
        self.assertTrue(loop._looks_like_fake_proposal(
            "已将赵海的面试结论更新为「拟录用」。", []))
        self.assertTrue(loop._looks_like_fake_proposal(
            "已将张伟加入标签「核心」。", []))
        self.assertTrue(loop._looks_like_fake_proposal(
            "已为您修改候选人档位并导出名单。",
            [{"tool": "export_roster", "write": False, "ok": True}]))
        self.assertFalse(loop._looks_like_fake_proposal(
            "我会帮您生成待确认的提案。", []))

    def test_clarifying_and_status_replies_are_not_fake_proposals(self):
        """线上回归：普通查档汇报/澄清问句不能被假提案护栏误判后整段替换。"""
        trace = [
            {"tool": "get_candidates", "write": False, "ok": True},
            {"tool": "pipeline_overview", "write": False, "ok": True},
            {"tool": "get_interview_dict", "write": False, "ok": True},
        ]
        replies = [
            "岳博津、刘思园目前都已处于「待面试」阶段，面试日期分别为 11-12、11-07，"
            "已超过一个月未更新。由于面试日期已过、没有结论，需要您确认下一步："
            "1) 若面试已完成，请补充结论，我可以提交推进到「已面试」的待确认提案；"
            "2) 若尚未面试，我可以提交改约时间提案，请提供新时间。",
            "已为您检查两位候选人，面试日期已过且无结论，请问是否推进到下一阶段？",
            "已超过一个月未更新，建议尽快处理。",
            "已为您查询到：两人的面试日期已过，建议确认是否已面试并推进到下一阶段。",
            "我已查询到两位候选人的档案：均已停留在待面试超过一个月。"
            "建议先确认面试是否已进行，再决定是否推进到已面试阶段。",
            "赵海的面试结论已经是「拟录用」，无需修改。",
            "已为您查询到候选人的档位为A，请调整为B。",
            "目前状态已更新到待面试。",
            "已为您导出全量名单（未按档位筛选）。",
            "如果已为您生成提案，请确认。",
        ]
        for text in replies:
            self.assertFalse(loop._looks_like_fake_proposal(text, trace), text)

    def test_successful_write_disables_guard(self):
        self.assertFalse(loop._looks_like_fake_proposal(
            "已提交待确认提案。", [
                {"tool": "bulk_assign_job", "write": True, "ok": True}]))

    def test_candidate_refs_extracted_from_tool_results(self):
        import json
        raw = json.dumps({"items": [
            {"candidate_id": 814, "name": "岳博津", "school": "陕西工业职业技术大学"},
            {"candidate_id": 827, "name": "刘思园"},
            {"candidate_id": 814, "name": "岳博津"},       # 重复去重
            {"candidate_id": 0, "name": "无效"},
            {"candidate_id": 900, "name": ""},
        ]}, ensure_ascii=False)
        refs = loop._candidate_refs_of_result(raw)
        self.assertEqual(refs, [
            {"id": 814, "name": "岳博津"},
            {"id": 827, "name": "刘思园"},
        ])
        self.assertEqual(loop._candidate_refs_of_result("not json"), [])
        # 超过 12 人的检索结果不能提前截断：答案里排第 4 或第 15 的候选人
        # 也要进入 refs，前端才能把「涉及候选人」标签展示出来。
        many_raw = json.dumps({"candidates": [
            {"candidate_id": i, "name": f"候选人{i}"} for i in range(1, 21)
        ]}, ensure_ascii=False)
        many = loop._candidate_refs_of_result(many_raw)
        self.assertEqual(len(many), 20)
        self.assertEqual(many[-1], {"id": 20, "name": "候选人20"})



class ModelErrorTextTest(unittest.TestCase):
    """模型不可用时，聊天正文只出现人话；原始 body 留给系统设置诊断。"""

    def _http_error(self, code: int, body: str):
        import urllib.error
        exc = urllib.error.HTTPError("https://model.example/v1/chat", code,
                                     "Unauthorized", {}, None)
        exc._hr_body = body
        return exc

    def test_auth_error_is_readable_and_not_raw(self):
        from app.agent import llm
        exc = self._http_error(401, '{"error": {"message": "Invalid API Key"}}')
        text = llm.friendly_error(exc)
        self.assertIn("401", text)
        self.assertIn("密钥", text)
        self.assertNotIn("Invalid API Key", text)
        self.assertNotIn("{", text)
        # 诊断信息仍然保留原始 body，便于系统设置页定位
        self.assertIn("Invalid API Key", llm.error_detail(exc))

    def test_network_and_empty_answer_are_readable(self):
        import urllib.error
        from app.agent import llm
        self.assertIn("连不上", llm.friendly_error(
            urllib.error.URLError("Connection refused")))
        self.assertIn("没有返回内容", llm.friendly_error(
            ValueError("模型返回了空答复")))

    def test_rule_answer_header_has_no_raw_error_body(self):
        reason = "模型服务拒绝访问（401）：密钥无效或没有调用权限"
        text = loop._rule_answer("人才库有多少人？", None, reason=reason)
        self.assertIn("【规则应答】", text)
        self.assertIn(reason, text)
        self.assertNotIn("Invalid API Key", text)
        self.assertNotIn("config/model.json", text)


if __name__ == "__main__":
    unittest.main()
