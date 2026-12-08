"""文本简历的 GBK / UTF-16 解码回归。"""
from __future__ import annotations

import os
import tempfile
import unittest

from app.pipeline import parse


class ParseTextEncodingTest(unittest.TestCase):
    def _parse(self, raw: bytes) -> tuple[str, str, bool]:
        fd, path = tempfile.mkstemp(suffix=".txt")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw)
            return parse.parse_file_ex(path)
        finally:
            os.remove(path)

    def test_gbk_name_and_phone_survive(self):
        text, engine, ok = self._parse(
            "姓名：李雷\n电话：13800138000\n学历：硕士".encode("gbk"))
        self.assertTrue(ok)
        self.assertEqual(engine, "text")
        self.assertIn("李雷", text)
        self.assertIn("13800138000", text)

    def test_utf16_has_no_nul_bytes(self):
        text, _engine, ok = self._parse(
            "姓名：李雷\n电话：13800138000".encode("utf-16"))
        self.assertTrue(ok)
        self.assertNotIn("\x00", text)
        self.assertIn("李雷", text)

    def test_empty_text_is_not_ok(self):
        _text, _engine, ok = self._parse(b"")
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
