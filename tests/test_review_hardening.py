"""Regression tests for P0/P1 fixes from the full-codebase & frontend review."""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from fastapi import HTTPException


class FrontendReviewHardeningTest(unittest.TestCase):
    def test_overview_reject_reads_data_ov_decide(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertIn("el.getAttribute('data-ov-decide')", js)
        self.assertNotIn("el.getAttribute('data-decision') || 'approve'", js)

    def test_set_view_preserves_readonly_class(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertNotIn("document.body.className = 'v-' + v;", js)
        self.assertIn("document.body.classList.add('v-' + v);", js)

    def test_editor_paste_uses_inert_domparser(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertIn("new DOMParser().parseFromString(html, 'text/html')", js)

    def test_similar_tab_clears_collapsed(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertIn("sim.classList.remove('collapsed');", js)


class BackendReviewHardeningTest(unittest.TestCase):
    def test_source_dir_rejects_data_root_and_config_dir(self):
        from app import paths, source_files
        with self.assertRaises(source_files.SourceFileError):
            source_files.validate_source_dir(paths.DATA_DIR)
        with self.assertRaises(source_files.SourceFileError):
            source_files.validate_source_dir(paths.CONFIG_DIR)
        with self.assertRaises(source_files.SourceFileError):
            source_files.source_file_path("首次登录密码.txt")

    def test_websearch_guard_fails_closed_on_db_error(self):
        from app import websearch

        class BrokenConn:
            def execute(self, *_a, **_kw):
                raise sqlite3.OperationalError("database is locked")

        msg = websearch.guard(BrokenConn(), "西安电子科技大学 软科排名")
        self.assertIsNotNone(msg)
        self.assertIn("暂停对外搜索", msg)

    def test_websearch_url_validation_blocks_non_http_and_metadata_ip(self):
        from app import websearch
        self.assertIsNotNone(websearch._validate_search_url("file:///etc/passwd"))
        self.assertIsNotNone(websearch._validate_search_url("http://169.254.169.254/latest/meta-data"))
        self.assertIsNone(websearch._validate_search_url("https://api.bochaai.com/v1/web-search"))

    def test_sql_query_masks_sensitive_candidate_columns(self):
        from app import crypto, db
        from app.agent import tools

        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "t.db")
            conn = db.connect(db_path)
            try:
                cid = db.insert_candidate(conn, {
                    "identity_key": "id-secret-1",
                    "name": "测试人",
                    "phone_enc": crypto.encrypt("13800138000"),
                    "email_enc": crypto.encrypt("a@b.com"),
                    "phone_bidx": "bidx-p",
                    "email_bidx": "bidx-e",
                })
                ctx = tools.ToolCtx(db_path=db_path, operator="hr", role="hr")
                import json
                res = json.loads(tools.execute(
                    "sql_query",
                    {"sql": f"SELECT id, name, phone_enc, email_enc, identity_key FROM v_candidates WHERE id={cid}"},
                    ctx,
                ))
                self.assertNotIn("error", res, res)
                rows = res.get("rows") or []
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["name"], "测试人")
                self.assertIsNone(rows[0]["phone_enc"])
                self.assertIsNone(rows[0]["email_enc"])
                self.assertIsNone(rows[0]["identity_key"])
            finally:
                conn.close()
                db.close_pool(db_path)

    def test_pooled_connection_double_close_does_not_corrupt_pool(self):
        from app import db
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "pool.db")
            conn = db.connect(db_path)
            conn.close()
            conn.close()  # double-close must be idempotent
            conn2 = db.connect(db_path)
            try:
                val = conn2.execute("SELECT 1").fetchone()[0]
                self.assertEqual(val, 1)
            finally:
                conn2.close()
                db.close_pool(db_path)

    def test_llm_status_handles_empty_model_list(self):
        from app.agent import llm
        cfg = {"enabled": True, "base_url": "http://127.0.0.1:11434/v1", "model": "qwen2.5:14b"}
        with mock.patch.object(llm, "load_cfg", return_value=cfg), \
             mock.patch.object(llm, "list_models", return_value=[]):
            st = llm.status()
            self.assertTrue(st["reachable"])
            self.assertFalse(st["model_installed"])
            self.assertIn("未返回可用模型列表", st["hint"])

    def test_is_local_host_accepts_ipv6_loopback(self):
        from app import server
        self.assertTrue(server._is_local_host("::1"))
        self.assertTrue(server._is_local_host("[::1]:8756"))
        self.assertTrue(server._is_local_host("127.0.0.1:8756"))
        self.assertFalse(server._is_local_host("evil.example.com"))

    def test_resolve_imap_blocks_secret_reuse_on_host_change(self):
        from app import server
        saved = {"imap": {"host": "imap.corp.local", "port": 993, "ssl": True, "user": "hr@corp.local"}}
        req = SimpleNamespace(
            imap_host="attacker.example.com", imap_port=993,
            imap_ssl=True, imap_user="hr@corp.local", imap_folder="INBOX", password=None,
        )
        with mock.patch.object(server.mb, "load_config", return_value=saved), \
             mock.patch.object(server.mb, "read_secret", return_value="super-secret"):
            with self.assertRaises(HTTPException) as cm:
                server._resolve_imap(req)
            self.assertEqual(cm.exception.status_code, 400)

    def test_chat_cancel_enforces_owner(self):
        from app import server
        ev = threading.Event()
        sid = "test_owner_guard_sid"
        server._chat_acquire(sid, ev, owner="alice")
        try:
            with self.assertRaises(HTTPException) as cm:
                server._chat_cancel(sid, requester="bob", is_admin=False)
            self.assertEqual(cm.exception.status_code, 403)
            self.assertFalse(ev.is_set())
            self.assertTrue(server._chat_cancel(sid, requester="alice", is_admin=False))
            self.assertTrue(ev.is_set())
        finally:
            server._chat_release(sid)


if __name__ == "__main__":
    unittest.main()
