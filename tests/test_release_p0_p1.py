"""发行前 P0/P1 修复回归测试（不依赖真实库/网络）。"""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from app import auth, crypto, db, mailbox, paths
from app.agent import llm, mail_agent, tools
from app.agent.tools import ToolCtx
from app import actions


def _close_physical(conn) -> None:
    key = getattr(conn, "_pool_key", None)
    conn.close()
    if not key:
        return
    pool = getattr(db._db_pool_local, "by_key", None)
    if pool:
        pooled = pool.pop(key, None)
        if pooled is not None:
            sqlite3.Connection.close(pooled)


class SeedUserSecurityTest(unittest.TestCase):
    def test_new_db_uses_random_password_not_fixed_default(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                saved = {}
                def _fake_write(user, pw):
                    saved["user"] = user
                    saved["pw"] = pw
                with mock.patch("app.auth._write_initial_password_file", _fake_write):
                    created = auth.ensure_seed_users(conn)
                self.assertEqual(created, ["admin"])
                self.assertTrue(saved.get("pw"))
                self.assertNotEqual(saved["pw"], auth.DEFAULT_PASSWORD)
                self.assertIsNone(auth.authenticate(conn, "admin", "change-me"))
                r = auth.authenticate(conn, "admin", saved["pw"])
                self.assertIsNotNone(r)
                self.assertTrue(r.get("must_change_password"))
            finally:
                _close_physical(conn)

    def test_legacy_default_password_is_rotated(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                db.create_user(conn, "admin", "change-me", "admin", "管理员",
                               must_change=False)
                saved = {}
                with mock.patch("app.auth._write_initial_password_file",
                                lambda u, p: saved.update(user=u, pw=p)):
                    auth.ensure_seed_users(conn)
                self.assertTrue(saved.get("pw"))
                self.assertNotEqual(saved["pw"], "change-me")
                self.assertIsNone(auth.authenticate(conn, "admin", "change-me"))
                r = auth.authenticate(conn, "admin", saved["pw"])
                self.assertIsNotNone(r)
                self.assertTrue(r.get("must_change_password"))
            finally:
                _close_physical(conn)


class MailConfigProposalTest(unittest.TestCase):
    def test_save_mail_config_writes_smtp_subdict_and_secret_file(self):
        with tempfile.TemporaryDirectory() as d:
            cfgdir = os.path.join(d, "config")
            os.makedirs(cfgdir, exist_ok=True)
            mb_path = os.path.join(cfgdir, "mailbox.json")
            sec_path = os.path.join(cfgdir, "smtp.secret")
            with open(mb_path, "w", encoding="utf-8") as fh:
                json.dump({"smtp": {"host": "old.example.com", "user": "old@example.com",
                                    "port": 465, "ssl": True}}, fh)
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                ctx = ToolCtx(db_path=dbp, session_id="mail-cfg", operator="HR", role="hr")
                with mock.patch.object(paths, "CONFIG_DIR", cfgdir), \
                        mock.patch.object(mailbox, "CONFIG_PATH", mb_path), \
                        mock.patch.object(mailbox, "_SMTP_SECRET_DEFAULT_PATH", sec_path):
                    out = json.loads(tools.execute("save_mail_config", {
                        "host": "smtp.example.com", "port": 587, "ssl": False,
                        "user": "hr@example.com", "password": "auth-code-123",
                    }, ctx))
                    self.assertEqual(out.get("status"), "pending_confirmation")
                    r = actions.apply_proposal(dbp, out["proposal_id"], "approve", "HR", "hr")
                    self.assertTrue(r.get("ok"), r)
                    with open(mb_path, encoding="utf-8") as fh:
                        saved = json.load(fh)
                    self.assertEqual(saved["smtp"]["host"], "smtp.example.com")
                    self.assertEqual(saved["smtp"]["user"], "hr@example.com")
                    self.assertNotIn("password", saved["smtp"])
                    self.assertNotIn("password", saved)
                    with open(sec_path, encoding="utf-8") as fh:
                        self.assertEqual(fh.read().strip(), "auth-code-123")
            finally:
                _close_physical(conn)


class MailAgentMatchTest(unittest.TestCase):
    def test_duplicate_name_not_auto_matched(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                db.insert_candidate(conn, {"identity_key": "dup-a", "name": "张三"})
                db.insert_candidate(conn, {"identity_key": "dup-b", "name": "张三"})
                cid, _name = mail_agent._match_candidate(conn, "张三", "")
                self.assertEqual(cid, 0)
            finally:
                _close_physical(conn)

    def test_email_exact_blind_index_match(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                cid = db.insert_candidate(conn, {"identity_key": "mail-a", "name": "李四"})
                conn.execute("UPDATE candidates SET email_bidx=? WHERE id=?",
                             (crypto.blind_index("lisi@example.com"), cid))
                conn.commit()
                got, name = mail_agent._match_candidate(
                    conn, "", "李四 <LiSi@example.com>")
                self.assertEqual(got, cid)
                self.assertEqual(name, "李四")
                # 子串地址不应命中
                got2, _ = mail_agent._match_candidate(
                    conn, "", "someone@x-lisi@example.com")
                self.assertEqual(got2, 0)
            finally:
                _close_physical(conn)


class ProposalPreImageTest(unittest.TestCase):
    def test_stale_tier_proposal_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "workbench.db")
            conn = db.connect(dbp)
            try:
                cid = db.insert_candidate(conn, {"identity_key": "pre-1", "name": "王五"})
                db.insert_application(conn, {"candidate_id": cid, "channel": "测试",
                                             "stage": "新投递"})
                aid = conn.execute(
                    "SELECT id FROM applications WHERE candidate_id=?", (cid,)).fetchone()["id"]
                pid = db.create_proposal(conn, "sess", "set_tier", {
                    "application_id": aid, "tier": "A", "note": "推荐"}, "tier", "低")
                conn.execute("UPDATE applications SET tier_final='B', updated_at=? WHERE id=?",
                             (db.now(), aid))
                conn.commit()
                r = actions.apply_proposal(dbp, pid, "approve", "HR", "hr")
                self.assertFalse(r.get("ok"))
                tier = conn.execute("SELECT tier_final FROM applications WHERE id=?",
                                    (aid,)).fetchone()["tier_final"]
                self.assertEqual(tier, "B")
            finally:
                _close_physical(conn)


class CryptoKeyTest(unittest.TestCase):
    def test_key_created_atomically_and_corrupt_file_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(paths, "CONFIG_DIR", d), \
                    mock.patch.object(paths, "DATA_DIR", d), \
                    mock.patch.object(paths, "BASE", d), \
                    mock.patch.dict(os.environ, {"TP_MASTER_KEY": ""}):
                crypto._CACHE.clear()
                k1 = crypto.get_key()
                self.assertIsNotNone(k1)
                self.assertEqual(len(k1), 32)
                self.assertEqual(crypto.get_key(), k1)
                kp = os.path.join(d, "master.key")
                with open(kp, "w", encoding="utf-8") as fh:
                    fh.write("broken")
                crypto._CACHE.clear()
                self.assertIsNone(crypto.get_key())
                crypto._CACHE.clear()


class ImapTlsTest(unittest.TestCase):
    def test_plain_imap_requires_starttls(self):
        class FakeIMAP:
            def __init__(self, *a, **k):
                self.logged_out = False
            def starttls(self, *a, **k):
                raise Exception("not supported")
            def logout(self):
                self.logged_out = True

        import imaplib
        import ssl
        err_cls = imaplib.IMAP4.error
        with mock.patch.object(mailbox.imaplib, "IMAP4", FakeIMAP):
            with self.assertRaises(err_cls):
                mailbox._imap_open("imap.example.com", 143, False, 5,
                                   ssl.create_default_context())


class ResumeAgeTest(unittest.TestCase):
    def test_age_extracted_from_resume_text(self):
        from datetime import datetime
        from app.pipeline import extract as ex
        today = datetime(2026, 12, 16)
        self.assertEqual(ex.resume_age("出生年月：1990.05", today=today), 36)
        self.assertEqual(ex.resume_age("1992年3月出生", today=datetime(2026, 1, 1)), 33)
        self.assertEqual(ex.resume_age("年龄：35岁", today=today), 35)
        self.assertIsNone(ex.resume_age("2016.09-2020.06 本科 计算机", today=today))


class LlmPayloadTest(unittest.TestCase):
    def test_chat_sends_max_tokens_and_chat_json_bad_content_returns_none(self):
        cfg = {"base_url": "http://x", "model": "m", "api_key": "k", "max_tokens": 1234}
        captured = {}

        def _fake_post(path, payload, cfg2):
            captured["payload"] = payload
            return {"choices": [{"message": {"content": "not json at all"}}]}

        with mock.patch.object(llm, "_post", _fake_post):
            r = llm.chat_json("sys", "user", cfg=cfg)
            self.assertIsNone(r)
            self.assertEqual(captured["payload"].get("max_tokens"), 1234)


if __name__ == "__main__":
    unittest.main()
