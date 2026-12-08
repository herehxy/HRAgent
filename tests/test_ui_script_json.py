"""内联 <script> 的 JSON 必须转义脚本闭合符。"""
from __future__ import annotations

import unittest

from app.ui_v2 import _json_for_script


class JsonForScriptTest(unittest.TestCase):
    def test_closing_script_is_escaped(self):
        out = _json_for_script({"name": "</script><script>alert(1)</script>"})
        self.assertNotIn("</script>", out)
        self.assertIn("\\u003c/script\\u003e", out)

    def test_line_separators_are_escaped(self):
        out = _json_for_script({"x": "a\u2028b\u2029c"})
        self.assertIn("\\u2028", out)
        self.assertIn("\\u2029", out)


if __name__ == "__main__":
    unittest.main()
