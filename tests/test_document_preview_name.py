"""简历原件预览显示原始附件名回归测试。

事故现场：在线打开 PDF 时前端用 URL.createObjectURL(blob) 打开，
blob URL 的 UUID（如 59026a2b-cf8a-4d27-a649-ad9c4009685f）被浏览器
PDF 查看器和标签页当成文档名显示。修复：预览 URL 末段带上原件文件名，
并由浏览器原生打开；同时 /api/files/sign 签发带文件名的 URL。
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
import urllib.parse

from app import db, server


def _asgi(app, method: str, url: str, headers=None, body: bytes = b""):
    """直接驱动 ASGI，返回 (状态码, 响应体, 响应头)（含 Content-Disposition）。"""
    from urllib.parse import urlsplit
    parts = urlsplit(url)
    raw = [(k.lower().encode(), v.encode("utf-8")) for k, v in (headers or {}).items()]
    if body:
        raw.append((b"content-length", str(len(body)).encode()))
    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1", "method": method.upper(), "scheme": "http",
        "path": urllib.parse.unquote(parts.path),
        "raw_path": parts.path.encode("utf-8"),
        "query_string": parts.query.encode("utf-8"), "root_path": "",
        "headers": raw, "client": ("127.0.0.1", 51234),
        "server": ("127.0.0.1", 80), "state": {},
    }
    state = {"sent": False}
    cap = {"status": 0, "body": bytearray(), "headers": {}}

    async def receive():
        if state["sent"]:
            return {"type": "http.disconnect"}
        state["sent"] = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            cap["status"] = message["status"]
            cap["headers"] = {k.decode("latin-1").lower(): v.decode("latin-1")
                              for k, v in message.get("headers", [])}
        elif message["type"] == "http.response.body":
            cap["body"] += message.get("body", b"")

    asyncio.run(app(scope, receive, send))
    return cap["status"], bytes(cap["body"]), cap["headers"]


def _close_pool_path(path: str) -> None:
    pool = getattr(db._db_pool_local, "by_key", None)
    if not pool:
        return
    for key in list(pool.keys()):
        if key and os.path.abspath(str(key[0])) == os.path.abspath(path):
            conn = pool.pop(key, None)
            if conn is not None:
                try:
                    sqlite3.Connection.close(conn)
                except Exception:                            # noqa: BLE001
                    pass


class DocumentPreviewNameTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="doc-preview-name-")
        self.addCleanup(_close_pool_path, os.path.join(self.tmp, "workbench.db"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.dbp = os.path.join(self.tmp, "workbench.db")
        self.data_dir = os.path.join(self.tmp, "data")
        os.makedirs(self.data_dir, exist_ok=True)
        self.old_db = server.DB_PATH
        self.old_data = server.DATA_DIR
        self.old_auth = os.environ.get("TP_AUTH")
        server.DB_PATH = self.dbp
        server.DATA_DIR = self.data_dir
        os.environ["TP_AUTH"] = "0"
        self.payload = b"%PDF-1.4\npreview-name-test\n%%EOF\n"
        self.pdf_path = os.path.join(self.data_dir, "archived-resume.pdf")
        with open(self.pdf_path, "wb") as fh:
            fh.write(self.payload)
        conn = db.connect(self.dbp)
        try:
            cid = db.insert_candidate(conn, {
                "identity_key": "doc-preview-name-1", "name": "傅荣博"})
            self.did = db.insert_document(conn, {
                "file_hash": "doc-preview-name-hash", "candidate_id": cid,
                "file_name": "傅荣博-个人简历.pdf",
                "file_path": self.pdf_path, "archived_path": self.pdf_path,
                "mime": "application/pdf", "size": len(self.payload),
                "parse_ok": True, "kind": "resume",
            })
        finally:
            conn.close()

    def tearDown(self):
        server.DB_PATH = self.old_db
        server.DATA_DIR = self.old_data
        if self.old_auth is None:
            os.environ.pop("TP_AUTH", None)
        else:
            os.environ["TP_AUTH"] = self.old_auth

    def test_preview_url_with_filename_serves_original_bytes_and_name(self):
        name = "傅荣博-个人简历.pdf"
        url = (f"/api/documents/{self.did}/file/"
               + urllib.parse.quote(name, safe="") + "?inline=1")
        st, body, hdr = _asgi(server.app, "GET", url, {})
        self.assertEqual(st, 200, hdr)
        self.assertEqual(body, self.payload)
        cd = hdr.get("content-disposition") or ""
        self.assertIn("inline", cd)
        self.assertIn(urllib.parse.quote(name, safe=""), cd)

    def test_sign_document_url_contains_original_filename(self):
        body = json.dumps({"kind": "document", "id": self.did,
                           "inline": True}).encode("utf-8")
        st, raw, _hdr = _asgi(server.app, "POST", "/api/files/sign",
                              {"Content-Type": "application/json"}, body)
        self.assertEqual(st, 200, raw)
        url = json.loads(raw).get("url") or ""
        self.assertTrue(url.startswith(f"/api/documents/{self.did}/file/"), url)
        self.assertIn(urllib.parse.quote("傅荣博-个人简历.pdf", safe=""), url)
        self.assertIn("inline=1", url)
        st2, body2, hdr2 = _asgi(server.app, "GET", url, {})
        self.assertEqual(st2, 200, hdr2)
        self.assertEqual(body2, self.payload)

    def test_ui_navigates_to_filename_url_not_blob_uuid(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        start = js.index("async function openDoc(")
        end = js.index('/* 让"刚才那个动作"', start)
        fn = js[start:end]
        self.assertIn("/file", fn)
        self.assertIn("encodeURIComponent(nm)", fn)
        self.assertIn("w.location.href = url", fn)
        self.assertNotIn("URL.createObjectURL(blob)", fn)
        self.assertNotIn("w.location = burl", fn)


if __name__ == "__main__":
    unittest.main()
