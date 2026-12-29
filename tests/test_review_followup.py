"""Regression tests for follow-up fixes after commit 812c351 code review.

Covers:
  - /api/sources/file and /api/mail/outbox/{id} inline preview (module-level _INLINE_SAFE)
  - /api/mailbox/config save no longer raises NameError and blocks IMAP port changes
  - embedding config origin change requires a (separate) API key
  - Host header userinfo rejection, Windows sensitive source roots
  - api_login uses the one-time seed/rotation helper
  - frontend: similar avatar condition, right-side collapse click, dark-mode dot CSS, embedding key field
"""
from __future__ import annotations

import json
import os
import tempfile
import types
import unittest
from unittest import mock

from tests.selftest import _asgi


class _FakeConn:
    def close(self):
        pass


def _admin_session():
    from app import auth
    return {"username": "admin", "role": "admin", "anonymous": False,
            "permissions": auth.permissions("admin")}


class FollowupFrontendTest(unittest.TestCase):
    def test_similar_card_avatar_uses_signed_url_only(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertNotIn("x.avatar_path && x.avatar_path !== '-'", js)
        self.assertIn("if(x.avatar_url){", js)

    def test_side_click_collapses_pool_list_for_whole_panel(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertIn("side.addEventListener('click', function(){", js)
        self.assertNotIn("closest('button, input, textarea, .sim-item, .copilot-act')", js)

    def test_dark_progress_dot_rule_scoped_to_default_steps(self):
        from app import ui_v2_css
        css = ui_v2_css._CSS
        rule = (".hireprog .hp-step:not(.passed):not(.current):not(.rejected) "
                ".hp-dot{border-color:#475569!important}")
        self.assertIn(rule, css)
        self.assertNotIn(" .hireprog .hp-dot{border-color:#475569!important}", css)

    def test_embedding_key_field_wired_in_settings(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertIn("cfgEdit('embKey'", js)
        self.assertIn("if(v('embKey')) be.api_key = v('embKey');", js)
        self.assertIn("embKey:'embed'", js)


class FollowupFileEndpointsTest(unittest.TestCase):
    def _write(self, td: str, name: str, data: bytes) -> str:
        p = os.path.join(td, name)
        with open(p, "wb") as fh:
            fh.write(data)
        return p

    def test_source_file_inline_preview_works(self):
        from app import server
        with tempfile.TemporaryDirectory() as td:
            pdf = self._write(td, "resume.pdf", b"%PDF-1.4 test")
            with mock.patch.object(server, "_file_session", return_value=_admin_session()), \
                 mock.patch.object(server, "_source_file_path", return_value=pdf), \
                 mock.patch.object(server.db, "connect", return_value=_FakeConn()), \
                 mock.patch.object(server.db, "add_audit", lambda *a, **k: None):
                caps = {}
                st, _ = _asgi(server.app, "GET",
                              "/api/sources/file?name=resume.pdf&inline=1", {}, b"", caps)
                self.assertEqual(st, 200)
                self.assertTrue(caps["headers"].get("content-disposition", "").startswith("inline"),
                                caps["headers"])
                self.assertEqual(caps["headers"].get("content-type", ""), "application/pdf")
                caps2 = {}
                st2, _ = _asgi(server.app, "GET",
                               "/api/sources/file?name=resume.pdf", {}, b"", caps2)
                self.assertEqual(st2, 200)
                self.assertTrue(caps2["headers"].get("content-disposition", "").startswith("attachment"))

    def test_outbox_open_inline_only_for_safe_types(self):
        from app import server
        with tempfile.TemporaryDirectory() as td:
            pdf = self._write(td, "scan.pdf", b"%PDF-1.4 scan")
            html = self._write(td, "evil.html", b"<script>alert(1)</script>")
            with mock.patch.object(server, "_file_session", return_value=_admin_session()):
                with mock.patch.object(server, "_outbox_path", return_value=pdf):
                    caps = {}
                    st, _ = _asgi(server.app, "GET",
                                  "/api/mail/outbox/0123456789abcdef?name=scan.pdf&inline=1",
                                  {}, b"", caps)
                    self.assertEqual(st, 200)
                    self.assertTrue(caps["headers"].get("content-disposition", "").startswith("inline"))
                    self.assertEqual(caps["headers"].get("content-type", ""), "application/pdf")
                with mock.patch.object(server, "_outbox_path", return_value=html):
                    caps2 = {}
                    st2, _ = _asgi(server.app, "GET",
                                   "/api/mail/outbox/0123456789abcdef?name=evil.html&inline=1",
                                   {}, b"", caps2)
                    self.assertEqual(st2, 200)
                    self.assertTrue(caps2["headers"].get("content-disposition", "").startswith("attachment"))


class FollowupMailboxSaveTest(unittest.TestCase):
    def _saved_cfg(self):
        return {"mode": "imap", "attachment_ext": [".pdf"], "max_attachment_mb": 20,
                "imap": {"host": "imap.example.com", "port": 993, "ssl": True, "user": "hr@x.com"},
                "folder_dir": "data/resumes"}

    def test_save_with_folder_dir_does_not_hit_name_error(self):
        from app import server
        cfg = self._saved_cfg()
        with mock.patch.object(server, "_session", return_value=_admin_session()), \
             mock.patch.object(server.mb, "load_config", return_value=cfg), \
             mock.patch.object(server.mb, "save_config", return_value=cfg), \
             mock.patch.object(server.mb, "read_secret", return_value=None), \
             mock.patch.object(server.db, "connect", return_value=_FakeConn()), \
             mock.patch.object(server.db, "add_audit", lambda *a, **k: None):
            st, body = _asgi(server.app, "POST", "/api/mailbox/config",
                             {"Content-Type": "application/json"},
                             json.dumps({"folder_dir": "data/resumes"}).encode())
            self.assertEqual(st, 200, body)
            self.assertTrue(json.loads(body).get("ok"))

    def test_save_rejects_imap_port_change_without_password(self):
        from app import server
        cfg = self._saved_cfg()
        with mock.patch.object(server, "_session", return_value=_admin_session()), \
             mock.patch.object(server.mb, "load_config", return_value=cfg), \
             mock.patch.object(server.mb, "save_config", return_value=cfg), \
             mock.patch.object(server.mb, "read_secret", return_value="saved-secret"):
            st, body = _asgi(server.app, "POST", "/api/mailbox/config",
                             {"Content-Type": "application/json"},
                             json.dumps({"imap_port": 1993}).encode())
            self.assertEqual(st, 400, body)
            self.assertIn("端口", body)
            # 同一端口 + 同一主机不改动，不应要求密码
        with mock.patch.object(server, "_session", return_value=_admin_session()), \
             mock.patch.object(server.mb, "load_config", return_value=cfg), \
             mock.patch.object(server.mb, "save_config", return_value=cfg), \
             mock.patch.object(server.mb, "read_secret", return_value="saved-secret"), \
             mock.patch.object(server.db, "connect", return_value=_FakeConn()), \
             mock.patch.object(server.db, "add_audit", lambda *a, **k: None):
            st, body = _asgi(server.app, "POST", "/api/mailbox/config",
                             {"Content-Type": "application/json"},
                             json.dumps({"imap_port": 993, "imap_host": "imap.example.com"}).encode())
            self.assertEqual(st, 200, body)


class FollowupSecurityTest(unittest.TestCase):
    def test_local_host_rejects_userinfo_and_weird_hosts(self):
        from app import server
        self.assertTrue(server._is_local_host("::1"))
        self.assertTrue(server._is_local_host("[::1]:8756"))
        self.assertTrue(server._is_local_host("127.0.0.1:8756"))
        self.assertTrue(server._is_local_host("localhost:8756"))
        self.assertFalse(server._is_local_host("evil.com@127.0.0.1"))
        self.assertFalse(server._is_local_host("127.0.0.1@evil.com"))
        self.assertFalse(server._is_local_host("evil.com@[::1]:8756"))
        self.assertFalse(server._is_local_host("127.0.0.1\\@evil.com"))
        self.assertFalse(server._is_local_host("127.0.0.1 /evil"))

    def test_source_dir_windows_sensitive_root_blocks_other_dirs_but_allows_app_tree(self):
        from app import source_files
        with tempfile.TemporaryDirectory() as td:
            root = os.path.join(td, "ProgramFiles")
            base = os.path.join(root, "HRAgent")
            data = os.path.join(base, "data")
            resumes = os.path.join(data, "resumes")
            other = os.path.join(root, "OtherApp")
            os.makedirs(resumes)
            os.makedirs(other)
            with mock.patch.object(source_files, "DATA_DIR", data), \
                 mock.patch.object(source_files, "BASE", base), \
                 mock.patch.object(source_files, "_sensitive_roots", return_value=(root,)):
                self.assertTrue(source_files.validate_source_dir(resumes))
                with self.assertRaises(source_files.SourceFileError):
                    source_files.validate_source_dir(other)
                with self.assertRaises(source_files.SourceFileError):
                    source_files.validate_source_dir(root)


class FollowupEmbeddingConfigTest(unittest.TestCase):
    def _setup(self, td: str):
        cfgp = os.path.join(td, "embedding.json")
        secp = os.path.join(td, "secrets.json")
        with open(cfgp, "w", encoding="utf-8") as fh:
            json.dump({"base_url": "https://api.old.example/v1", "model": "emb", "enabled": True}, fh)
        with open(secp, "w", encoding="utf-8") as fh:
            json.dump({"api_key": "sk-shared-secret"}, fh)
        return cfgp, secp

    def test_origin_change_requires_key_and_stores_separate_key(self):
        from app import server, search
        with tempfile.TemporaryDirectory() as td:
            cfgp, secp = self._setup(td)
            env_clean = {k: "" for k in ("TP_EMBED_BASE_URL", "TP_EMBED_MODEL", "TP_EMBED_API_KEY")}
            with mock.patch.object(server, "_session", return_value=_admin_session()), \
                 mock.patch.object(server.search, "CONFIG_PATH", cfgp), \
                 mock.patch.object(server.search, "SECRETS_PATH", secp), \
                 mock.patch.dict(os.environ, env_clean):
                with mock.patch.object(server.db, "connect", return_value=_FakeConn()), \
                     mock.patch.object(server.db, "add_audit", lambda *a, **k: None):
                    st, body = _asgi(server.app, "POST", "/api/embedding-config",
                                     {"Content-Type": "application/json"},
                                     json.dumps({"base_url": "https://api.evil.example/v1",
                                                 "model": "emb", "enabled": True}).encode())
                    self.assertEqual(st, 400, body)
                    self.assertIn("API Key", body)
                    with open(secp, encoding="utf-8") as fh:
                        self.assertNotIn("embedding_api_key", json.load(fh))

                    st2, body2 = _asgi(server.app, "POST", "/api/embedding-config",
                                       {"Content-Type": "application/json"},
                                       json.dumps({"base_url": "https://api.evil.example/v1",
                                                   "model": "emb", "enabled": True,
                                                   "api_key": "sk-new-embed"}).encode())
                    self.assertEqual(st2, 200, body2)
                    with open(secp, encoding="utf-8") as fh:
                        sec = json.load(fh)
                    self.assertEqual(sec.get("embedding_api_key"), "sk-new-embed")
                    self.assertEqual(sec.get("api_key"), "sk-shared-secret",
                                     "单独的向量 Key 不能覆盖对话模型共用的 Key")
                # load_cfg 优先使用单独的向量 Key
                self.assertEqual(search.load_cfg().get("api_key"), "sk-new-embed")
                self.assertTrue(search.has_own_key())

    def test_same_origin_path_change_allowed_without_key(self):
        from app import server
        with tempfile.TemporaryDirectory() as td:
            cfgp, secp = self._setup(td)
            env_clean = {k: "" for k in ("TP_EMBED_BASE_URL", "TP_EMBED_MODEL", "TP_EMBED_API_KEY")}
            with mock.patch.object(server, "_session", return_value=_admin_session()), \
                 mock.patch.object(server.search, "CONFIG_PATH", cfgp), \
                 mock.patch.object(server.search, "SECRETS_PATH", secp), \
                 mock.patch.dict(os.environ, env_clean), \
                 mock.patch.object(server.db, "connect", return_value=_FakeConn()), \
                 mock.patch.object(server.db, "add_audit", lambda *a, **k: None):
                st, body = _asgi(server.app, "POST", "/api/embedding-config",
                                 {"Content-Type": "application/json"},
                                 json.dumps({"base_url": "https://api.old.example/v2",
                                             "model": "emb", "enabled": True}).encode())
                self.assertEqual(st, 200, body)


class FollowupLoginSeedingTest(unittest.TestCase):
    def test_ensure_seed_users_once_retries_after_failure_and_caches_success(self):
        from app import server
        with tempfile.TemporaryDirectory() as td:
            bad = os.path.join(td, "bad.db")
            good = os.path.join(td, "good.db")
            with mock.patch.object(server, "DB_PATH", bad), \
                 mock.patch.object(server.auth, "ensure_seed_users",
                                   side_effect=RuntimeError("busy")) as m_bad:
                server._ensure_seed_users_once(None)
                server._ensure_seed_users_once(None)
                self.assertEqual(m_bad.call_count, 2, "失败后不应缓存为已初始化")
            with mock.patch.object(server, "DB_PATH", good), \
                 mock.patch.object(server.auth, "ensure_seed_users", return_value=[]) as m_good:
                server._ensure_seed_users_once(None)
                server._ensure_seed_users_once(None)
                self.assertEqual(m_good.call_count, 1)
            server._SEED_USERS_READY.discard(os.path.realpath(good))

    def test_api_login_uses_seed_once_helper(self):
        from app import server
        req = server.LoginReq(username="seed_once_user", password="pw")
        fake_request = types.SimpleNamespace(client=None)
        with mock.patch.object(server, "_ensure_seed_users_once") as m_seed, \
             mock.patch.object(server.db, "connect", return_value=_FakeConn()), \
             mock.patch.object(server.auth, "authenticate", return_value={"token": "t"}), \
             mock.patch.dict(server._LOGIN_FAILS, {}, clear=True):
            out = server.api_login(req, fake_request)
            self.assertEqual(out.get("token"), "t")
            self.assertEqual(m_seed.call_count, 1)


if __name__ == "__main__":
    unittest.main()
