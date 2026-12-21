"""对话下方「涉及候选人」标签排序回归测试。

实测事故（run 403）：助手回答了 4 位同时学过计算机和材料的候选人（含吴辰辰），
但底部标签只取了工具结果里的前 12 人，且全是宽泛检索的无关候选人；吴辰辰
在批量读取结果里排第 4，却被截掉了。修复后：答案中提到的候选人优先且按
出现顺序排列，详细读取的次之，最后才补齐其他检索结果。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
JS_PATH = os.path.join(os.path.dirname(HERE), "app", "ui_v2_js.py")

HARNESS = r"""
function names(xs){ return xs.map(function(x){ return x.name; }).join('|'); }
var others = ['张柯凡','许虎','王小刚','王梓涵','核核核核','张佳榆','刘晗煜',
              '王连会','张笑阳','刘康康','刘星辰','贺怿阳'];
var trace = [
  {tool: 'search_candidates', refs: others.map(function(n, i){ return {id: 100 + i, name: n}; })},
  {tool: 'get_candidates', refs: [
    {id: 1161, name: '冯俊义'}, {id: 1234, name: '于翔弛'},
    {id: 554, name: '秦帅'}, {id: 1429, name: '吴辰辰'}
  ]}
];
var r = {
  answer: '冯俊义、于翔弛、秦帅、吴辰辰这 4 位同时学过计算机和材料。',
  trace: trace
};
var got = _chatRefsOf(r);
if(!got.length) throw new Error('empty refs');
var first4 = got.slice(0, 4).map(function(x){ return x.name; }).join('|');
if(first4 !== '冯俊义|于翔弛|秦帅|吴辰辰') throw new Error('答案提到的未优先：' + first4);
if(!got.some(function(x){ return x.id === 1429; })) throw new Error('吴辰辰缺失');
if(got.length > 12) throw new Error('默认应补到 12 个（实际 ' + got.length + '）');
if(got[4].name !== '张柯凡') throw new Error('其余候选人顺序被破坏：' + names(got));

// 历史消息使用 content + tools（没有 trace/answer）
var h = {
  content: '重点看吴辰辰。',
  tools: [
    {tool: 'search_candidates', refs: others.map(function(n, i){ return {id: 100 + i, name: n}; })},
    {tool: 'get_candidates', refs: [{id: 1429, name: '吴辰辰'}]}
  ]
};
var got2 = _chatRefsOf(h);
if(got2[0].id !== 1429) throw new Error('历史消息未优先答案中的候选人');

// 只有检索结果时保持原来的顺序与前 12 个上限
var legacy = _chatRefsOf({answer: '', trace: [{tool: 'search_candidates',
  refs: others.concat(['第十三']).map(function(n, i){ return {id: 200 + i, name: n}; }) }] });
if(legacy.length !== 12 || legacy[0].name !== '张柯凡') throw new Error('兼容行为异常');
console.log('CHAT_REFS_OK');
"""


class ChatCandidateRefsJsTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 node 才能跑前端脚本测试")
    def test_answer_mentioned_candidates_prioritized_and_wu_kept(self):
        with open(JS_PATH, encoding="utf-8") as fh:
            src = fh.read()
        start = src.index("function _chatRefsOf")
        end = src.index("function renderMsgCandidateRefs")
        script = src[start:end] + "\n" + HARNESS
        fd, path = tempfile.mkstemp(suffix=".js")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(script)
            proc = subprocess.run([shutil.which("node"), path],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            self.assertIn("CHAT_REFS_OK", proc.stdout)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main()
