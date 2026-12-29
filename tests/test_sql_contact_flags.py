"""SQL 掩码后仍能正确判断「缺电话 / 缺邮箱」：v_candidates.has_phone / has_email 生成列。"""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest

from app import crypto, db
from app.agent import tools


class SqlContactFlagsTest(unittest.TestCase):
    def test_sql_query_uses_generated_flags_while_ciphertext_masked(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "t.db")
            conn = db.connect(p)
            try:
                db.insert_candidate(conn, {
                    "identity_key": "hp-1", "name": "有电话",
                    "phone_enc": crypto.encrypt("13800138000")})
                db.insert_candidate(conn, {"identity_key": "hp-2", "name": "没电话"})
                db.insert_candidate(conn, {
                    "identity_key": "hp-3", "name": "有邮箱没电话",
                    "email_enc": crypto.encrypt("a@b.com")})
            finally:
                conn.close()
                db.close_pool(p)
            ctx = tools.ToolCtx(db_path=p, operator="hr", role="hr")
            try:
                res = json.loads(tools.execute(
                    "sql_query",
                    {"sql": "SELECT name FROM v_candidates WHERE has_phone=0 ORDER BY id"},
                    ctx))
                self.assertNotIn("error", res, res)
                self.assertEqual([r["name"] for r in res["rows"]], ["没电话", "有邮箱没电话"])
                res2 = json.loads(tools.execute(
                    "sql_query",
                    {"sql": "SELECT name FROM v_candidates WHERE has_email=0 ORDER BY id"},
                    ctx))
                self.assertEqual([r["name"] for r in res2["rows"]], ["有电话", "没电话"])
                res3 = json.loads(tools.execute(
                    "sql_query",
                    {"sql": "SELECT name, phone_enc, has_phone, has_email FROM v_candidates "
                            "WHERE name='有电话'"},
                    ctx))
                row = res3["rows"][0]
                self.assertIsNone(row["phone_enc"], "密文列仍应被掩码为 NULL")
                self.assertEqual(row["has_phone"], 1)
                self.assertEqual(row["has_email"], 0)
                schema = json.loads(tools.execute("sql_schema", {}, ctx))
                self.assertIn("has_phone", schema["views"]["v_candidates"])
                self.assertIn("has_email", schema["views"]["v_candidates"])
                self.assertIn("has_phone", schema["descriptions"]["v_candidates"])
            finally:
                db.close_pool(p)

    def test_old_db_migration_adds_generated_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "old.db")
            raw = sqlite3.connect(p)
            raw.execute(
                "CREATE TABLE candidates (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "identity_key TEXT UNIQUE, name TEXT, phone_enc TEXT, email_enc TEXT, "
                "created_at TEXT, updated_at TEXT)")
            raw.execute(
                "INSERT INTO candidates(identity_key,name,phone_enc) VALUES ('o1','老库有电话',?)",
                (crypto.encrypt("13900000000"),))
            raw.execute(
                "INSERT INTO candidates(identity_key,name) VALUES ('o2','老库没电话')")
            raw.commit()
            raw.close()
            conn = db.connect(p)
            try:
                rows = [tuple(r) for r in conn.execute(
                    "SELECT name, has_phone, has_email FROM candidates ORDER BY id")]
                self.assertEqual(rows, [("老库有电话", 1, 0), ("老库没电话", 0, 0)])
            finally:
                conn.close()
                db.close_pool(p)


if __name__ == "__main__":
    unittest.main()
