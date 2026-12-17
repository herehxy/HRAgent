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

    def test_every_write_tool_has_apply_proposal_branch(self):
        """每个写工具（除域级 manage_* 包装）都必须有可执行的提案分支。

        之前 save_model_config 能生成提案但 actions 里没有分支，HR 确认后
        永远回到“待确认”。这里静态对账，防止再漏。
        """
        src = pathlib.Path(BASE, "app", "actions.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "apply_proposal")
        handled: set[str] = set()
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Compare)
                    and isinstance(node.left, ast.Name)
                    and node.left.id == "tool"):
                continue
            for op, comp in zip(node.ops, node.comparators):
                if isinstance(op, ast.Eq) and isinstance(comp, ast.Constant) \
                        and isinstance(comp.value, str):
                    handled.add(comp.value)
        expected = set(tools.WRITE_TOOLS) - set(tools.MANAGE_ACTIONS)
        missing = sorted(expected - handled)
        self.assertEqual(missing, [],
                         "这些写工具没有 apply_proposal 执行分支：" + "、".join(missing))

    def test_every_write_branch_checks_permission(self):
        """提案执行分支必须带权限校验（auth.can 或 _denied），避免越权执行。"""
        lines = pathlib.Path(BASE, "app", "actions.py").read_text(
            encoding="utf-8").splitlines()
        missing = []
        for name in sorted(set(tools.WRITE_TOOLS) - set(tools.MANAGE_ACTIONS)):
            idx = next((i for i, line in enumerate(lines)
                        if f'tool == "{name}"' in line), None)
            if idx is None:
                missing.append(name)
                continue
            window = "\n".join(lines[idx:idx + 16])
            if "auth.can" not in window and "_denied" not in window:
                missing.append(name)
        self.assertEqual(missing, [], "这些写工具分支缺少权限校验：" + "、".join(missing))


if __name__ == "__main__":
    unittest.main()
