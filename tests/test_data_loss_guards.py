# -*- coding: utf-8 -*-
"""数据丢失 0 容忍回归：死信游标命名空间、合并目标清理、毕业时间回填、
压缩包告警保留、附件白名单规整、旧路径规范化、附件归档修复。"""
from __future__ import annotations

import hashlib
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import db, ingest, mailbox


class DeadLetterNamespaceTest(unittest.TestCase):
    def test_dead_letter_retry_uids_filtered_by_uidvalidity(self):
        tmp = tempfile.mkdtemp(prefix="dl-uv-")
        dbp = os.path.join(tmp, "t.db")
        conn = db.connect(dbp)
        try:
            db.record_email(conn, {
                "message_id": "old-1", "uid": "5000", "mailbox": "INBOX",
                "uidvalidity": "1", "from_addr": "", "subject": "旧死信",
            })
            db.mark_email_dead(conn, "old-1", "失败")
            db.record_email(conn, {
                "message_id": "new-1", "uid": "25", "mailbox": "INBOX",
                "uidvalidity": "2", "from_addr": "", "subject": "新死信",
            })
            db.mark_email_dead(conn, "new-1", "失败")
            got = db.dead_letter_retry_uids(conn, "INBOX", uidvalidity="2")
            self.assertEqual(got, ["25"], "旧 UIDVALIDITY 的死信不能被自动重试")
            row = conn.execute(
                "SELECT uidvalidity FROM email_messages WHERE message_id='old-1'"
            ).fetchone()
            self.assertEqual(row["uidvalidity"], "1")
        finally:
            conn.close()

    def test_skip_old_namespace_does_not_advance_cursor(self):
        from app import server
        tmp = tempfile.mkdtemp(prefix="dl-skip-")
        dbp = os.path.join(tmp, "t.db")
        conn = db.connect(dbp)
        try:
            db.set_email_cursor(conn, "INBOX", {
                "account": "u@h", "uid": "20", "uidvalidity": "2"})
            row = {"message_id": "old-1", "uid": "5000", "uidvalidity": "1"}
            row_uv, cur_uv = server._imap_row_namespace(conn, "INBOX", row)
            self.assertEqual((row_uv, cur_uv), ("1", "2"))
            self.assertFalse(server._imap_namespace_same(row_uv, cur_uv))
            # 同命名空间允许正常推进
            self.assertTrue(server._imap_namespace_same("2", "2"))
        finally:
            conn.close()


class PurgeMergeTargetTest(unittest.TestCase):
    def test_purging_merged_target_moves_source_data_back(self):
        tmp = tempfile.mkdtemp(prefix="purge-merge-")
        dbp = os.path.join(tmp, "t.db")
        conn = db.connect(dbp)
        try:
            a = db.insert_candidate(conn, {"identity_key": "a-1", "name": "源档甲"})
            b = db.insert_candidate(conn, {"identity_key": "b-1", "name": "目标乙"})
            app_a = db.insert_application(conn, {"candidate_id": a, "channel": "邮箱"})
            arch = os.path.join(tmp, "a.txt")
            with open(arch, "wb") as fh:
                fh.write(b"resume a")
            did = db.insert_document(conn, {
                "file_hash": "hash-a", "candidate_id": a, "application_id": app_a,
                "file_name": "a.txt", "file_path": arch, "archived_path": arch,
                "raw_text": "resume a", "kind": "resume",
            })
            conn.execute("UPDATE applications SET resume_doc_id=? WHERE id=?", (did, app_a))
            conn.commit()
            r = db.merge_candidates(conn, a, b, "hr", "hr")
            self.assertTrue(r.get("ok"), r)
            db.set_candidate_archived(conn, b, True, "hr", "hr")
            out = db.purge_due_candidates(conn, 30, "hr", "hr", only_ids=[b])
            self.assertEqual(out.get("purged"), 1, out)
            src = db.get_candidate(conn, a)
            self.assertIsNotNone(src, "源档必须保留")
            self.assertIsNone(src.get("merged_into"), "源档不能挂在已删除目标上")
            self.assertIsNone(src.get("archived_at"), "恢复后的源档应回到人才库")
            row = conn.execute("SELECT candidate_id, merged_from_candidate FROM applications WHERE id=?",
                               (app_a,)).fetchone()
            self.assertEqual(row["candidate_id"], a)
            self.assertIsNone(row["merged_from_candidate"])
            drow = conn.execute("SELECT candidate_id FROM documents WHERE id=?", (did,)).fetchone()
            self.assertEqual(drow["candidate_id"], a)
            self.assertTrue(os.path.isfile(arch), "源档原件不能被连带删除")
        finally:
            conn.close()

    def test_dangling_merged_into_self_heals(self):
        tmp = tempfile.mkdtemp(prefix="dangling-merge-")
        dbp = os.path.join(tmp, "t.db")
        conn = db.connect(dbp)
        try:
            a = db.insert_candidate(conn, {"identity_key": "shell-a", "name": "甲"})
            conn.execute("UPDATE candidates SET merged_into=999999, pool_status='已归档' WHERE id=?",
                         (a,))
            conn.commit()
            got = db.find_candidate_by_identity(conn, "shell-a")
            self.assertIsNotNone(got)
            self.assertEqual(got["id"], a)
            row = db.get_candidate(conn, a)
            self.assertIsNone(row.get("merged_into"))
            self.assertEqual(row.get("pool_status"), "在池")
        finally:
            conn.close()


class BackfillGradDateTest(unittest.TestCase):
    def test_uses_latest_resume_protects_hr_and_rotates(self):
        from app import server
        tmp = tempfile.mkdtemp(prefix="grad-bf-")
        dbp = os.path.join(tmp, "t.db")
        conn = db.connect(dbp)
        try:
            c1 = db.insert_candidate(conn, {"identity_key": "g1", "name": "甲"})
            # 旧简历 + 最新其他材料（成绩单）都带日期：只能用最新简历 kind != other
            db.insert_document(conn, {
                "file_hash": "g1-old", "candidate_id": c1, "file_name": "old.pdf",
                "raw_text": "2016.09-2020.06 西安科技大学 本科 毕业\n", "kind": "resume",
            })
            db.insert_document(conn, {
                "file_hash": "g1-new", "candidate_id": c1, "file_name": "新简历.pdf",
                "raw_text": "2018.09-2022.06 西北工业大学 本科 毕业\n", "kind": "resume",
            })
            db.insert_document(conn, {
                "file_hash": "g1-other", "candidate_id": c1, "file_name": "成绩单.pdf",
                "raw_text": "2025.06 毕业 成绩单\n", "kind": "other",
            })
            c2 = db.insert_candidate(conn, {
                "identity_key": "g2", "name": "乙", "grad_date": "2030-01",
                "in_school": 0})
            db.insert_document(conn, {
                "file_hash": "g2-r", "candidate_id": c2, "file_name": "r.pdf",
                "raw_text": "2018.09-2022.06 某大学 本科 毕业\n", "kind": "resume",
            })
            # 模拟 HR 手动改过 c2 的毕业时间（写审计）
            db.add_audit(conn, "candidate", str(c2), "edit_fields", "毕业时间=空",
                         "毕业时间=2030-01", "hr", "hr")
            with patch.object(server, "DB_PATH", dbp):
                n = server._backfill_grad_date(limit=1)
                self.assertEqual(n, 1)
                # 第二个人有 HR 审计保护，不能被回填覆盖
                n2 = server._backfill_grad_date(limit=10)
                self.assertEqual(n2, 0)
        finally:
            conn.close()
        conn = db.connect(dbp)
        try:
            # c1 取的是最新简历 2022 届，而不是成绩单 2025
            r1 = db.get_candidate(conn, c1)
            self.assertIn("2022", str(r1.get("grad_date") or ""), r1)
            r2 = db.get_candidate(conn, c2)
            self.assertEqual(r2.get("grad_date"), "2030-01")
        finally:
            conn.close()


class UploadZipWarningsTest(unittest.TestCase):
    def test_zip_warnings_keep_uploaded_zip(self):
        from app import server
        self.assertTrue(server._upload_ingest_incomplete({"zip_warnings": ["坏条目"]}))
        self.assertTrue(server._upload_ingest_incomplete(
            {"zips_unpacked": 1, "scanned": 0}))
        self.assertFalse(server._upload_ingest_incomplete(
            {"zips_unpacked": 1, "scanned": 2, "added": 2}))

    def test_corrupt_zip_entry_does_not_drop_remaining_entries(self):
        import io
        import zipfile
        tmp = tempfile.mkdtemp(prefix="zip-corrupt-")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("张三-简历.txt", "AAAA" * 10)
            zf.writestr("李四-简历.txt", "姓名：李四\n电话：13900139000\n")
        raw = bytearray(buf.getvalue())
        idx = raw.find(b"AAAA")
        raw[idx:idx + 4] = b"ZZZZ"
        zpath = os.path.join(tmp, "x.zip")
        with open(zpath, "wb") as fh:
            fh.write(raw)
        warns: list[str] = []
        out = ingest._safe_extract_zip(zpath, tmp, warnings=warns)
        names = [os.path.basename(p) for p, _h in out]
        self.assertTrue(any("李四-简历.txt" in n for n in names), names)
        self.assertTrue(warns)


class AttachmentExtNormalizeTest(unittest.TestCase):
    def test_dotless_and_uppercase_exts_are_normalized(self):
        got = mailbox.normalize_attachment_ext(["PDF", " docx ", ".JPG", "pdf"])
        self.assertEqual(got, [".pdf", ".docx", ".jpg"])

    def test_other_attachment_missing_file_is_repaired_before_conflict(self):
        tmp = tempfile.mkdtemp(prefix="att-repair-")
        dbp = os.path.join(tmp, "t.db")
        conn = db.connect(dbp)
        try:
            a = db.insert_candidate(conn, {"identity_key": "oa", "name": "甲"})
            b = db.insert_candidate(conn, {"identity_key": "ob", "name": "乙"})
            old_missing = os.path.join(tmp, "gone.pdf")
            did = db.insert_document(conn, {
                "file_hash": hashlib.sha256(b"shared material").hexdigest(),
                "candidate_id": a, "file_name": "证明.pdf",
                "file_path": old_missing, "archived_path": old_missing,
                "kind": "other", "parse_ok": None,
            })
            cfg = {"archive_dir": os.path.join(tmp, "archive")}
            res = ingest._save_other_attachments(
                conn, cfg, [{"filename": "证明.pdf", "data": b"shared material",
                             "mime": "application/pdf"}], candidate_id=b,
                message_id="m1", received_at=db.now())
            self.assertTrue(res.get("reused"), res)
            row = db.get_document(conn, did)
            self.assertTrue(os.path.isfile(row["archived_path"]),
                            "旧台账原件丢失时，本次归档副本必须回写修复")
        finally:
            conn.close()


class PathNormalizeTest(unittest.TestCase):
    def test_external_existing_path_is_not_rewritten(self):
        from app import profile_migrate as pm
        tmp = tempfile.mkdtemp(prefix="path-norm-")
        dbp = os.path.join(tmp, "workbench.db")
        ext_dir = os.path.join(tmp, "external", "data", "archive")
        os.makedirs(ext_dir)
        ext_file = os.path.join(ext_dir, "a.pdf")
        with open(ext_file, "wb") as fh:
            fh.write(b"x")
        conn = sqlite3.connect(dbp)
        try:
            conn.execute("CREATE TABLE documents (id INTEGER PRIMARY KEY, archived_path TEXT)")
            conn.execute("INSERT INTO documents (archived_path) VALUES (?)", (ext_file,))
            conn.commit()
        finally:
            conn.close()
        new_data = os.path.join(tmp, "newdata")
        os.makedirs(os.path.join(new_data, "archive"))
        changed = pm.normalize_existing_data_paths(dbp, new_data)
        self.assertEqual(changed, 0)
        conn = sqlite3.connect(dbp)
        try:
            got = conn.execute("SELECT archived_path FROM documents").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(os.path.normcase(got), os.path.normcase(ext_file))


class MigrationContactTest(unittest.TestCase):
    def test_v01_migration_keeps_phone_email_and_marks_done(self):
        import json
        tmp = tempfile.mkdtemp(prefix="v01-mig-")
        dbp = os.path.join(tmp, "old.db")
        raw = sqlite3.connect(dbp)
        try:
            raw.execute(
                "CREATE TABLE candidates (id INTEGER PRIMARY KEY, name TEXT, "
                "contact TEXT, school TEXT, created_at TEXT, updated_at TEXT)")
            raw.execute(
                "INSERT INTO candidates VALUES (1, '张三', ?, '西安科技大学', "
                "'2026-01-01', '2026-01-01')",
                (json.dumps({"phone": "13800138000", "email": "zs@example.com"}),))
            raw.commit()
        finally:
            raw.close()
        conn = db.connect(dbp)
        try:
            row = dict(conn.execute("SELECT * FROM candidates WHERE id=1").fetchone())
            self.assertTrue(str(row.get("phone_enc") or "").startswith(("enc:", "plain:")))
            self.assertTrue(str(row.get("email_enc") or "").startswith(("enc:", "plain:")))
            self.assertTrue(row.get("phone_bidx"))
            self.assertTrue(row.get("email_bidx"))
            st = conn.execute(
                "SELECT value FROM _migration_state WHERE key='v01'").fetchone()
            self.assertEqual(st[0], "done")
        finally:
            conn.close()


class OversizeAttachmentTest(unittest.TestCase):
    def test_oversize_resume_creates_profile_and_keeps_reason(self):
        import json
        tmp = tempfile.mkdtemp(prefix="oversize-mail-")
        dbp = os.path.join(tmp, "t.db")
        db.connect(dbp).close()
        data = b"x" * 1024
        mail = {
            "message_id": "<oversize-1@example.com>", "uid": "11",
            "mailbox": "INBOX", "from_addr": "hr@example.com",
            "subject": "应聘", "body_text": "简历见附件",
            "received_at": "2026-12-17 15:00:00", "attachments": [],
            "attachments_skipped": [{
                "filename": "张三.pdf", "mime": "application/pdf",
                "size": len(data), "reason": "oversize", "data": data,
            }],
        }
        cfg = {"max_attachment_mb": 1, "archive_dir": os.path.join(tmp, "archive")}
        rep = ingest.ingest_mails([mail], cfg, {}, {}, dbp, spawn=False)
        self.assertEqual(rep.get("added"), 1, rep)
        conn = db.connect(dbp)
        try:
            rows = {r["name"]: r for r in db.list_candidates(conn)}
            self.assertIn("张三", rows)
            docs = [dict(r) for r in conn.execute(
                "SELECT candidate_id, file_name, kind FROM documents")]
            self.assertTrue(any(d["file_name"] == "张三.pdf"
                                and d["candidate_id"] == rows["张三"]["id"]
                                for d in docs), docs)
            em = conn.execute(
                "SELECT attachment_skipped_json FROM email_messages "
                "WHERE message_id='<oversize-1@example.com>'").fetchone()
            manifest = json.loads(em["attachment_skipped_json"] or "[]")
            self.assertTrue(any(x.get("filename") == "张三.pdf"
                                and x.get("reason") == "oversize"
                                for x in manifest), manifest)
        finally:
            conn.close()
