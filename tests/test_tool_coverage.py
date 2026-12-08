# -*- coding: utf-8 -*-
"""工具清单与执行分支必须一一对应。

`list_jobs` 曾经在 TOOL_SPECS / 路由里都有，但 `execute()` 少了
`if name == "list_jobs":`，模型一调就得到“未知工具”。这类错误静态可查，
必须由测试拦住，不能等用户截图才发现。
"""
from __future__ import annotations

import ast
import os
import pathlib
import sys
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from app.agent import tools  # noqa: E402


def _execute_handled_names() -> set[str]:
    """返回 execute() 直接处理的名字；manage_* 与显式禁用工具走统一分支。"""
    src = pathlib.Path(BASE, "app", "agent", "tools.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == "execute")
    handled: set[str] = set(tools.MANAGE_ACTIONS) | set(tools.DISABLED_TOOLS)
    for node in ast.walk(fn):
        if not isinstance(node, ast.Compare):
            continue
        left = node.left
        if not (isinstance(left, ast.Name) and left.id == "name"):
            continue
        for op, comp in zip(node.ops, node.comparators):
            if isinstance(op, ast.Eq) and isinstance(comp, ast.Constant) \
                    and isinstance(comp.value, str):
                handled.add(comp.value)
            if isinstance(op, ast.In) and isinstance(
                    comp, (ast.Tuple, ast.List, ast.Set)):
                handled.update(
                    item.value for item in comp.elts
                    if isinstance(item, ast.Constant) and isinstance(item.value, str))
    return handled


class ToolCoverageTest(unittest.TestCase):
    def test_every_spec_or_action_is_implemented(self):
        specs = {s["function"]["name"] for s in tools.TOOL_SPECS}
        expected = specs | set(tools.MANAGE_ACTIONS) | set(tools.DISABLED_TOOLS)
        missing = sorted(expected - _execute_handled_names())
        self.assertEqual(missing, [],
                         "这些工具在清单里但没有执行分支：" + "、".join(missing))

    def test_management_actions_map_to_real_tools(self):
        spec_names = {s["function"]["name"] for s in tools.TOOL_SPECS}
        for name, actions in tools.MANAGE_ACTIONS.items():
            for action, target in actions.items():
                self.assertTrue(
                    target in spec_names or target in tools.DISABLED_TOOLS,
                    f"{name}.{action} 指向不存在的工具 {target}")


if __name__ == "__main__":
    unittest.main()
