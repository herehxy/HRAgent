"""年龄人工修改：按 birth_year 落库、清空持久化（-1）、校验与审计。"""
from __future__ import annotations

import datetime
import os
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from app import auth, db


def _session():
    return {"username": "hr", "role": "hr", "anonymous": False,
            "permissions": auth.permissions("hr")}


class AgeEditTest(unittest.TestCase):
    def _rename(self, server, dbp, cid, body):
        with mock.patch.object(server, "DB_PATH", dbp), \
             mock.patch.object(server, "_session", return_value=_session()):
            return server.api_candidate_rename(cid, body, x_tp_token="t", x_tp_role="hr")

    def test_age_edit_saves_birth_year_clears_and_audits(self):
        from app import server
        with tempfile.TemporaryDirectory() as td:
            dbp = os.path.join(td, "t.db")
            conn = db.connect(dbp)
            try:
                cid = db.insert_candidate(conn, {"identity_key": "age-1", "name": "年龄测试"})
            finally:
                conn.close()
                db.close_pool(dbp)
            year = datetime.date.today().year
            r = self._rename(server, dbp, cid, {"age": "31"})
            self.assertTrue(r.get("ok"), r)
            self.assertIn("age", r.get("changed") or [])
            self.assertIn("年龄", r.get("note") or "")
            conn = db.connect(dbp)
            try:
                d = db.candidate_detail(conn, cid)
                self.assertEqual(d.get("age"), 31)
                self.assertEqual(d.get("birth_year"), year - 31)
                au = conn.execute(
                    "SELECT before, after FROM audit_log WHERE entity='candidate' AND action='edit_fields' "
                    "ORDER BY id DESC LIMIT 1").fetchone()
                self.assertIn("年龄=31", au["after"] if au else "")
                self.assertIn("年龄=（空）", au["before"] if au else "")
            finally:
                conn.close()
                db.close_pool(dbp)
            # 清空：birth_year=-1，详情不再显示年龄
            r2 = self._rename(server, dbp, cid, {"age": ""})
            self.assertTrue(r2.get("ok"), r2)
            conn = db.connect(dbp)
            try:
                d2 = db.candidate_detail(conn, cid)
                self.assertIsNone(d2.get("age"))
                self.assertEqual(d2.get("birth_year"), -1)
            finally:
                conn.close()
                db.close_pool(dbp)

    def test_age_rejects_out_of_range_and_non_numeric(self):
        from app import server
        with tempfile.TemporaryDirectory() as td:
            dbp = os.path.join(td, "t.db")
            conn = db.connect(dbp)
            try:
                cid = db.insert_candidate(conn, {"identity_key": "age-2", "name": "校验测试"})
            finally:
                conn.close()
                db.close_pool(dbp)
            for bad in ("abc", "12", "80", "-3", "200"):
                with self.assertRaises(HTTPException) as cm:
                    self._rename(server, dbp, cid, {"age": bad})
                self.assertEqual(cm.exception.status_code, 422, bad)

    def test_cleared_age_stays_hidden_even_if_resume_text_has_age(self):
        from app import server
        from app.pipeline import extract as extract_mod
        with tempfile.TemporaryDirectory() as td:
            dbp = os.path.join(td, "t.db")
            conn = db.connect(dbp)
            try:
                cid = db.insert_candidate(conn, {"identity_key": "age-3", "name": "简历年龄"})
                db.insert_document(conn, {
                    "file_hash": "age-doc-1", "candidate_id": cid,
                    "file_name": "resume.txt", "file_path": "",
                    "raw_text": "年龄：29岁，本科", "parse_ok": True, "kind": "resume",
                })
                self.assertEqual(extract_mod.resume_age("年龄：29岁，本科", None), 29)
                self.assertEqual(db.candidate_detail(conn, cid).get("age"), 29)
            finally:
                conn.close()
                db.close_pool(dbp)
            r = self._rename(server, dbp, cid, {"age": "29"})
            self.assertTrue(r.get("ok"), r)
            conn = db.connect(dbp)
            try:
                self.assertEqual(db.candidate_detail(conn, cid).get("age"), 29)
            finally:
                conn.close()
                db.close_pool(dbp)
            r2 = self._rename(server, dbp, cid, {"age": ""})
            self.assertTrue(r2.get("ok"), r2)
            conn = db.connect(dbp)
            try:
                self.assertIsNone(db.candidate_detail(conn, cid).get("age"))
            finally:
                conn.close()
                db.close_pool(dbp)


if __name__ == "__main__":
    unittest.main()
