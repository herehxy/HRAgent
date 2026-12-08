"""已发送邮件留档：正文/附件清单/候选人发送记录合并。"""
from __future__ import annotations

import json
import os
import tempfile
import unittest

from app import db


class MailSendHistoryTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(os.path.join(tempfile.mkdtemp(prefix="mail-send-"),
                                            "workbench.db"))

    def tearDown(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def test_body_and_attachments_roundtrip(self):
        sid = db.insert_mail_send(self.conn, {
            "candidate_id": 7, "application_id": 9, "to_addr": "a@b.com",
            "subject": "面试通知", "body_text": "正文内容",
            "body_html": "<p>正文内容</p>", "template_name": "面试邀请",
            "attachments_json": json.dumps([
                {"filename": "说明.pdf", "size": 12, "path": "/tmp/x.pdf"}]),
            "ok": True, "operator": "hr", "created_at": "2026-12-08 10:00:00",
        })
        d = db.get_mail_send(self.conn, sid)
        self.assertEqual(d["subject"], "面试通知")
        self.assertEqual(d["body_text"], "正文内容")
        self.assertEqual(d["attachments"][0]["filename"], "说明.pdf")

        st = db.candidate_email_state(self.conn, 7)
        self.assertTrue(st["sent"])
        self.assertEqual(st["items"][0]["send_id"], sid)
        self.assertTrue(st["items"][0]["has_body"])
        self.assertEqual(st["items"][0]["attachments"], ["说明.pdf"])

    def test_legacy_audit_before_new_table_is_kept_once(self):
        db.add_audit(self.conn, "mail", "8", "send", "ok",
                     "发送邮件给 x@y.com｜主题：旧邮件｜成功", "hr", "hr")
        self.conn.execute("UPDATE audit_log SET ts='2026-12-01 09:00:00' "
                          "WHERE entity='mail'")
        self.conn.commit()
        sid = db.insert_mail_send(self.conn, {
            "candidate_id": 8, "to_addr": "x@y.com", "subject": "新邮件",
            "body_text": "新正文", "ok": True, "operator": "hr",
            "created_at": "2026-12-08 10:00:00",
        })
        st = db.candidate_email_state(self.conn, 8)
        subjects = [x["subject"] for x in st["items"]]
        self.assertEqual(subjects, ["新邮件", "旧邮件"])
        self.assertEqual(st["items"][0]["send_id"], sid)
        self.assertIsNone(st["items"][1]["send_id"])


if __name__ == "__main__":
    unittest.main()
