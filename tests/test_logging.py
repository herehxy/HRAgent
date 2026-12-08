"""结构化日志（v6.6.22）的格式与上下文测试。"""
from __future__ import annotations

import logging
import os
import re
import tempfile
import unittest

from app.logs import get_logger, log_context, log_fields, setup_logging


class LoggingTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="hra-log-")
        self.path = setup_logging(self.dir, level="DEBUG", force=True)
        self.logger = get_logger("test")

    def tearDown(self):
        logger = logging.getLogger("hra")
        for h in list(logger.handlers):
            logger.removeHandler(h)
            try:
                h.close()
            except Exception:
                pass

    def _lines(self):
        for h in logging.getLogger("hra").handlers:
            h.flush()
        with open(self.path, encoding="utf-8") as fh:
            return [ln.rstrip("\n") for ln in fh if ln.strip()]

    def test_context_and_fields_are_in_one_line(self):
        with log_context(task="t-1", mail="m-9"):
            self.logger.info("处理邮件 %s", "张三",
                             extra=log_fields(file="a.pdf", bytes=3))
        lines = self._lines()
        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertRegex(line, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}")
        self.assertIn("[info]", line)
        self.assertIn("[v=", line)
        self.assertIn("[task=t-1]", line)
        self.assertIn("[mail=m-9]", line)
        self.assertIn("[file=a.pdf]", line)
        self.assertIn("[bytes=3]", line)
        self.assertIn("[hra.test]", line)
        self.assertTrue(line.endswith("处理邮件 张三"))

    def test_exception_includes_traceback(self):
        try:
            raise TimeoutError("The read operation timed out")
        except TimeoutError:
            self.logger.exception("附件失败", extra=log_fields(file="x.pdf"))
        text = "\n".join(self._lines())
        self.assertIn("附件失败", text)
        self.assertIn("TimeoutError: The read operation timed out", text)
        self.assertIn("Traceback (most recent call last)", text)

    def test_level_filter(self):
        setup_logging(self.dir, level="WARNING", force=True)
        self.logger.info("不应出现")
        self.logger.warning("应出现")
        text = "\n".join(self._lines())
        self.assertNotIn("不应出现", text)
        self.assertIn("应出现", text)

    def test_default_level_is_warning(self):
        old = os.environ.pop("HRA_LOG_LEVEL", None)
        try:
            setup_logging(self.dir, level=None, force=True)
            self.logger.info("默认不应出现")
            self.logger.warning("默认应出现")
            text = "\n".join(self._lines())
            self.assertNotIn("默认不应出现", text)
            self.assertIn("默认应出现", text)
        finally:
            if old is not None:
                os.environ["HRA_LOG_LEVEL"] = old

    def test_repeated_setup_can_raise_level_without_force(self):
        setup_logging(self.dir, level="WARNING", force=True)
        setup_logging(self.dir, level="INFO")
        self.logger.info("临时详细日志应出现")
        self.assertIn("临时详细日志应出现", "\n".join(self._lines()))

    def test_log_file_path(self):
        self.assertEqual(os.path.basename(self.path), "hragent.log")
        self.assertTrue(self.path.startswith(self.dir))


if __name__ == "__main__":
    unittest.main()
