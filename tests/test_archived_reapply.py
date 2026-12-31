"""已归档候选人重新投递：新简历/新邮件 → 新建投递并自动取消归档；无变化 → 保持归档。"""
from __future__ import annotations

import os
import tempfile
import unittest

from app import db, ingest


class ArchivedReapplyTest(unittest.TestCase):
    def _cfg(self, tmp):
        archive = os.path.join(tmp, "archive")
        os.makedirs(archive, exist_ok=True)
        return {"max_attachment_mb": 20, "archive_dir": archive}

    def _ingest(self, conn, cfg, text, *, filename="陈志远-简历.txt",
                source_message_id=None, applied_at=None):
        return ingest.ingest_one(
            conn, cfg, {}, {}, filename=filename, data=text.encode("utf-8"),
            local_path=None, channel="邮箱" if source_message_id else "文件夹",
            applied_at=applied_at or db.now(), source_message_id=source_message_id,
            job_id=None, use_llm=False, subject_meta=None)

    def test_archived_reapply_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg(tmp)
            dbp = os.path.join(tmp, "t.db")
            conn = db.connect(dbp)
            try:
                base_text = ("姓名：陈志远\n学历：本科\n电话：13800138000\n"
                             "邮箱：chenzy@example.com\n西安电子科技大学 计算机科学与技术 本科\n")
                r1 = self._ingest(conn, cfg, base_text, source_message_id="msg-1")
                self.assertEqual(r1.get("status"), "added", r1)
                cid = r1["candidate_id"]
                # 归档
                db.set_candidate_archived(conn, cid, True, "hr", "hr")
                self.assertTrue(db.get_candidate(conn, cid)["archived_at"])

                # ① 同一份简历 + 不是新邮件（文件夹重扫）→ 无变化：不新建投递、保持归档
                r2 = self._ingest(conn, cfg, base_text, source_message_id=None)
                self.assertEqual(r2.get("status"), "skipped_dup", r2)
                self.assertTrue(r2.get("archived_remains"))
                self.assertTrue(db.get_candidate(conn, cid)["archived_at"])
                self.assertEqual(len(db.list_applications(conn, cid=cid)), 1)

                # ② 同一份简历 + 新邮件 → 新建投递并自动取消归档回到人才库
                r3 = self._ingest(conn, cfg, base_text, source_message_id="msg-2")
                self.assertEqual(r3.get("status"), "added", r3)
                self.assertEqual(r3.get("candidate_id"), cid, "同一档案，不重复建档")
                self.assertTrue(r3.get("auto_unarchived"), r3)
                self.assertFalse(db.get_candidate(conn, cid)["archived_at"])
                self.assertEqual(len(db.list_applications(conn, cid=cid)), 2)
                acts = [a["action"] for a in db.list_audit(conn, limit=200)]
                self.assertIn("unarchive_on_reapply", acts)

                # ③ 归档 + 新简历文件（hash 变化，无新邮件）→ 新建投递并自动取消归档
                db.set_candidate_archived(conn, cid, True, "hr", "hr")
                self.assertTrue(db.get_candidate(conn, cid)["archived_at"])
                new_text = base_text + "项目经历：分布式检索系统开发\n"
                r4 = self._ingest(conn, cfg, new_text, filename="陈志远-新简历.txt",
                                  source_message_id=None)
                self.assertEqual(r4.get("status"), "added", r4)
                self.assertEqual(r4.get("candidate_id"), cid)
                self.assertTrue(r4.get("auto_unarchived"), r4)
                self.assertFalse(db.get_candidate(conn, cid)["archived_at"])
                self.assertEqual(len(db.list_applications(conn, cid=cid)), 3)
                # 同一手机号/邮箱仍是一人一档
                self.assertEqual(
                    sum(1 for c in db.list_candidates(conn)
                        if c.get("name") == "陈志远"), 1)
            finally:
                conn.close()
                db.close_pool(dbp)


class PurgeScopeTest(unittest.TestCase):
    def test_purge_only_deletes_target_candidates_own_archive_file(self):
        from app import server
        with tempfile.TemporaryDirectory() as d:
            data = os.path.join(d, "data")
            archive = os.path.join(data, "archive")
            os.makedirs(archive, exist_ok=True)
            fa = os.path.join(archive, "a.pdf")
            fb = os.path.join(archive, "b.pdf")
            for p in (fa, fb):
                with open(p, "wb") as fh:
                    fh.write(b"resume-bytes")
            dbp = os.path.join(data, "workbench.db")
            conn = db.connect(dbp)
            old = server.DATA_DIR
            try:
                a = db.insert_candidate(conn, {"identity_key": "purge-a", "name": "甲"})
                b = db.insert_candidate(conn, {"identity_key": "purge-b", "name": "乙"})
                for cid, fn, path in ((a, "a.pdf", fa), (b, "b.pdf", fb)):
                    db.insert_document(conn, {
                        "file_hash": "hash-" + fn, "candidate_id": cid,
                        "file_name": fn, "file_path": path, "archived_path": path,
                        "mime": "application/pdf", "size": 12, "parse_ok": True})
                    conn.execute(
                        "UPDATE candidates SET archived_at='2020-01-01 00:00:00' WHERE id=?",
                        (cid,))
                conn.commit()
                server.DATA_DIR = data
                out = server._purge_expired(conn=conn, actor="tester", role="hr",
                                            only_ids=[a])
                self.assertEqual(out.get("purged"), 1, out)
                self.assertEqual(out.get("files_deleted"), 1, out)
                self.assertFalse(os.path.exists(fa), "被彻底删除候选人的原件应物理删除")
                self.assertTrue(os.path.exists(fb), "其他候选人的原件绝不能删")
                self.assertIsNone(db.get_candidate(conn, a))
                self.assertTrue(db.get_candidate(conn, b)["archived_at"])
            finally:
                server.DATA_DIR = old
                conn.close()
                db.close_pool(dbp)


if __name__ == "__main__":
    unittest.main()
