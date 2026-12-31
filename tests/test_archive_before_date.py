"""按日期归档：before_date 口径（严格早于截止日）、事务内复核、接口校验。"""
from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from app import auth, db


def _session():
    return {"username": "hr", "role": "hr", "anonymous": False,
            "permissions": auth.permissions("hr")}


def _mk_candidate(conn, key, name, applied_at):
    cid = db.insert_candidate(conn, {"identity_key": key, "name": name})
    db.insert_application(conn, {"candidate_id": cid, "channel": "测试",
                                 "applied_at": applied_at, "score": 0.1,
                                 "tier_suggested": "B"})
    return cid


class ArchiveBeforeDateTest(unittest.TestCase):
    def test_db_before_date_archives_only_strictly_earlier_and_rechecks(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "t.db")
            conn = db.connect(p)
            try:
                a = _mk_candidate(conn, "d-1", "去年底", "2025-12-31 23:59:00")
                b = _mk_candidate(conn, "d-2", "当天零点", "2026-01-01 00:00:00")
                c = _mk_candidate(conn, "d-3", "今年三月", "2026-03-01 10:00:00")
                # 即使调用方把三个人都传进来，事务内仍按最后投递日期复核，只归档 A
                out = db.set_candidates_archived(
                    conn, [a, b, c], True, "tester", "hr", before_date="2026-01-01")
                self.assertEqual(out["changed"], 1)
                self.assertEqual(out["ids"], [a])
                self.assertEqual(out["skipped"], 2)
                rows = {r["id"]: r["archived_at"] for r in conn.execute(
                    "SELECT id, archived_at FROM candidates WHERE id IN (?,?,?)",
                    (a, b, c)).fetchall()}
                self.assertTrue(rows[a])
                self.assertFalse(rows[b])
                self.assertFalse(rows[c])
            finally:
                conn.close()
                db.close_pool(p)

    def test_api_before_date_selects_and_validates(self):
        from app import server
        with tempfile.TemporaryDirectory() as tmp:
            dbp = os.path.join(tmp, "t.db")
            conn = db.connect(dbp)
            try:
                a = _mk_candidate(conn, "i-1", "早于", "2026-12-30 09:00:00")
                b = _mk_candidate(conn, "i-2", "等于", "2026-12-31 09:00:00")
                c = _mk_candidate(conn, "i-3", "晚于", "2027-01-02 09:00:00")
            finally:
                conn.close()
                db.close_pool(dbp)
            with mock.patch.object(server, "DB_PATH", dbp), \
                 mock.patch.object(server, "_session", return_value=_session()):
                r = server.api_candidates_archive_batch(
                    server.ArchiveBatchReq(before_date="2026-12-31", archived=True),
                    x_tp_token="t", x_tp_role="hr")
                self.assertEqual(r.get("picked_by_date"), 1, r)
                self.assertEqual(r.get("changed"), 1, r)
                self.assertEqual(r.get("before_date"), "2026-12-31")
                conn = db.connect(dbp)
                try:
                    rows = {x["id"]: x["archived_at"] for x in conn.execute(
                        "SELECT id, archived_at FROM candidates WHERE id IN (?,?,?)",
                        (a, b, c)).fetchall()}
                    self.assertTrue(rows[a])
                    self.assertFalse(rows[b])
                    self.assertFalse(rows[c])
                finally:
                    conn.close()
                    db.close_pool(dbp)
                with self.assertRaises(HTTPException) as cm:
                    server.api_candidates_archive_batch(
                        server.ArchiveBatchReq(before_date="2026/13/99", archived=True),
                        x_tp_token="t", x_tp_role="hr")
                self.assertEqual(cm.exception.status_code, 422)
                with self.assertRaises(HTTPException) as cm2:
                    server.api_candidates_archive_batch(
                        server.ArchiveBatchReq(archived=True),
                        x_tp_token="t", x_tp_role="hr")
                self.assertEqual(cm2.exception.status_code, 400)
            db.close_pool(dbp)

    def test_archive_page_uses_date_input(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertIn('id="archDate"', js)
        self.assertIn("before_date: dstr, archived: true", js)
        self.assertNotIn('id="archYear"', js)
        self.assertNotIn("before_year: y, archived: true", js)
        # 归档详情头：学历/学校都为空时不能再渲染孤立的「·」
        self.assertIn("var _eduLine = [d.edu_level, d.school].filter", js)
        self.assertNotIn("esc(d.edu_level || '') + ' · ' + esc(d.school || '')", js)
        # 归档详情展示基本信息页（基本信息/教育经历/投递记录/技能与标签）
        self.assertIn("<h3>基本信息</h3>", js)
        self.assertIn('class="arch-kv"', js)
        self.assertIn("<h3>教育经历</h3>", js)
        self.assertIn("<h3>投递记录</h3>", js)
        self.assertIn("<h3>技能与标签</h3>", js)
        # 第一学历补位行与教育经历里的同校不同写法（母体 vs 校区）不再重复显示
        self.assertIn("function _eduSameSchool(a, b){", js)
        self.assertIn("_eduSameSchool(h.school, d.first_degree_school)", js)
        self.assertIn("_eduSameSchool(h.school, d.school)", js)


if __name__ == "__main__":
    unittest.main()
