"""项目经历前端缓存的作废/竞态测试（v6.6.24）。

后端在收到新简历/重新分析时会清空 projects_json；前端旧缓存如果仍按 id
永久命中，就会把上一版简历的项目经历一直显示出来。这里用 node 跑真实
源码里的缓存与加载函数，覆盖三条：
  1. 首次加载能渲染；
  2. 后端说未提炼 → 旧缓存作废、重新请求；
  3. 作废前发出的旧请求晚到，不能覆盖新缓存。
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
var rendered=[];
var pending={};
var calls=0;
function api(url){ calls++; return new Promise(function(res,rej){ pending[url]={res:res,rej:rej}; }); }
function esc(x){ return String(x==null?'':x); }
function projectSectionHtml(p){
  var items=(p&&p.projects)||[]; if(!items.length) return '';
  return '<sec>'+items.map(function(x){return x.name+':'+x.summary;}).join('|')+'</sec>';
}
function projectFill(wrap,data){
  var h=projectSectionHtml(data);
  if(!h){ if(wrap.parentNode) wrap.parentNode.removeChild(wrap); return; }
  wrap.outerHTML=h; rendered.push(h);
}
function makeBox(cid){
  var wrap={isConnected:true,parentNode:{removeChild:function(){wrap.isConnected=false;}},outerHTML:''};
  var box={dataset:{cid:String(cid)},querySelector:function(){return wrap.isConnected?wrap:null;}};
  return {box:box,wrap:wrap};
}
async function tick(){ await new Promise(function(r){setTimeout(r,0);}); }
(async function(){
  var a=makeBox(1);
  var p1=loadProjects({id:1},a.box);
  await tick();
  pending['/api/candidates/1/projects'].res({ok:true,projects:[{name:'OLD',summary:'旧项目'}],direction_summary:''});
  await p1;
  if(!rendered.join('').includes('OLD')) throw new Error('首次未渲染旧项目');

  var d2={id:1,projects_checked:false};
  if(d2.projects_checked){} else if(!d2._projLoaded){ projectInvalidate('1'); }
  var b=makeBox(1);
  var p2=loadProjects(d2,b.box);
  await tick();
  if(!pending['/api/candidates/1/projects'] || p2===p1) throw new Error('作废后没有重新请求');
  pending['/api/candidates/1/projects'].res({ok:true,projects:[{name:'NEW',summary:'新项目'}],direction_summary:''});
  await p2;
  if(!rendered.join('').includes('NEW')) throw new Error('新项目未渲染');
  if(PROJECT_CACHE['1'].projects[0].name!=='NEW') throw new Error('缓存仍是旧项目');

  var c=makeBox(1);
  var p3=loadProjects({id:1},c.box);
  await tick();
  projectInvalidate('1');
  var e=makeBox(1);
  var p4=loadProjects({id:1},e.box);
  await tick();
  pending['/api/candidates/1/projects'].res({ok:true,projects:[{name:'NEWER',summary:'更新'}],direction_summary:''});
  await p4;
  pending['/api/candidates/1/projects'].res({ok:true,projects:[{name:'STALE',summary:'迟到旧'}],direction_summary:''});
  await p3;
  if(PROJECT_CACHE['1'].projects[0].name!=='NEWER') throw new Error('迟到旧请求覆盖了新缓存');

  // 同一 d 的二次渲染（面试字典到货）复用进行中的请求，不重复调模型
  projectInvalidate('1');
  var d5={id:1};
  var f=makeBox(1);
  var p5=loadProjects(d5,f.box);
  await tick();
  if(!d5._projLoading) throw new Error('加载中未标记');
  var before=calls;
  if(!d5._projLoaded && !d5._projLoading){ projectInvalidate('1'); }
  var g=makeBox(1);
  var p6=loadProjects(d5,g.box);
  await tick();
  if(calls!==before) throw new Error('二次渲染重复发了模型请求');
  pending['/api/candidates/1/projects'].res({ok:true,projects:[{name:'ONCE',summary:'只一次'}],direction_summary:''});
  await p5; await p6;
  if(PROJECT_CACHE['1'].projects[0].name!=='ONCE') throw new Error('复用请求未落缓存');
  console.log('PROJECT_CACHE_OK');
})().catch(function(e){ console.error(e.stack||e); process.exit(1); });
"""


class ProjectCacheJsTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "需要 node 才能跑前端缓存测试")
    def test_stale_cache_invalidated_and_race_guarded(self):
        with open(JS_PATH, encoding="utf-8") as fh:
            src = fh.read()
        start = src.index("var PROJECT_CACHE")
        end = src.index("function openDetail(d)")
        script = src[start:end] + "\n" + HARNESS
        fd, path = tempfile.mkstemp(suffix=".js")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(script)
            proc = subprocess.run([shutil.which("node"), path],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            self.assertIn("PROJECT_CACHE_OK", proc.stdout)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main()
