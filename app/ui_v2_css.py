"""v2 界面样式（从 ui_v2.py 拆出，避免单文件无限膨胀）。"""

_CSS = r"""
:root{
  /* DUDUskills 极净工作台体系（agent-platform-ui）设计 Token：
     极净白底 (#ffffff) + 浅灰侧栏 (#f9f9fa) + 极细分割线 (#f0f0f2)，
     曜石黑 (#18181b) 主结构 + 品牌蓝 (#93c5fd -> #60a5fa -> #2563eb) 克制强调。 */
  color-scheme:light;
  /* 字号缩放系数：只影响字体大小，不缩放布局（2026-11-23） */
  --ui-fs:1;
  --font-ui:"Inter","SF Pro Text",-apple-system,BlinkMacSystemFont,
    "Segoe UI Variable Text","Segoe UI","PingFang SC","Hiragino Sans GB",
    "HarmonyOS Sans SC","Source Han Sans SC","Noto Sans SC",
    "Microsoft YaHei UI","Microsoft YaHei",system-ui,sans-serif;
  --ease:cubic-bezier(.2,.8,.2,1);
  --ease-out:cubic-bezier(.16,1,.3,1);
  --ring:0 0 0 3px rgba(37,99,235,.14);
  --ground:#ffffff;
  --surface:#ffffff;
  --surface-2:#f4f4f5;
  --nav:#f9f9fa;
  --nav-2:#f4f4f5;
  --nav-hover:#f0f0f2;
  --nav-active:#e4e4e7;
  --nav-active-ink:#18181b;
  --nav-line:#f0f0f2;
  --ink:#18181b;
  --ink-2:#3f3f46;
  --ink-3:#52525b;
  --ink-4:#71717a;
  --line:#e4e4e7;
  --line-2:#d4d4d8;
  --line-soft:#f0f0f2;
  --line-hover:#93c5fd;
  --accent:#2563eb;
  --accent-hover:#1d4ed8;
  --accent-ink:#1d4ed8;
  --accent-soft:rgba(37,99,235,.08);
  --accent-line:rgba(37,99,235,.22);
  --accent-hi:rgba(37,99,235,.14);
  /* 导航 / 列表“选中”统一用这一套（聊天页也不跟着内容变色） */
  --sel:rgba(37,99,235,.08); --sel-ink:#1d4ed8; --sel-line:rgba(37,99,235,.22);
  --row-alt:#fafafa; --row-unit:#f4f4f5;
  /* 智能助手页与主界面共用主色。 */
  --warm:#2563eb; --warm-soft:rgba(37,99,235,.08); --warm-line:rgba(37,99,235,.22);
  --plum:#7c3aed; --plum-soft:#f5f3ff;
  --ok:#16a34a;   --ok-ink:#15803d;   --ok-soft:#f0fdf4;   --ok-line:#bbf7d0;   --ok-hi:#dcfce7;
  --warn:#d97706; --warn-ink:#b45309; --warn-soft:#fffbeb; --warn-line:#fde68a;
  --bad:#dc2626;  --bad-ink:#b91c1c;  --bad-soft:#fef2f2;  --bad-line:#fecaca;
  --tier-b:#2563eb; --tier-b-soft:rgba(37,99,235,.08);
  --r:12px; --r-s:8px; --r-pill:999px;
  --shadow:0 1px 2px rgba(9,9,11,.04),0 8px 24px rgba(9,9,11,.08);
  --shadow-card:0 1px 2px rgba(9,9,11,.03);
  --shadow-hover:0 2px 8px rgba(9,9,11,.06);
  --fill-hover:rgba(24,24,27,.04);
  --fill-active:rgba(24,24,27,.08);
  --glass:rgba(255,255,255,.92);
  --scroll-thumb:rgba(113,113,122,.24);
}
/* Manual dark theme (set on <html> by the account menu) — Google Material 3 Dark */
:root[data-theme="dark"]{
  color-scheme:dark;
  --ground:#131314; --surface:#1e1f20; --surface-2:#282a2c; --nav:#1b1b1d;
  --nav-2:#232426; --nav-hover:#282a2c; --nav-active:#004a77; --nav-active-ink:#c2e7ff; --nav-line:#2d2e30;
  --ink:#e3e3e3; --ink-2:#c4c7c5; --ink-3:#8e918f; --ink-4:#747775;
  --line:#3c4043; --line-2:#5f6368; --line-soft:#2d2e30; --line-hover:#8ab4f8;
  --accent:#8ab4f8; --accent-hover:#aecbfa; --accent-ink:#c2e7ff; --accent-soft:#1a2d47;
  --accent-line:#2f5484; --accent-hi:#223b5c;
  --sel:#1a2d47; --sel-ink:#c2e7ff; --sel-line:#2f5484;
  --row-alt:#212224; --row-unit:#282a2c;
  --warm:#8ab4f8; --warm-soft:#1a2d47; --warm-line:#2f5484;
  --plum:#c58af9; --plum-soft:#2c1f3d;
  --ok:#81c995; --ok-ink:#a8dab5; --ok-soft:#132a1c; --ok-line:#245235; --ok-hi:#1a3a26;
  --warn:#fdd663; --warn-ink:#fde293; --warn-soft:#2d2310; --warn-line:#594218;
  --bad:#f28b82; --bad-ink:#f6aea9; --bad-soft:#321618; --bad-line:#61282c;
  --tier-b:#8ab4f8; --tier-b-soft:#1a2d47;
  --shadow:0 1px 2px rgba(0,0,0,.4),0 12px 32px rgba(0,0,0,.45);
  --shadow-card:0 1px 2px rgba(0,0,0,.28);
  --shadow-hover:0 2px 10px rgba(0,0,0,.36);
  --ring:0 0 0 3px rgba(138,180,248,.22);
  --fill-hover:rgba(255,255,255,.06);
  --fill-active:rgba(255,255,255,.10);
  --glass:rgba(30,31,32,.90);
  --scroll-thumb:rgba(255,255,255,.22);
}
/* OS dark mode, unless the user explicitly chose light in the account menu. */
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    color-scheme:dark;
    --ground:#131314; --surface:#1e1f20; --surface-2:#282a2c; --nav:#1b1b1d;
    --nav-2:#232426; --nav-hover:#282a2c; --nav-active:#004a77; --nav-active-ink:#c2e7ff; --nav-line:#2d2e30;
    --ink:#e3e3e3; --ink-2:#c4c7c5; --ink-3:#8e918f; --ink-4:#747775;
    --line:#3c4043; --line-2:#5f6368; --line-soft:#2d2e30; --line-hover:#8ab4f8;
    --accent:#8ab4f8; --accent-hover:#aecbfa; --accent-ink:#c2e7ff; --accent-soft:#1a2d47;
    --accent-line:#2f5484; --accent-hi:#223b5c;
    --sel:#1a2d47; --sel-ink:#c2e7ff; --sel-line:#2f5484;
    --row-alt:#212224; --row-unit:#282a2c;
    --warm:#8ab4f8; --warm-soft:#1a2d47; --warm-line:#2f5484;
    --plum:#c58af9; --plum-soft:#2c1f3d;
    --ok:#81c995; --ok-ink:#a8dab5; --ok-soft:#132a1c; --ok-line:#245235; --ok-hi:#1a3a26;
    --warn:#fdd663; --warn-ink:#fde293; --warn-soft:#2d2310; --warn-line:#594218;
    --bad:#f28b82; --bad-ink:#f6aea9; --bad-soft:#321618; --bad-line:#61282c;
    --tier-b:#8ab4f8; --tier-b-soft:#1a2d47;
    --shadow:0 1px 2px rgba(0,0,0,.4),0 12px 32px rgba(0,0,0,.45);
    --shadow-card:0 1px 2px rgba(0,0,0,.28);
    --shadow-hover:0 2px 10px rgba(0,0,0,.36);
    --ring:0 0 0 3px rgba(138,180,248,.22);
    --fill-hover:rgba(255,255,255,.06);
    --fill-active:rgba(255,255,255,.10);
    --glass:rgba(30,31,32,.90);
    --scroll-thumb:rgba(255,255,255,.22);
  }
}
*{box-sizing:border-box}
html,body{height:100%}
body{
  margin:0; background:var(--ground); color:var(--ink);
  font:14px/1.65 var(--font-ui);
  -webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale;
  text-rendering:optimizeLegibility;
  display:grid;grid-template-columns:248px 1fr;height:100vh;overflow:hidden;
}
button,input,select,textarea{font:inherit;color:inherit}
button{cursor:pointer}
.num{font-variant-numeric:tabular-nums;font-feature-settings:"tnum" 1}

/* ---------------- 顶栏 ---------------- */
.top{
  flex:none;height:52px;display:flex;align-items:center;gap:10px;padding:0 16px;
  background:var(--surface);border-bottom:1px solid var(--line);
}
.brand{font-size:calc(15px * var(--ui-fs, 1));font-weight:600;letter-spacing:.02em;margin-right:4px;flex:none;white-space:nowrap}
.brand i{
  display:inline-block;width:8px;height:8px;border-radius:2px;background:var(--accent);
  margin-right:7px;vertical-align:1px;
}
.search{
  width:300px;height:32px;padding:0 10px;border:1px solid var(--line-2);border-radius:var(--r-s);
  background:var(--ground);outline:none;flex:none;
}
.search:focus{border-color:var(--accent);background:var(--surface);box-shadow:0 0 0 3px var(--accent-soft)}
.sel{
  height:32px;padding:0 8px;border:1px solid var(--line-2);border-radius:var(--r-s);
  background:var(--surface);color:var(--ink-2);flex:none;
}
/* 勾选式多选下拉：外观与普通 .sel 一致，点开是带复选框的浮层 */
.msel{position:relative;flex:none}
.msel > .msbtn{cursor:pointer;text-align:left;min-width:0;max-width:210px;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font:inherit;
  font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2)}
.msel > .msbtn.active{color:var(--accent-ink);border-color:var(--accent-line);
  background:var(--accent-soft)}
.msel .msPanel{display:none;position:absolute;top:36px;left:0;z-index:45;min-width:190px;
  max-height:280px;overflow-y:auto;background:var(--surface);border:1px solid var(--line-2);
  border-radius:var(--r);box-shadow:0 8px 22px rgba(24,28,32,.12);padding:4px}
.msel.open .msPanel{display:block}
.msItem{display:flex;align-items:center;gap:7px;padding:6px 8px;border-radius:4px;
  font-size:calc(13px * var(--ui-fs, 1));color:var(--ink);cursor:pointer}
.msItem:hover{background:var(--accent-soft)}
.msItem input{width:14px;height:14px;accent-color:var(--accent);cursor:pointer}
.msFoot{border-top:1px solid var(--line);margin-top:4px;padding-top:5px;
  display:flex;justify-content:flex-end}
.sel:focus{outline:none;border-color:var(--accent)}
.count{margin-left:auto;color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1));flex:none;white-space:nowrap}
.count b{color:var(--ink);font-size:calc(15px * var(--ui-fs, 1));font-weight:600}

/* ---------------- 两栏 ---------------- */
/* ---------------- 第二行：动作 + 频道 ---------------- */
.top2{
  flex:none;min-height:44px;display:flex;align-items:center;gap:6px;padding:5px 12px;
  background:var(--surface);border-bottom:1px solid var(--line);
  /* 业务方 2026-10-27：**必须一行**，不许换行到第二排。
     之前是 flex-wrap:wrap，1150px 窗口下确实不会溢出，代价是最后几个按钮
     （"批量按模型重跑""分析待分析的人"）掉到第二行，整条工具栏变两行高。
     现在改成 nowrap + 紧凑尺寸（见下面的 .top2 .btn-lg），1920 窗口下
     整条约 1420px、可用 1724px，一行放得下还剩 300px。
     再窄的窗口才退化为横向滚动——仍然是一行，只是可以左右拖。 */
  flex-wrap:nowrap;overflow-x:auto;overflow-y:hidden;
  scrollbar-width:thin;
}
/* 这一条栏里的按钮比别处**小一档**：btn-lg 的 9px/18px 是给详情页那种
   稀疏布局定的，13 个按钮并排时每个省 10px 就是 130px。
   语义色（蓝=收进来 / 绿=发出去）和字重一概不动，只收紧内边距与字号。 */
.top2 .btn-lg{padding:7px 10px;font-size:calc(13px * var(--ui-fs, 1));letter-spacing:-.01em}
/* 计数型按钮（归档勾选（0）/ 对比档案（0/10））的数字用等宽：
   数字变化时按钮宽度不跳，右边的按钮不会跟着左右滑。 */
.top2 .btn{font-variant-numeric:tabular-nums}
.top2::-webkit-scrollbar{height:6px}
.top2::-webkit-scrollbar-thumb{background:var(--line-2);border-radius:3px}
/* 岗位管理页自己的那条栏。**不复用 .top2**：那一组"非人才库视图让位"规则
   （`body.v-org .top2{display:none!important}`）会把它一起隐藏掉。*/
.jobbar{
  flex:none;min-height:44px;display:flex;align-items:center;gap:8px;padding:6px 16px;
  background:var(--surface);border-bottom:1px solid var(--line);
}
.vdiv{width:1px;height:18px;background:var(--line-2);margin:0 2px;flex:none}
.allbox{display:inline-flex;align-items:center;gap:5px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);
  cursor:pointer;user-select:none;padding:0 4px;white-space:nowrap;flex:none}
.allbox input{width:14px;height:14px;accent-color:var(--accent);cursor:pointer}
.more{position:relative}
.morePanel{
  position:absolute;top:34px;left:0;z-index:30;display:none;flex-wrap:wrap;
  gap:8px;align-items:center;padding:10px 12px;background:var(--surface);
  border:1px solid var(--line-2);border-radius:var(--r);
  box-shadow:0 8px 22px rgba(24,28,32,.10);max-width:820px;
}
.morePanel.on{display:flex}
/* 「批量维护」是**动作菜单**，不是筛选面板：竖排、每项占满宽度、不换行。
   复用 .morePanel 的浮层外观（边框/阴影/圆角），只覆盖布局。 */
/* ⚠️ 这里必须 position:fixed，不能用 .morePanel 的 absolute。
   父级 `.top2` 为了"工具栏只占一行"设了 `overflow-x:auto;overflow-y:hidden`，
   而 CSS 规定：只要有一个轴不是 visible，另一个轴就会被算成 auto —— 于是浮层
   被工具栏那 44px 的高度整个裁掉，点开「批量维护」只看得到一条边（v3.1.16 修）。
   改成 fixed 后跳出裁切，位置由 `placeBatchPanel()` 按按钮的实时坐标算。 */
#batchPanel,#batchOpsPanel{flex-direction:column;flex-wrap:nowrap;gap:2px;padding:5px;min-width:170px;
  max-width:none;position:fixed;top:0;left:0}
#batchPanel .btn,#batchOpsPanel .btn{width:100%;text-align:left;border-color:transparent;background:transparent;
  padding:8px 10px;font-size:calc(13.5px * var(--ui-fs, 1))}
#batchPanel .btn:hover,#batchOpsPanel .btn:hover{background:var(--accent-soft);border-color:transparent;
  color:var(--accent-ink)}
/* 面板里所有筛选框**同宽同字号**（业务方 2026-10-21：四楞八样的宽度和字号看着乱）。
   `.sel` 原来由文字长度决定宽度，勾选式下拉又自带 min/max-width —— 统一成一把尺子。 */
.morePanel .sel,.morePanel .msel > .msbtn{
  width:172px;min-width:172px;max-width:172px;box-sizing:border-box;flex:none;
  font-size:calc(14px * var(--ui-fs, 1));line-height:1.2}
.morePanel .lbl{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3)}
/* 投递时间：开始/结束两个日期框（业务方 2026-11-02 要求具体到天）。
   单独占一行，避免和 172px 的下拉挤在一起；宽度够显示完整 yyyy-mm-dd。 */
.morePanel .dateRange{flex:0 0 100%;display:flex;align-items:center;gap:8px;height:32px}
.morePanel .dateRange .lbl{white-space:nowrap}
.morePanel .dateRange input{
  width:150px;height:32px;padding:0 8px;border:1px solid var(--line-2);
  border-radius:var(--r-s);background:var(--surface);color:var(--ink-2);
  font:inherit;font-size:calc(14px * var(--ui-fs, 1));box-sizing:border-box}
.morePanel .dateRange input:focus{outline:none;border-color:var(--accent)}
.morePanel .dateRange .dash{color:var(--ink-3);user-select:none}
/* 「清空筛选」单独占一行、靠右、用警示色（它是"推翻所有条件"的动作，
   混在一排下拉里既容易误点、也看不出来是按钮） */
.morePanel .clearRow{flex-basis:100%;display:flex;justify-content:flex-end;margin-top:4px;
  padding-top:8px;border-top:1px solid var(--line)}
.morePanel .clearRow .btn{color:var(--bad);border-color:var(--bad-line);
  background:var(--bad-soft);font-weight:600}
.morePanel .clearRow .btn:hover{background:var(--bad);color:#fff;border-color:var(--bad)}
.tabbar{flex:none;display:flex;align-items:center;min-height:38px;padding:4px 16px;
  background:var(--surface);border-bottom:1px solid var(--line)}
.tabs{display:flex;gap:2px;flex-wrap:wrap}
.tabs button{flex:none;white-space:nowrap}
.tabs button{
  border:1px solid transparent;background:transparent;color:var(--ink-2);
  padding:4px 10px;border-radius:14px;font-size:calc(13px * var(--ui-fs, 1));
}
.tabs button:hover{background:var(--ground)}
.tabs button.on{
  background:var(--accent-soft);border-color:var(--accent-line);
  color:var(--accent-ink);font-weight:600;
}
/* ---------------- 左侧栏（模块切换） ----------------
   2026-11-02 重做：图标 + 单行账号。
   设计要求（业务方原话）："像 workbuddy 那样一行就可以"、"不要emoji、用图标"、
   "克制、克制、再克制" —— 所以这里只做三件事：
     · 每项 = 17px 线性图标 + 文字，行高 34px，间距统一 2px；
     · 分组标题 11px、字距 .08em，只做"分区提示"，不抢视线；
     · 账号压成一行（头像 22 + 名字 + 角色），点击出菜单。 */
.side{background:var(--nav);border-right:1px solid var(--line);
  padding:14px 8px 10px;overflow-y:auto;display:flex;flex-direction:column}
/* 品牌区 = 应用图标 + 产品名。图标用内联 data URI：
   这个页面是**单文件内联**的（JS/CSS 全在 HTML 里，见 render_page_v2），
   再挂一个 /logo.png 请求只会多一次往返，还会在服务刚起时闪一下空图。
   base64 是 icon_tray.png 缩到 96px 的版本，四角已透明，浅色侧栏上不露白边。 */
.sbrand{display:flex;align-items:center;gap:9px;font-size:calc(14.5px * var(--ui-fs, 1));font-weight:600;
  padding:2px 10px 14px;letter-spacing:.01em;line-height:1.25}
.sbrand img{width:26px;height:26px;flex:none;display:block;
  border-radius:7px;box-shadow:0 1px 2px rgba(24,28,32,.14)}
.sbrand span{display:flex;flex-direction:column;min-width:0}
.sbrand b{font-weight:650;color:var(--ink);white-space:nowrap}
.sbrand small{font-size:calc(11.5px * var(--ui-fs, 1));font-weight:400;color:var(--ink-3);
  white-space:nowrap;letter-spacing:.02em;margin-top:1px}
.sgroup{font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-3);padding:14px 10px 6px;
  letter-spacing:.08em;font-weight:500}
.side button{
  display:flex;align-items:center;gap:10px;width:100%;text-align:left;
  border:0;background:transparent;color:var(--ink-2);
  padding:0 10px;height:34px;border-radius:8px;font-size:calc(14px * var(--ui-fs, 1));
  margin-bottom:2px;line-height:1;cursor:pointer;
}
.side button .ico{width:17px;height:17px;flex:none;stroke:currentColor;fill:none;
  stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;opacity:.66}
.side button:hover{background:var(--ground)}
.side button:hover .ico{opacity:.9}
.side button.on{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}
.side button.on .ico{opacity:1;stroke-width:1.8}
.multi{display:inline-flex;flex-wrap:wrap;align-items:center;gap:5px;flex:1;min-width:230px}
.mchip{display:inline-flex;align-items:center;gap:4px;background:var(--accent-soft);
  border:1px solid var(--accent-line);color:var(--accent-ink);border-radius:4px;
  padding:2px 5px 2px 8px;font-size:calc(13px * var(--ui-fs, 1))}
.mchip b{cursor:pointer;font-weight:700;color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1))}
.tochip b{cursor:pointer;font-weight:700;color:var(--accent-ink);font-size:calc(14px * var(--ui-fs, 1));
  margin-left:6px;opacity:.7}
.tochip b:hover{opacity:1;color:var(--bad)}
.mchip b:hover{color:var(--bad)}
#madd_ivunit{flex:1;min-width:150px;height:30px;padding:0 8px;border:1px solid var(--line-2);
  border-radius:var(--r-s);background:var(--surface);font:inherit;outline:none}
#madd_ivunit:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.chatwrap{display:flex;flex-direction:column;min-height:0;height:100%}
.chatlog{flex:1;min-height:0;overflow-y:auto;padding:18px 24px}
/* 消息气泡：**按内容宽度自适应**，不撑满也不贴边；整列限宽 880px。
   超宽屏上把气泡拉到 1100px，一句话占一整屏 —— 很难读。 */
.chatlog > *{max-width:880px}
.msg{display:inline-block;max-width:100%;margin:0 0 12px;padding:9px 13px;border-radius:8px;
  font-size:calc(15px * var(--ui-fs, 1));line-height:1.7;vertical-align:top}
.msg.user{background:var(--accent-soft);color:var(--ink);border:1px solid var(--accent-line)}
.msg.assistant{background:var(--surface);border:1px solid var(--line);display:block}
.msg h3,.msg h4{margin:8px 0 6px;font-size:calc(15px * var(--ui-fs, 1))}
.msg blockquote{margin:6px 0;padding:4px 10px;border-left:2px solid var(--line-2);color:var(--ink-2)}
.msg code{background:var(--surface-2);padding:1px 5px;border-radius:4px;font-size:calc(13px * var(--ui-fs, 1))}
.msg ul{margin:6px 0;padding-left:20px}
.msg ol{margin:6px 0;padding-left:20px}
.msg pre{background:var(--surface-2);padding:9px 11px;border-radius:6px;overflow:auto;
  margin:8px 0;font-size:calc(13px * var(--ui-fs, 1));line-height:1.55}
.msg pre code{background:none;padding:0}
/* 管道表格：模型做"全员对比"时几乎一定输出表格，没有它整块以原始 `|` 文本怼在页面上 */
.mdtable-wrap{margin:8px 0;overflow-x:auto}
.mdtable-bar{display:flex;gap:6px;justify-content:flex-end;margin-bottom:4px}
.mdt-btn{border:1px solid var(--line);background:var(--surface);color:var(--ink-3);
  border-radius:5px;padding:2px 8px;font-size:calc(11.5px * var(--ui-fs, 1));cursor:pointer}
.mdt-btn:hover{color:var(--ink);border-color:var(--line-2);background:var(--surface-2)}
.mdtable{border-collapse:collapse;font-size:calc(13px * var(--ui-fs, 1));min-width:100%}
.mdtable th,.mdtable td{border:1px solid var(--line);padding:5px 9px;text-align:left;
  vertical-align:top}
.mdtable th{background:var(--surface-2);font-weight:600;white-space:nowrap}
.mdtable tbody tr:nth-child(even){background:var(--surface-2)}
/* 助手输入框：**三行起步**，随内容长高，**上限 10 行**，再长就内部向上滚动；
   发送键放在框内右下角（不占外面的位置）。 */
.chatinput{flex:none;padding:12px 24px;border-top:1px solid var(--line);background:var(--surface)}
.ciwrap{position:relative}
.chatinput textarea{
  width:100%;min-height:calc(3 * 1.72em);max-height:calc(10 * 1.72em);
  padding:14px 92px 16px 11px;border:1px solid var(--line-2);
  border-radius:var(--r-s);font:inherit;font-size:calc(15px * var(--ui-fs, 1));resize:none;outline:none;
  overflow-y:hidden;line-height:1.72;
  transition:padding-right .15s ease,border-color .15s ease;
}
.chatinput #detail textarea:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
/* 发送/停止键：业务方 2026-10-21 要求"变大一点"。
   这两个键是高频操作目标，34px 高在 1500px 宽屏上偏小（旁边还有 392px 的右栏），
   放到 40px 并加 min-width，按下去命中率明显更稳。
   ⚠️ 高度变大后，输入框的 padding-bottom / padding-right 必须同步 ——
   否则键会压住最后一行字和右侧的引用标记。 */
#chatSend, #chatStop{
  position:absolute;right:8px;bottom:8px;transition:right .15s ease;
  min-height:40px;padding:0 18px;font-size:calc(15px * var(--ui-fs, 1));font-weight:600;
}
#chatStop{position:absolute;right:8px;bottom:8px;background:var(--bad-soft);
  border-color:var(--bad-line);color:var(--bad);font-weight:600}
/* ⚠️ 「停止」出现时「发送」要**让开** —— 两个都是绝对定位在右下角，
   不让开就会叠在一起（业务方 2026-10-20 17:0x 截图反馈）。 */
#chatSend.busy{right:74px}
#chatStop:hover{background:var(--bad-soft);filter:brightness(.97)}
#chatSend.busy{opacity:.5;pointer-events:none}
.chatside{border-left:1px solid var(--line);background:var(--surface);padding:16px 18px;overflow-y:auto}
.metricpanel{display:flex;flex-direction:column;gap:6px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2)}
.metric-row{display:flex;justify-content:space-between;gap:8px;padding:6px 9px;
  background:var(--surface-2);border-radius:6px}
.metric-k{color:var(--ink-3);flex:none;font-size:calc(12.5px * var(--ui-fs, 1))}
.metric-v{font-variant-numeric:tabular-nums;text-align:right;min-width:0;font-size:calc(13px * var(--ui-fs, 1))}
.ctxpanel{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2)}
.ctxmodel{font-size:calc(14px * var(--ui-fs, 1));color:var(--ink-3);line-height:1.55;margin-bottom:6px;
  word-break:break-word}
.ctxmodel b{color:var(--ink);font-weight:700;font-size:calc(15px * var(--ui-fs, 1))}
.ctxhead{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:5px}
.ctxhead b{font-size:calc(15px * var(--ui-fs, 1));color:var(--ink)}
.ctxhead span{color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1))}
.ctxbar{display:flex;height:8px;border-radius:5px;overflow:hidden;
  background:var(--surface-2);margin:0 0 8px}
.ctxseg{height:100%;min-width:0}
.ctxrow{display:flex;align-items:center;gap:7px;padding:3px 0;font-size:calc(12.5px * var(--ui-fs, 1))}
.ctxdot{width:8px;height:8px;border-radius:2px;flex:none}
.ctxname{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ctxnum{font-variant-numeric:tabular-nums;color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1));flex:none}
.outpanel{display:flex;flex-direction:column;gap:4px;font-size:calc(13px * var(--ui-fs, 1))}
.outitem{display:flex;align-items:center;gap:7px;padding:6px 8px;
  border:1px solid var(--line);border-radius:6px;background:var(--surface-2);
  cursor:pointer;color:var(--ink-2);text-align:left;width:100%;font:inherit;
  font-size:calc(12.5px * var(--ui-fs, 1))}
.outitem:hover{border-color:var(--line-2);color:var(--ink)}
.outicon{width:17px;text-align:center;flex:none;color:var(--accent-ink)}
.outname{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.outtag{font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-3);flex:none}
/* v4.0.17：右侧实时调用轨迹 */
.tracepanel{display:flex;flex-direction:column}
.tp-step{position:relative;padding:0 0 16px 22px}
.tp-step:before{content:"";position:absolute;left:5px;top:14px;bottom:0;width:1px;background:var(--line)}
.tp-step:last-child:before{display:none}
.tp-dot{position:absolute;left:0;top:3px;width:11px;height:11px;border-radius:50%;
  background:var(--accent);border:2px solid var(--surface);box-sizing:content-box}
.tp-dot.m{background:var(--plum)}
.tp-dot.t{background:var(--accent)}
.tp-dot.a{background:var(--ok)}
.tp-title{font-size:calc(13px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.tp-meta{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);margin-top:2px;line-height:1.5;word-break:break-all}
.tp-badge{display:inline-block;margin:4px 6px 0 0;padding:1px 6px;border-radius:4px;
  font-size:calc(10.5px * var(--ui-fs, 1));background:var(--warn-soft);color:var(--warn)}
.tp-badge.disabled{background:var(--bad-soft);color:var(--bad)}
.tp-running .tp-dot{animation:tpPulse 1s infinite}
.trace-empty{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);line-height:1.7;padding:8px 0}
@keyframes tpPulse{0%,100%{opacity:1}50%{opacity:.35}}
.asks{display:flex;flex-direction:column;gap:6px;align-items:flex-start}
.askhead{display:flex;align-items:center;gap:8px}
.askhead .btn{margin-left:auto}
.ask{border:1px solid var(--line-2);background:var(--surface);border-radius:14px;
  padding:4px 11px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);text-align:left}
.ask:hover{border-color:var(--accent);color:var(--accent-ink);background:var(--accent-soft)}
.src-line{margin-top:6px;font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);line-height:1.6}
.msg-actions{margin-top:6px;display:flex;gap:6px}
.tracebox{margin-top:8px;font-size:calc(13px * var(--ui-fs, 1))}
.tracebox summary{cursor:pointer;color:var(--ink-3)}
.trace{margin-top:4px;padding:6px 9px;background:var(--surface-2);border-radius:5px;
  color:var(--ink-2);line-height:1.7}
/* 思考过程：生成中展开显示，答复落地后自动收成一个可点开的折叠块 */
.thinkbox{margin:0 0 10px;border:1px solid var(--line);border-radius:8px;
  background:var(--surface-2);overflow:hidden}
.thinkbox>summary{display:flex;align-items:center;gap:7px;padding:6px 10px;
  cursor:pointer;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);user-select:none;list-style:none}
.thinkbox>summary::-webkit-details-marker{display:none}
.thinkbox>summary::before{content:'▸';font-size:calc(10px * var(--ui-fs, 1));transition:transform .15s}
.thinkbox[open]>summary::before{transform:rotate(90deg)}
.thinkbox .think-meta{margin-left:auto;font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3)}
.think-body{padding:0 11px 9px;font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.72;color:var(--ink-2);
  word-break:break-word;max-height:150px;overflow:auto}
.think-live{margin:0 0 8px;padding:8px 10px;border:1px dashed var(--accent-line);
  border-radius:8px;background:var(--accent-soft)}
.think-live-h{font-size:calc(12px * var(--ui-fs, 1));color:var(--accent-ink);margin-bottom:4px}
/* 流式阶段先按纯文本追加（逐字可见），完成后再用 mdLite 渲染成排版 */
.think-live .think-body{white-space:pre-wrap}
.stream-answer{min-height:8px}
/* 长任务进度卡：导入/收取每处理一份都更新，刷新或切回会话后也能接回 */
.taskprog{margin:0 0 10px;padding:10px 12px;border:1px solid var(--line);
  border-radius:10px;background:var(--surface-2)}
.taskprog[data-state="done"]{background:var(--accent-soft);border-color:var(--accent-line)}
.taskprog[data-state="error"]{background:var(--bad-soft);border-color:var(--bad-line)}
.taskprog-h{display:flex;align-items:center;gap:8px;
  font-size:calc(13px * var(--ui-fs, 1));color:var(--ink)}
.taskprog-title{font-weight:600;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.taskprog-count{margin-left:auto;flex:none;color:var(--ink-3);
  font-variant-numeric:tabular-nums}
.taskprog-bar{height:6px;margin:8px 0 7px;border-radius:99px;background:var(--line);
  overflow:hidden}
.taskprog-bar>i{display:block;height:100%;width:0;border-radius:99px;
  background:var(--accent);transition:width .25s ease}
.taskprog[data-state="done"] .taskprog-bar>i{background:var(--ok)}
.taskprog[data-state="error"] .taskprog-bar>i{background:var(--bad)}
.taskprog-bar.indet>i{width:35%;animation:taskprogMove 1.15s ease-in-out infinite}
@keyframes taskprogMove{0%{transform:translateX(-110%)}100%{transform:translateX(320%)}}
.taskprog-msg{font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.55;color:var(--ink-2);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.taskprog-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.taskprog-chip{font-size:calc(11.5px * var(--ui-fs, 1));line-height:1.7;padding:0 7px;
  border-radius:99px;background:var(--surface);border:1px solid var(--line);
  color:var(--ink-3);font-variant-numeric:tabular-nums}
.taskprog-chip.ok{color:var(--ok);border-color:var(--ok-line);background:var(--ok-soft)}
.taskprog-chip.bad{color:var(--bad);border-color:var(--bad-line);background:var(--bad-soft)}
.taskprog-chip.warn{color:var(--warn);border-color:var(--warn-line);background:var(--warn-soft)}
.taskprog-files{list-style:none;margin:7px 0 0;padding:0;max-height:150px;overflow:auto}
.taskprog-file{display:flex;align-items:baseline;gap:8px;padding:2px 0;
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2)}
.taskprog-file .fn{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.taskprog-file .st{margin-left:auto;flex:none;font-size:calc(11.5px * var(--ui-fs, 1));
  color:var(--ink-3)}
.taskprog-file .st.ok{color:var(--ok)}
.taskprog-file .st.bad{color:var(--bad)}
.taskprog-file .st.warn{color:var(--warn)}
/* Mermaid 图表：饼图 / 折线图 / 柱状图，直接内联 SVG，不依赖外部库 */
.mchart{margin:10px 0;padding:8px;border:1px solid var(--line);border-radius:8px;
  background:var(--surface);overflow-x:auto}
.mchart-bar{display:flex;justify-content:flex-end;margin-bottom:2px}
.mchart svg{display:block;width:100%;height:auto;max-width:620px;margin:0 auto}
.dcard{margin-top:9px;padding:10px 12px;border:1px solid var(--accent-line);
  border-radius:var(--r-s);background:var(--accent-soft)}
.dcard.prop{border-color:var(--warn-line);background:var(--warn-soft)}
.dcard-t{font-weight:600;font-size:calc(14px * var(--ui-fs, 1));margin-bottom:4px}
.dcard-b{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);line-height:1.6}
.dcard-a{margin-top:8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
/* 行内勾选框（来源文件逐文件选择用） */
.ck2{display:inline-flex;align-items:center;gap:5px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);cursor:pointer}
.ck2 input{width:14px;height:14px;accent-color:var(--accent);cursor:pointer}
/* 提案卡里的一条：标题 + 风险标 + 两个决定按钮，每条独立可点 */
.proprow{padding:7px 0;border-top:1px dashed var(--warn-line)}
.proprow:first-of-type{border-top:0;padding-top:2px}
.proprow-t{font-size:calc(13px * var(--ui-fs, 1));line-height:1.6;color:var(--ink)}
/* 提案里的候选人姓名：点开右侧档案。做成明确的下划线链接，别让人猜可不可点 */
.plink{color:var(--accent-ink);text-decoration:none;border-bottom:1px dashed var(--accent-line);
  cursor:pointer}
.plink:hover{color:var(--accent);border-bottom-style:solid}
.proprow-a{margin-top:6px;display:flex;gap:6px;align-items:center}
/* 提案的前后值：让 HR 在卡片上核对完再点，不用跳档案盲签 */
.proprow-c{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);margin-top:4px;line-height:1.55}
.proprow-c b{color:var(--ink-3);font-weight:500;margin:0 2px}
.proprow-st{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3)}
.proprow-st.approve{color:var(--ok);font-weight:600}
.proprow-st.reject{color:var(--bad);font-weight:600}
.proprow.done{opacity:.62}
/* 点下决定后、接口返回前：两个按钮一起禁用，旁边明确写出“选了哪一个”。 */
.propchoice{font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;white-space:nowrap}
.propchoice.approve{color:var(--ok)}
.propchoice.reject{color:var(--bad)}
.btn.chosen{box-shadow:0 0 0 2px var(--accent-soft),0 0 0 3px var(--accent-line)}
/* 同类型提案超过 3 条时折叠成一组，避免一屏几十条。 */
.propgroup{margin:6px 0;border-top:1px dashed var(--warn-line);padding-top:6px}
.propgroup > summary{cursor:pointer;list-style:none;font-size:calc(13px * var(--ui-fs, 1));font-weight:600;
  color:var(--ink);display:flex;align-items:center;gap:6px}
.propgroup > summary::-webkit-details-marker{display:none}
.propgroup > summary::before{content:'▸';color:var(--ink-3);font-size:calc(12px * var(--ui-fs, 1))}
.propgroup[open] > summary::before{content:'▾'}
.propgroup-hint{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);font-weight:400;margin-left:auto}
.stg{font-size:calc(12px * var(--ui-fs, 1));line-height:1;padding:2px 7px;border-radius:4px;margin-left:7px;
  font-weight:600;white-space:nowrap;display:inline-block;vertical-align:1px}
.ochip{font-size:calc(13px * var(--ui-fs, 1));line-height:1;padding:3px 9px;border-radius:5px;margin-left:6px;
  font-weight:700;white-space:nowrap;display:inline-block;vertical-align:1px;
  border:1px solid transparent}
.ochip.g{color:var(--ok);background:var(--ok-soft);border:1px solid var(--ok-line)}
.ochip.r{color:var(--bad);background:var(--bad-soft);border-color:var(--bad-line);
  box-shadow:0 0 0 1px var(--bad-line)}
.jchip{display:inline-block;font-size:calc(12px * var(--ui-fs, 1));padding:1px 7px;border-radius:4px;
  background:var(--surface-2);color:var(--ink-2);border:1px solid var(--line)}
.jchip.sug{background:var(--warn-soft);color:var(--warn);border-color:var(--warn-line)}
.jchip.none{color:var(--ink-3);background:transparent}
.ppager{display:flex;align-items:center;gap:6px;margin-top:4px;font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.ppager .pg{border:1px solid var(--line-2);background:var(--surface);border-radius:4px;
  width:22px;height:20px;line-height:1;color:var(--ink-2);padding:0}
.ppager .pg:hover:not(:disabled){border-color:var(--accent);color:var(--accent-ink)}
.ppager .pg:disabled{opacity:.4;cursor:default}
/* 配置项：现值只读 + 「改」按钮；编辑区独占一行 */
/* 外观设置的分段选择器（主题 / 字体大小）：浅灰轨道 + 选中项白底 */
.seg{display:inline-flex;align-items:center;gap:2px;padding:3px;
  border-radius:12px;background:var(--surface-2);border:1px solid var(--line)}
.seg button{display:inline-flex;align-items:center;justify-content:center;
  min-width:40px;height:32px;padding:0 10px;border:0;border-radius:9px;
  background:transparent;color:var(--ink-2);font:inherit;font-size:calc(13.5px * var(--ui-fs, 1));
  cursor:pointer;transition:background .15s,color .15s,box-shadow .15s}
.seg button:hover{color:var(--ink)}
.seg button.on{background:var(--surface);color:var(--ink);
  box-shadow:0 1px 3px rgba(0,0,0,.12)}
.seg button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
@media (prefers-reduced-motion: reduce){.seg button{transition:none}}
.cfgsec h3{display:flex;align-items:center;gap:8px}
/* 必填标记：黑色星号，跟在字段名后（替代红色“必填”文字） */
.req{margin-left:2px;font-size:14px;font-weight:700;color:var(--ink);
  line-height:1;vertical-align:1px;letter-spacing:0}
.cfgsec h3 .cfgacts{margin-left:auto;display:flex;gap:6px}
.cfgsec .ced{display:none}
/* 院校学科强项：这里是常驻可编辑的档位下拉，不走"先点修改"那套显隐规则 */
#settingsSchoolSubjects .ced{display:block}
.subjmeta{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);margin:2px 0 6px}
/* 2026-11-23：设置不再有「修改」这一步——输入框常驻，改完直接点「保存」覆盖。
   因此 `.editing` 在渲染时就固定加上；现值文本只在有输入框的行里隐藏。 */
.cfgsec.editing .crow:has(.ced) .cur{display:none}
.cfgsec.editing .ced{display:block}
.cfgsec.editing .ck.sw > .ced{display:block;position:absolute}
/* 面试字典（2026-11-02 重做）：只读态只显示条目本身，编辑态才出现"添加"框和批量文本框。
   原来两行都在：上面一行"面试单位（还没有条目）[输入后回车添加]"，下面一行
   "面试单位 未设置" —— 同一个标题出现两次，用户不知道该用哪个。 */
/* 字典的批量文本框只作为保存载荷，**始终不显示**：
   界面上用「条目 + 输入框」维护，避免同一组值出现两套编辑器。 */
.dict-bulk{display:none}
.dict-add{display:none}
.cfgsec.editing .dict-add{display:block}
/* 面试字典：条目一行、添加框单独一行，所有输入框与标签对齐 */
.dict-row{padding:12px 0;border-top:1px dashed var(--line);align-items:flex-start}
.dict-row > label{padding-top:8px;color:var(--ink-2)}
.dictrow{display:flex;flex-direction:column;gap:9px;flex:1;min-width:0}
.dictchips{display:flex;flex-wrap:wrap;gap:6px;min-height:24px;align-items:center}
.dictrow .dict-add{width:100%;height:36px}
.vsel{height:32px;padding:0 8px;border:1px solid var(--line-2);border-radius:var(--r-s);
  background:var(--surface);font:inherit;outline:none;cursor:pointer;min-width:110px}
.vsel:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.stagesel{height:32px;padding:0 8px;border:1px solid var(--line-2);border-radius:var(--r-s);
  background:var(--surface);font:inherit;outline:none;cursor:pointer}
.stagesel:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.cval{display:flex;align-items:center;gap:9px;flex:1;min-width:0}
.cval .ced{flex:1;min-width:0;height:34px;padding:0 10px;border:1px solid var(--line-2);
  border-radius:var(--r-s);background:var(--surface);font:inherit;outline:none}
.cval .ced[type=checkbox]{width:15px;height:15px;accent-color:var(--accent)}
.cval textarea.ced{height:auto;padding:8px 10px;line-height:1.6;resize:vertical}
.cval .ced:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.cval .cur{font-size:calc(14px * var(--ui-fs, 1));color:var(--ink);word-break:break-all;white-space:pre-wrap;
  font-family:inherit;line-height:1.55}
.cval .cur.none{color:var(--ink-3)}
.btn.sm{height:26px;padding:0 10px;font-size:calc(13px * var(--ui-fs, 1))}
.cedit{background:var(--surface-2);border-radius:var(--r-s);padding:8px 10px;margin-bottom:4px}
.cinput{display:flex;align-items:flex-start;gap:8px;flex:1;min-width:0;flex-wrap:wrap}
.cinput input,.cinput select,.cinput textarea{
  flex:1;min-width:180px;height:34px;padding:0 10px;border:1px solid var(--line-2);
  border-radius:var(--r-s);background:var(--surface);font:inherit;outline:none}
.cinput textarea{height:auto;padding:8px 10px;line-height:1.6;resize:vertical}
.cinput input:focus,.cinput select:focus,.cinput textarea:focus{
  border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.crow{display:flex;align-items:flex-start;gap:10px;margin:6px 0}
.crow > label{width:86px;flex:none;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3);padding-top:7px}
.crow input,.crow select,.crow textarea{
  flex:1;min-width:0;height:34px;padding:0 10px;border:1px solid var(--line-2);
  border-radius:var(--r-s);background:var(--surface);font:inherit;outline:none}
.crow textarea{height:auto;padding:8px 10px;line-height:1.6;resize:vertical}
.crow input:focus,.crow select:focus,.crow textarea:focus{
  border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.ck{display:inline-flex;align-items:center;gap:6px;font-size:calc(14px * var(--ui-fs, 1));padding-top:7px}
.ck input{width:15px;height:15px;accent-color:var(--accent)}
/* 设置里的布尔项统一用拨动开关（2026-11-23）：
   原生 checkbox 隐藏，轨道 + 圆点自己画；点击轨道/圆点都能切换，Tab + 空格也可用。 */
.ck.sw{padding-top:0;gap:0;position:relative;vertical-align:middle}
.ck.sw > input{position:absolute;width:1px;height:1px;margin:0;padding:0;
  opacity:0;pointer-events:none}
.ck.sw > .sw-track{display:inline-block;position:relative;flex:none;
  width:44px;height:26px;border-radius:999px;background:var(--line-2);
  border:1px solid transparent;cursor:pointer;
  transition:background .18s ease,border-color .18s ease}
.ck.sw > .sw-track::after{content:'';position:absolute;top:2px;left:2px;
  width:20px;height:20px;border-radius:50%;background:#fff;
  box-shadow:0 1px 3px rgba(0,0,0,.28);
  transition:transform .18s ease}
.ck.sw > input:checked + .sw-track{background:var(--accent)}
.ck.sw > input:checked + .sw-track::after{transform:translateX(18px)}
.ck.sw > input:focus-visible + .sw-track{box-shadow:0 0 0 3px var(--accent-soft)}
.ck.sw > input:disabled + .sw-track{opacity:.45;cursor:default}
@media (prefers-reduced-motion: reduce){
  .ck.sw > .sw-track,.ck.sw > .sw-track::after{transition:none}
}
.archbar{flex:none;height:44px;align-items:center;gap:8px;padding:0 16px;
  background:var(--surface);border-bottom:1px solid var(--line);flex-wrap:wrap}
.propbox{display:none;max-height:320px;overflow-y:auto;padding:10px 16px;
  background:var(--surface);border-bottom:1px solid var(--line)}
.propbox.on{display:block}
.prow{display:flex;align-items:center;gap:10px;padding:7px 0;border-bottom:1px solid var(--line);
  font-size:calc(14px * var(--ui-fs, 1))}
.prow:last-child{border-bottom:0}
.prow.done{opacity:.45}
.ptext{flex:1;min-width:0}
.prisk{font-size:calc(12px * var(--ui-fs, 1));padding:1px 6px;border-radius:4px;white-space:nowrap;
  background:var(--surface-2);color:var(--ink-3)}
.prisk.中{background:var(--warn-soft);color:var(--warn)}
.prisk.高{background:var(--bad-soft);color:var(--bad)}
.pacts{display:flex;gap:6px;flex:none}
#btnProp.on{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink)}
.taskbar{display:flex;align-items:center;gap:12px;padding:8px 16px;background:var(--warn-soft);
  border-bottom:1px solid var(--warn-line);font-size:calc(13px * var(--ui-fs, 1));color:var(--ink)}
.progtrack{height:10px;background:var(--surface-2);border-radius:6px;overflow:hidden;margin:12px 0 8px}
.progfill{height:100%;background:var(--accent);border-radius:6px;transition:width .3s ease}
.progmeta{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);line-height:1.6}
/* 提示条：**浅绿底**（原版 ok-soft 口径）——原来用灰字太淡，看不出是"成功"还是"没跑" */
.msgline{display:inline-block;margin-left:8px;padding:3px 10px;border-radius:5px;
  background:var(--ok-soft);border:1px solid var(--ok-line);color:var(--ok);font-size:calc(13px * var(--ui-fs, 1))}
.msgline.bad{background:var(--bad-soft);border-color:var(--bad-line);color:var(--bad)}
.msgline.busy{background:var(--surface-2);border-color:var(--line);color:var(--ink-3)}
.pvbox{border:1px solid var(--line);border-radius:var(--r-s);background:var(--surface-2);
  padding:6px 10px;max-width:520px}
.pvhead{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3);margin-bottom:4px}
.pvrow{display:flex;align-items:baseline;gap:8px;padding:2px 0;font-size:calc(13px * var(--ui-fs, 1));line-height:1.5}
.pvsub{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--ink)}
.pvmeta{flex:none;max-width:210px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  color:var(--ink-3);font-size:calc(12px * var(--ui-fs, 1))}
/* ---------------- 图表（纯 CSS/SVG，不引图表库） ---------------- */
.tier-donut{display:flex;align-items:center;gap:14px;flex:none}
.tier-donut svg .td-seg{cursor:pointer;transition:stroke-width .12s}
.tier-donut svg .td-seg:hover{stroke-width:18}
.tier-donut svg .td-total{cursor:pointer;transition:fill .12s}
.tier-donut svg .td-total:hover{fill:var(--accent-ink)}
.donutlegend{display:grid;gap:3px}
.lgitem{display:flex;align-items:center;gap:6px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);
  cursor:pointer;padding:1px 4px;border-radius:4px}
.lgitem:hover{background:var(--surface-2)}
.lgitem i{width:8px;height:8px;border-radius:2px;display:inline-block;flex:none}
.lgitem span{flex:1;min-width:0}
.lgitem b{font-weight:600;color:var(--ink)}
.barchart{display:flex;flex-direction:column;gap:7px;max-width:640px}
.brow{display:flex;align-items:center;gap:10px;font-size:calc(13px * var(--ui-fs, 1))}
.blabel{width:126px;flex:none;text-align:right;color:var(--ink-2);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.btrack{flex:1;min-width:0;height:14px;background:var(--surface-2);border-radius:3px;overflow:hidden}
.btrack i{display:block;height:100%;border-radius:3px;transition:width .25s ease}
.bnum{width:44px;flex:none;text-align:right;color:var(--ink);font-weight:600}
/* 环 + 图例一行，提示另起一行（挤在一行会与图例叠字） */
.anaring{display:block}
.anaringtip{color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1));line-height:1.7;margin-top:10px}
.anagrp{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:6px 0}
/* 条件选项排成网格：每行放几个由宽度决定，不再由"这一行字有多长"决定 */
.anackgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(94px,1fr));
  gap:5px 10px;flex:1;min-width:0;align-items:center}
.anagname{width:78px;flex:none;color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1))}
.anack{display:inline-flex;align-items:center;gap:4px;font-size:calc(13px * var(--ui-fs, 1));cursor:pointer;
  padding:2px 8px;border:1px solid var(--line-2);border-radius:12px;background:var(--surface)}
.anack input{width:13px;height:13px;accent-color:var(--accent);margin:0}
.anack:hover{border-color:var(--accent-line)}
.anares{margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}
.anacount{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);margin-bottom:8px}
.anacount b{font-size:calc(18px * var(--ui-fs, 1));color:var(--ink);margin-right:2px}
.anadim{display:flex;gap:4px;flex-wrap:wrap;margin-bottom:10px}
.dimbtn{border:1px solid var(--line-2);background:var(--surface);border-radius:12px;
  padding:2px 10px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2)}
.dimbtn.on{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);font-weight:600}
/* 概览第一行：环 + 库存并排 */
.ovrow{display:grid;grid-template-columns:minmax(300px,.9fr) minmax(400px,1.1fr);
  gap:22px;align-items:stretch}
.ovcol{min-width:0;background:var(--surface);border:1px solid var(--line);
  border-radius:8px;padding:14px 16px;display:flex;flex-direction:column}
.ovcol > h3{margin:0 0 12px;padding-bottom:8px;border-bottom:1px solid var(--line);
  font-size:calc(15px * var(--ui-fs, 1));font-weight:650;color:var(--ink);flex:none}
.ov-todos{flex:1 1 auto;min-height:0}
.ov-progress .anaring{display:flex;justify-content:center}
.ov-progress .anaringtip{text-align:center;max-width:420px;margin:10px auto 0}
/* v4.0.17：投递进度下方补“岗位投递人数”横向柱，填掉原来那块空白 */
.ov-jobs{margin-top:16px;padding-top:14px;border-top:1px solid var(--line)}
.ov-jobs h3{font-size:calc(14px * var(--ui-fs, 1));margin:0 0 4px;color:var(--ink)}
.ov-jobs .ov-jobs-note{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);margin:0 0 10px}
.ovjob-list{max-height:300px;overflow:auto;padding-right:4px}
.ovjob{margin-bottom:10px}
.ovjob-head{display:flex;justify-content:space-between;gap:10px;font-size:calc(12.5px * var(--ui-fs, 1));
  color:var(--ink-2);margin-bottom:5px}
.ovjob-head span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ovjob-head b{font-variant-numeric:tabular-nums;color:var(--ink);flex:none}
.ovjob-track{height:9px;background:var(--surface-2);border-radius:999px;overflow:hidden}
.ovjob-track i{display:block;height:100%;border-radius:999px;min-width:2px;
  background:linear-gradient(90deg,var(--accent),#6f9bff)}
.ovcol .stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.ovgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 26px;
  align-items:start;grid-auto-flow:row dense}
.ovgrid > .sec{min-width:0}
.ovgrid > .ov-span2{grid-column:1/-1}
.ov-analysis{background:var(--surface);border:1px solid var(--line);border-radius:8px;
  padding:14px 16px}
.ana-workbench{display:grid;grid-template-columns:minmax(250px,360px) minmax(0,1fr);
  gap:20px;align-items:start;margin-top:12px}
.ana-controls{background:var(--surface-2);border:1px solid var(--line);border-radius:7px;
  padding:10px 12px}
.ana-controls .anagrp{margin:4px 0}
.ana-result{min-width:0}
.ana-result .barchart{max-width:none}
.anacondhead{display:flex;align-items:center;gap:12px;margin-bottom:8px}
.anack.on{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink)}
.pgjump{height:26px;width:52px;text-align:center;border:1px solid var(--line-2);
  border-radius:4px;font:inherit;font-size:calc(13px * var(--ui-fs, 1));outline:none}
.pgjump:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.contactline{display:flex;flex-wrap:wrap;gap:14px;align-items:center;font-size:calc(14px * var(--ui-fs, 1))}
.cval1{display:inline-flex;align-items:center;gap:6px}
.pgjump{height:26px;width:52px;text-align:center;border:1px solid var(--line-2);
  border-radius:4px;font:inherit;font-size:calc(13px * var(--ui-fs, 1));outline:none}
.pgjump:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.contactline{display:flex;flex-wrap:wrap;gap:14px;align-items:center;font-size:calc(14px * var(--ui-fs, 1))}
.cval1{display:inline-flex;align-items:center;gap:6px}
.achip{font-size:calc(12px * var(--ui-fs, 1));line-height:1;padding:2px 7px;border-radius:4px;
  margin-left:6px;white-space:nowrap;display:inline-block;vertical-align:1px}
.achip.exp{color:var(--bad);background:var(--bad-soft);border:1px solid var(--bad-line)}
.btn.danger{background:var(--bad-soft);border-color:var(--bad-line);color:var(--bad)}
.btn.danger:hover{background:var(--bad-soft);filter:brightness(.97)}
.jst{font-size:calc(12px * var(--ui-fs, 1));line-height:1;padding:3px 7px;border-radius:4px;
  font-weight:600;white-space:nowrap;display:inline-block}
.jst.on{color:var(--ok);background:var(--ok-soft);border:1px solid var(--ok-line)}
.jst.off{color:var(--ink-3);background:var(--surface-2);border:1px solid var(--line)}
/* 左下角**账号区**（2026-10-30 加入，2026-11-02 压成一行）。
   业务方反馈："账号太大了，像 workbuddy 那样一行就可以，为什么这么高"。
   所以：头像 22px + 名字 + 角色**同一行**，整块高 36px，无边框、无卡片底色；
   点开是菜单：账号管理（有权限才显示）+ 退出登录。
   「系统配置」不在菜单里 —— 它已经是左侧导航的一项，重复放两处只会让人犹豫点哪个。 */
.sfoot{margin-top:auto;padding:8px 2px 2px;position:relative;
  border-top:1px solid var(--line);display:flex;align-items:center;gap:3px}
.acct{display:flex;align-items:center;gap:8px;flex:1;min-width:0;padding:0 8px;height:34px;
  border:0;background:transparent;border-radius:8px;cursor:pointer;
  text-align:left;font:inherit;color:var(--ink)}
/* `.side button` 的 width:100% 也会作用到账号行里的两个按钮；
   这里必须用 `.side .acct` / `.side .acctgear` 压过它，否则头像和齿轮会重叠。 */
.side .acct{width:auto;flex:1;min-width:0;height:42px}
.side .acctgear{width:36px;height:36px;flex:none;margin-left:auto;padding:0;
  border:0;background:transparent;border-radius:9px;
  display:grid;place-items:center;cursor:pointer;color:var(--ink-3)}
.side .acctgear:hover{background:var(--surface-2);color:var(--ink)}
.side .acctgear svg{width:21px;height:21px;fill:none;stroke:currentColor;stroke-width:1.55;
  stroke-linecap:round;stroke-linejoin:round}
.acctgear[hidden]{display:none!important}
.acct:hover{background:var(--ground)}
.acct:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.acct .av{width:22px;height:22px;border-radius:50%;flex:none;display:grid;place-items:center;
  background:var(--accent-soft);color:var(--accent-ink);font-weight:700;font-size:calc(11px * var(--ui-fs, 1))}
.acct .txt{flex:1;min-width:0;display:flex;align-items:baseline;gap:6px;overflow:hidden}
.acct .txt b{font-size:calc(13.5px * var(--ui-fs, 1));font-weight:600;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis}
.acct .txt i{font-style:normal;font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis}
.acct .chev{color:var(--ink-3);font-size:calc(10px * var(--ui-fs, 1));flex:none;opacity:.55}
.acctMenu{position:absolute;left:2px;right:2px;bottom:calc(100% + 4px);z-index:60;
  background:var(--surface);border:1px solid var(--line);border-radius:10px;
  box-shadow:0 12px 30px rgba(16,24,40,.16);padding:4px;display:none}
.acctMenu.on{display:block}
.acctMenu button{display:block;width:100%;text-align:left;padding:0 10px;height:32px;
  border:0;background:transparent;border-radius:7px;cursor:pointer;font:inherit;
  color:var(--ink);font-size:calc(13.5px * var(--ui-fs, 1));line-height:32px}
.acctMenu button:hover{background:var(--ground)}
/* ⚠️ 必须显式写：上面把 display 设成 block，会盖掉浏览器对 [hidden] 的默认隐藏，
   导致"没权限的账号管理"仍然显示出来（点了才 403）。 */
.acctMenu button[hidden]{display:none}
.acctMenu .ver{margin-top:2px;padding:7px 10px 3px;border-top:1px solid var(--line);
  font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-3);font-variant-numeric:tabular-nums}

.main{min-width:0;height:100vh;display:flex;flex-direction:column;overflow:hidden}

/* ---------------- 写邮件 ---------------- */
/* 非人才库视图：整条工具栏与主区都让位给该视图自己的内容。
   ⚠️ `.tabbar` 必须一起隐藏：它是人才库的档次筛选条（全部 / A / B / C /
   信息缺失 / 未复核），只对人才库列表有意义。漏掉它时，写邮件、岗位管理、
   归档、系统、对话五个页面顶部都会挂一条点了没反应的筛选条。 */
body.v-mail .top,body.v-mail .top2,body.v-mail .tabbar,body.v-mail .pipe,body.v-mail .wrap,
body.v-org  .top,body.v-org  .top2,body.v-org  .tabbar,body.v-org  .pipe,body.v-org  .wrap,
/* ⚠️ 类名必须和 setView 里 `document.body.className = 'v-' + v` 生成的**完全一致**：
   视图名是 archive → 类名是 v-archive（曾写成 v-arch，导致归档页里人才库主区还在）。 */
body.v-archive .top,body.v-archive .top2,body.v-archive .tabbar,body.v-archive .pipe,body.v-archive .wrap,
body.v-sys  .top,body.v-sys  .top2,body.v-sys  .tabbar,body.v-sys  .pipe,body.v-sys  .wrap,
body.v-users .top,body.v-users .top2,body.v-users .tabbar,body.v-users .pipe,body.v-users .wrap,
body.v-chat .top,body.v-chat .top2,body.v-chat .tabbar,body.v-chat .pipe,body.v-chat .wrap,
body.v-recruit .top,body.v-recruit .top2,body.v-recruit .tabbar,body.v-recruit .pipe,body.v-recruit .wrap,
body.v-schedule .top,body.v-schedule .top2,body.v-schedule .tabbar,body.v-schedule .pipe,body.v-schedule .wrap{display:none!important}
#mailView,#orgView,#archView,#sysView,#usersView,#chatView,#recruitView,#scheduleView{display:none;flex:1;min-height:0;overflow:hidden}
#usersView.on{display:block;overflow-y:auto}
/* ---------- 设置弹窗 ---------- */
.settingsmask{position:fixed;inset:0;z-index:120;background:rgba(0,0,0,.28);
  display:none;align-items:center;justify-content:center;padding:24px}
.settingsmask.on{display:flex}
.settingsdlg{width:min(1180px,96vw);height:min(840px,92vh);background:var(--ground);
  border:1px solid var(--line);border-radius:18px;box-shadow:0 24px 80px rgba(0,0,0,.22);
  display:grid;grid-template-columns:232px 1fr;overflow:hidden;position:relative}
.settingsnav{padding:20px 12px;border-right:1px solid var(--line);background:var(--nav)}
.settingsnav h3{font-size:calc(16px * var(--ui-fs, 1));margin:0 10px 16px}
.settingsnav button{display:block;width:100%;text-align:left;border:0;background:transparent;
  color:var(--ink-2);font:inherit;font-size:calc(14px * var(--ui-fs, 1));padding:10px 11px;border-radius:9px;cursor:pointer}
.settingsnav button:hover,.settingsnav button.on{background:var(--surface-2);color:var(--ink)}
.settingsbody{padding:28px 34px;overflow:auto;min-width:0}
.settingsbody .dhead{display:none}
.settingsclose{position:absolute;top:12px;right:14px;width:32px;height:32px;border:0;
  border-radius:50%;background:var(--surface-2);color:var(--ink-2);font-size:calc(18px * var(--ui-fs, 1));cursor:pointer}
@media (max-width:800px){
  .settingsdlg{grid-template-columns:1fr;height:90vh}
  .settingsnav{display:flex;gap:4px;overflow:auto;border-right:0;border-bottom:1px solid var(--line);padding:10px}
  .settingsnav h3{display:none}
  .settingsnav button{white-space:nowrap;width:auto}
}
/* 写邮件：左侧准备材料，右侧专心编辑正文。去掉收件人预览后，编辑区获得主要宽度。 */
#mailView.on{display:grid;grid-template-columns:minmax(360px,.82fr) minmax(560px,1.18fr)}
#orgView.on{display:grid;grid-template-columns:330px 1fr}
/* 岗位页左列 = 列表(上) + 「新增岗位」(下)，右列 = 详情。
   ⚠️ 之前 jobBar 是 grid 的**第三个**子元素，会被自动放到第二行第一列 ——
   也就是**详情被挤进 330px 窄列**，文字全被压成竖排（业务方 2026-10-21 截图反馈）。*/
.orgleft{display:flex;flex-direction:column;min-height:0;min-width:0;
  border-right:1px solid var(--line)}
.orgleft .list{flex:1;min-height:0;overflow-y:auto}
.orgleft .jobbar{flex:none;border-bottom:none;border-top:1px solid var(--line)}
#archView.on{display:grid;grid-template-columns:392px 1fr;grid-template-rows:auto 1fr}
#sysView.on{display:block;overflow-y:auto;padding:18px 24px 40px}
#sysView > *{max-width:820px}
/* 招聘进度：整页滚动，表格自己横向滚动 + 表头 sticky。
   和系统配置页不同，这里内容很宽（单位×学历×签约人），不能限制 820px。 */
#recruitView.on{display:block;overflow-y:auto;padding:18px 24px 40px}
#scheduleView.on{display:flex;flex-direction:column;overflow:hidden;padding:20px 24px 18px}
#chatView.on{display:grid;grid-template-columns:250px minmax(0,1fr) 320px}
/* v4.0.17：Claude 式会话栏 */
.chatconv{display:flex;flex-direction:column;min-height:0;border-right:1px solid var(--line);
  background:var(--surface)}
.chatconv-head{padding:16px 14px 10px;display:flex;align-items:center;justify-content:space-between;gap:8px}
.chatconv-head h3{font-size:calc(14px * var(--ui-fs, 1));margin:0}
/* 智能助手左侧「新对话」：默认 .btn.sm 只有 26px，实操偏小；单独放大。 */
#chatNew{height:34px;padding:0 18px;font-size:calc(14px * var(--ui-fs, 1));font-weight:600;border-radius:999px}
.chatconv-list{flex:1;overflow-y:auto;padding:0 8px 14px;min-height:0}
.chatconv-item{position:relative;padding:10px 30px 10px 10px;border-radius:6px;cursor:pointer;margin-bottom:3px}
.chatconv-item:hover{background:var(--surface-2)}
.chatconv-item.on{background:var(--accent-soft)}
.cc-title{font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cc-meta{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);margin-top:2px}
.cc-del{position:absolute;right:4px;top:50%;transform:translateY(-50%);border:0;background:transparent;
  color:var(--ink-3);font-size:calc(16px * var(--ui-fs, 1));line-height:1;padding:3px 6px;border-radius:4px;opacity:0}
.cc-ren{position:absolute;right:26px;top:50%;transform:translateY(-50%);border:0;background:transparent;
  color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1));line-height:1;padding:3px 5px;border-radius:4px;opacity:0}
.chatconv-item:hover .cc-del,.chatconv-item:hover .cc-ren{opacity:1}
.cc-del:hover{background:var(--bad-soft);color:var(--bad)}
.cc-ren:hover{background:var(--accent-soft);color:var(--accent-ink)}
.chatconv-empty{padding:22px 12px;color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1));text-align:center;line-height:1.8}
/* 会话超过 10 条时，第 11 条起折叠在「更早的会话」下面；
   不隐藏入口，点一下展开/收起，列表长度可控。 */
.chatconv-foldbar{flex:none;padding:0 8px 10px;background:var(--nav)}
.chatconv-foldbar[hidden]{display:none}
.chatconv-fold{display:flex;align-items:center;justify-content:space-between;gap:6px;
  width:100%;margin:0;padding:9px 10px;border:0;border-top:1px solid var(--line);
  border-radius:0;background:transparent;color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1));
  line-height:1.4;text-align:left;cursor:pointer}
.chatconv-fold:hover{background:var(--fill-hover);color:var(--ink)}
.chatconv-fold:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
/* 新会话欢迎区：输入第一句后由 pushMsg 移除 */
.chatwelcome{max-width:760px;margin:4vh auto 0;padding:0 2px 20px}
.cw-mark{width:46px;height:46px;border-radius:14px;background:var(--accent-soft);
  display:flex;align-items:center;justify-content:center;color:var(--accent-ink);font-weight:800;font-size:calc(16px * var(--ui-fs, 1));
  letter-spacing:.5px;margin-bottom:18px}
.chatwelcome h2{font-size:calc(27px * var(--ui-fs, 1));line-height:1.3;margin:0 0 8px;letter-spacing:-.4px}
.chatwelcome p{color:var(--ink-3);font-size:calc(14px * var(--ui-fs, 1));margin:0 0 22px;max-width:620px}
.cw-asks{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.cw-card{text-align:left;background:var(--surface);border:1px solid var(--line);border-radius:8px;
  padding:12px 14px;cursor:pointer;transition:border-color .15s ease,background .15s ease}
.cw-card:hover{border-color:var(--accent-line);background:var(--accent-soft)}
.cw-card .cw-q{display:block;color:var(--ink);font-size:calc(13.5px * var(--ui-fs, 1));line-height:1.5}
.cw-config{margin-top:12px;text-align:right}
@media(max-width:1280px){
  #chatView.on{grid-template-columns:220px minmax(0,1fr)}
  #chatView .chatside{display:none}
}
@media(max-width:900px){
  #chatView.on{grid-template-columns:1fr}
  #chatView .chatconv{display:none}
  .cw-asks{grid-template-columns:1fr}
}
#archBar{grid-column:1 / -1;border-bottom:1px solid var(--line)}
.mform{padding:18px 22px 40px;overflow-y:auto;background:var(--ground);
  border-right:1px solid var(--line)}
.mform > *{max-width:none}
.medit{padding:18px 24px 0;overflow-y:auto;background:var(--surface);
  display:flex;flex-direction:column;min-width:0}
.medit > .sec:first-child{margin-top:0}
.medit .richeditor{min-height:48vh}
.medit-actions{position:sticky;bottom:0;z-index:5;display:flex;align-items:center;
  gap:8px;flex-wrap:wrap;margin-top:12px;padding:12px 0 16px;
  border-top:1px solid var(--line);background:var(--surface)}
@media (max-width:1180px){
  #mailView.on{display:block;overflow-y:auto}
  .mform,.medit{overflow:visible;border-right:0}
  .medit{border-top:1px solid var(--line);padding-top:18px}
  .medit .richeditor{min-height:360px}
}
.mrow{display:flex;align-items:center;gap:8px;margin-bottom:10px}
.mrow > label{width:64px;flex:none;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3)}
.mrow input,.mrow select{flex:1;min-width:0;height:34px;padding:0 10px;border:1px solid var(--line-2);
  border-radius:var(--r-s);background:var(--surface);outline:none;font-size:calc(14px * var(--ui-fs, 1));box-sizing:border-box}
/* 变量区的控件在 `<div style="flex:1">` 包裹层里，**不是** .mrow 的直接子元素 ——
   上面那条 `flex:1` 管不到它，裸 input 只有浏览器默认的 ~177px，
   于是左栏拖宽后这些框还是原来那么窄（业务方 2026-10-21 反馈"格式太小"）。
   这里让包裹层内的控件填满，日期这类定长字段单独限宽，不跟着拉成一条长条。 */
.mrow > div > input,.mrow > div > select{width:100%;min-width:0;height:34px;
  padding:0 10px;border:1px solid var(--line-2);border-radius:var(--r-s);
  background:var(--surface);outline:none;font-size:calc(14px * var(--ui-fs, 1));box-sizing:border-box}
.mrow > div > input[type="date"]{width:auto;max-width:220px}
.mrow > div > input:focus,.mrow > div > select:focus{
  border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.mrow input:focus,.mrow select:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.mtool{display:flex;gap:4px;align-items:center;flex-wrap:wrap;margin-bottom:6px}
.richeditor{background:var(--surface);border:1px solid var(--line-2);border-radius:var(--r-s);
  padding:10px 12px;min-height:300px;outline:none;overflow-y:auto}
.richeditor:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.richeditor table{border-collapse:collapse;width:100%;margin:8px 0}
.richeditor td,.richeditor th{border:1px solid #bfbfbf;padding:6px 10px;vertical-align:middle}
.mtool .btn-primary{background:var(--accent-soft);border:1px solid var(--accent-line);
  color:var(--accent-ink);padding:2px 10px;border-radius:4px;font-size:calc(13px * var(--ui-fs, 1))}
.mtool button{height:26px;min-width:28px;padding:0 8px;border:1px solid var(--line-2);
  border-radius:4px;background:var(--surface);color:var(--ink-2);font-size:calc(13px * var(--ui-fs, 1))}
.mtool button:hover{border-color:var(--accent);color:var(--accent-ink)}
#mBody{width:100%;min-height:320px;padding:10px 12px;border:1px solid var(--line-2);
  border-radius:var(--r-s);background:var(--surface);font-size:calc(14px * var(--ui-fs, 1));line-height:1.7;
  outline:none;overflow-y:auto}
#mBody:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
#mBody table{border-collapse:collapse;width:100%;margin:6px 0}
#mBody td,#mBody th{border:1px solid var(--line-2);padding:5px 8px;font-size:calc(14px * var(--ui-fs, 1))}
.ac{position:relative;flex:1;min-width:0}
/* 补全容器是 flex:1，但里面的 input 默认只有 ~177px —— 同样要显式填满 */
.ac > input{width:100%;min-width:0;box-sizing:border-box}
.acList{position:absolute;top:36px;left:0;right:0;z-index:30;max-height:260px;overflow-y:auto;
  background:var(--surface);border:1px solid var(--line-2);border-radius:var(--r);
  box-shadow:0 8px 22px rgba(24,28,32,.10);display:none}
.acList.on{display:block}
.acItem{padding:6px 10px;font-size:calc(14px * var(--ui-fs, 1));cursor:pointer}
.acItem:hover{background:var(--accent-soft);color:var(--accent-ink)}
.acItem small{color:var(--ink-3);margin-left:8px}
.att{display:flex;align-items:center;gap:7px;font-size:calc(14px * var(--ui-fs, 1));padding:3px 0}
.att input{width:14px;height:14px;accent-color:var(--accent)}
.pv{background:#fff;border:1px solid var(--line);border-radius:var(--r);padding:16px 18px;
  font-size:calc(14px * var(--ui-fs, 1));line-height:1.75;min-height:200px}
.pv table{border-collapse:collapse;width:100%;margin:8px 0}
.pv td,.pv th{border:1px solid var(--line-2);padding:5px 8px;font-size:calc(14px * var(--ui-fs, 1))}
.tochip{display:inline-block;background:var(--accent-soft);border:1px solid var(--accent-line);color:var(--accent-ink);font-size:calc(15px * var(--ui-fs, 1));font-weight:600;padding:5px 12px;border-radius:6px}
.vhint code{background:var(--ground);border:1px solid var(--line);border-radius:4px;padding:1px 6px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);margin-right:4px;display:inline-block;margin-bottom:4px}
.acItem.sel{background:var(--accent-soft);color:var(--accent-ink)}
.miss{color:var(--bad);font-size:calc(13px * var(--ui-fs, 1));background:var(--bad-soft);border-radius:5px;padding:7px 10px;margin-bottom:10px}

.wrap{flex:1;min-height:0;display:grid;grid-template-columns:392px 1fr;overflow:hidden}

/* ---------------- 投递管道（第二行折叠） ---------------- */
.pipe{display:none;flex:none;height:auto;max-height:210px;gap:0;padding:8px 16px;background:var(--surface);
  border-bottom:1px solid var(--line);overflow-x:auto}
.pipe.on{display:flex;flex-wrap:wrap}
/* 管道面板头部：标题在左，「超期设置」在右上角。
   ⚠️ 管道是 flex 容器，头部必须 `flex:0 0 100%` **独占一整行** ——
   否则它会被当成一个普通列挤在左边，按钮跟着跑到最左边（实测过）。
   同时面板高度改成自适应（原来写死 134px，多一行头部就放不下了）。 */
.pipehead{flex:0 0 100%;display:flex;align-items:center;justify-content:space-between;
  gap:12px;margin-bottom:6px;padding-bottom:5px;border-bottom:1px solid var(--line)}
.pipeh-t{font-size:calc(13px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2)}
.pcol{flex:1 0 168px;min-width:168px;padding:0 10px 0 0;border-right:1px solid var(--line)}
.pcol:last-child{border-right:0;padding-right:0}
.pcol > h4{margin:0 0 6px;font-size:calc(12px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2);
  display:flex;align-items:center;gap:6px}
.pcol > h4 b{font-size:calc(13px * var(--ui-fs, 1))}
.pcol.zero > h4{color:var(--ink-3)}
.pchip{display:block;width:100%;text-align:left;border:0;background:transparent;
  padding:2px 6px;border-radius:4px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pchip:hover{background:var(--accent-soft);color:var(--accent-ink)}
.pmore{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);padding:2px 6px}

/* 左：候选人列表 —— 一行一人，靠分隔线分隔，不做卡片 */
.listwrap{display:flex;flex-direction:column;min-height:0;background:var(--surface);
  border-right:1px solid var(--line)}
.list{flex:1;min-height:0;overflow-y:auto}
.pgwrap{display:inline-flex;align-items:center;gap:3px;white-space:nowrap}
.pager{flex:none;display:flex;align-items:center;gap:8px;padding:8px 12px;
  border-top:1px solid var(--line);font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);flex-wrap:wrap}
.row{
  display:grid;grid-template-columns:3px 18px 26px 1fr auto;gap:8px;align-items:center;
  padding:9px 12px 9px 0;border-bottom:1px solid var(--line);cursor:pointer;
}
/* 岗位行没有勾选框，列数另给一套 —— 否则状态标签会落进 1fr 那一列被拉满（实测宽 238px） */
.row.jrow{grid-template-columns:3px 26px 1fr auto}
.jrowacts{display:flex;align-items:center;gap:6px;flex:none}
.row:hover{background:var(--surface-2)}
.row{transition:background .12s ease}
.row.on{background:var(--accent-soft)}
.row.on .rowbar{background:var(--accent)}
.chk input{width:14px;height:14px;accent-color:var(--accent);cursor:pointer;display:block}
.rowbar{width:3px;height:100%;min-height:34px;background:transparent;border-radius:0 2px 2px 0;
  transition:background .14s ease}
.av{
  width:26px;height:26px;border-radius:50%;overflow:hidden;position:relative;flex:none;
  background:var(--ground);color:var(--ink-3);font-size:calc(12px * var(--ui-fs, 1));font-weight:600;
  display:flex;align-items:center;justify-content:center;
}
.av img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.row .nm{font-size:calc(15px * var(--ui-fs, 1));font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row .sub{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tier{
  min-width:22px;height:20px;padding:0 6px;border-radius:4px;font-size:calc(12px * var(--ui-fs, 1));font-weight:700;
  display:inline-flex;align-items:center;justify-content:center;
}
.tier.A{color:var(--ok);background:var(--ok-soft)}
.tier.B{color:var(--tier-b);background:var(--tier-b-soft)}
.tier.C{color:var(--ink-3);background:var(--surface-2)}
.empty{padding:28px 16px;color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1));text-align:center}

/* 右：详情 */
/* 上内边距挪进 `.detail-toolbar`（见那里的说明）：否则 sticky 贴边后
   顶部会留一条露出滚动内容的缝。 */
.detail{overflow-y:auto;scrollbar-gutter:stable;padding:0 24px 40px}
.detail.comparing{padding-top:0}
/* 右栏限宽：1600px 下内容只占左侧 60%，右边一大片空白会把视线拉散。
   限到 960px 后行宽落在舒适区（中文 ~45 字/行）。 */
.detail > *{max-width:1280px}
.detail > .detail-toolbar{max-width:none;width:auto;margin:0 -24px;padding:20px 24px 12px}
/* 候选人详情的工作台 + 右侧检查器：只加布局，不移除任何原有区块。 */
.cockpit-on{display:grid;grid-template-columns:minmax(0,1fr) 272px;
  gap:0;align-content:start}
.cockpit-on > .cockpit-main{grid-column:1;grid-row:1;min-width:0;max-width:none}
.cockpit-on > .cockpit-main > .detail-toolbar{
  max-width:none;width:auto;margin:0;padding:20px 0 12px}
/* 单人详情里点相似人后，对比页签插在 cockpit-main 顶部；不能沿用对比页的
   负边距（会伸出左边界），也不能让 grid 把它排到主内容之后。 */
.cockpit-main > .pinned-tabs{margin:0 0 10px;padding:6px 0;background:var(--surface);
  border-bottom:1px solid var(--line)}
.cockpit-on > .cockpit-side{grid-column:2;grid-row:1;align-self:start;
  position:sticky;top:0;min-width:0;max-width:none;
  height:calc(100vh - 186px);max-height:calc(100vh - 186px);
  overflow-y:auto;overscroll-behavior:contain;
  margin-right:-24px;padding:20px 24px 30px 18px;
  border-left:1px solid var(--line)}
/* 对比页顶部有固定标签条，检查器避让，避免盖住标签。 */
.comparing .cockpit-on > .cockpit-side{top:54px}
/* 右侧「问 AI」独立入口：唯一一个实心强调按钮，和普通操作明显分开。 */
.cockpit-askai{display:flex;width:100%;align-items:center;gap:8px;cursor:pointer;
  height:36px;justify-content:flex-start;padding:0 11px;margin-bottom:12px;
  border:1px solid var(--accent-line);
  border-radius:6px;background:var(--accent-soft);
  color:var(--accent-ink);font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600}
.cockpit-askai:hover{background:var(--accent-hi);border-color:var(--accent-line);
  color:var(--accent-ink)}
.cockpit-askai svg{width:15px;height:15px;opacity:.85}
.cockpit-side-in .cockpit-side-h{padding-bottom:9px}
.cockpit-next{padding-top:9px;padding-bottom:9px}
.cockpit-ai-actions{margin-top:10px;padding-top:10px}
.cockpit-askai svg{width:15px;height:15px;flex:none}
.cockpit-askai:hover{background:var(--accent-hi);border-color:var(--accent-line);
  color:var(--accent-ink)}
.cockpit-askai:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (prefers-reduced-motion: reduce){.cockpit-askai{transition:none}}
.cockpit-side-h{display:flex;align-items:center;justify-content:space-between;gap:10px;
  padding:0 0 9px;border-bottom:1px solid var(--line)}
.cockpit-side-h h2{margin:0;font-size:calc(15px * var(--ui-fs, 1));font-weight:600}
.cockpit-next{display:flex;align-items:baseline;gap:8px;padding:9px 0 0;
  border-bottom:1px solid var(--line);padding-bottom:9px}
.cockpit-next span{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.cockpit-next b{font-size:calc(13.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.cockpit-sum{margin:14px 0 0;font-size:calc(13px * var(--ui-fs, 1));
  line-height:1.7;color:var(--ink-2)}
.cockpit-ai.has-more .cockpit-sum{display:-webkit-box;-webkit-line-clamp:5;
  -webkit-box-orient:vertical;overflow:hidden}
.cockpit-ai.expanded .cockpit-sum{display:block;overflow:visible}
.cockpit-risk{margin-top:12px;padding:8px 9px;border:1px solid var(--warn-line);
  border-radius:6px;background:var(--warn-soft);color:var(--warn);
  font-size:calc(12px * var(--ui-fs, 1));line-height:1.6}
.cockpit-risk b{font-weight:600;margin-right:4px}
.cockpit-ai.has-more:not(.expanded) .cockpit-risk{display:-webkit-box;
  -webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.cockpit-expand{margin-top:8px;padding:0;border:0;background:transparent;
  color:var(--accent-ink);font-size:calc(12px * var(--ui-fs, 1));cursor:pointer;
  text-align:left}
.cockpit-expand:hover{text-decoration:underline;text-underline-offset:2px}
.cockpit-ai-actions{display:flex;gap:6px;flex-wrap:wrap;margin-top:12px;
  padding-top:12px;border-top:1px solid var(--line)}
.cockpit-ai-actions .btn{height:30px;padding:0 10px;font-size:calc(12px * var(--ui-fs, 1))}
/* 相似候选人：右下角常驻；点姓名只挂起对比，不跳转。 */
.cockpit-similar{margin-top:18px;padding-top:14px;border-top:1px solid var(--line)}
.cockpit-similar .cockpit-side-h{padding-bottom:8px}
.cockpit-similar .cockpit-side-h h2{font-size:calc(13px * var(--ui-fs, 1))}
.cockpit-similar .cockpit-side-h .hint{font-size:calc(10.5px * var(--ui-fs, 1))}
.sim-list{display:flex;flex-direction:column;gap:1px;margin-top:6px}
.sim-item{position:relative;padding:7px 8px;border:1px solid transparent;border-radius:6px;
  cursor:pointer;transition:background-color .14s var(--ease),border-color .14s var(--ease)}
.sim-item:hover{background:var(--surface-2);border-color:var(--line)}
.sim-item.on{background:var(--accent-soft);border-color:var(--accent-line)}
.sim-item.ready .sim-score{color:var(--ok)}
.sim-item.loading .sim-score{color:var(--accent-ink)}
.sim-name{display:block;padding:0;border:0;background:transparent;color:var(--ink);font:inherit;
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;line-height:1.4;cursor:pointer;
  text-align:left;max-width:calc(100% - 50px)}
.sim-name:hover{color:var(--accent-ink);text-decoration:underline;text-underline-offset:2px}
.sim-item.on .sim-name{color:var(--accent-ink)}
.sim-score{position:absolute;right:8px;top:7px;color:var(--ink-3);
  font-size:calc(10.5px * var(--ui-fs, 1));font-variant-numeric:tabular-nums}
.sim-meta{margin-top:1px;color:var(--ink-3);font-size:calc(11px * var(--ui-fs, 1));
  line-height:1.45;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sim-why{margin-top:1px;color:var(--ink-2);font-size:calc(10.8px * var(--ui-fs, 1));
  line-height:1.4;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sim-empty{padding:10px 0;font-size:calc(11.5px * var(--ui-fs, 1));line-height:1.5}
.sim-tray{display:flex;flex-wrap:wrap;gap:4px;align-items:center;margin-top:8px;
  padding-top:9px;border-top:1px dashed var(--line)}
.sim-tray-t{width:100%;color:var(--ink-3);font-size:calc(10.8px * var(--ui-fs, 1))}
.sim-pin{padding:2px 7px;border:1px solid var(--accent-line);border-radius:4px;
  background:var(--accent-soft);color:var(--accent-ink);font:inherit;
  font-size:calc(10.8px * var(--ui-fs, 1));line-height:1.5;cursor:pointer;max-width:100%;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sim-pin:hover{background:var(--accent-hi)}
.sim-go{width:100%;justify-content:center;margin-top:4px;height:28px;
  font-size:calc(12px * var(--ui-fs, 1))}
@media (max-width:1399px){.cockpit-similar{display:none}}
/* 检查器收起时，AI 动作回落到主区，避免窄屏功能消失。 */
.ai-fallback{display:none}
@media (max-width:1399px){ .ai-fallback{display:inline-flex} }
.cockpit-side-sec{padding:16px 0;border-bottom:1px solid var(--line)}
.cockpit-side-sec h3{margin:0 0 10px;font-size:calc(12px * var(--ui-fs, 1));
  font-weight:600;color:var(--ink-3)}
.cockpit-actions{display:flex;flex-direction:column;gap:7px}
.cockpit-actions .btn{justify-content:center}
.cockpit-kv{display:grid;grid-template-columns:auto minmax(0,1fr);gap:7px 12px;
  font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.5}
.cockpit-kv span{color:var(--ink-3)}
.cockpit-kv b{font-weight:500;color:var(--ink-2);min-width:0;overflow:hidden;
  text-overflow:ellipsis;white-space:nowrap}
/* 页签：只做滚动定位，内容仍在页面上，功能一个不少。 */
/* 页签恢复原来的紧凑排布；所有页签同字重，切换时不会因加粗而挪位。 */
.cockpit-tabs{grid-column:1/-1;display:flex;gap:24px;
  border-bottom:1px solid var(--line);padding:0 2px;margin:0 0 2px}
.cockpit-tab{flex:none;border:0;background:transparent;color:var(--ink-3);
  height:44px;padding:0 1px;position:relative;text-align:left;
  white-space:nowrap;font-weight:600;font-size:calc(13px * var(--ui-fs, 1))}
.cockpit-tab:hover{color:var(--ink)}
.cockpit-tab.on{color:var(--ink)}
.cockpit-tab.on::after{content:"";position:absolute;left:0;right:0;bottom:-1px;
  height:2px;background:var(--accent)}
/* 流程记录按“档位 → 面试与录用 → 备注 → 更多操作 → 邮件记录”顺序整行排列。 */
.cockpit-on [data-cockpit-pane="flow"]{grid-column:1/-1}
.cockpit-on .profile-head,
.cockpit-on .hireprog,
.cockpit-on .sec,
.cockpit-on .srcbar{scroll-margin-top:72px}
/* 真实应用左侧导航比原型宽：1440/1600 下把检查器收起，优先保证主内容可读。
   宽度足够（约 1700+）时再显示右侧检查器。 */
@media (max-width:1600px){
  .cockpit-on{grid-template-columns:1fr}
  .cockpit-on > .cockpit-side{display:none}
  .cockpit-on .profile-layout{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media (max-width:1380px){
  .cockpit-on .profile-layout{grid-template-columns:1fr}
}
/* 切换候选人时的右栏骨架屏：先给反馈，不让旧档案一直挂着、
   等请求回来再"突然跳过去"。 */
.detail-loading{padding:28px 0 40px;max-width:980px}
.dl-head{display:flex;align-items:center;gap:10px;margin:2px 0 20px;
  font-size:calc(14px * var(--ui-fs, 1));color:var(--ink-2)}
.dl-head b{color:var(--ink);font-weight:600}
.dl-spin{width:18px;height:18px;flex:none;border-radius:50%;
  border:2px solid var(--line-2);border-top-color:var(--accent);
  animation:dlspin .8s linear infinite}
@keyframes dlspin{to{transform:rotate(360deg)}}
.dl-card{display:flex;gap:16px;align-items:flex-start;
  padding:20px;margin-bottom:14px;border:1px solid var(--line);
  border-radius:16px;background:var(--surface-2)}
.dl-hero .dl-av{width:64px;height:64px;border-radius:16px;flex:none;
  background:var(--fill-hover)}
.dl-lines{flex:1;min-width:0}
.dl-line{display:block;height:12px;margin:8px 0;border-radius:6px;
  background:var(--fill-hover);position:relative;overflow:hidden}
.dl-line::after{content:'';position:absolute;inset:0;transform:translateX(-100%);
  background:linear-gradient(90deg,transparent,var(--surface),transparent);
  animation:dlshimmer 1.15s ease-in-out infinite}
@keyframes dlshimmer{to{transform:translateX(100%)}}
@media (prefers-reduced-motion: reduce){
  .dl-spin,.dl-line::after{animation:none}
  .dl-line::after{display:none}
}
/* 操作条**常驻**（2026-10-28）：档案往下滚时，"保存更正 / 阶段 / 归档"要一直够得着。
   原先是 position:relative，跟着内容一起滚走 —— 看到页面下半部分想改阶段，
   得先滚回顶部。
   sticky 的容器是 `.detail`（它自己 overflow-y:auto），所以 top:0 贴的是详情栏顶边。 */
/* 常驻且**紧贴顶边**（2026-10-28）：sticky 的贴边基准是滚动容器的 padding box，
   而 `.detail` 有 `padding-top:20px` —— 于是操作条下方贴住了，上方那条 20px 的缝里
   会露出下面滚上来的档案内容（看起来像"漏出来"）。
   解法：把这段上内边距从容器挪进操作条自己（`padding-top:20px`），
   再用负左右外边距抵掉容器的左右 padding，让背景色铺满整栏宽度。 */
.detail-toolbar{
  position:sticky;top:0;z-index:6;display:flex;justify-content:flex-end;align-items:flex-start;
  margin:0;padding:14px 0 12px;background:var(--surface);
  border-bottom:1px solid var(--line);box-shadow:0 1px 0 rgba(31,35,41,.04);
}
.detail-toolbar .dact{flex:initial;width:100%;margin-left:0}
.profile-head{margin-top:22px;padding-top:0}
.profile-head .dname{line-height:1.4}
/* 姓名行：姓名在左、动作组贴最右（2026-10-30）。
   窄窗口下允许换行，动作组整体掉到第二行右对齐 —— 不允许把姓名挤成竖排。 */
.namerow{display:flex;align-items:flex-start;gap:14px;flex-wrap:wrap}
.namerow .dname{min-width:0}
/* 姓名旁的「问 AI」小入口：图标按钮，收在姓名右侧，不和主操作抢位。 */
.askai{width:28px;height:28px;padding:0;margin-top:4px;flex:none;
  display:inline-flex;align-items:center;justify-content:center;
  border:1px solid var(--accent-line);border-radius:8px;
  background:var(--accent-soft);color:var(--accent-ink);cursor:pointer;
  transition:background .15s,color .15s,border-color .15s}
.askai svg{width:16px;height:16px}
.askai:hover{background:var(--accent);border-color:var(--accent);color:#fff}
.askai:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (prefers-reduced-motion: reduce){
  .askai{transition:none}
  .hp-dot{transition:none}
}
.dhead-act{margin-left:auto;display:flex;gap:8px;align-items:center;flex:none;flex-wrap:wrap;
  padding-top:2px}
.profile-layout{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));
  gap:0 26px;align-items:start;grid-auto-flow:row dense}
.profile-layout > *{min-width:0}
.profile-layout > .profile-wide,
.profile-layout > .dupwarn,
.profile-layout > .quality,
.profile-layout > .srcbar,
.profile-layout > .edu-band{grid-column:1/-1}
/* 头部信息行字号在 `.dmeta` 里统一定义（17px，比姓名小一号）；
   这里原有一行 `font-size:calc(15px * var(--ui-fs, 1))` 因为选择器更具体会把它盖掉，已去掉。 */
.profile-layout{font-size:calc(15px * var(--ui-fs, 1))}
.profile-layout .sec > h3{font-size:calc(14px * var(--ui-fs, 1))}
.profile-layout .hint{font-size:calc(14px * var(--ui-fs, 1))}
.profile-layout .ev{font-size:calc(15px * var(--ui-fs, 1));line-height:1.7}
.profile-layout .sum{font-size:calc(16px * var(--ui-fs, 1))}
.profile-layout .edu-line{font-size:calc(15px * var(--ui-fs, 1))}
.profile-layout .edu-degree,.profile-layout .edu-major{font-size:calc(14px * var(--ui-fs, 1))}
.profile-layout .doc{font-size:calc(15px * var(--ui-fs, 1))}
.profile-layout .fld > .fl,.profile-layout .lbl2{font-size:calc(14px * var(--ui-fs, 1))}
.profile-layout .skill span{font-size:calc(14px * var(--ui-fs, 1))}
.profile-layout .chipl{font-size:calc(14px * var(--ui-fs, 1))}
.profile-layout .edv{font-size:calc(15px * var(--ui-fs, 1))}
.profile-layout input,.profile-layout select,.profile-layout textarea{font-size:calc(15px * var(--ui-fs, 1))}
.profile-layout .rawbox pre{font-size:calc(13.5px * var(--ui-fs, 1))}
.profile-layout .auditbox{font-size:calc(14px * var(--ui-fs, 1))}
.dhead{display:flex;align-items:flex-start;gap:14px;flex-wrap:wrap}
.dhead-act{flex:0 1 auto;max-width:100%}
/* 头部两行：上=姓名+操作按钮，下=基本信息。信息与姓名左对齐、头像顶对齐 */
.dmain{flex:1;min-width:0}
.dtop{display:flex;align-items:center;gap:16px}
.dtop .dname{flex:none;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
/* 证件照是"认人"的第一眼信息，52px 只够看出有人脸（2026-10-28 放大到 96px）。
   用圆角方框而不是圆形：证件照多是竖版白底证件照，圆形会把头顶和衣领裁掉；
   圆角方框能保留整张脸和肩线，也更像人事档案里的照片位。 */
.av-lg{
  width:96px;height:96px;border-radius:10px;overflow:hidden;position:relative;flex:none;
  background:var(--surface);border:1px solid var(--line);color:var(--ink-3);
  font-size:calc(30px * var(--ui-fs, 1));font-weight:600;display:flex;align-items:center;justify-content:center;
}
.av-lg img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.dname{font-size:calc(24px * var(--ui-fs, 1));font-weight:650;letter-spacing:-.01em;line-height:1.25}
/* 姓名可点改：hover 才显出底色，平时保持大标题的干净 */
.dname.edu-click{border-bottom-color:transparent}
.dname.edu-click:hover{background:var(--accent-soft);color:var(--accent-ink)}
/* ---------- 头部信息区（2026-10-28 重做） ----------
   问题：性别/岗位/状态/电话/邮箱**五种不同性质的信息**全做成同样大小的白底方框，
   还有五六个边框，远看是一排一样的东西 —— 没有层级，也不整齐。
   现在按"这一行是什么"分三段，各自一种形状：
     ① 事实（性别 · 岗位 · 状态）：**无框纯文字**，中间用小圆点分隔，像一句陈述；
     ② 竖线：把"人是谁"和"怎么联系"分开；
     ③ 联系方式：浅灰底的胶囊（可点改），比纯文字重、比阶段/结论轻。 */
/* 字号：比姓名（24px）小一号（17px）。这一行是"这个人是谁"的全部关键信息，
   13.5px 在 24px 的姓名旁边显得像脚注（业务方 2026-10-28 反馈）。 */
.dmeta{margin-top:6px;display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;min-width:0;
  font-size:calc(17px * var(--ui-fs, 1));color:var(--ink-2)}
.dfacts{display:inline-flex;align-items:center;min-width:0}
/* ⚠️ 必须带 `#detail` 前缀：下面"详情页整体放大一号"那段有 `#detail .chipl{font-size:calc(14px * var(--ui-fs, 1))}`，
   ID 选择器会把这里的字号盖掉（2026-10-28 踩过：改了等于没改）。 */
#detail .dmeta .chipl{background:transparent;border-color:transparent;color:var(--ink-3);
  font-weight:500;font-size:calc(16px * var(--ui-fs, 1));padding:0;border-radius:0}
.dmeta .chipl.jchip{color:var(--ink-2);font-weight:600}
.dmeta .chipl.jchip.none{color:var(--warn)}
.dmeta .chipl.jchip:hover{background:transparent;border-color:transparent;
  color:var(--accent-ink);text-decoration:underline}
.fdsep{width:4px;height:4px;border-radius:50%;background:var(--line-2);
  margin:0 10px;flex:none}
.vsep{width:1px;height:16px;background:var(--line);margin:0 4px;flex:none}
.dcontact{display:inline-flex;align-items:center;gap:8px;min-width:0}
.dmeta .edv{max-width:100%;min-width:0;background:var(--surface-2);
  border:1px solid transparent;color:var(--ink);
  font-weight:500;font-size:calc(16px * var(--ui-fs, 1));padding:3px 11px;border-radius:6px}
.dmeta .edv:hover{background:var(--surface);border-color:var(--accent-line);
  color:var(--accent-ink)}
.dmeta .edv.empty{color:var(--ink-3);font-weight:400}
/* 第二行：阶段 / 结论 / 录用函 / 数据质量 —— 这些才是"判断类"信息，
   给实底（阶段深灰、结论绿/红、录用函浅绿），与上面那行的事实区拉开层级。 */
.dmeta.dmeta2{margin-top:10px;gap:8px}
/* 同样要带 `#detail`：上面 `#detail .dmeta .chipl` 会连第二行一起放大 */
#detail .dmeta.dmeta2 .chipl{font-size:calc(14px * var(--ui-fs, 1));font-weight:600;padding:3px 11px;border-radius:6px;
  background:var(--surface-2);border:1px solid var(--line);color:var(--ink-2)}
.dmeta.dmeta2 .stagechip{background:#3f4753;border-color:#3f4753;color:#fff}
.dmeta.dmeta2 .offerchip{background:var(--ok-soft);border-color:var(--ok-line);
  color:var(--ok)}
.dmeta.dmeta2 .ochip{font-size:calc(14px * var(--ui-fs, 1));padding:4px 11px;margin-left:0}
/* 岗位标签做成可点：看起来是标签，点下去是"改岗位" */
.jchip{cursor:pointer;font-family:inherit;line-height:1.5}
.jchip:hover{background:var(--accent-soft);border-color:var(--accent-line);
  color:var(--accent-ink)}
/* 疑似重复提示：只由姓名完全一致触发，暖色底提醒但不示警（同名真的可能是两个人）。
   右侧那个按钮是"确认过了，别再提示"，所以整条做成 flex，按钮贴着右边。 */
.dupwarn{background:var(--warn-soft);border:1px solid var(--warn-line);border-radius:var(--r);
  padding:7px 11px;margin:10px 0 0;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink);
  display:flex;align-items:center;gap:12px}
.dupwarn-t{flex:1;min-width:0}
.dupwarn .btn{flex:none;background:var(--surface);border-color:var(--warn-line);
  color:var(--ink-2)}
.dupwarn .btn:hover{background:var(--warn);color:#fff;border-color:var(--warn)}
/* “是同一个人”是合并（不可随手撤销），用红色实心按钮与普通提醒区分。 */
.dupwarn .btn.dupdanger{background:var(--bad);border-color:var(--bad);color:#fff}
.dupwarn .btn.dupdanger:hover{background:var(--bad);border-color:var(--bad);color:#fff;filter:brightness(.93)}
.dupi{display:inline-block;margin-left:10px;color:var(--ink-2)}
/* 敏感字段剔除明细：绿底＝隐私处理已生效；none 用中性底色，明说"没留痕"≠"没敏感信息" */
.sensline{background:var(--ok-soft);border:1px solid var(--ok-line);border-radius:var(--r);
  padding:7px 11px;margin-bottom:9px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink)}
.sensline.none{background:var(--surface-2);border-color:var(--line);color:var(--ink-2)}
/* （原有一条重复的 .dmeta 规则在这里，字号 14px 把上面 17px 覆盖掉了 —— 已合并进上方） */
.chipl{
  padding:2px 8px;border-radius:4px;font-size:calc(13px * var(--ui-fs, 1));font-weight:700;
  color:var(--accent-ink);background:var(--accent-soft);border:1px solid var(--accent-line);
}
/* 软科排名是业务方明确要看重的信息 —— 不当灰注释，给强调色与字重 */
.rk{color:var(--accent-ink);font-size:calc(13px * var(--ui-fs, 1));font-weight:600;background:var(--accent-soft);
  border-radius:4px;padding:1px 6px}
.rk.none{color:var(--ink-3);background:transparent;font-weight:400}
.chipl.gray{color:var(--ink-3);background:var(--ground);border-color:var(--line)}
/* 学科强项：与 985/211 并列但视觉上区分开（虚线），提示它是"学科维度"而不是身份标签 */
.chipl.subj{color:var(--accent-ink);background:var(--ground);border:1px dashed var(--accent-line)}
/* 操作按钮：独占第一行右侧；宽度不够时**只在这一块里换行**，不会挤到下面的信息行 */
.dact{margin-left:auto;display:flex;gap:8px;align-items:center;
  flex-wrap:wrap;justify-content:flex-end;flex:1;min-width:0}
/* 多档案固定标签：同一时间只展示一个完整档案，像浏览器标签页一样切换。 */
/* 对比档案的固定条：**紧贴上方**（业务方 2026-10-21：不要留缝），
   与下方正文之间靠 padding-bottom 留出呼吸。
   ⚠️ 原来的 `margin-top:-20px` 是"当它是详情区第一个子元素时"用来抵消 padding 的；
   现在它前面还有工具条与档案头部，负边距会让它往上压、出现错位 —— 改成 0。 */
.pinned-tabs{position:sticky;top:0;z-index:22;display:flex;align-items:stretch;gap:8px;
  min-height:38px;margin:0 -24px;padding:0 24px;background:var(--surface);
  border-bottom:1px solid var(--line-2)}
.pinned-tab-list{display:flex;align-items:stretch;gap:4px;min-width:0;flex:1;
  overflow-x:auto;padding-bottom:0}
.pinned-tab{display:flex;align-items:center;gap:7px;flex:none;max-width:220px;
  padding:8px 8px 8px 11px;margin-bottom:-1px;border:1px solid var(--line);
  border-bottom:0;border-radius:7px 7px 0 0;background:var(--surface-2);
  color:var(--ink-2);cursor:pointer;font-size:calc(13px * var(--ui-fs, 1));white-space:nowrap}
.pinned-tab:hover{background:var(--accent-soft)}
.pinned-tab.on{background:var(--surface);color:var(--accent-ink);font-weight:600;
  border-color:var(--line-2);position:relative;z-index:1}
.pinned-tab .pt-name{max-width:150px;overflow:hidden;text-overflow:ellipsis}
.pinned-tab .pt-x{border:0;background:transparent;color:var(--ink-3);font-size:calc(16px * var(--ui-fs, 1));
  line-height:1;padding:1px 3px;border-radius:3px;flex:none}
.pinned-tab .pt-x:hover{background:var(--bad-soft);color:var(--bad)}
.pinned-tab-actions{flex:none;display:flex;align-items:center;gap:8px;
  align-self:stretch;background:var(--surface)}
.pinned-profile{min-width:0;padding-top:18px}

/* 档位：三个按钮，选中即改（不弹确认——上下文里一眼能看出改了什么） */
.seg{display:inline-flex;border:1px solid var(--line-2);border-radius:var(--r-s);overflow:hidden}
.seg button{
  border:0;background:var(--surface);color:var(--ink-2);padding:5px 13px;font-size:calc(13px * var(--ui-fs, 1));
  border-right:1px solid var(--line-2);
}
.seg button:last-child{border-right:0}
.seg button:hover{background:var(--ground)}
.seg button.on{background:var(--accent-soft);color:var(--accent-ink);font-weight:700;
  box-shadow:inset 0 0 0 1.5px var(--accent)}
.btn{
  border:1px solid var(--line-2);background:var(--surface);border-radius:var(--r-s);
  padding:6px 13px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink);
  /* ⚠️ 必须 flex:none + nowrap：否则工具条里按钮会被压成竖排（一个字一行） */
  flex:none;white-space:nowrap;line-height:1.5;
}
.btn:hover{border-color:var(--accent);color:var(--accent-ink)}
.btn.primary{background:var(--accent-soft);border-color:var(--accent-line);
  color:var(--accent-ink);font-weight:700}
.btn.primary:hover{background:var(--accent-hi);border-color:var(--accent);color:var(--accent-ink)}
/* 「已复核」态（2026-11-02）：按下之后按钮本身要能一眼看出来，
   天蓝底 + 深蓝字 + 前面一个对勾；悬停提示"点击撤销复核"。
   原来按下后文字变成"撤销复核"，用户反而看不出"这个人复核过了没有"。 */
.btn.reviewed{background:#e6f4fd;border-color:#9fd4f3;color:#0f6fa8;font-weight:600}
.btn.reviewed:hover{background:#d6ecfa;border-color:#7cc4ea;color:#0b5c8c}
.btn:disabled{opacity:.45;cursor:not-allowed}

/* 分节：一条细线 + 小标题，不用卡片 */
.sec{margin-top:22px}
.sec > h3{
  margin:0 0 11px;font-size:calc(13px * var(--ui-fs, 1));font-weight:600;letter-spacing:.06em;
  color:var(--ink-3);text-transform:none;border-bottom:1px solid var(--line);padding-bottom:7px;
}
/* 档位是这张档案的**判断结论** —— 全页唯一"用力"的地方。
   其它区块标题统一是 13px 灰字 + 分割线（背景/说明性质），
   这里提到正文色、加大一档、去掉分割线，并让右侧档位按钮更实。
   原则：把强调只用在一处，四周保持安静（否则每块都在喊，等于没人在喊）。*/
/* 区块标题右侧带操作（如「复制」）：标题变 flex，按钮靠右、垂直居中 */
.sec > h3.ha{display:flex;align-items:center;gap:8px}
.sec > h3.ha .h3act{margin-left:auto;display:inline-flex;gap:6px}
.sec.tier-sec{margin-top:18px}
.sec.tier-sec > h3{
  color:var(--ink);font-size:calc(15px * var(--ui-fs, 1));font-weight:650;letter-spacing:0;
  border-bottom:0;padding-bottom:0;margin-bottom:8px;
}
.tier-sec .seg button{font-size:calc(14px * var(--ui-fs, 1));padding:6px 16px}
.kv{display:grid;grid-template-columns:96px 1fr;gap:8px 14px;font-size:calc(14px * var(--ui-fs, 1))}
.kv dt{color:var(--ink-3)}
.kv dd{margin:0;color:var(--ink)}
.skill{display:flex;gap:8px;flex-wrap:wrap}
.skill span{
  padding:3px 10px;border-radius:4px;font-size:calc(13px * var(--ui-fs, 1));border:1px solid transparent;
}
/* ---------- 完整档案：正文整体放大一号（业务方 2026-10-21：字太小，看久了费眼） ----------
   只动档案详情区，不影响左侧列表与其它页面。
   放大一档（+1px）而不是两档：再大就撑破现有的行高与标签间距了。 */
#detail .ev{font-size:calc(15px * var(--ui-fs, 1));line-height:1.8}
#detail .ev b{font-size:calc(15px * var(--ui-fs, 1))}
#detail .doc{font-size:calc(15px * var(--ui-fs, 1))}
#detail .doc-n{font-size:calc(15px * var(--ui-fs, 1))}
#detail .skill span{font-size:calc(14px * var(--ui-fs, 1));padding:4px 11px}
#detail .kv{font-size:calc(15px * var(--ui-fs, 1))}
#detail .sec > h3{font-size:calc(14px * var(--ui-fs, 1))}
#detail .sec .hint{font-size:calc(13.5px * var(--ui-fs, 1))}
#detail .chipl{font-size:calc(14px * var(--ui-fs, 1))}
#detail .rk{font-size:calc(14px * var(--ui-fs, 1))}
#detail .auditbox{font-size:calc(14px * var(--ui-fs, 1))}
#detail .auditbox th{font-size:calc(13px * var(--ui-fs, 1))}
#detail .auditbox td{font-size:calc(14px * var(--ui-fs, 1));padding:6px 11px}

/* ---------- 详情页：投递来源一行 + 面试与录用一行（2026-10-28） ----------
   两块改动都出于同一个理由：**右栏是"判断一个人"的地方，视线要能顺着一条线走完**
   「是谁 → 材料从哪来 → 怎么判的 → 走到哪一步」，而不是在页面上下反复找。 */
/* 底色用**浅鼠尾草绿**，不是状态绿（--ok 那套表示"命中/通过"）：
   这一行的语义是"材料来源"，需要一个和正文灰、和状态色都不撞的第三种色，
   同时又要足够浅，不抢档位那一处的强调。
   对比度：#2f5a33 on #eef4ec ≈ 7.5:1；按钮文字同色，hover 反白。 */
.srcbar{display:flex;align-items:center;gap:12px;margin:14px 0 0;padding:9px 12px;
  background:#eef4ec;border:1px solid #dbe7d8;border-radius:var(--r);
  font-size:calc(13.5px * var(--ui-fs, 1));min-width:0;flex-wrap:wrap}
.srcbar > .srck{flex:none;color:#4b7a51;font-weight:600}
.srcbar > .srcmail{display:flex;align-items:baseline;gap:8px;min-width:0;flex:1 1 auto;
  overflow:hidden;white-space:nowrap}
/* 邮件主题是这一行里信息量最大的，必须让它先拿到宽度：
   flex:1 1 auto + min-width 保证它不会被发件人/文件名挤成几个字。 */
.srcbar .srcsub{color:#2f5a33;font-weight:600;overflow:hidden;text-overflow:ellipsis;
  white-space:nowrap;flex:1 1 auto;min-width:180px}
.srcbar .srcmeta{color:#5c7a60;flex:none;font-size:calc(13px * var(--ui-fs, 1));max-width:18ch;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
/* 同一封邮件可能带 2 份以上简历（2026-11-05 业务方反馈“显示共两份、在线打开只有一个”）。
   一份时和原来一样贴在右侧；多份时整块换到第二行，逐份列出，每份都有自己的打开/下载。 */
.srcbar > .srcfiles{flex:none;display:flex;flex-direction:column;gap:5px;min-width:0;
  border-left:1px solid #cfe0cc;padding-left:12px}
.srcbar > .srcfiles.many{flex:1 1 100%;border-left:0;padding-left:0;margin-top:1px;
  padding-top:7px;border-top:1px solid #d3e2d0}
.srcbar > .srcfiles .srccount{max-width:none;color:#4b7a51;font-weight:600}
.srcbar > .srck .subcount{margin-left:8px;padding:1px 8px;border-radius:999px;
  font-weight:650;font-size:calc(13px * var(--ui-fs, 1));color:var(--accent);background:var(--accent-soft);
  white-space:nowrap;opacity:1}
/* 有“相同简历重复投递”时用暖色：这是 HR 该注意到的信号，不该和普通次数一个观感 */
.srcbar > .srck .subcount.dup{color:var(--warn);background:var(--warn-soft)}
.srcbar .srcfile{display:flex;align-items:center;gap:6px;min-width:0;
  flex-wrap:wrap;row-gap:4px}
/* 投递记录（2026-11-25）：同一份简历的多次投递时间都列在这行上，
   时间用等宽数字、左对齐，便于竖着扫。
   "当前"用强调色，"重复简历"用暖色，与标题里的重复投递提示同一套语义。 */
.srcbar .srcfile .srcwhen{max-width:none;min-width:8.5ch;color:#5c7a60;
  font-variant-numeric:tabular-nums;white-space:nowrap}
.srcbar .srcfile .srcnow{max-width:none;color:var(--accent);font-weight:650}
.srcbar .srcfile .srcdup{max-width:none;color:var(--warn);background:var(--warn-soft);
  padding:0 7px;border-radius:999px;font-weight:600}
.srcbar .srcfile .fn{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  color:#3c6b41;max-width:20ch}
.srcbar > .srcfiles.many .srcfile{width:100%}
.srcbar > .srcfiles.many .srcfile .fn{max-width:40ch;flex:0 1 auto}
.srcbar > .srcfiles.many .srcfile .btn:first-of-type{margin-left:auto}
/* 按钮跟着这一行的绿走：默认白底绿字，hover 反白。
   不用 btn.primary（那是蓝色的"主操作"语义），这里只是同一族里的次级动作。 */
.srcbar .btn{height:26px;padding:0 9px;font-size:calc(13px * var(--ui-fs, 1));background:#fff;
  border:1px solid #bcd4b9;color:#2f5a33;border-radius:var(--r-s)}
.srcbar .btn:hover{background:#2f5a33;border-color:#2f5a33;color:#fff}

.ivsec{margin-top:20px}
.ivrow{display:flex;align-items:flex-start;gap:14px;flex-wrap:wrap}
.ivrow + .ivrow{margin-top:14px;padding-top:14px;border-top:1px solid var(--line)}
.ivrow .fld{display:inline-flex;flex-direction:column;align-items:flex-start;gap:4px}
.ivrow .fl{font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink-3);white-space:nowrap}
/* 面试单位**独占一整行**：它要能并排放下三个单位名 + 一个"继续添加"输入框，
   宽度不够就只能在框里换行，反而更难读。其余四项（日期/时段/方式/结论）
   在下一行并排 —— 这样不论窗口多宽，这块永远是整齐的两行，不会因为
   结论的提示文字长而被挤到第三行。 */
.ivrow .fld-wide{flex:1 1 100%;min-width:100%;align-self:stretch}
.ivrow input,.ivrow select{height:34px;padding:0 9px;font-size:calc(14.5px * var(--ui-fs, 1));
  border:1px solid var(--line-2);border-radius:var(--r-s);background:var(--surface);color:var(--ink)}
.ivrow input[type="date"]{width:152px}
.ivrow #ivSlot{width:156px}
.ivrow #ivMode{width:118px}
.ivrow #ivPlace{width:170px}
.ivrow #obStatus{width:118px}
/* 面试单位：一个框里能并排放下三个单位名（每个约 5-7 字）+ 一个"继续添加"输入 */
.ivrow .multi{width:100%;min-height:34px;padding:4px 6px;gap:6px;
  border:1px solid var(--line-2);border-radius:var(--r-s);background:var(--surface)}
.ivrow .multi input{height:26px;border:0;background:transparent;padding:0 4px;min-width:150px;flex:1}
.ivrow .multi input:focus{outline:none}
/* 结论 = 徽标 + 下拉 + 「清空结论」，三者同一行（见 outcomeField 的说明） */
.ivrow .ivout{display:inline-flex;align-items:center;gap:8px;min-height:34px}
.ivrow .ivout .btn{height:34px;padding:0 11px}
.ivrow .mchip{font-size:calc(13.5px * var(--ui-fs, 1));padding:3px 8px;border-radius:4px;background:var(--accent-soft);
  color:var(--accent-ink);border:1px solid var(--accent-line);white-space:nowrap}

/* 「quiet」区块：证据类内容压小一号，把强调留给档位 */
#detail .sec.quiet{margin-top:16px}
#detail .sec.quiet > h3{font-size:calc(13px * var(--ui-fs, 1));letter-spacing:.04em}
#detail .sec.quiet .sum{font-size:calc(14px * var(--ui-fs, 1));font-weight:500;line-height:1.6}
#detail .sec.quiet .ev{font-size:calc(13px * var(--ui-fs, 1));line-height:1.6;padding:6px 9px;margin-top:6px}
#detail .sec.quiet .ev b{font-size:calc(13px * var(--ui-fs, 1))}
#detail .sec.quiet .skill span{font-size:calc(13px * var(--ui-fs, 1));padding:2px 9px}
.skill .hit{color:var(--ok);background:var(--ok-soft);border-color:var(--ok-line)}
.skill .miss{color:var(--warn);background:var(--warn-soft);border-color:var(--warn-line)}
.skill .plain{color:var(--ink-2);background:var(--ground);border-color:var(--line)}
.ev{
  margin-top:8px;font-size:calc(14px * var(--ui-fs, 1));color:var(--ink-2);background:var(--ground);
  border-left:2px solid var(--line-2);border-radius:0 4px 4px 0;padding:7px 10px;
}
.ev b{color:var(--ink);font-weight:600}
.sum{
  font-size:calc(15px * var(--ui-fs, 1));color:var(--ink);font-weight:500;line-height:1.65;
}
.bar2{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:6px 0}
.lbl2{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3)}
/* 字段分组卡片：把"面试安排 / 面试结论 / 录用与入职"按语义分开，
   底色 + 组标题让一眼能看出这几项各管什么（业务方 2026-10-21 反馈：
   原来十几个控件堆在两行里，日期时段方式都没标签，看不出是干什么的）。*/
/* 分组只靠**一层底色**表达（业务方 2026-10-21 要求"按分类用底色分离"）。
   原来底色 + 1px 边框 + 圆角同时在说"这是一个组"，三重表达同一件事；
   底色已经够，边框去掉 —— 少一件装饰，分组关系反而更清楚。*/
.fgroup{background:var(--surface-2);border-radius:var(--r);padding:10px 12px;margin:8px 0}
.fgroup > h4{margin:0 0 8px;font-size:calc(13px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2)}
.frow{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.frow + .frow{margin-top:8px}
.fld{display:inline-flex;align-items:center;gap:5px}
.fld > .fl{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3);white-space:nowrap}
/* 面试安排与结论放在同一块里左右排：左=事实记录，右=判断结果。 */
/* 面试提纲：问题按序号排、考察意图用灰字紧随其后（原来是一整段 JSON 原文） */
.ivqwrap{background:var(--surface-2);border-radius:var(--r);padding:10px 14px}
.ivqh{font-size:calc(13px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2);margin-bottom:8px}
.ivq{margin:0;padding-left:20px;display:grid;gap:11px}
.ivq li{font-size:calc(14px * var(--ui-fs, 1));line-height:1.7;color:var(--ink)}
.ivq li::marker{color:var(--accent-ink);font-weight:600}
.ivq-q{color:var(--ink)}
.ivq-w{color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1));margin-top:3px}
/* 操作记录：折叠头做成一条明确可点的横条（箭头 + 条数 + 底色），
   而不是一行灰字。展开才铺表格 —— 平时不该占版面，但必须看得出"这里能点开"。 */
.auditbox{border:1px solid var(--line-2);border-radius:var(--r-s);background:var(--surface)}
.auditbox > summary{
  list-style:none;cursor:pointer;display:flex;align-items:center;gap:7px;
  padding:7px 11px;font-size:calc(13px * var(--ui-fs, 1));font-weight:600;color:var(--accent-ink);
  background:var(--accent-soft);border-radius:calc(var(--r-s) - 1px);
}
.auditbox > summary::-webkit-details-marker{display:none}
.auditbox > summary:hover{filter:brightness(.97)}
.audit-arrow{display:inline-block;transition:transform .15s ease;font-size:calc(11px * var(--ui-fs, 1))}
.auditbox[open] > summary{border-radius:calc(var(--r-s) - 1px) calc(var(--r-s) - 1px) 0 0}
.auditbox[open] .audit-arrow{transform:rotate(90deg)}
.audit-n{margin-left:auto;font-weight:600;color:var(--ink-2);font-size:calc(12px * var(--ui-fs, 1))}
.auditbox > table{width:100%;border-collapse:collapse;font-size:calc(13px * var(--ui-fs, 1));padding:0}
.auditbox th{text-align:left;padding:7px 11px 4px;font-size:calc(12px * var(--ui-fs, 1));font-weight:600;
  color:var(--ink-3);border-bottom:1px solid var(--line)}
.auditbox th:last-child,.auditbox td:last-child{width:80px}
.auditbox td{padding:5px 11px;border-bottom:1px solid var(--line);vertical-align:top}
.auditbox td.t{white-space:nowrap;color:var(--ink-2)}
.auditbox tbody tr:last-child td{border-bottom:0}
.auditbox #auditNote{padding:0 11px 8px;margin-top:0}
.iv-split{display:grid;grid-template-columns:1fr;
  gap:0;align-items:stretch}
/* 上下排列（业务方 2026-10-21）：左右两列时「面试安排」内容多占满左列、
   「面试结论」只有一行，右边空一大片，是卡片套件的通病 —— 格子对齐了但内容量不匹配。
   改成上下：各自按内容占高，中间用一条横线分隔。 */
.iv-col{min-width:0;padding:2px 0}
.iv-col + .iv-col{margin-top:10px;padding-top:10px;border-top:1px solid var(--line)}
.iv-col > h4{margin:0 0 8px;font-size:calc(13px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2)}
/* 招聘进度：节点 + 连线，蓝色表示已经走过的阶段 */
.hireprog{display:flex;align-items:flex-start;margin:16px 0 24px;padding:2px 2px 4px}
.hp-steps{display:flex;align-items:flex-start;width:100%}
.hp-step{position:relative;flex:1;min-width:0;display:flex;flex-direction:column;
  align-items:center;text-align:center;padding-top:2px}
.hp-step::before{content:'';position:absolute;top:7px;right:50%;width:100%;height:2px;
  background:var(--line-2);z-index:0}
.hp-step.first::before{right:50%;width:50%}
.hp-step.done::before{background:var(--accent)}
.hp-dot{position:relative;z-index:1;width:12px;height:12px;border-radius:50%;
  background:var(--line-2);transition:transform .2s ease}
.hp-step.done .hp-dot{background:var(--accent)}
/* 放大用 transform：不改变节点占位，所有阶段名才会落在同一条基线上。 */
.hp-step.current .hp-dot{transform:scale(1.33);box-shadow:0 0 0 4px var(--accent-soft)}
/* 面试不通过 / 拒签 / 毁约：停在当前节点，红点里画 × */
.hp-step.rejected .hp-dot{display:flex;align-items:center;justify-content:center;
  background:var(--bad);transform:scale(1.33);box-shadow:0 0 0 4px var(--bad-soft)}
.hp-step.rejected .hp-dot::after{content:'×';color:#fff;
  font-size:calc(11px * var(--ui-fs, 1));line-height:1;margin-top:-1px}
.hp-step.rejected.current .hp-dot{transform:scale(1.5)}
.hp-step.rejected .hp-label{color:var(--bad);font-weight:600}
.hp-label{margin-top:8px;max-width:100%;overflow:hidden;text-overflow:ellipsis;
  white-space:nowrap;font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.4;
  color:var(--ink-3)}
.hp-step.done .hp-label{color:var(--ink-2)}
.hp-step.current .hp-label{color:var(--accent-ink);font-weight:600}
.hp-step.rejected .hp-label,.hp-step.rejected.current .hp-label{color:var(--bad);font-weight:600}
@media (max-width:720px){
  .hp-label{font-size:calc(12.5px * var(--ui-fs, 1))}
}
/* 教育经历紧贴姓名展示，不做折叠；第一学历与最高学历都保留编辑入口。 */
.edu-band{margin-top:12px;padding:11px 0 12px;border-top:1px solid var(--line);
  border-bottom:1px solid var(--line)}
.edu-band-head{display:flex;align-items:center;justify-content:space-between;gap:10px;
  margin-bottom:0}
.edu-band-head h3{margin:0 0 16px;font-size:calc(18px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.015em;
  color:var(--ink);width:100%;border-bottom:1px solid var(--line);padding-bottom:11px}
.edu-list{display:grid;gap:5px}
/* 教育经历固定一行：左侧内容不换行（太长时学校/专业省略），右侧时间段独立成列。
   起止时间只在右侧占位，不能把整行撑成两行或撑高。 */
.edu-line{display:grid;grid-template-columns:minmax(0,1fr) auto;
  align-items:center;gap:14px;min-height:28px;font-size:calc(16px * var(--ui-fs, 1));padding:1px 0;
  container-type:inline-size}
/* 窄卡片里只保留第一个院校标签（985/211），避免排名标签被裁成半截；
   宽屏（如两栏布局里的通栏 858px）仍然显示全部标签。 */
@container (max-width: 600px){
  .edu-main > .edu-tags > :not(:first-child){display:none}
}
.edu-main{display:flex;align-items:center;gap:11px;min-width:0;
  flex-wrap:nowrap;overflow:hidden}
.edu-main > .edu-degree{flex:none;white-space:nowrap}
.edu-main > .edu-school{flex:none;white-space:nowrap}
.edu-main > .edu-major{flex:none;white-space:nowrap}
.edu-main > .edu-tags{flex:0 1 auto;min-width:0;flex-wrap:nowrap;overflow:hidden}
.edu-main > .edu-tags > *{flex:none;white-space:nowrap}
.edu-line .chipl{font-size:calc(12.5px * var(--ui-fs, 1));padding:2px 8px;line-height:1.5}
.edu-line .rk{font-size:calc(12.5px * var(--ui-fs, 1));padding:2px 8px;line-height:1.5}
.edu-period{font-size:calc(16.5px * var(--ui-fs, 1));color:var(--ink);font-weight:500;white-space:nowrap;
  font-variant-numeric:tabular-nums;line-height:1.5;flex:none;padding:1px 4px;
  margin-right:1em}
.edu-period.missing{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink);font-weight:400;opacity:1;
  border-bottom:1px dashed var(--line-2)}
.edu-period-edit{display:grid;grid-template-columns:1fr auto 1fr;
  align-items:center;gap:8px}
.edu-period-edit input{width:100%;min-width:0;height:34px;padding:0 10px;
  border:1px solid var(--line-2);border-radius:var(--r-s);
  background:var(--surface);font:inherit;outline:none}
.edu-period-edit input:focus{border-color:var(--accent);
  box-shadow:0 0 0 3px var(--accent-soft)}
.edu-period-edit .dash{color:var(--ink-3)}
/* 时间线提示：教育断档用暖色，在读期间工作用强调色；一条一行，不折叠 */
.edu-issues{margin-top:10px;display:grid;gap:6px}
.edu-issue{font-size:calc(13px * var(--ui-fs, 1));line-height:1.6;
  padding:7px 10px;border-radius:8px;border:1px solid var(--warn-line);
  background:var(--warn-soft);color:var(--warn)}
.edu-issue.work{border-color:var(--accent-line);background:var(--accent-soft);
  color:var(--accent-ink)}
.edu-degree{font-size:calc(15px * var(--ui-fs, 1));color:var(--ink);font-weight:500}
/* 荣誉/论文/专利：分类名用强调色加粗，条目名也加粗，出处保持常规 ——
   原来整行一个灰度，扫一眼分不出"是什么"和"凭什么"（业务方 2026-10-21）。 */
#detail .sec .ev b{color:var(--accent-ink);font-weight:650}
/* 每条荣誉做成一个浅色块：这篇档案里它是"加分事实"，不该和普通正文一个观感 */
.honosec .ev{background:var(--surface-2);border-radius:var(--r-s);
  padding:7px 11px;margin-top:6px;line-height:1.7}
/* 荣誉/论文/专利逐条展示：序号放在行内，不额外缩进正文，
   保证内容左右宽度与其他分区一致。 */
.honosec .honor-list{margin:5px 0 0;padding-left:0;list-style-position:inside}
.honosec .honor-list li{margin:2px 0;line-height:1.7;overflow-wrap:anywhere;
  word-break:break-word}
.honosec .honor-list li::marker{color:var(--ink-3);font-weight:500}
/* 项目经历（v4.0.18）：AI 短摘要，不是简历原文。
   方向总结用强调底高亮，项目本身一条一块；摘要固定两行，避免长文把档案拉得很长。 */
.projectsec .ai-tag{display:inline-block;margin-left:8px;padding:1px 7px;
  border-radius:999px;background:var(--warm-soft);border:1px solid var(--warm-line);
  color:var(--warm);font-size:calc(11.5px * var(--ui-fs, 1));font-weight:600;vertical-align:2px}
.proj-dir{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;
  padding:8px 11px;margin:2px 0 10px;border-radius:var(--r-s);
  background:var(--warm-soft);border:1px solid var(--warm-line);line-height:1.65}
.proj-dir span{font-size:calc(12px * var(--ui-fs, 1));color:var(--warm);font-weight:650;flex:none}
.proj-dir b{font-size:calc(14.5px * var(--ui-fs, 1));color:var(--ink);font-weight:650}
.proj-list{display:flex;flex-direction:column;gap:8px}
.proj-item{padding:9px 12px;border-left:3px solid var(--accent-line);
  background:var(--surface-2);border-radius:0 var(--r-s) var(--r-s) 0}
.proj-name{font-size:calc(14px * var(--ui-fs, 1));font-weight:650;color:var(--ink);line-height:1.5;
  overflow-wrap:anywhere}
.proj-sum{font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink-2);line-height:1.65;margin-top:2px;
  display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;
  overflow:hidden;overflow-wrap:anywhere}
.projectsec .proj-loading{padding:4px 0 2px}
/* 四六级那一行：标签名加粗，值用同一套淡灰可点控件 */
.honosec .cetrow b{color:var(--accent-ink);font-weight:650}
/* v5.1.1：未填时只占一行高度。原来 .edv 继承 1.7 行高 + 空值伪元素，
   在四六级/证书这一行会被撑成一个很高的浅蓝块（业务方截图反馈）。 */
.honosec .cetrow{display:flex;align-items:center;flex-wrap:wrap;gap:4px}
.honosec .cetrow .edv{vertical-align:middle;margin-left:2px;
  height:24px;min-height:24px;padding:0 8px;line-height:1.15}
.honosec .cetrow .edv.empty{height:24px;min-height:24px;line-height:1.15}
.honosec .cetrow .edv.empty::after{line-height:1}
.honosec .cetrow select{height:26px;min-height:26px;padding:0 8px;
  font-size:calc(13.5px * var(--ui-fs, 1));line-height:1.2}
/* 教育经历里可点的学校/专业：虚下划线提示"这里能改"，与基本信息那套淡灰可点击一致 */
.edu-click{cursor:pointer;border-bottom:1px dashed transparent;border-radius:2px}
.edu-click:hover{background:var(--accent-soft);border-bottom-color:var(--accent-line);
  color:var(--accent-ink)}
.edu-school{font-weight:600;color:var(--ink);overflow-wrap:anywhere}
.edu-major{font-size:calc(15.5px * var(--ui-fs, 1));color:var(--ink);overflow-wrap:anywhere}
.edu-tags{display:inline-flex;align-items:center;gap:5px;flex-wrap:wrap}
.edu-edit{display:grid;grid-template-columns:minmax(170px,1.25fr) 112px minmax(150px,1fr) minmax(140px,1fr);
  gap:10px;align-items:start;margin-top:8px;padding-top:8px;border-top:1px dashed var(--line)}
/* ---- 淡灰可点击的字段：点一下才变输入框 ----
   业务方 2026-10-21：档案里常驻一排编辑框，看着像"待填的表单"，
   可这些字段平时九成时候只是"看一眼"。默认显示淡灰文本、点击才进入编辑，
   页面立刻安静下来，需要改的字段再点开。 */
.edv{display:inline-flex;align-items:center;gap:4px;min-width:56px;padding:2px 8px;
  border:1px solid transparent;border-radius:4px;background:var(--surface-2);
  color:var(--ink-2);font-size:calc(14px * var(--ui-fs, 1));cursor:text;max-width:100%}
.edv:hover{background:var(--accent-soft);color:var(--ink);border-color:var(--accent-line)}
.edv.empty{color:var(--ink-3)}
.edv.empty::after{content:'未填';font-size:calc(13px * var(--ui-fs, 1))}
.edv .edv-txt{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:240px}
.edu-field{display:grid;gap:4px;min-width:0}
/* ⚠️ 只作用于**第一个**子 span（那是字段名）。
     写成 `.edu-field > span` 会把里面的 `.edv`（淡灰可点击值）也套上
     11.5px 灰字 —— 值就比标签还小，看着像没内容（业务方 2026-10-21 截图）。 */
.edu-field > span:first-child{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);line-height:1.4}
.edu-field input,.edu-field select{width:100%;min-width:0;height:32px;padding:0 9px;
  border:1px solid var(--line-2);border-radius:var(--r-s);background:var(--surface);font:inherit}
.edu-field input:focus,.edu-field select:focus{border-color:var(--accent);
  box-shadow:0 0 0 3px var(--accent-soft);outline:none}
@media (max-width:1180px){
  /* .iv-split 现在默认就是上下单列，无需再覆盖；
     .edu-line 是 flex 内联，窄屏只把编辑组收成两列。 */
  .edu-edit{grid-template-columns:1fr 1fr}
  .detail-toolbar{padding:10px 18px}
  .detail-toolbar .dact{justify-content:flex-start}
  .ovrow,.ovgrid,.profile-layout{grid-template-columns:1fr}
  .ana-workbench{grid-template-columns:1fr}
  .ovgrid > .ov-span2,.profile-layout > .profile-wide,
  .profile-layout > .dupwarn,.profile-layout > .quality,
  .profile-layout > .edu-band{grid-column:auto}
}
/* ⚠️ 这条**必须限定在详情区**：写成裸 `textarea` 会把助手输入框也管住
   （max-width:760px → 助手框被压到 760 宽，发送键就跑到框外面去了）。 */
/* 行长控制：760px 在 14px 字号下约 54 个中文字，偏长（技能口径：正文 < 80 字符的换行节奏，
   中文按 45~60 字/行更稳）。收到 640px，备注这种自由文本读起来更顺。 */
#detail textarea{
  width:100%;max-width:640px;padding:8px 10px;border:1px solid var(--line-2);
  border-radius:var(--r-s);background:var(--surface);resize:vertical;font:inherit;outline:none;
}
textarea:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.stats{display:grid;grid-template-columns:repeat(auto-fill,minmax(132px,1fr));gap:10px}
.stat{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:9px 12px}
.stat-n{font-size:calc(21px * var(--ui-fs, 1));font-weight:600;line-height:1.2}
.stat-l{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);margin-top:1px}
.stat-h{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);margin-top:2px}
.todo{display:flex;gap:10px;padding:9px 0;border-bottom:1px solid var(--line)}
.todo:last-child{border-bottom:0}
.todo-i{color:var(--ink-3);font-size:calc(12px * var(--ui-fs, 1));font-weight:600;min-width:14px;padding-top:2px}
.todo-t{font-size:calc(14px * var(--ui-fs, 1));font-weight:600}
.todo-w{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);margin-top:2px}
.todo-a{font-size:calc(13px * var(--ui-fs, 1));color:var(--accent-ink);margin-top:2px}
.doc{display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px dashed var(--line);font-size:calc(14px * var(--ui-fs, 1))}
.doc:last-child{border-bottom:0}
.doc-n{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.doc-a{flex:none;display:flex;gap:6px}
.hint{color:var(--ink-3);font-size:calc(14px * var(--ui-fs, 1))}
.flagbad,.flagwarn,.flagneutral{display:inline-flex;align-items:center;border-radius:4px;
  padding:1px 6px;font-size:calc(12px * var(--ui-fs, 1));line-height:1.55;white-space:nowrap}
.flagbad{color:var(--bad);background:var(--bad-soft);border:1px solid var(--bad-line)}
.flagwarn{color:var(--warn);background:var(--warn-soft);border:1px solid var(--warn-line)}
.flagneutral{color:var(--ink-2);background:var(--surface-2);border:1px solid var(--line)}
.quality{border-left:3px solid var(--warn);background:var(--warn-soft);padding:8px 11px;
  border-radius:5px;margin:8px 0;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2)}
.quality.bad{border-left-color:var(--bad);background:var(--bad-soft)}
.rawbox{margin-top:8px;border:1px solid var(--line);border-radius:6px;background:var(--surface)}
.rawbox > summary{cursor:pointer;padding:7px 10px;font-size:calc(13px * var(--ui-fs, 1));color:var(--accent-ink);
  background:var(--accent-soft);border-radius:5px;font-weight:600}
.rawbox pre{margin:0;padding:10px 12px;max-height:420px;overflow:auto;white-space:pre-wrap;
  overflow-wrap:anywhere;background:var(--surface);font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.65}
.skill{display:flex;flex-wrap:wrap;gap:6px}
.skill > span{border:1px solid var(--line);background:var(--surface-2);
  border-radius:4px;padding:2px 7px;font-size:calc(12.5px * var(--ui-fs, 1))}
.skill .hit{color:var(--ok);background:var(--ok-soft);border-color:var(--ok-line)}
.skill .miss{color:var(--bad);background:var(--bad-soft);border-color:var(--bad-line)}
.skill .plain.unverified{color:var(--ink-3);background:transparent;border-style:dashed}
.toast{
  position:fixed;left:50%;bottom:26px;transform:translateX(-50%);z-index:260;
  background:var(--ink);color:#fff;padding:9px 16px;border-radius:8px;font-size:calc(13px * var(--ui-fs, 1));
  opacity:0;pointer-events:none;transition:opacity .18s;
}
.toast.on{opacity:1}
/* 提示分四种语气（2026-10-20）。原来只有一个样式，于是 `toast(msg,'warn')`
   的第二个参数被**静默丢弃**——"保存失败"和"已保存"长得一模一样，
   出错时根本看不出来。写代码时传了 kind 却没生效，比根本不支持更坑。 */
.toast.ok{background:var(--ok-ink,var(--ok));color:#fff}
.toast.warn{background:var(--warn-soft);color:var(--warn);border:1px solid var(--warn-line)}
.toast.danger{background:var(--bad);color:#fff}
.toast.info{background:var(--ink);color:#fff}

/* ---------------- 页内确认弹窗 ----------------
   为什么不用浏览器原生 confirm()：原生那个是浏览器画的框，样式、字号、按钮文案都不可控，
   换台机器/换个浏览器长得就不一样，而且它挡住整个应用、看不出正在确认的是哪件事。
   HR 看到"网页弹出的框"而不是"这个系统的框"。 */
/* 普通业务弹窗必须压在设置弹窗之上：设置里的“新建模板 / 编辑模板 / 确认”
   打开的是同一个 `#mask`，如果它还在 60，就会被 settingsmask(120) 盖住。 */
.mask{position:fixed;inset:0;z-index:140;background:rgba(31,35,41,.36);display:none;
  align-items:center;justify-content:center}
.mask.on{display:flex}
.dlg{background:var(--surface);border-radius:10px;box-shadow:0 16px 48px rgba(31,35,41,.20);
  padding:22px 24px;width:min(560px,calc(100% - 48px))}
/* 宽体弹窗（编辑邮件模板用）：560px 装不下富文本编辑器 —— 正文区只剩一条缝，
   工具栏还要换行，等于没法排版。宽到 940px 并限高，内容超出在弹窗内滚动。 */
.dlg.wide{width:min(940px,calc(100% - 48px));max-height:calc(100vh - 56px);overflow-y:auto}
.dlg.wide .crow{display:block}
.dlg.wide .crow > label{display:block;width:auto;margin-bottom:4px;padding-top:0}
/* ⚠️ `.cinput` 是 flex 容器，只有 input/select/textarea 才带 `flex:1`；
   富文本编辑器是 `<div class="richeditor">`，拿不到那条规则 → 宽度塌成内容宽（实测 26px）。
   这里显式铺满，工具栏也一起占整行。 */
.dlg.wide .crow > .cinput{display:block;width:100%}
.dlg.wide .cinput > .mtool{width:100%;margin-bottom:6px}
.dlg.wide .cinput > .richeditor{width:100%;box-sizing:border-box;
  min-height:300px;max-height:46vh;overflow-y:auto}
.dlg.wide .cinput > input,.dlg.wide .cinput > select{width:100%;box-sizing:border-box}
.dlg h3{margin:0 0 12px;font-size:calc(18px * var(--ui-fs, 1));font-weight:600;position:relative;padding-right:26px}
.dlg-x{position:absolute;right:0;top:-2px;font-size:calc(21px * var(--ui-fs, 1));font-weight:400;color:var(--ink-3);
  cursor:pointer;line-height:1;padding:2px 5px;border-radius:4px}
.dlg-x:hover{color:var(--ink);background:var(--surface-2)}
.btn.busy{border-color:var(--accent-line);color:var(--accent-ink);background:var(--accent-soft)}
.dlg .db{line-height:1.8;font-size:calc(15px * var(--ui-fs, 1));white-space:pre-wrap;color:var(--ink)}
.dlg .dbar{display:flex;gap:8px;justify-content:flex-end;margin-top:20px}
/* 下载初筛简历：时间段选择（v4.0.19） */
.bundle-dates{display:flex;gap:14px;flex-wrap:wrap;margin:12px 0}
.bundle-dates label{display:flex;flex-direction:column;gap:5px;font-size:calc(13px * var(--ui-fs, 1));
  color:var(--ink-2);min-width:180px}
.bundle-dates input{height:36px;padding:0 10px;border:1px solid var(--line-2);
  border-radius:var(--r-s);background:var(--surface);font:inherit;color:var(--ink)}
.bundle-dates input:focus{border-color:var(--accent);outline:none;
  box-shadow:0 0 0 3px var(--accent-soft)}
.bundle-last{margin-top:4px;padding:9px 11px;border-radius:var(--r-s);
  background:var(--surface-2);color:var(--ink-2);font-size:calc(13px * var(--ui-fs, 1));line-height:1.6}
/* ---- 按钮变体：**全部照搬原版**（ui.py 的同名规则）----
   原版的规矩（业务方 2026-10-14 定）：
     · 导入/收取组 = **浅蓝底深蓝字**（btn-primary）且**加大一档**（btn-lg）——每日常用动作；
     · 下载/导出组 = **浅绿底深绿字**（btn-green）——与导入组区分动作类别：**蓝=收进来，绿=发出去**；
     · 危险动作 = **白底灰边红字**（btn-danger），hover 才变红底 —— 一眼不吓人，但点之前清楚；
     · 主按钮一律浅底深字（HR 反馈"深底浅字看不清"）。 */
.btn-primary{background:var(--accent-soft);border-color:var(--accent);color:var(--accent-ink);font-weight:600}
.btn-primary:hover{background:var(--accent-hi);border-color:var(--accent-ink);color:var(--accent-ink)}
.btn-green{background:var(--ok-soft);border-color:var(--ok-line);color:var(--ok)}
.btn-green:hover{background:var(--ok-hi);border-color:var(--ok);color:var(--ok)}
.btn-ok{background:var(--ok);border-color:var(--ok);color:var(--surface);font-weight:600}
.btn-ok:hover{background:var(--ok);border-color:var(--ok);color:var(--surface)}
.btn-danger{background:var(--surface);border-color:var(--line-2);color:var(--bad);font-weight:600}
.btn-danger:hover{background:var(--bad-soft);border-color:var(--bad);color:var(--bad)}
.btn-lg{padding:9px 18px;font-size:calc(15px * var(--ui-fs, 1))}

/* ---------------- 动效：只回应动作，不做装饰性入场 ----------------
   判断标准只有一条：**这段动画是不是在回答"你刚才做了什么"**。
     是 → 留：切换候选人（右栏淡入，表示"换人了"）、改档成功（档位按钮脉动）、
              选中行高亮条过渡（眼睛能跟上"选中的是谁"）。
     否 → 删：逐行 stagger 淡入、hover 放大、无限脉动 —— 这三样是"看起来像 AI 做的"
              页面的典型信号，对这个每天盯几小时的内部工具也只有干扰。
   全部尊重 prefers-reduced-motion。 */
@keyframes v2in{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
@keyframes v2pulse{0%{transform:scale(1)}45%{transform:scale(1.1)}100%{transform:scale(1)}}
/* ⚠️ 操作条**不参与**这个入场动画（2026-10-28）：v2in 的起始帧带
   `transform: translateY(5px)`，而 sticky 元素一旦有 transform，就会整体下移 5px ——
   表现为"常驻条上方露出 5px 的缝，下面的档案内容从缝里透出来"。 */
.detail.swap > *:not(.detail-toolbar){animation:v2in .17s cubic-bezier(.2,.7,.3,1) both}
.pulse{animation:v2pulse .32s ease-out}
@media (prefers-reduced-motion: reduce){
  .detail.swap > *, .pulse{animation:none!important}
  .row,.bar{transition:none!important}
  /* 登录页（v3.2）：位移/缩放/抖动全部去掉，**只留淡入淡出**。
     为什么还留淡入：它不引起前庭反应（没有位移），却仍然是"从无到有"的
     必要提示；全砍掉就退回原来的硬切了。星图的逐帧动画由 JS 侧关掉
     （见 startLoginNet 里的 NET_REDUCED 判断），这里管不到 canvas 内容。 */
  .loginwrap.enter .loginbox,.loginbox.shake,.loginerr.on{animation-name:loginFade!important}
  .loginbox.leaving{animation-name:loginFadeOut!important}
  .loginbtn.busy .loginico circle{animation:none!important}
  .loginbtn.done .loginico path{animation:none!important;stroke-dashoffset:0}
  body > .side,body > .main{transition:opacity .2s ease!important}
  body.locked > .side,body.locked > .main{transform:none!important}
}
@keyframes loginFade{from{opacity:0}to{opacity:1}}
@keyframes loginFadeOut{from{opacity:1}to{opacity:0}}

/* ---------------- 登录页（v3.0.3） ---------------- */
/* 只负责"拦住界面"。刻意不用卡片堆叠的营销式排版：这是一个每天要用、
   且只在登录时出现一次的东西，越平静越好。 */
/* 登录页背景：西北有色金属研究院大楼（v3.1.3）。
   三层叠出"融合"效果，而不是把图片压暗了事：
     ① 底图 —— 固定、cover、轻微放大，避免边缘露白；
     ② 白色蒙版 —— 从左上到右下由 .93 → .72 渐变，
        让登录框所在的中央区域更亮、四周稍暗，视线自然收到中间；
     ③ 一层极淡的品牌蓝斜向光晕，把画面和企业色连起来。
   `background-attachment:fixed` 在小窗口下会有滚动残影，这里不用它。 */
.loginwrap{
  position:fixed;inset:0;z-index:200;display:flex;align-items:center;justify-content:center;
  overflow:hidden;                 /* 星图 canvas 贴边，不让它把页面撑出滚动条 */
  transition:opacity .28s ease;    /* 退场时整层淡出，与登录框的放大同时进行 */
  background:
    linear-gradient(135deg, rgba(255,255,255,.93) 0%, rgba(255,255,255,.78) 45%,
                    rgba(238,244,255,.72) 100%),
    radial-gradient(circle at 72% 28%, rgba(51,112,255,.10), transparent 58%),
    url("/login-bg.jpg") center 42% / cover no-repeat,
    linear-gradient(160deg, #eef2f8 0%, #e6ecf6 100%);   /* 图缺失时的兜底 */
}
/* 窄屏（手机/小窗）：图会显得太挤，改成从顶部对齐并加深蒙版 */
@media (max-width: 720px){
  .loginwrap{background-position:center top, 72% 28%, center top, center;}
  .loginwrap{background-blend-mode:normal;}
}
/* 没登录：把整个应用区藏起来（遮罩之下的内容不该被看到/被读屏念出来）。
   用 opacity+transform 而不是原来的 visibility:hidden —— 后者是硬切，
   登录成功后没法淡入（见上面 body.locked 那条）。 */
.loginwrap[hidden]{display:none}
/* 人才星图（v3.2）：登录框之下的一层 canvas。
   注意层级：canvas 是 .loginwrap 的**子元素**，所以它一定画在 .loginwrap
   自己的背景（照片 + 白色渐变蒙版）**之上**——元素背景永远在子元素下面。
   换句话说，粒子是直接压在白色蒙版上画的，不会被蒙版压淡；
   "若隐若现"是靠代码里那几个低 alpha 值（点 .5、线 .3）做出来的，
   不是靠遮罩。改 alpha 时心里要有这个数。
   语义上它不是随便的科技感——这是个人才库，"点与点连成网"就是人才关系网。
   为什么用 canvas 而不是一堆 DOM 点：60 个点 + 每帧连线，DOM 方案要写
   上千个元素并每帧改样式，在这类办公机（集显/远程桌面）上必掉帧。 */
#loginNet{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:0}

/* ---- 登录框动效（v3.2）----
   三段，各回答一个问题：
     入场  "界面出来了"  → 淡入 + 上浮 8px（只动 opacity/transform，走合成层）
     失败  "密码不对"    → 横向轻抖，不用读字也知道错在哪
     成功  "进去了"      → 框放大淡出 + 整层淡出 + 应用区从 97% 推开
   入场只做一次（靠 .loginwrap.enter 类控制），401 把登录页叫回来时不重播 ——
   会话过期被弹回来时用户是着急的，这时候再让他等 280ms 是帮倒忙。 */
@keyframes loginIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes loginShake{
  0%,100%{transform:none}
  18%{transform:translateX(-5px)} 38%{transform:translateX(5px)}
  58%{transform:translateX(-3px)} 78%{transform:translateX(3px)}
}
@keyframes loginOut{
  from{opacity:1;transform:none}
  to{opacity:0;transform:scale(1.04)}
}
/* 登录框：在照片背景上要"浮起来"—— 用近乎不透明的白 + 更深的投影，
   不用 backdrop-filter（部分老显卡/远程桌面下会糊成一片）。 */
.loginbox{
  position:relative;z-index:1;      /* 压在星图之上 */
  width:min(340px,calc(100vw - 48px));padding:30px 28px 24px;
  background:rgba(255,255,255,.97);border:1px solid rgba(255,255,255,.9);
  border-radius:var(--r);
  box-shadow:0 18px 48px rgba(24,32,48,.18), 0 2px 8px rgba(24,32,48,.06);
}
.loginwrap.enter .loginbox{animation:loginIn .3s cubic-bezier(.2,.7,.3,1) both}
.loginbox.shake{animation:loginShake .24s cubic-bezier(.36,.07,.19,.97) both}
.loginbox.leaving{animation:loginOut .17s ease-in both;pointer-events:none}
.loginwrap.leaving{opacity:0}
/* 应用区：登录成功后从 97% 推开到 100%，和登录层的淡出叠在一起，
   观感是"推门进去"而不是"页面刷新了一下"。 */
body > .side,body > .main{transition:opacity .3s ease,transform .3s cubic-bezier(.2,.7,.3,1)}
body.locked > .side,body.locked > .main{opacity:0;transform:scale(.985);transform-origin:50% 40%}
.loginbrand{display:flex;align-items:center;gap:8px;font-size:calc(17px * var(--ui-fs, 1));font-weight:650;
  color:var(--ink);letter-spacing:.01em}
.logindot{width:9px;height:9px;border-radius:2px;background:var(--accent);flex:none}
.loginsub{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);margin:3px 0 22px;letter-spacing:.02em}
.loginlabel{display:block;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);margin-bottom:5px}
.logininput{
  width:100%;box-sizing:border-box;height:38px;padding:0 11px;margin-bottom:14px;
  border:1px solid var(--line-2);border-radius:var(--r-s);background:var(--ground);
  font:inherit;font-size:calc(14px * var(--ui-fs, 1));color:var(--ink);outline:none;
  transition:border-color .14s ease,box-shadow .14s ease,background .14s ease;
}
.logininput:focus{border-color:var(--accent);background:var(--surface);
  box-shadow:0 0 0 3px var(--accent-soft)}
.loginerr{min-height:18px;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--bad);margin:-4px 0 10px}
/* 错误行淡入：抖完之后"错在哪"再出现。用 .on 类触发而不是直接挂在元素上 ——
   挂在元素上只会在页面加载时播一次，之后每次改 textContent 都不会重播。 */
.loginerr.on{animation:loginIn .16s ease-out both}
.loginbtn{width:100%;height:38px;font-size:calc(14.5px * var(--ui-fs, 1));
  display:flex;align-items:center;justify-content:center;gap:7px}
/* 按钮里的"忙碌"图标（v3.2）：旋转环 → 对勾，用同一条 SVG 路径做 morph。
   **不用文字"登录中…"代替它**：文字每换一次长度，按钮内容就会左右跳一下；
   这里固定 14px 见方，只在里面换形状。 */
.loginico{width:14px;height:14px;flex:none;display:none}
.loginico circle,.loginico path{
  fill:none;stroke:currentColor;stroke-width:2.4;stroke-linecap:round;stroke-linejoin:round;
}
/* r=6 → 周长 37.7；留 26 实线 + 12 空白，转起来才看得出方向 */
.loginico circle{stroke-dasharray:26 12;opacity:.9;
  transform-box:fill-box;transform-origin:50% 50%}
/* 对勾路径长 8.6，dasharray 给 14 保证完全盖住 */
.loginico path{stroke-dasharray:14;stroke-dashoffset:14}
.loginbtn.busy .loginico{display:block}
.loginbtn.busy .loginico circle{animation:spin .72s linear infinite}
.loginbtn.done .loginico{display:block}
.loginbtn.done .loginico circle{display:none}
.loginbtn.done .loginico path{animation:drawCheck .22s ease-out forwards}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes drawCheck{to{stroke-dashoffset:0}}
.loginhint{margin-top:14px;font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);text-align:center}
/* 首次使用提示：与普通脚注**同一副样子**（灰、小、居中），
   只是允许换行 —— 账号和密码挤在一行会糊成一片。
   刻意不做高亮块：登录框里只该有一个视觉重点（那个登录按钮）。 */
#loginFirstHint{
  margin-top:14px;font-size:calc(11.5px * var(--ui-fs, 1));line-height:1.7;
  color:var(--ink-3);text-align:center;white-space:pre-line;
}
/* 顶栏上的"当前用户 + 退出"（登录模式才出现） */
.whoami{display:flex;align-items:center;gap:8px;flex:none;margin-left:6px;
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);white-space:nowrap}
.whoami b{color:var(--ink);font-weight:600}
.whoami button{border:0;background:transparent;color:var(--ink-3);cursor:pointer;
  font:inherit;font-size:calc(12.5px * var(--ui-fs, 1));padding:2px 4px;border-radius:4px}
.whoami button:hover{background:var(--surface-2);color:var(--ink)}

/* ---------------- 账号管理（v3.0.3） ---------------- */
.uwrap{max-width:920px;padding:24px 28px 40px}
.uhead{display:flex;align-items:baseline;justify-content:space-between;
  gap:12px;margin-bottom:12px}
.uhead h3{margin:0;font-size:calc(16px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.utable{width:100%;border-collapse:collapse;font-size:calc(13.5px * var(--ui-fs, 1))}
.utable th{text-align:left;font-weight:600;font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);
  letter-spacing:.04em;padding:7px 10px;border-bottom:1px solid var(--line)}
.utable td{padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:middle}
.utable tr.off td{opacity:.55}
.usub{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);margin-top:2px}
.utag{display:inline-block;font-size:calc(10.5px * var(--ui-fs, 1));padding:1px 5px;border-radius:3px;
  margin-left:6px;vertical-align:1px}
.utag.me{background:var(--accent-soft);color:var(--accent-ink)}
.utag.off{background:var(--bad-soft);color:var(--bad)}
.pmtable td{font-size:calc(12px * var(--ui-fs, 1))}
/* 表头竖排：13 个权限横着放不下，写成两字一列竖着读反而清楚 */
.pmcol{display:inline-block;width:22px;text-align:center;font-size:calc(11px * var(--ui-fs, 1));
  color:var(--ink-3);line-height:1.15;vertical-align:bottom;
  writing-mode:vertical-rl;letter-spacing:1px;padding-bottom:4px}
.pmask{display:inline-block;width:22px;text-align:center;font-size:calc(13px * var(--ui-fs, 1));
  color:var(--line-2)}
.pmask.on{color:var(--ok);font-weight:700}

/* 只读角色：把"会改数据"的入口藏起来。
   **这是体验层的减法，不是安全边界** —— 服务端每个写接口都有 require()。
   藏掉的是那些对只读用户毫无意义、点了一定失败的按钮。 */
body.readonly .top2 .btn-primary,          /* 收取/导入/上传 */
body.readonly #btnArch,body.readonly #btnCompare,body.readonly .allbox,
body.readonly #btnBatch,
body.readonly .detail-toolbar .btn.primary,  /* 保存更正 */
body.readonly .detail-toolbar [onclick*="avatarRefresh"],
body.readonly .seg button,                   /* 档位按钮 */
body.readonly .stagesel,
body.readonly [data-act]{display:none!important}

/* ---------------- 前端体验优化（2026-11-02） ---------------- */
/* 列表加载态：一条顶部细进度条 + 列表/分页变淡，慢查询不再像"点了没反应" */
.loadbar{position:fixed;top:0;left:0;right:0;height:3px;z-index:80;overflow:hidden;
  pointer-events:none;opacity:0;transition:opacity .15s}
.loadbar.on{opacity:1}
.loadbar::before{content:'';display:block;width:35%;height:100%;background:var(--accent);
  border-radius:0 2px 2px 0;animation:loadslide 1s ease-in-out infinite}
@keyframes loadslide{0%{transform:translateX(-120%)}100%{transform:translateX(380%)}}
body.list-busy #list{opacity:.55;pointer-events:none}
body.list-busy #pager{opacity:.5;pointer-events:none}
/* 键盘可见焦点：鼠标点击不出现，Tab 才出现 */
button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,
[tabindex]:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.row:focus-visible{outline:2px solid var(--accent);outline-offset:-2px;background:var(--accent-soft)}
/* 窄屏：左栏抽成抽屉；侧栏只留图标 */
.listmask{display:none;position:fixed;inset:0;z-index:38;background:rgba(20,24,30,.18)}
#btnListToggle{display:none}
@media (max-width:1280px){
  body{grid-template-columns:168px 1fr}
  .wrap{grid-template-columns:340px 1fr}
  .search{width:230px}
  .detail{padding:0 18px 36px}
}
@media (max-width:1100px){
  body{grid-template-columns:64px 1fr}
  .side{padding:10px 6px}
  .sbrand{justify-content:center;padding:2px 0 12px}
  .sbrand span,.side button span,.side .sgroup,.side .sfoot .txt,.side .sfoot .chev{display:none}
  .side .sfoot .av{display:inline-flex}
  .side button{justify-content:center;padding:0}
  .wrap{grid-template-columns:1fr}
  .listwrap{position:fixed;left:64px;top:0;bottom:0;width:min(360px,82vw);z-index:40;
    transform:translateX(-115%);transition:transform .2s ease;
    box-shadow:8px 0 24px rgba(24,28,32,.16)}
  body.list-open .listwrap{transform:none}
  body.list-open .listmask{display:block}
  #btnListToggle{display:inline-flex}
  .detail{padding:0 14px 36px}
  .morePanel{max-width:calc(100vw - 90px)}
  /* 窄屏顶部工具条允许换行：1000px 下一行放不下搜索+筛选，硬塞会把
     "全部/未复核" 和工具栏按钮挤出可视区。 */
  .top{height:auto;min-height:52px;flex-wrap:wrap;gap:6px;padding:6px 10px}
  .top .search{flex:1 1 220px;width:auto;min-width:160px}
  #count{display:none}
}
/* ---------------- 招聘进度（v4.0.16） ---------------- */
.rp-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:14px}
.rp-head h2{font-size:calc(20px * var(--ui-fs, 1));margin:0 8px 0 0}
.rp-toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-left:auto}
.rp-cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:12px}
.rp-card{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);
  padding:16px 18px;position:relative;overflow:hidden}
.rp-card::before{content:"";position:absolute;left:0;top:0;bottom:0;width:5px;background:var(--accent)}
.rp-card.c-blue::before{background:var(--accent)}
.rp-card.c-green::before{background:var(--ok)}
.rp-card.c-amber::before{background:var(--warn)}
.rp-card.c-red::before{background:var(--bad)}
.rp-card.c-purple::before{background:#7b61ff}
.rp-card .k{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3)}
.rp-card .v{font-size:calc(32px * var(--ui-fs, 1));font-weight:800;line-height:1.15;margin-top:2px;
  font-variant-numeric:tabular-nums}
.rp-card.c-blue .v{color:var(--accent-ink)}
.rp-card.c-green .v{color:var(--ok)}
.rp-card.c-amber .v{color:var(--warn)}
.rp-card.c-red .v{color:var(--bad)}
.rp-card.c-purple .v{color:#6b4fe0}
.rp-card .s{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);margin-left:6px;font-weight:400}
.rp-degrees{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:16px}
.rp-degree{background:var(--surface);border:1px solid var(--line);border-left:5px solid var(--line-2);
  border-radius:var(--r);padding:12px 14px}
.rp-degree .dt{font-size:calc(16px * var(--ui-fs, 1));font-weight:700;margin-bottom:6px}
.rp-degree .dm{display:flex;gap:12px;flex-wrap:wrap;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2)}
.rp-degree .dm b{font-size:calc(15px * var(--ui-fs, 1));color:var(--ink);font-variant-numeric:tabular-nums}
.rp-degree .gap.pos b{color:var(--warn)}
.rp-degree .gap.zero b{color:var(--ok)}
.rp-degree .gap.neg b{color:var(--bad)}
.rp-degree.d-doctor{border-left-color:#7b61ff}
.rp-degree.d-master{border-left-color:var(--accent)}
.rp-degree.d-bachelor{border-left-color:var(--ok)}
.rp-degree.d-college{border-left-color:#d97706}
/* v4.0.17：招聘进度主视觉（替代 8 个同构卡片） */
.recruit-hero{display:grid;grid-template-columns:210px minmax(0,1fr);gap:26px;
  background:var(--surface);border:1px solid var(--line);border-radius:var(--r);
  padding:20px 22px;margin-bottom:16px;position:relative;overflow:hidden}
.recruit-hero::after{content:"";position:absolute;right:-70px;top:-90px;width:260px;height:260px;
  border-radius:50%;background:radial-gradient(circle,var(--accent-soft),transparent 70%);
  pointer-events:none}
.rh-left{position:relative;z-index:1;display:flex;align-items:center;justify-content:center}
.rh-ring{position:relative;width:190px;height:190px}
.rh-ring svg{width:190px;height:190px;display:block}
.rh-ring-center{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;
  justify-content:center;gap:2px}
.rh-ring-center b{font-size:calc(32px * var(--ui-fs, 1));font-weight:800;letter-spacing:-1px;font-variant-numeric:tabular-nums}
.rh-ring-center span{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);white-space:nowrap}
.rh-right{position:relative;z-index:1;min-width:0}
.rh-kpis{display:grid;grid-template-columns:repeat(4,1fr);border-bottom:1px solid var(--line);
  padding-bottom:14px;margin-bottom:14px}
.rh-kpi{padding:0 14px;border-left:1px solid var(--line)}
.rh-kpi:first-child{border-left:0;padding-left:0}
.rh-k{display:block;font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);white-space:nowrap}
.rh-v{display:block;font-size:calc(26px * var(--ui-fs, 1));font-weight:800;line-height:1.25;font-variant-numeric:tabular-nums}
.rh-v.blue{color:var(--accent-ink)}
.rh-v.green{color:var(--ok)}
.rh-v.amber{color:var(--warn)}
.rh-v.red{color:var(--bad)}
.rh-v.purple{color:#6b4fe0}
.rh-degrees{display:grid;grid-template-columns:repeat(4,1fr);gap:0;
  border-top:1px solid var(--line);padding-top:12px}
.rh-degree{min-width:0;padding:0 14px;border-left:1px solid var(--line)}
.rh-degree:first-child{border-left:0;padding-left:0}
.rh-dhead{display:flex;align-items:center;gap:8px;font-size:calc(14px * var(--ui-fs, 1));color:var(--ink-2);
  margin-bottom:6px}
.rh-dot{width:9px;height:9px;border-radius:50%;flex:none}
.rh-dot.doctor{background:#7b61ff}
.rh-dot.master{background:var(--accent)}
.rh-dot.bachelor{background:var(--ok)}
.rh-dot.college{background:#d97706}
.rh-dname{font-weight:600;color:var(--ink);font-size:calc(14px * var(--ui-fs, 1))}
.rh-dstat{display:block;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3);margin-top:3px;
  white-space:nowrap;line-height:1.55}
.rh-dstat b{font-size:calc(18px * var(--ui-fs, 1));font-variant-numeric:tabular-nums;color:var(--ink)}
.rh-dstat.gap.pos b{color:var(--warn)}
.rh-dstat.gap.zero b{color:var(--ok)}
.rh-dstat.gap.neg b{color:var(--bad)}
@media(max-width:900px){
  .recruit-hero{grid-template-columns:1fr;gap:16px}
  .rh-kpis{grid-template-columns:1fr 1fr;gap:12px 0}
  .rh-kpi:nth-child(3){border-left:0;padding-left:0}
  .rh-degrees{grid-template-columns:1fr 1fr;gap:14px 0}
  .rh-degree:nth-child(3){border-left:0;padding-left:0}
}
.rp-tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin-bottom:12px}
.rp-tab{border:0;background:transparent;padding:8px 14px;color:var(--ink-3);border-bottom:2px solid transparent;font-size:calc(14px * var(--ui-fs, 1))}
.rp-tab.on{color:var(--accent-ink);border-bottom-color:var(--accent);font-weight:600}
.rp-bar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.rp-wrap{overflow:auto;background:var(--surface);border:1px solid var(--line);border-radius:var(--r);max-height:calc(100vh - 300px)}
.rp-table{border-collapse:separate;border-spacing:0;width:100%;font-size:calc(13px * var(--ui-fs, 1));min-width:980px}
.rp-table th{position:sticky;top:0;z-index:2;background:var(--surface-2);color:var(--ink-2);font-weight:600;font-size:calc(12px * var(--ui-fs, 1));text-align:center;padding:9px 8px;border-bottom:1px solid var(--line-2);white-space:nowrap}
.rp-table th.plan{background:#fff8e1;color:#8a5a00}
.rp-table th.calc{background:#eef4ff;color:var(--accent-ink)}
.rp-table th.sign{background:#f3efff;color:#6b4fe0}
.rp-table td{padding:8px;border-bottom:1px solid var(--line);text-align:center;vertical-align:middle}
.rp-table tr.unit-start td{border-top:1px solid var(--line-2)}
.rp-table tr.has-sign td{background:#f6fcf8}
.rp-table td.unit{font-weight:600;background:var(--surface)}
.rp-unit-del{margin-left:6px;border:0;background:var(--bad-soft);color:var(--bad);
  border-radius:4px;font-size:calc(12px * var(--ui-fs, 1));line-height:1.4;padding:1px 6px;cursor:pointer}
.rp-unit-del:hover{background:var(--bad);color:#fff}
.rp-table td.num{font-variant-numeric:tabular-nums}
.rp-table td.gap-pos{color:var(--warn);font-weight:600}
.rp-table td.gap-neg{color:var(--bad);font-weight:600}
.rp-table td.signed-pos{color:var(--ok);font-weight:700}
.rp-table td.rate-good{color:var(--ok);font-weight:600}
.rp-table td.rate-mid{color:var(--accent-ink);font-weight:600}
.rp-table td.rate-zero{color:var(--ink-3)}
.rp-table td.rate-none{color:var(--ink-3)}
.rp-table input.rp-num{width:64px;height:30px;text-align:center;border:1px solid var(--line-2);border-radius:4px;padding:0 4px}
.rp-signee{display:inline-block;margin:2px 3px 2px 0;padding:2px 7px;border-radius:999px;background:var(--accent-soft);color:var(--accent-ink);cursor:pointer;font-size:calc(12px * var(--ui-fs, 1))}
.rp-signee:hover{background:var(--accent-hi)}
.rp-empty{background:var(--surface);border:1px dashed var(--line-2);border-radius:var(--r);padding:36px 20px;text-align:center;color:var(--ink-3)}
.rp-health{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px}
.rp-health-card{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:12px 14px}
.rp-health-card h4{margin:0 0 6px;font-size:calc(14px * var(--ui-fs, 1));display:flex;justify-content:space-between;gap:8px}
.rp-health-card .n{color:var(--warn);font-weight:700}
.rp-health-item{padding:6px 0;border-top:1px dashed var(--line);font-size:calc(13px * var(--ui-fs, 1));display:flex;gap:8px;align-items:center;justify-content:space-between}
.rp-health-item .m{color:var(--ink-3);font-size:calc(12px * var(--ui-fs, 1))}
.rp-health-item .a{display:flex;gap:6px;flex-shrink:0}
.rp-import-table{width:100%;border-collapse:collapse;font-size:calc(12.5px * var(--ui-fs, 1))}
.rp-import-table th,.rp-import-table td{border-bottom:1px solid var(--line);padding:5px 6px;text-align:center}
.rp-form{display:flex;flex-direction:column;gap:10px}
.rp-form label{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3);margin-bottom:-4px}
.rp-form > input{height:34px;border:1px solid var(--line-2);border-radius:6px;padding:0 10px;font-size:calc(14px * var(--ui-fs, 1))}
.rp-form > input:focus{outline:none;border-color:var(--accent)}
.rp-date-range{display:flex;align-items:center;gap:8px}
.rp-date-range input{height:34px;border:1px solid var(--line-2);border-radius:6px;padding:0 10px;
  font-size:calc(14px * var(--ui-fs, 1));width:170px}
.rp-date-range input:focus{outline:none;border-color:var(--accent)}
.rp-date-range .dash{color:var(--ink-3);user-select:none}
@media(max-width:900px){.rp-cards,.rp-degrees{grid-template-columns:repeat(2,1fr)}}

/* ---------------- 日程安排（v4.4.3） ----------------
   日历只读「待面试」阶段；拖拽只改面试日期/时刻，不改阶段。 */
.sched-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px;flex:none}
.sched-title{font-size:calc(20px * var(--ui-fs, 1));font-weight:700;letter-spacing:-.01em;line-height:1.3}
.sched-sub{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3)}
.sched-tools{margin-left:auto;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.sched-body{flex:1;min-height:0;overflow:auto;padding-bottom:8px}
.sched-month{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));border:1px solid var(--line);
  border-radius:10px;overflow:hidden;background:var(--surface);min-width:700px}
.sched-dow{padding:8px 9px;font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink-3);
  background:var(--surface-2);border-left:1px solid var(--line)}
.sched-dow:first-child{border-left:0}
.sched-cell{min-height:118px;padding:5px 6px 6px;border-top:1px solid var(--line);
  border-left:1px solid var(--line);min-width:0;position:relative;transition:background .12s}
.sched-cell:nth-child(7n+1){border-left:0}
.sched-cell.out{background:var(--surface-2)}
.sched-daynum{display:inline-flex;align-items:center;justify-content:center;min-width:22px;height:22px;
  padding:0 5px;border-radius:999px;font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2)}
.sched-cell.out .sched-daynum{color:var(--ink-3);opacity:.65}
.sched-cell.today .sched-daynum{background:var(--accent);color:#fff}
.sched-ev{display:block;width:100%;text-align:left;font:inherit;font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.3;
  margin-top:3px;padding:3px 6px;border:0;border-left:3px solid var(--accent);border-radius:3px;
  background:var(--accent-soft);color:var(--ink);cursor:pointer;overflow:hidden;
  text-overflow:ellipsis;white-space:nowrap;transition:filter .12s,box-shadow .12s}
.sched-ev:hover{filter:brightness(.97);box-shadow:0 0 0 1px var(--accent-line)}
.sched-ev.dragging{opacity:.42}
.sched-ev .t{font-weight:700;margin-right:0;color:var(--accent-ink)}
.sched-ev .meta{display:inline;font-size:calc(11px * var(--ui-fs, 1));font-weight:400;color:var(--ink-2);
  white-space:normal}
/* 月视图格子窄：让“08:00-08:30”先占一行，姓名不够宽时自然换到第二行，
   时间范围始终完整可见（周/日视图仍是单行块）。 */
.sched-cell .sched-ev{white-space:normal;text-overflow:clip;line-height:1.25;
  font-size:calc(11.5px * var(--ui-fs, 1));padding:2px 4px}
.sched-cell .sched-ev .t{margin-right:0}
.sched-more{display:block;margin-top:2px;padding:0 2px;border:0;background:none;color:var(--ink-3);
  font:inherit;font-size:calc(11.5px * var(--ui-fs, 1));cursor:pointer;text-align:left}
.sched-more:hover{color:var(--accent-ink)}
.sched-cell.drag-over{background:var(--accent-soft);outline:2px dashed var(--accent);outline-offset:-3px}
.sched-empty{padding:28px;text-align:center;color:var(--ink-3);font-size:calc(14px * var(--ui-fs, 1))}
/* 有并发的日列会被 schedDayWidth 加宽；超出时整张周表横向滚动，
   表头和表体在同一个滚动容器里，不会错位。 */
.sched-week{min-width:760px;border:1px solid var(--line);border-radius:10px;
  overflow-x:auto;overflow-y:hidden;background:var(--surface)}
.sched-weekhead{display:flex;background:var(--surface-2);border-bottom:1px solid var(--line)}
.sched-weekhead .sched-timecol{border-right:1px solid var(--line)}
.sched-weekhead .sched-dayhead{flex:1;min-width:92px;padding:7px 8px;font-size:calc(12.5px * var(--ui-fs, 1));
  font-weight:600;color:var(--ink-2);border-left:1px solid var(--line)}
.sched-weekhead .sched-dayhead:first-of-type{border-left:0}
.sched-weekhead .sched-dayhead.today{color:var(--accent-ink);background:var(--accent-soft)}
.sched-weekbody{display:flex}
.sched-timecol{width:58px;flex:none;color:var(--ink-3);font-size:calc(11.5px * var(--ui-fs, 1));text-align:right;
  padding-right:6px;background:var(--surface);position:relative}
.sched-allday-label{height:34px;line-height:34px;border-bottom:1px solid var(--line)}
.sched-hourlabel{height:46px;position:relative;top:-7px}
.sched-endtime{position:absolute;left:0;right:6px;bottom:0;line-height:1;
  transform:translateY(-2px);text-align:right;color:var(--ink-3)}
.sched-daycol{flex:1;min-width:92px;position:relative;border-left:1px solid var(--line)}
.sched-daycol:first-child{border-left:0}
.sched-allday{min-height:34px;border-bottom:1px solid var(--line);padding:2px 3px}
.sched-allday .sched-ev{margin-top:2px;padding:1px 4px;font-size:calc(11.5px * var(--ui-fs, 1));line-height:1.25}
.sched-hours{position:relative}
.sched-hline{height:46px;border-top:1px solid var(--line)}
.sched-hline:nth-child(2n){background:rgba(127,127,127,.025)}
.sched-ev.timed{position:absolute;left:3px;right:3px;margin:0;z-index:1;
  font-size:calc(13px * var(--ui-fs, 1));line-height:1.15;padding:1px 6px;
  white-space:normal;overflow:hidden;min-height:19px}
.sched-daycol.drag-over{background:var(--accent-soft)}
.sched-week.single{min-width:0}
.sched-week.single .sched-daycol{min-width:0}
/* 日视图是单列，空间足够：时间/姓名/单位/地点统一放大两号（15px），
   行高压紧以容纳 30 分钟的卡片高度。 */
.sched-week.single .sched-ev.timed{font-size:calc(15px * var(--ui-fs, 1));line-height:1.05;padding:0 6px}
.sched-week.single .sched-ev .meta{font-size:calc(15px * var(--ui-fs, 1))}
.sched-readonly .sched-ev{cursor:pointer}


/* ============================================================================
   v4.1 — Warm Minimal design system (Anthropic / Claude-inspired)
   ----------------------------------------------------------------------------
   This block intentionally sits last: it re-skins the existing business pages
   through shared tokens and base components without changing any DOM contract,
   route, permission or data path. Business logic stays frozen.
   ============================================================================ */
::selection{background:var(--accent-soft);color:var(--ink)}
*{scrollbar-color:var(--line-2) transparent;scrollbar-width:thin}
::-webkit-scrollbar{width:8px;height:8px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:var(--line-2);border-radius:999px}
a{color:var(--accent-ink)}
.loadbar{background:var(--accent)}
h1,h2,h3,h4{letter-spacing:-.01em}

/* ---- Navigation / chrome ------------------------------------------------ */
body{grid-template-columns:232px 1fr}
.side{padding:20px 12px 12px;background:var(--nav);border-right:1px solid var(--line)}
.sbrand{padding:2px 12px 18px;gap:10px;font-size:calc(15px * var(--ui-fs, 1));letter-spacing:0}
.sbrand img{width:28px;height:28px;border-radius:8px;box-shadow:none}
.sbrand b{font-weight:600;letter-spacing:0}
.sgroup{padding:16px 12px 7px;font-size:calc(10.5px * var(--ui-fs, 1));font-weight:600;
  letter-spacing:.12em;color:var(--ink-3)}
.side button{height:38px;padding:0 11px;gap:11px;border-radius:8px;
  font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink-2);
  transition:background-color .18s ease,color .18s ease,box-shadow .18s ease}
.side button .ico{width:18px;height:18px;opacity:.62;stroke-width:1.55}
.side button:hover{background:var(--surface-2);color:var(--ink)}
.side button:hover .ico{opacity:.85}
.side button.on{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}
.side button.on .ico{opacity:1;stroke-width:1.7}
.sfoot{padding:10px 2px 2px}
.acct{height:44px;border-radius:8px;transition:background-color .18s ease}
.acct:hover{background:var(--surface-2)}
.acctMenu{border-radius:10px;box-shadow:var(--shadow);padding:5px}
.acctMenu button{border-radius:6px}
.acctMenu .ver{font-size:calc(10.5px * var(--ui-fs, 1));letter-spacing:.02em}

.top{height:56px;padding:0 22px;gap:9px;background:var(--surface);
  border-bottom:1px solid var(--line)}
.top2{padding:9px 22px;gap:7px;background:var(--surface);
  border-bottom:1px solid var(--line)}
.tabbar{padding:0 22px;background:var(--surface);border-bottom:1px solid var(--line)}
.brand{font-size:calc(14px * var(--ui-fs, 1));font-weight:600}
.brand i{width:7px;height:7px;border-radius:2px;background:var(--accent)}
.search{width:280px;height:34px;border-radius:7px;border-color:transparent;
  background:var(--surface-2);font-size:calc(13px * var(--ui-fs, 1));
  transition:background-color .18s ease,border-color .18s ease,box-shadow .18s ease}
.search:hover{background:var(--surface-2);border-color:var(--line)}
.search:focus{background:var(--surface);border-color:var(--accent-line);
  box-shadow:0 0 0 3px var(--accent-soft)}
.sel,.msel > .msbtn{height:34px;border-radius:7px;border-color:var(--line);
  background:var(--surface);color:var(--ink-2);font-size:calc(13px * var(--ui-fs, 1))}
.sel:hover,.msel > .msbtn:hover{border-color:var(--line-2);color:var(--ink)}
.count{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.count b{font-size:calc(14px * var(--ui-fs, 1));font-weight:600}
.vdiv{background:var(--line)}
.mchip,.tochip{border-radius:999px}

/* ---- Buttons / forms ---------------------------------------------------- */
.btn{height:32px;padding:0 13px;border-radius:7px;border-color:var(--line);
  background:var(--surface);font-size:calc(13px * var(--ui-fs, 1));font-weight:500;
  transition:background-color .18s ease,border-color .18s ease,color .18s ease}
.btn:hover{background:var(--surface-2);border-color:var(--line-2);color:var(--ink)}
.btn.primary{background:var(--accent-soft);border-color:var(--accent-line);
  color:var(--accent-ink);font-weight:600}
.btn.primary:hover{background:var(--accent-hi);border-color:var(--accent);
  color:var(--accent-ink)}
.btn-primary{background:var(--accent-soft);border-color:var(--accent-line);
  color:var(--accent-ink);font-weight:600}
.btn-primary:hover{background:var(--accent-hi);border-color:var(--accent);
  color:var(--accent-ink)}
.btn-green{background:var(--ok-soft);border-color:var(--ok-line);color:var(--ok)}
.btn-green:hover{background:var(--ok-hi);border-color:var(--ok-line);color:var(--ok)}
.btn.danger{background:var(--bad-soft);border-color:var(--bad-line);color:var(--bad)}
.btn.danger:hover{background:var(--bad-soft);border-color:var(--bad);color:var(--bad)}
.btn-lg{height:34px;padding:0 14px;font-size:calc(13.5px * var(--ui-fs, 1))}
.top2 .btn-lg{height:32px;padding:0 12px;font-size:calc(12.5px * var(--ui-fs, 1))}
.btn:disabled{opacity:.42}
.btn:focus-visible,.side button:focus-visible,.row:focus-visible,
.tabs button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.seg{border-radius:8px;overflow:hidden}
.seg button{font-size:calc(12.5px * var(--ui-fs, 1));padding:6px 14px;transition:background-color .18s ease}
.seg button.on{background:var(--accent-soft);color:var(--accent-ink);
  box-shadow:inset 0 0 0 1px var(--accent-line)}
input:not([type=checkbox]):not([type=radio]),select,textarea{
  border-color:var(--line);border-radius:7px;background:var(--surface);
  transition:border-color .18s ease,box-shadow .18s ease,background-color .18s ease}
input:not([type=checkbox]):not([type=radio]):hover,select:hover,textarea:hover{
  border-color:var(--line-2)}
input:not([type=checkbox]):not([type=radio]):focus,select:focus,textarea:focus{
  outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
input[type=checkbox],input[type=radio]{accent-color:var(--accent)}

/* ---- Candidate list ----------------------------------------------------- */
.wrap{grid-template-columns:380px 1fr}
.listwrap{background:var(--surface);border-right:1px solid var(--line)}
.row{padding:11px 14px 11px 0;gap:9px;border-bottom-color:var(--line);
  transition:background-color .18s ease}
.row:hover{background:var(--surface-2)}
.row.on{background:var(--accent-soft)}
.row .nm{font-size:calc(14px * var(--ui-fs, 1));font-weight:600}
.row .sub{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3)}
.rowbar{width:2px;min-height:38px;border-radius:0}
.row.on .rowbar{background:var(--accent)}
.av{background:var(--surface-2);color:var(--ink-3);font-size:calc(11px * var(--ui-fs, 1))}
.pager{background:var(--surface);border-top-color:var(--line);font-size:calc(12px * var(--ui-fs, 1))}
.tier{border-radius:5px;font-weight:600}

/* ---- Detail / content --------------------------------------------------- */
.detail{padding:0 30px 48px;background:var(--surface)}
.detail-toolbar{background:var(--surface);border-bottom:1px solid var(--line);
  box-shadow:none;padding:16px 0 12px}
.dname{font-size:calc(24px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.015em}
.dmeta{font-size:calc(14px * var(--ui-fs, 1));color:var(--ink-2);gap:7px 10px}
#detail .dmeta .chipl{font-size:calc(13.5px * var(--ui-fs, 1))}
.dmeta .edv{font-size:calc(14px * var(--ui-fs, 1));background:var(--surface-2)}
.dmeta.dmeta2 .stagechip{background:var(--surface-2);border-color:var(--line);
  color:var(--ink)}
.av-lg{border-radius:10px;background:var(--surface-2)}
.sec{margin-top:24px}
.sec > h3,#detail .sec > h3{font-size:calc(16px * var(--ui-fs, 1));font-weight:600;letter-spacing:0;
  color:var(--ink);border-bottom:1px solid var(--line);padding-bottom:8px;
  margin-bottom:14px}
.sec.tier-sec > h3{font-size:calc(16px * var(--ui-fs, 1));border-bottom:0;padding-bottom:0}
.profile-layout{font-size:calc(15px * var(--ui-fs, 1));gap:0 28px}
.profile-layout .ev,#detail .ev{font-size:calc(14px * var(--ui-fs, 1));line-height:1.75}
.profile-layout .sum,#detail .sum{font-size:calc(15px * var(--ui-fs, 1));line-height:1.75}
.profile-layout .edu-line{font-size:calc(16px * var(--ui-fs, 1))}
.profile-layout .edu-school{font-size:calc(16.5px * var(--ui-fs, 1))}
.profile-layout .edu-major{font-size:calc(15.5px * var(--ui-fs, 1))}
.profile-layout .edu-degree{font-size:calc(15px * var(--ui-fs, 1))}
.profile-layout .hint{font-size:calc(12.5px * var(--ui-fs, 1))}
.honosec .ev{background:var(--surface-2);border-radius:7px}
.chipl,.jchip,.rk,.stg,.ochip{border-radius:999px;font-weight:500}
.chipl{font-size:calc(12px * var(--ui-fs, 1));padding:3px 9px}
.rk{font-size:calc(12px * var(--ui-fs, 1));padding:2px 8px}
.srcbar{background:var(--ok-soft);border-color:var(--ok-line)}
.srcbar > .srck{color:var(--ok)}
.srcbar .srcsub,.srcbar .srcfile .fn{color:var(--ok)}
.srcbar .srcmeta{color:var(--ok)}
.srcbar .srcfile{border-left-color:var(--ok-line)}
.srcbar > .srcfiles{border-left-color:var(--ok-line);border-top-color:var(--ok-line)}
.srcbar .btn{background:var(--surface);border-color:var(--ok-line);color:var(--ok)}
.srcbar .btn:hover{background:var(--ok);border-color:var(--ok);color:var(--surface)}
.btn.reviewed{background:var(--ok-soft);border-color:var(--ok-line);color:var(--ok)}
.btn.reviewed:hover{background:var(--ok-hi);border-color:var(--ok);color:var(--ok)}
.pv{background:var(--surface)}
.auditbox{border-color:var(--line);border-radius:8px}
.auditbox th{background:var(--surface-2)}
.mdtable th{background:var(--surface-2);font-weight:600}
.mdtable tbody tr:nth-child(even){background:transparent}
.mdtable tbody tr:hover{background:var(--surface-2)}

/* ---- Overview / stats / recruit ---------------------------------------- */
.ovcol,.rp-card,.rp-degree,.recruit-hero,.rp-wrap,.rp-health-card,
.ana-workbench,.ov-analysis,.stat{background:var(--surface);border-color:var(--line);
  border-radius:10px;box-shadow:none}
.ovcol{padding:18px 20px}
.ovcol > h3{font-size:calc(16px * var(--ui-fs, 1));font-weight:600;padding-bottom:10px}
.rp-card{padding:18px 20px}
.rp-card::before{display:none}
.rp-card .v{font-size:calc(30px * var(--ui-fs, 1));font-weight:650;letter-spacing:-.02em}
.rp-card .k{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3)}
.rp-degree{border-left-width:2px;padding:14px 16px;border-radius:8px}
.rp-degree .dt{font-size:calc(15px * var(--ui-fs, 1));font-weight:600}
.rp-degree.d-doctor{border-left-color:var(--plum)}
.rp-degree.d-college{border-left-color:var(--warn)}
.recruit-hero{padding:22px 24px;border-radius:10px}
.recruit-hero::after{display:none}
.rh-ring-center b{font-size:calc(30px * var(--ui-fs, 1));font-weight:650}
.rh-ring-track{stroke:var(--surface-2)}
.rp-card.c-purple::before{display:none}
.rp-card.c-purple .v,.rh-v.purple{color:var(--plum)}
.rh-dot.doctor{background:var(--plum)}
.rh-dot.college{background:var(--warn)}
.rh-kpis{border-bottom-color:var(--line)}
.rh-degrees{border-top-color:var(--line)}
.rh-degree{border-left-color:var(--line)}
.rp-wrap{border-radius:10px}
.rp-table{font-size:calc(14.5px * var(--ui-fs, 1))}
.rp-table th{background:var(--surface-2);color:var(--ink-2);font-size:calc(12.5px * var(--ui-fs, 1));
  letter-spacing:.02em;font-weight:600;padding:11px 9px;border-bottom-color:var(--line-2)}
.rp-table th.plan{background:var(--warn-soft);color:var(--warn)}
.rp-table th.calc{background:var(--accent-soft);color:var(--accent-ink)}
.rp-table th.sign{background:var(--plum-soft);color:var(--plum)}
.rp-table td{padding:11px 9px;border-bottom-color:var(--line)}
/* 每个单位交替底色，扫表时能一眼分出单位边界（v4.3.0） */
.rp-table tbody tr.unit-even td{background:var(--row-alt)}
.rp-table tbody tr.unit-even td.unit{background:var(--row-unit);font-weight:650}
.rp-table tbody tr.unit-even.has-sign td{background:#f3faf6}
.rp-table tbody tr.unit-even.has-sign td.unit{background:#e7f4ea}
.rp-table .rp-signee{font-size:calc(13.5px * var(--ui-fs, 1))}
.rp-table .rp-signee .rp-deadline{font-style:normal;color:var(--ink-3);font-size:calc(12px * var(--ui-fs, 1));margin-left:1px}
/* 签约人全部展示、不折叠：单元格保持单行，表格横向滚动查看；
   前三列（序号/单位/学历）固定，滚动时始终可见。 */
.rp-table td.signee-cell{text-align:left;white-space:nowrap;min-width:420px}
.rp-table .sticky-seq,.rp-table .sticky-unit,.rp-table .sticky-edu{
  position:sticky;z-index:4;background:var(--surface)}
.rp-table th.sticky-seq,.rp-table th.sticky-unit,.rp-table th.sticky-edu{z-index:7}
.rp-table .sticky-seq,.rp-table .sticky-unit,.rp-table .sticky-edu{white-space:nowrap}
.rp-table .sticky-seq{left:0}
.rp-table .sticky-unit{left:var(--freeze1,52px)}
.rp-table .sticky-edu{left:var(--freeze2,148px);box-shadow:2px 0 0 var(--line)}
.rp-table tbody tr.unit-even .sticky-unit{background:var(--row-unit)}
.rp-table tbody tr.unit-even .sticky-seq,
.rp-table tbody tr.unit-even .sticky-edu{background:var(--row-alt)}
/* 鼠标悬停必须有变化：交替底色/已签底色的选择器更具体，
   普通 tr:hover 会被盖掉，这里显式提高优先级。 */
.rp-table tbody tr:hover td,
.rp-table tbody tr.unit-even:hover td,
.rp-table tbody tr.unit-odd:hover td,
.rp-table tbody tr.has-sign:hover td{background:var(--surface-2)!important}
.rp-table tr.has-sign td{background:var(--ok-soft)}
.rp-table td.unit{background:var(--surface)}
.rp-table input.rp-num{height:30px;border-radius:6px}
.rp-signee{background:var(--accent-soft);color:var(--accent-ink);font-size:calc(11.5px * var(--ui-fs, 1))}
.rp-signee:hover{background:var(--accent-hi)}
.rp-health-card h4{font-size:calc(14px * var(--ui-fs, 1))}
.rp-tab{font-size:calc(13px * var(--ui-fs, 1));padding:9px 14px;font-weight:500}
.rp-tab.on{font-weight:600}
.rp-head h2{font-size:calc(24px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.015em}
.rp-empty{border-color:var(--line-2);background:var(--surface)}
.ovjob-track{height:7px;background:var(--surface-2)}
.ovjob-track i{background:var(--accent)}
.ovjob-head{font-size:calc(12px * var(--ui-fs, 1))}
.ovjob{margin-bottom:12px}
.lgitem{border-radius:5px;font-size:calc(12.5px * var(--ui-fs, 1))}
.lgitem:hover{background:var(--surface-2)}
.tier-donut svg .td-seg{transition:stroke-width .18s ease}
.tier-donut svg .td-seg:hover{stroke-width:17}
.stat{padding:12px 14px}
.stat-n{font-size:calc(28px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.01em}
.stat-l{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2)}
.stat-h{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3)}
.stats{gap:12px}

/* ---- Mail / editor / system pages -------------------------------------- */
#sysView.on{padding:26px 30px 48px}
#sysView > *{max-width:1080px}
#recruitView.on{padding:26px 30px 48px}
#mailView.on,#orgView.on,#archView.on,#chatView.on{background:var(--surface)}
.medit{padding:22px 30px 0;background:var(--surface)}
.mrow > label{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3)}
.richeditor,#mBody{border-color:var(--line);background:var(--surface)}
.cw-mark{width:44px;height:44px;border-radius:12px;background:var(--accent-soft);
  color:var(--accent-ink);box-shadow:none}
.cw-card{border-radius:9px;transition:background-color .18s ease,border-color .18s ease}
.cw-card:hover{background:var(--surface-2);border-color:var(--line-2)}
.chatconv{border-right-color:var(--line)}
.chatconv-item{border-radius:7px}
.chatconv-item:hover{background:var(--surface-2)}
.chatconv-item.on{background:var(--accent-soft)}
.chatinput{background:var(--surface);border-top-color:var(--line)}
.chatside{background:var(--surface);border-left-color:var(--line)}
.msg{border-radius:9px;font-size:calc(15.5px * var(--ui-fs, 1));line-height:1.75}
/* 用户自己发的消息靠右、浅蓝底，和助手的白色回答分开（2026-11-05）。
   width:fit-content 让短句只占一句话的宽度，长句到 680px 再换行；
   margin-left:auto 是右对齐的关键，只改颜色不改布局的话仍然会贴在左边。 */
.msg.user{display:block;width:fit-content;max-width:min(100%,680px);
  margin:0 0 12px auto;background:#e8f1ff;border-color:#cfe0f7;
  border-bottom-right-radius:3px}
.msg.assistant{background:var(--surface);border-color:var(--line);
  border-bottom-left-radius:3px}
/* 回答里的结构：小标题加粗、段间距拉开，长答案不再是一整块文字 */
#chatView .msg h3{font-size:calc(16.5px * var(--ui-fs, 1));font-weight:700;margin:14px 0 7px;
  letter-spacing:-.01em;line-height:1.5}
#chatView .msg h4{font-size:calc(15.5px * var(--ui-fs, 1));font-weight:700;margin:12px 0 6px;line-height:1.55}
#chatView .msg p{margin:0 0 8px}
#chatView .msg p:last-child{margin-bottom:0}
#chatView .msg ul,#chatView .msg ol{margin:6px 0 10px;line-height:1.75}
#chatView .msg li{margin:3px 0}
#chatView .msg strong{font-weight:700;color:var(--ink)}
#chatView .msg .mdtable{font-size:calc(15px * var(--ui-fs, 1))}
#chatView .msg blockquote{margin:8px 0;padding:6px 12px}
.ask{border-radius:999px;border-color:var(--line);font-size:calc(12.5px * var(--ui-fs, 1))}
.ask:hover{background:var(--surface-2);border-color:var(--line-2);color:var(--ink)}
/* Empty chat: put the welcome block in the optical centre of the canvas
   instead of leaving a tall band of dead space under it. */
.chatlog:has(.chatwelcome){display:flex;flex-direction:column;justify-content:center}
.chatlog:has(.chatwelcome) .chatwelcome{margin:0 auto;padding-bottom:5vh}
.chatwelcome h2{font-size:calc(26px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.03em}
.chatwelcome p{color:var(--ink-2);font-size:calc(13px * var(--ui-fs, 1))}
.cw-card{background:var(--surface);border-color:var(--line)}
.cw-card:hover{background:var(--surface-2);border-color:var(--line-2)}
.cw-brief{margin-top:18px;display:flex;flex-direction:column;gap:6px;align-items:flex-start}
.cw-brief-h{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);margin-bottom:2px}
.cw-brief-card{align-items:flex-start;text-align:left}
.cw-w{display:block;font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);margin-top:3px;line-height:1.5}

/* 智能助手页：Claude Code 暖色（第一版）。只作用于聊天内容区；
   左侧主导航与会话列表的“选中/点击”统一用原始蓝色，避免同一列里两种强调色。 */
#chatView .chatwrap{
  --accent:#C56A45; --accent-ink:#A34E2F; --accent-soft:#F1EAE5;
  --accent-line:#E4D2C7; --accent-hi:#EADDD4;
}
:root[data-theme="dark"] #chatView .chatwrap{
  --accent:#D98A65; --accent-ink:#E7A985; --accent-soft:#382F29;
  --accent-line:#5A4438; --accent-hi:#42352E;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) #chatView .chatwrap{
    --accent:#D98A65; --accent-ink:#E7A985; --accent-soft:#382F29;
    --accent-line:#5A4438; --accent-hi:#42352E;
  }
}
/* 用户气泡固定浅蓝，不跟随助手页的 Claude 暖色：暖色画布 + 浅蓝气泡，
   一眼能分清“我说的”和“助手答的”。 */
:root[data-theme="dark"] .msg.user{background:#1c2f47;border-color:#2f4d70}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .msg.user{background:#1c2f47;border-color:#2f4d70}
}
/* 会话列表选中态：与左侧主导航同一套蓝色，不再跟着聊天内容变暖色 */
.chatconv-item.on{background:var(--sel);color:var(--sel-ink)}
.chatconv-item.on .cc-title{color:var(--sel-ink)}
#chatView .chatlog:has(.chatwelcome){display:block}
#chatView .chatlog:has(.chatwelcome) .chatwelcome{margin:4vh auto 0;padding-bottom:20px}
#chatView .chatwelcome h2{font-size:calc(27px * var(--ui-fs, 1));line-height:1.3;font-weight:650;letter-spacing:-.4px;margin:0 0 8px}
#chatView .chatwelcome p{font-size:calc(14px * var(--ui-fs, 1));line-height:1.65;color:var(--ink-3);max-width:620px}
#chatView .cw-mark{width:44px;height:44px;border-radius:12px;background:var(--accent-soft);
  color:var(--accent-ink);box-shadow:none}
#chatView .cw-card{border-radius:8px}
#chatView .cw-card:hover{background:var(--accent-soft);border-color:var(--accent-line)}
#chatView #chatSend{background:var(--ink);border-color:var(--ink);color:var(--surface)}
#chatView #chatSend:hover{background:var(--ink);border-color:var(--ink);color:var(--surface);
  filter:brightness(.94)}

/* ---- Dialogs / overlays ------------------------------------------------ */
.mask{background:rgba(41,40,36,.34)}
.dlg{border:1px solid var(--line);border-radius:14px;
  box-shadow:0 24px 64px rgba(41,40,36,.16);padding:24px 26px}
.dlg h3{font-size:calc(17px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.01em}
.dlg .db{font-size:calc(14px * var(--ui-fs, 1));line-height:1.75}
.dlg .dbar{margin-top:22px;gap:9px}
.mask.on .dlg{animation:tpDlgIn .18s cubic-bezier(.2,.7,.3,1) both}
@keyframes tpDlgIn{from{opacity:0;transform:scale(.985)}to{opacity:1;transform:none}}
.msel .msPanel,.morePanel,.batchPanel,.acctMenu{box-shadow:var(--shadow);
  border-color:var(--line);border-radius:10px}
.toast{border-radius:8px;box-shadow:var(--shadow);font-size:calc(12.5px * var(--ui-fs, 1))}
.toast.ok,.toast.danger,.toast.info{color:var(--surface)}
.rp-unit-del:hover,.morePanel .clearRow .btn:hover,.dupwarn .btn:hover{
  background:var(--bad);border-color:var(--bad);color:var(--surface)}
.richeditor td,.richeditor th{border-color:var(--line-2)}

/* ---- Login -------------------------------------------------------------- */
/* 登录页保留原始的三层背景（白蒙版 + 淡蓝光晕 + 大楼照片），
   只是尺寸/圆角沿用 v4.1 的组件形状。 */
.loginwrap{background:
  linear-gradient(135deg,rgba(255,255,255,.93) 0%,rgba(255,255,255,.78) 45%,
                  rgba(238,244,255,.72) 100%),
  radial-gradient(circle at 72% 28%,rgba(51,112,255,.10),transparent 58%),
  url("/login-bg.jpg") center 42% / cover no-repeat,
  linear-gradient(160deg,#eef2f8 0%,#e6ecf6 100%)}
.loginbox{background:var(--surface);border:1px solid var(--line);
  border-radius:14px;box-shadow:0 24px 64px rgba(24,32,48,.16);padding:32px 30px 26px}
.loginbrand{font-size:calc(18px * var(--ui-fs, 1));font-weight:600}
.logindot{background:var(--accent);border-radius:2px}
.logininput{background:var(--surface-2);border-color:transparent}
.logininput:focus{background:var(--surface);border-color:var(--accent-line)}
.loginbtn{border-radius:8px;font-weight:600}

/* ---- Dark-mode fixes for legacy hard-coded colours --------------------- */
:root[data-theme="dark"] .loginwrap{
  background:linear-gradient(135deg,rgba(23,24,27,.95),rgba(31,32,36,.9)),
    url("/login-bg.jpg") center 42% / cover no-repeat,var(--ground)}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .loginwrap{
    background:linear-gradient(135deg,rgba(23,24,27,.95),rgba(31,32,36,.9)),
      url("/login-bg.jpg") center 42% / cover no-repeat,var(--ground)}
}
:root[data-theme="dark"] .toast{background:var(--surface-2);color:var(--ink)}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .toast{background:var(--surface-2);color:var(--ink)}
}
:root[data-theme="dark"] .pv,
:root[data-theme="dark"] .loginbox{background:var(--surface)}

/* ---- Responsive -------------------------------------------------------- */
@media (max-width:1280px){
  body{grid-template-columns:200px 1fr}
  .wrap{grid-template-columns:340px 1fr}
  .search{width:230px}
  .detail{padding:0 22px 40px}
}
@media (max-width:1100px){
  body{grid-template-columns:64px 1fr}
  .side{padding:12px 6px}
  .side button{justify-content:center;padding:0;box-shadow:none}
  .side button.on{box-shadow:none}
  .wrap{grid-template-columns:1fr}
  .detail{padding:0 18px 36px}
  .top{height:auto;min-height:52px;flex-wrap:wrap;gap:6px;padding:6px 14px}
}
@media (max-width:720px){
  .dlg{padding:20px}
  .dname{font-size:calc(22px * var(--ui-fs, 1))}
  .rp-head h2{font-size:calc(22px * var(--ui-fs, 1))}
}
@media (prefers-reduced-motion: reduce){
  .mask.on .dlg{animation:none!important}
  .btn,.row,.side button,.cw-card,.lgitem,.seg button{transition:none!important}
}

/* ============================================================================
   v5 — Apple-inspired visual system
   ----------------------------------------------------------------------------
   A final, purely visual layer on top of the existing business UI. It changes
   colour, type, spacing, hairlines, radii and motion only — every DOM contract,
   route, permission and data path stays exactly as it was.

   Design language
     · canvas #f5f5f7 / content white / ink #1d1d1f
     · one accent — Apple Blue #0071e3
     · hairlines and soft fills instead of heavy borders
     · 14–22px radii, pill controls, generous rhythm
     · SF-style type scale with tight display tracking
     · motion that answers an action: 200–420ms, Apple ease curves
   ============================================================================ */

/* ---------- 0. Elevation tokens ---------- */
:root{
  --elev:0 1px 2px rgba(16,24,40,.05),0 0 0 1px rgba(16,24,40,.04);
  --elev-2:0 8px 24px rgba(16,24,40,.10);
  --elev-card:0 1px 2px rgba(16,24,40,.03);
}
:root[data-theme="dark"]{
  --elev:0 1px 3px rgba(0,0,0,.5),0 0 0 1px #27272a;
  --elev-2:0 12px 32px rgba(0,0,0,.5);
  --elev-card:0 1px 2px rgba(0,0,0,.3);
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --elev:0 1px 3px rgba(0,0,0,.5),0 0 0 1px #27272a;
    --elev-2:0 12px 32px rgba(0,0,0,.5);
    --elev-card:0 1px 2px rgba(0,0,0,.3);
  }
}

/* ---------- 1. Global text, scrollbars, focus ---------- */
::selection{background:rgba(0,113,227,.16);color:var(--ink)}
*{scrollbar-color:var(--scroll-thumb) transparent;scrollbar-width:thin}
::-webkit-scrollbar{width:10px;height:10px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:var(--scroll-thumb);border:3px solid transparent;
  background-clip:content-box;border-radius:999px}
::-webkit-scrollbar-thumb:hover{background:var(--ink-3);border:3px solid transparent;
  background-clip:content-box}
a{color:var(--accent-ink);text-decoration:none}
a:hover{text-decoration:underline}
h1,h2,h3,h4{letter-spacing:-.015em}
.num,.stat-n,.rh-v,.rp-card .v,.rh-ring-center b,.count b{letter-spacing:-.02em}
button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,
[tabindex]:focus-visible{outline:2px solid var(--accent);outline-offset:2px}

/* ---------- 2. Sidebar ---------- */
body{grid-template-columns:248px 1fr}
.side{padding:18px 14px 12px;background:var(--nav);border-right:1px solid var(--line)}
.sbrand{padding:4px 10px 20px;gap:11px;font-size:calc(15.5px * var(--ui-fs, 1));letter-spacing:-.01em}
.sbrand img{width:30px;height:30px;border-radius:9px;
  box-shadow:0 1px 2px rgba(0,0,0,.14),0 0 0 .5px rgba(0,0,0,.06)}
.sbrand b{font-weight:600}
.sgroup{padding:16px 12px 8px;font-size:calc(10.5px * var(--ui-fs, 1));font-weight:600;
  letter-spacing:.12em;color:var(--ink-3)}
.side button{height:38px;padding:0 11px;gap:11px;border-radius:10px;
  font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink-2);
  transition:background-color .2s var(--ease),color .2s var(--ease),
    box-shadow .2s var(--ease),transform .12s var(--ease)}
.side button:hover{background:var(--fill-hover);color:var(--ink)}
.side button:active{transform:scale(.985)}
.side button.on{background:var(--surface);color:var(--ink);font-weight:600;
  box-shadow:var(--elev)}
.side button.on .ico{color:var(--accent);opacity:1;stroke-width:1.8}
.sfoot{padding:12px 2px 2px;border-top:1px solid var(--line)}
.acct{height:42px;padding:0 9px;border-radius:10px;
  transition:background-color .2s var(--ease)}
.acct:hover{background:var(--fill-hover)}
.acct .av{width:26px;height:26px;font-size:calc(11px * var(--ui-fs, 1));font-weight:600;color:#fff;
  background:var(--accent);box-shadow:none}
.acct .txt b{font-size:calc(13px * var(--ui-fs, 1))}
.acct .txt i{font-size:calc(11px * var(--ui-fs, 1))}
.acctMenu{border:1px solid var(--line);border-radius:14px;background:var(--surface);
  box-shadow:var(--elev-2);padding:6px}
.acctMenu button{height:34px;line-height:34px;border-radius:8px;font-size:calc(13px * var(--ui-fs, 1))}
.acctMenu button:hover{background:var(--fill-hover)}
.acctMenu .ver{font-size:calc(10.5px * var(--ui-fs, 1))}

/* ---------- 3. Top bars / filters ---------- */
.top{height:60px;padding:0 24px;gap:10px;background:var(--surface);
  border-bottom:1px solid var(--line)}
.brand{font-size:calc(14px * var(--ui-fs, 1));font-weight:600}
.search{width:300px;height:36px;padding:0 15px;border:1px solid transparent;
  border-radius:999px;background:var(--surface-2);color:var(--ink);font-size:calc(13px * var(--ui-fs, 1));
  transition:background-color .2s var(--ease),border-color .2s var(--ease),
    box-shadow .2s var(--ease)}
.search::placeholder{color:var(--ink-3)}
.search:hover{border-color:var(--line)}
.search:focus{background:var(--surface);border-color:var(--accent);box-shadow:var(--ring)}
.sel,.msel > .msbtn,.vsel,.stagesel{height:36px;padding:0 13px;border:1px solid transparent;
  border-radius:999px;background:var(--surface-2);color:var(--ink-2);font-size:calc(13px * var(--ui-fs, 1));
  transition:background-color .2s var(--ease),border-color .2s var(--ease),
    color .2s var(--ease),box-shadow .2s var(--ease)}
.sel:hover,.msel > .msbtn:hover,.vsel:hover,.stagesel:hover{
  border-color:var(--line);color:var(--ink)}
.sel:focus,.msel > .msbtn:focus,.vsel:focus,.stagesel:focus{
  border-color:var(--accent);box-shadow:var(--ring)}
.msel > .msbtn.active{background:var(--accent-soft);border-color:transparent;
  color:var(--accent-ink)}
.count{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);letter-spacing:.01em}
.count b{font-size:calc(15px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.vdiv{height:16px;background:var(--line)}
.top2{padding:9px 20px;gap:6px;background:var(--surface);border-bottom:1px solid var(--line)}
.jobbar,.archbar{padding:9px 24px;background:var(--surface);border-color:var(--line)}
.tabbar{padding:8px 24px;background:var(--surface);border-bottom:1px solid var(--line)}
.tabs{display:flex;flex-wrap:wrap;gap:2px;padding:3px;border-radius:999px;
  background:var(--surface-2)}
.tabs button{padding:5px 14px;border:1px solid transparent;border-radius:999px;
  background:transparent;color:var(--ink-2);font-size:calc(12.5px * var(--ui-fs, 1));
  transition:background-color .2s var(--ease),color .2s var(--ease),
    box-shadow .2s var(--ease)}
.tabs button:hover{background:var(--fill-hover);color:var(--ink)}
.tabs button.on{background:var(--surface);border-color:transparent;color:var(--ink);
  font-weight:600;box-shadow:var(--elev)}

/* ---------- 4. Buttons ---------- */
.btn{height:34px;padding:0 15px;border:1px solid transparent;border-radius:999px;
  background:var(--surface-2);color:var(--ink);font-size:calc(13px * var(--ui-fs, 1));font-weight:500;
  line-height:1.2;transition:background-color .2s var(--ease),color .2s var(--ease),
    border-color .2s var(--ease),transform .12s var(--ease),box-shadow .2s var(--ease)}
.btn:hover{background:var(--line);border-color:transparent;color:var(--ink)}
.btn:active{transform:scale(.97)}
.btn.primary,.btn-primary{background:var(--accent-soft);border-color:transparent;
  color:var(--accent-ink);font-weight:600}
.btn.primary:hover,.btn-primary:hover{background:var(--accent-hi);color:var(--accent-ink)}
.btn-green{background:var(--ok-soft);border-color:transparent;color:var(--ok)}
.btn-green:hover{background:var(--ok-hi);border-color:transparent;color:var(--ok)}
.btn-ok{background:var(--ok);border-color:var(--ok);color:#fff;font-weight:600}
.btn-ok:hover{background:var(--ok);border-color:var(--ok);color:#fff;filter:brightness(1.06)}
.btn-danger,.btn.danger{background:var(--bad-soft);border-color:transparent;
  color:var(--bad);font-weight:500}
.btn-danger:hover,.btn.danger:hover{background:var(--bad-line);border-color:transparent;
  color:var(--bad)}
.btn.sm{height:28px;padding:0 11px;font-size:calc(12px * var(--ui-fs, 1))}
.btn-lg{height:36px;padding:0 16px;font-size:calc(13.5px * var(--ui-fs, 1))}
.top2 .btn-lg{height:32px;padding:0 11px;font-size:calc(12px * var(--ui-fs, 1))}
.btn:disabled{opacity:.38;cursor:not-allowed;transform:none}
.btn.busy{border-color:var(--accent-line);color:var(--accent-ink);
  background:var(--accent-soft)}
.btn.reviewed{background:var(--ok-soft);border-color:transparent;color:var(--ok)}
.btn.reviewed:hover{background:var(--ok-hi);border-color:transparent;color:var(--ok)}
#btnProp.on{background:var(--accent-soft);border-color:transparent;color:var(--accent-ink)}

/* iOS-style segmented control */
.seg{display:inline-flex;gap:2px;padding:3px;border:0;border-radius:999px;
  background:var(--surface-2);overflow:visible}
.seg button{border:0;border-right:0;border-radius:999px;background:transparent;
  color:var(--ink-2);padding:5px 14px;font-size:calc(12.5px * var(--ui-fs, 1));
  transition:background-color .2s var(--ease),color .2s var(--ease),
    box-shadow .2s var(--ease)}
.seg button:hover{background:var(--fill-hover);color:var(--ink)}
.seg button.on{background:var(--surface);color:var(--ink);font-weight:600;
  box-shadow:var(--elev)}
.tier-sec .seg button{font-size:calc(13.5px * var(--ui-fs, 1));padding:6px 18px}

/* ---------- 5. Inputs ---------- */
input:not([type=checkbox]):not([type=radio]),select,textarea{
  border:1px solid transparent;border-radius:10px;background:var(--surface-2);
  color:var(--ink);transition:background-color .2s var(--ease),
    border-color .2s var(--ease),box-shadow .2s var(--ease)}
input:not([type=checkbox]):not([type=radio]):hover,select:hover,textarea:hover{
  border-color:var(--line-2)}
input:not([type=checkbox]):not([type=radio]):focus,select:focus,textarea:focus{
  outline:none;background:var(--surface);border-color:var(--accent);
  box-shadow:var(--ring)}
input[type=checkbox],input[type=radio]{accent-color:var(--accent)}

/* ---------- 6. Candidate / job list ---------- */
.wrap{grid-template-columns:380px 1fr}
.listwrap{background:var(--surface);border-right:1px solid var(--line)}
.list{padding:8px}
.row{grid-template-columns:3px 18px 30px 1fr auto;gap:10px;
  padding:10px 12px 10px 0;margin:2px 0;border-bottom:0;border-radius:12px;
  transition:background-color .18s var(--ease)}
.row.jrow{grid-template-columns:3px 1fr auto}
.row:hover{background:var(--surface-2)}
.row.on{background:var(--accent-soft)}
.rowbar{width:3px;min-height:38px;border-radius:999px}
.row.on .rowbar{background:var(--accent)}
.row .nm{font-size:calc(14.5px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.01em}
.row .sub{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3)}
.av{width:30px;height:30px;background:var(--surface-2);font-size:calc(11.5px * var(--ui-fs, 1))}
.pager{padding:10px 14px;background:var(--surface);border-top:1px solid var(--line);
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);gap:6px 10px}
.pager .btn{height:28px;padding:0 11px;font-size:calc(12px * var(--ui-fs, 1))}
.pgjumpwrap{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.pgbreak{flex-basis:100%;width:0;height:0;margin:0;padding:0}
.pgwrap .pg,.ppager .pg,.pgjump{border-radius:8px;border-color:var(--line);
  background:var(--surface)}
.tier{border-radius:999px;font-size:calc(11.5px * var(--ui-fs, 1));font-weight:600}
.empty{padding:36px 18px;color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1))}
.listmask{background:rgba(0,0,0,.22)}

/* ---------- 7. Detail ---------- */
.detail{padding:0 36px 56px;background:var(--surface)}
.detail > *{max-width:1180px}
.detail-toolbar{padding:16px 0 12px;background:var(--surface);
  border-bottom:1px solid var(--line);box-shadow:none}
.detail.swap > *:not(.detail-toolbar){animation:appleViewIn .32s var(--ease-out) both}
.profile-head{margin-top:24px}
.dname{font-size:calc(28px * var(--ui-fs, 1));font-weight:650;letter-spacing:-.03em;line-height:1.22}
.av-lg{width:104px;height:104px;border:0;border-radius:18px;background:var(--surface-2);
  box-shadow:0 1px 3px rgba(0,0,0,.08);font-size:calc(32px * var(--ui-fs, 1))}
.dmeta{font-size:calc(14px * var(--ui-fs, 1));gap:8px 12px;color:var(--ink-2)}
#detail .dmeta .chipl{font-size:calc(14px * var(--ui-fs, 1))}
.dmeta .edv{background:var(--surface-2);border:1px solid transparent;border-radius:999px;
  padding:4px 12px;font-size:calc(13.5px * var(--ui-fs, 1))}
.dmeta .edv:hover{background:var(--accent-soft);border-color:transparent;
  color:var(--accent-ink)}
.dmeta .edv.empty{color:var(--ink-3)}
.dmeta.dmeta2{margin-top:12px}
#detail .dmeta.dmeta2 .chipl{font-size:calc(13px * var(--ui-fs, 1));font-weight:600;padding:4px 12px;
  border:1px solid transparent;border-radius:999px;background:var(--surface-2);
  color:var(--ink-2)}
.dmeta.dmeta2 .stagechip{background:var(--accent-soft);border-color:transparent;
  color:var(--accent-ink)}
.dmeta.dmeta2 .offerchip{background:var(--ok-soft);border-color:transparent;color:var(--ok)}
.dmeta.dmeta2 .ochip{font-size:calc(13px * var(--ui-fs, 1));padding:4px 12px}
.fdsep{background:var(--line-2)}
.vsep{background:var(--line)}

/* sections */
.sec{margin-top:30px}
.sec > h3,#detail .sec > h3{font-size:calc(17px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.015em;
  color:var(--ink);border-bottom:1px solid var(--line);padding-bottom:10px;
  margin-bottom:14px}
.sec.tier-sec{margin-top:24px}
.sec.tier-sec > h3{font-size:calc(17px * var(--ui-fs, 1));border-bottom:0;padding-bottom:0;margin-bottom:10px}
.profile-layout{gap:0 32px;font-size:calc(14px * var(--ui-fs, 1))}
.profile-layout .sec > h3{font-size:calc(15px * var(--ui-fs, 1))}
#detail .ev{font-size:calc(14px * var(--ui-fs, 1));line-height:1.75;background:var(--surface-2);
  border-left:0;border-radius:12px;padding:12px 14px;color:var(--ink-2)}
#detail .sec .ev b{color:var(--ink);font-weight:600}
#detail .sum{font-size:calc(15.5px * var(--ui-fs, 1));font-weight:500;line-height:1.7;color:var(--ink)}
#detail .sec.quiet > h3{font-size:calc(14px * var(--ui-fs, 1));letter-spacing:0;color:var(--ink-2)}
#detail .sec.quiet .ev{font-size:calc(13px * var(--ui-fs, 1));background:var(--surface-2)}
.honosec .ev{background:var(--surface-2);border-radius:12px;padding:10px 13px}
.proj-item{border-left:0;border-radius:14px;background:var(--surface-2);
  padding:12px 14px}
.proj-dir{border:0;border-radius:12px;background:var(--accent-soft)}
.proj-dir span{color:var(--accent-ink)}
.fgroup{background:var(--surface-2);border-radius:14px;padding:14px 16px}
.fgroup > h4{font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink-3);letter-spacing:.02em}
.ivqwrap{background:var(--surface-2);border-radius:14px;padding:14px 16px}
.ivrow + .ivrow{border-top:1px solid var(--line)}
.ivrow .multi{border-color:transparent;background:var(--surface-2);border-radius:10px}
.edu-band{border-color:var(--line)}
.edu-edit{border-top-color:var(--line)}
.fld > .fl,.lbl2{color:var(--ink-3)}

/* chips */
.chipl,.jchip,.rk,.stg,.ochip,.achip,.jst,.prisk,.flagbad,.flagwarn,.flagneutral,
.mchip,.tochip,.ivrow .mchip{border-radius:999px;border-color:transparent}
.chipl{padding:3px 10px;font-size:calc(12px * var(--ui-fs, 1));font-weight:500;background:var(--accent-soft);
  color:var(--accent-ink)}
.chipl.gray{background:var(--surface-2);color:var(--ink-2)}
.jchip{padding:2px 10px;font-size:calc(12px * var(--ui-fs, 1));background:var(--surface-2);color:var(--ink-2)}
.jchip:hover{background:var(--accent-soft);color:var(--accent-ink);border-color:transparent}
.rk{padding:2px 9px;font-size:calc(12px * var(--ui-fs, 1));background:var(--accent-soft);color:var(--accent-ink)}
.rk.none{background:transparent;color:var(--ink-3)}
.stg,.jst{padding:3px 9px;font-size:calc(11.5px * var(--ui-fs, 1))}
.ochip{padding:3px 11px;font-size:calc(12.5px * var(--ui-fs, 1))}
.achip{padding:2px 9px}
.prisk{padding:2px 9px}
.skill span{border:1px solid transparent;border-radius:999px;background:var(--surface-2);
  padding:4px 11px;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2)}
.skill .hit{background:var(--ok-soft);color:var(--ok);border-color:transparent}
.skill .miss{background:var(--bad-soft);color:var(--bad);border-color:transparent}
.skill .plain.unverified{background:transparent;border-style:dashed;border-color:var(--line-2)}

/* banners / callouts */
.srcbar{margin-top:16px;padding:12px 16px;background:var(--ok-soft);border:0;
  border-radius:14px}
.srcbar .btn{border-radius:999px;background:var(--surface);border-color:transparent}
.srcbar .btn:hover{background:var(--ok);border-color:var(--ok);color:#fff}
.dupwarn{border:0;border-radius:14px;background:var(--warn-soft);padding:12px 14px}
.dupwarn .btn{border-radius:999px;border-color:transparent;background:var(--surface)}
.quality{border-left:3px solid var(--warn);border-radius:12px;padding:12px 14px}
.sensline{border:0;border-radius:12px;padding:10px 13px}
.sensline.none{background:var(--surface-2)}
.dcard{border:0;border-radius:12px;background:var(--accent-soft);padding:12px 14px}
.dcard.prop{background:var(--warn-soft)}
.msgline{border:0;border-radius:999px;background:var(--ok-soft);color:var(--ok)}
.msgline.bad{background:var(--bad-soft);color:var(--bad)}
.msgline.busy{background:var(--surface-2);color:var(--ink-3)}
.taskbar{background:var(--warn-soft);border-bottom:1px solid var(--line)}
.progfill{background:var(--accent);border-radius:999px}
/* 思考块：DeepSeek 式“已思考（用时 N 秒）”折叠头 + 左侧竖线正文。 */
.thinkbox{background:transparent;border:0;border-radius:0;margin:0 0 18px;
  overflow:visible}
.thinkbox > summary{display:flex;align-items:center;gap:6px;padding:3px 0;
  font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3);cursor:pointer;list-style:none}
.thinkbox > summary::-webkit-details-marker{display:none}
.thinkbox > summary::before{content:'›';font-size:calc(17px * var(--ui-fs, 1));line-height:1;
  color:var(--ink-3);transition:transform .15s var(--ease)}
.thinkbox[open] > summary::before{transform:rotate(90deg)}
.thinkbox .think-body{margin:8px 0 0;padding:2px 0 2px 16px;
  border-left:2px solid var(--line-2);border-radius:0;
  background:transparent;color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1));
  line-height:1.75;max-height:210px;overflow:auto;white-space:normal}
.thinkbox .think-body p{margin:0 0 6px}
.thinkbox .think-body p:last-child{margin-bottom:0}
.think-live{display:block;margin:0 0 14px;padding:0;border:0;
  border-radius:0;background:transparent}
.think-live-h{display:flex;align-items:center;gap:6px;font-size:calc(12.5px * var(--ui-fs, 1));
  color:var(--ink-3);margin-bottom:6px}
.think-live-h::before{content:'›';font-size:calc(17px * var(--ui-fs, 1));line-height:1;
  color:var(--accent);transform:rotate(90deg)}
.think-live .think-body{margin:0;padding:2px 0 2px 16px;
  border-left:2px solid var(--line-2);border-radius:0;
  background:transparent;color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1));
  line-height:1.75;max-height:180px;overflow:auto;white-space:pre-wrap}
.mchart{border:0;border-radius:14px;background:var(--surface-2)}
.pvbox{border:0;border-radius:12px;background:var(--surface-2)}
.outitem{border:0;border-radius:10px;background:var(--surface-2)}
.outitem:hover{background:var(--fill-hover)}
.metric-row{border-radius:10px;background:var(--surface-2)}
.rawbox{border:0;border-radius:14px;overflow:hidden;box-shadow:0 0 0 1px var(--line)}
.rawbox > summary{background:var(--surface-2);color:var(--ink-2)}
.auditbox{border:0;border-radius:14px;overflow:hidden;box-shadow:0 0 0 1px var(--line)}
.auditbox > summary{background:var(--surface-2);color:var(--ink-2);font-size:calc(12.5px * var(--ui-fs, 1))}
.auditbox > summary:hover{background:var(--line)}
.auditbox th{background:transparent;color:var(--ink-3);border-bottom:1px solid var(--line)}
.auditbox td{border-bottom:1px solid var(--line)}

/* fields that open on click */
.edv{border-radius:8px;background:var(--surface-2)}
.edv:hover{background:var(--accent-soft);border-color:transparent;color:var(--accent-ink)}
.edu-field input,.edu-field select{border-radius:9px;background:var(--surface-2)}

/* duplicate / pinned comparison tabs */
.pinned-tabs{margin:0 -36px;padding:8px 36px;background:var(--surface);
  border-bottom:1px solid var(--line);gap:6px}
.pinned-tab{border:0;border-radius:999px;background:var(--surface-2);
  padding:7px 12px;margin-bottom:0;color:var(--ink-2)}
.pinned-tab:hover{background:var(--fill-hover)}
.pinned-tab.on{background:var(--accent-soft);color:var(--accent-ink);font-weight:600;
  border:0;box-shadow:none}
.pinned-tab.on .pt-name{color:var(--accent-ink)}
.pinned-profile{padding-top:22px}

/* ---------- 8. Overview / analysis ---------- */
.ovcol,.ov-analysis,.stat{background:var(--surface-2);border:0;border-radius:18px;
  padding:20px 22px;box-shadow:none}
.ovcol > h3{font-size:calc(16px * var(--ui-fs, 1));font-weight:600;border-bottom:1px solid var(--line);
  padding-bottom:12px;margin-bottom:14px}
.ov-analysis{padding:20px 22px}
.ana-workbench{background:transparent;border:0;border-radius:0;padding:0}
.ana-controls{background:var(--surface);border:0;border-radius:14px;padding:14px 16px;
  box-shadow:0 0 0 1px var(--line)}
.ov-todos .todo{border-bottom:1px solid var(--line);padding:12px 10px;margin:0 -10px;
  border-radius:12px;cursor:pointer;
  transition:background-color .15s var(--ease),transform .12s var(--ease)}
.ov-todos .todo:hover{background:var(--surface)}
.ov-todos .todo:active{background:var(--fill-hover)}
.ov-todos .todo:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.ov-todos .todo::after{content:'›';margin-left:auto;align-self:center;flex:none;
  color:var(--ink-3);font-size:calc(17px * var(--ui-fs, 1));line-height:1;
  transition:color .15s var(--ease),transform .15s var(--ease)}
.ov-todos .todo:hover::after{color:var(--accent);transform:translateX(2px)}
.todo-t{font-size:calc(14px * var(--ui-fs, 1))}
.todo-w{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2)}
.todo-a{font-size:calc(12.5px * var(--ui-fs, 1))}
.stat{padding:16px 18px}
.stat-n{font-size:calc(30px * var(--ui-fs, 1));font-weight:600}
.stat-l{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2)}
.stat-h{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3)}
.ovjob-track{height:8px;background:var(--surface);border-radius:999px}
.ovjob-track i{background:var(--accent);border-radius:999px}
.ovjob-head{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2)}
.lgitem{border-radius:8px;font-size:calc(12.5px * var(--ui-fs, 1))}
.lgitem:hover{background:var(--fill-hover)}
.anack{border-radius:999px;border-color:transparent;background:var(--surface)}
.anack:hover{border-color:transparent;background:var(--fill-hover)}
.anack.on{background:var(--accent-soft);border-color:transparent;color:var(--accent-ink)}
.dimbtn{border-radius:999px;border-color:transparent;background:var(--surface)}
.dimbtn.on{background:var(--accent-soft);border-color:transparent;color:var(--accent-ink)}
.barchart .btrack{height:10px;border-radius:999px;background:var(--surface)}
.barchart .btrack i{border-radius:999px}

/* ---------- 9. Recruit progress ---------- */
#recruitView.on{padding:28px 32px 56px;background:var(--ground)}
.rp-head h2{font-size:calc(28px * var(--ui-fs, 1));font-weight:650;letter-spacing:-.03em}
.rp-card,.rp-degree,.rp-health-card,.rp-wrap,.recruit-hero{background:var(--surface);
  border:0;border-radius:20px;box-shadow:0 0 0 1px var(--line)}
.rp-card{padding:22px 24px}
.rp-card::before{display:none}
.rp-card .k{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);font-weight:500;letter-spacing:.01em}
.rp-card .v{font-size:calc(36px * var(--ui-fs, 1));font-weight:650;letter-spacing:-.035em;margin-top:4px}
.rp-degree{padding:18px 20px}
.rp-degree .dt{font-size:calc(15px * var(--ui-fs, 1));font-weight:600}
.recruit-hero{padding:28px 32px;border-radius:24px}
.recruit-hero::after{display:none}
.rh-ring-center b{font-size:calc(40px * var(--ui-fs, 1));font-weight:650;letter-spacing:-.04em}
.rh-ring-center span{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.rh-kpis{border-bottom-color:var(--line);padding-bottom:18px;margin-bottom:18px}
.rh-v{font-size:calc(30px * var(--ui-fs, 1));font-weight:650;letter-spacing:-.03em}
.rh-k{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);letter-spacing:.01em}
.rh-degrees{border-top-color:var(--line);padding-top:16px}
.rh-degree{border-left-color:var(--line)}
.rh-dname{font-weight:600}
.rp-tabs{display:inline-flex;gap:2px;border:0;background:var(--surface-2);
  border-radius:999px;padding:3px;margin-bottom:18px}
.rp-tab{border:0;border-radius:999px;padding:7px 17px;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-2);
  transition:background-color .2s var(--ease),color .2s var(--ease),
    box-shadow .2s var(--ease)}
.rp-tab:hover{background:var(--fill-hover);color:var(--ink)}
.rp-tab.on{background:var(--surface);color:var(--ink);border:0;font-weight:600;
  box-shadow:var(--elev)}
.rp-bar .btn,.rp-toolbar .btn{border-radius:999px}
.rp-wrap{border-radius:18px}
.rp-table th{background:var(--surface-2);color:var(--ink-3);font-size:calc(11.5px * var(--ui-fs, 1));
  font-weight:600;letter-spacing:.03em;padding:12px 10px;border-bottom:1px solid var(--line)}
.rp-table th.plan{background:var(--surface-2);color:var(--warn)}
.rp-table th.calc{background:var(--surface-2);color:var(--accent-ink)}
.rp-table th.sign{background:var(--surface-2);color:var(--plum)}
.rp-table td{padding:12px 10px;border-bottom:1px solid var(--line)}
.rp-table tbody tr.unit-even td{background:var(--row-alt)}
.rp-table tbody tr.unit-even td.unit{background:var(--row-unit)}
.rp-table tbody tr.unit-even.has-sign td{background:var(--ok-soft)}
.rp-table tbody tr.unit-even.has-sign td.unit{background:var(--ok-hi)}
.rp-table input.rp-num{border-radius:8px;border-color:transparent;background:var(--surface-2)}
.rp-signee{background:var(--accent-soft);color:var(--accent-ink);border-radius:999px;
  font-size:calc(11.5px * var(--ui-fs, 1));padding:3px 9px}
.rp-signee:hover{background:var(--accent-hi)}
.rp-empty{border:1px dashed var(--line-2);background:var(--surface);border-radius:18px}
.rp-health-card{padding:16px 18px}
.rp-form > input,.rp-date-range input{border-radius:10px;background:var(--surface-2);
  border-color:transparent;height:38px}

/* ---------- 10. Schedule ---------- */
#scheduleView.on{padding:28px 32px 22px;background:var(--ground)}
.sched-head{margin-bottom:16px}
.sched-title{font-size:calc(28px * var(--ui-fs, 1));font-weight:650;letter-spacing:-.03em}
.sched-sub{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3)}
.sched-tools .btn{border-radius:999px}
.sched-month,.sched-week{border:0;border-radius:18px;background:var(--surface);
  box-shadow:0 0 0 1px var(--line);overflow:hidden}
.sched-dow{background:var(--surface-2);color:var(--ink-3);font-size:calc(11px * var(--ui-fs, 1));
  font-weight:600;letter-spacing:.06em;border-color:var(--line);padding:10px 11px}
.sched-cell{min-height:124px;border-color:var(--line);padding:7px 8px}
.sched-cell.out{background:var(--surface-2)}
.sched-cell.out .sched-daynum{color:var(--ink-3);opacity:.5}
.sched-daynum{min-width:24px;height:24px;font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600}
.sched-cell.today .sched-daynum{background:var(--accent);color:#fff;
  box-shadow:none}
.sched-ev{border:0;border-left:0;border-radius:7px;background:var(--accent-soft);
  color:var(--accent-ink);padding:3px 7px;font-weight:500;
  transition:background-color .15s var(--ease),box-shadow .15s var(--ease)}
.sched-ev:hover{background:var(--accent-hi);filter:none;box-shadow:none}
.sched-ev .t{color:var(--accent-ink)}
.sched-ev.dragging{opacity:.4}
.sched-cell.drag-over{background:var(--accent-soft);outline:2px dashed var(--accent);
  outline-offset:-3px}
.sched-weekhead{background:var(--surface-2);border-bottom:1px solid var(--line)}
.sched-weekhead .sched-dayhead{border-left-color:var(--line);color:var(--ink-2)}
.sched-weekhead .sched-dayhead.today{background:var(--accent-soft);color:var(--accent-ink)}
.sched-daycol,.sched-timecol{border-color:var(--line)}
.sched-hline{border-top-color:var(--line)}
.sched-hline:nth-child(2n){background:var(--fill-hover)}

/* ---------- 11. Mail / editor ---------- */
#mailView.on{background:var(--ground)}
.mform{padding:24px 28px 40px;background:var(--surface-2);
  border-right:1px solid var(--line)}
.medit{padding:24px 30px 0;background:var(--surface)}
.mform .sec > h3{font-size:calc(15px * var(--ui-fs, 1))}
.mrow > label{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3)}
.mrow input,.mrow select,.mrow > div > input,.mrow > div > select{
  height:38px;border-radius:10px;border-color:transparent;background:var(--surface);
  font-size:calc(13.5px * var(--ui-fs, 1))}
.mrow input:focus,.mrow select:focus,.mrow > div > input:focus,
.mrow > div > select:focus{background:var(--surface);border-color:var(--accent);
  box-shadow:var(--ring)}
.mtool button{border:0;border-radius:8px;background:var(--surface-2);color:var(--ink-2);
  height:28px;min-width:30px}
.mtool button:hover{background:var(--line);border-color:transparent;color:var(--ink)}
.mtool .btn-primary{background:var(--accent-soft);color:var(--accent-ink)}
.richeditor,#mBody{border:1px solid var(--line);border-radius:14px;background:var(--surface);
  padding:16px 18px;line-height:1.75}
.richeditor:focus,#mBody:focus{border-color:var(--accent);box-shadow:var(--ring)}
.medit-actions{border-top:1px solid var(--line);background:var(--surface);padding:14px 0 18px}
.tochip{font-size:calc(14px * var(--ui-fs, 1));padding:5px 13px;border-radius:999px}
.pv{border:0;border-radius:16px;box-shadow:0 0 0 1px var(--line)}
.miss{border-radius:10px;background:var(--bad-soft);color:var(--bad)}
.acList{border:0;border-radius:14px;box-shadow:var(--elev-2)}
.acItem{border-radius:8px;padding:8px 11px}
.acItem:hover{background:var(--fill-hover);color:var(--ink)}
.acItem.sel{background:var(--accent-soft);color:var(--accent-ink)}

/* ---------- 12. Job management / archive ---------- */
#orgView.on{grid-template-columns:340px 1fr;background:var(--surface)}
.orgleft{background:var(--surface);border-right:1px solid var(--line)}
.orgleft .jobbar{border-top:1px solid var(--line);background:var(--surface)}
#archView.on{grid-template-columns:400px 1fr;background:var(--surface)}
#archBar{background:var(--surface);border-bottom:1px solid var(--line)}
.jrowacts .btn{height:30px;padding:0 12px;font-size:calc(12px * var(--ui-fs, 1))}
/* 岗位 JD：用满详情区宽度，短字段三列、长字段整行，标签在上方。 */
.jdgroup{background:var(--surface-2);border-radius:16px;padding:16px 18px;margin-top:10px}
.jdgrid{display:grid;grid-template-columns:1fr;gap:16px}
.jdgrid-3{grid-template-columns:minmax(0,1.8fr) minmax(0,1fr) minmax(0,1fr)}
.jdfield{display:flex;flex-direction:column;gap:7px;min-width:0;
  font-size:calc(12px * var(--ui-fs, 1));font-weight:500;color:var(--ink-3);letter-spacing:.01em}
.jdgroup .jdfield input,.jdgroup .jdfield select,.jdgroup .jdfield textarea{
  width:100%;min-width:0;height:40px;padding:0 12px;
  border:1px solid transparent;border-radius:10px;
  background:var(--surface);color:var(--ink);font:inherit;font-size:calc(14px * var(--ui-fs, 1));
  outline:none;transition:background-color .2s var(--ease),border-color .2s var(--ease),
    box-shadow .2s var(--ease)}
.jdgroup .jdfield textarea{height:auto;min-height:96px;padding:10px 12px;
  line-height:1.7;resize:vertical}
.jdgroup .jdfield .jdlist{min-height:64px}
.jdgroup .jdfield input:focus,.jdgroup .jdfield select:focus,
.jdgroup .jdfield textarea:focus{background:var(--surface);
  border-color:var(--accent);box-shadow:var(--ring)}
.jdgroup .jdfield .jdinline{display:flex;align-items:center;gap:8px;width:100%;
  height:40px;padding:0 12px;border:1px solid transparent;border-radius:10px;
  background:var(--surface)}
.jdgroup .jdfield .jdinline input{flex:1;width:auto;min-width:0;height:100%;
  padding:0;border:0;background:transparent;box-shadow:none}
.jdgroup .jdfield .jdinline input:focus{border:0;background:transparent;
  box-shadow:none}
.jdgroup .jdfield .jdinline:focus-within{border-color:var(--accent);
  box-shadow:var(--ring)}
.jdinline i{font-style:normal;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3);white-space:nowrap;flex:none}
.jdseg{display:flex;flex-wrap:wrap;gap:4px;padding:4px;border-radius:12px;
  background:var(--surface)}
.jdseg-btn{border:0;border-radius:8px;background:transparent;padding:6px 10px;
  font:inherit;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);cursor:pointer;
  transition:background-color .15s var(--ease),color .15s var(--ease)}
.jdseg-btn:hover{background:var(--fill-hover);color:var(--ink)}
.jdseg-btn.on{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}
@media (max-width:900px){.jdgrid-3{grid-template-columns:1fr}}
/* 插入表格弹窗：两列数字 + 右对齐动作，不再用会被 pre-wrap 拉散的行内布局。 */
.tblform{display:grid;grid-template-columns:1fr 1fr;gap:14px;white-space:normal}
/* 插入表格：贴近工具栏的小型行列选择器，不再占一个 560px 大弹窗。
   10×10 网格足够覆盖常用模板；更大的表插完用「＋行/＋列」扩展。 */
.tablepicker{position:fixed;z-index:320;width:232px;padding:11px 12px 10px;
  background:var(--surface);border:1px solid var(--line);border-radius:13px;
  box-shadow:0 18px 48px rgba(0,0,0,.22);user-select:none}
.tablepicker .tpgrid{display:grid;grid-template-columns:repeat(10,18px);gap:3px}
.tablepicker .tphint{white-space:normal}
.tablepicker .tplabel{white-space:nowrap}
.tablepicker .tpc{width:18px;height:18px;border:1px solid var(--line-2);border-radius:3px;
  background:var(--surface-2);cursor:pointer;transition:background-color .08s ease,border-color .08s ease}
.tablepicker .tpc.on{background:var(--accent-soft);border-color:var(--accent)}
.tablepicker .tpc.anchor{background:var(--accent);border-color:var(--accent)}
.tablepicker .tplabel{font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink);margin-bottom:8px;
  min-width:88px}
.tablepicker .tphint{font-size:calc(10.5px * var(--ui-fs, 1));color:var(--ink-3);margin-top:8px;line-height:1.4}
.tblfield{display:flex;flex-direction:column;gap:7px;font-size:calc(12.5px * var(--ui-fs, 1));
  color:var(--ink-3)}
.tblfield input{height:40px;padding:0 12px;border:1px solid transparent;
  border-radius:10px;background:var(--surface-2);font:inherit;font-size:calc(14px * var(--ui-fs, 1));
  color:var(--ink);outline:none}
.tblfield input:focus{background:var(--surface);border-color:var(--accent);
  box-shadow:var(--ring)}
.tblbar{display:flex;justify-content:flex-end;gap:8px;margin-top:18px}
.tblhint{margin-top:16px;font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.75;color:var(--ink-3);
  white-space:normal}
@media (max-width:720px){.tblform{grid-template-columns:1fr}}

/* ---------- 13. System settings / users ---------- */
#sysView.on{padding:28px 32px 56px;background:var(--ground)}
#sysView > *{max-width:1080px}
.cfgsec{background:var(--surface);border-radius:18px;padding:20px 22px;
  box-shadow:0 0 0 1px var(--line)}
.cfgsec > h3{border-bottom:1px solid var(--line);padding-bottom:12px;margin-bottom:14px}
.cfgsec .btn.sm{border-radius:999px}
.crow > label{font-size:calc(12.5px * var(--ui-fs, 1))}
.crow input,.crow select,.crow textarea,.cinput input,.cinput select,.cinput textarea,
.cval .ced{border-radius:10px;border-color:transparent;background:var(--surface-2);
  height:38px}
.cval textarea.ced,.crow textarea,.cinput textarea{height:auto}
.crow input:focus,.crow select:focus,.crow textarea:focus,.cinput input:focus,
.cinput select:focus,.cinput textarea:focus,.cval .ced:focus{
  border-color:var(--accent);box-shadow:var(--ring)}
.cedit{background:var(--surface-2);border-radius:14px;padding:12px 14px}
.dict-add input,.dict-bulk textarea{border-radius:10px;background:var(--surface-2);
  border-color:transparent}
#usersView{background:var(--ground)}
.uwrap{max-width:980px;margin:28px 32px 48px;padding:24px 26px 32px;background:var(--surface);
  border-radius:20px;box-shadow:0 0 0 1px var(--line)}
.uhead h3{font-size:calc(20px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.02em}
.utable th{border-bottom:1px solid var(--line);color:var(--ink-3);font-size:calc(11.5px * var(--ui-fs, 1));
  letter-spacing:.04em}
.utable td{border-bottom:1px solid var(--line);padding:12px 10px}
.utable tbody tr:hover td{background:var(--fill-hover)}

/* ---------- 14. Pipeline / proposals ---------- */
.pipe{padding:10px 24px;background:var(--surface);border-bottom:1px solid var(--line)}
.pipehead{border-bottom:1px solid var(--line)}
.pcol{border-right:1px solid var(--line)}
.pchip{border-radius:8px;padding:4px 8px}
.pchip:hover{background:var(--accent-soft);color:var(--accent-ink)}
.propbox{background:var(--surface);border-bottom:1px solid var(--line);padding:12px 24px}
/* 待确认提案属于人才库视图：切到其它页面时必须一起让位，
   否则展开过一次之后会一直挂在每个页面底部（已修）。 */
body.v-mail .propbox,body.v-org .propbox,body.v-archive .propbox,
body.v-sys .propbox,body.v-users .propbox,body.v-chat .propbox,
body.v-recruit .propbox,body.v-schedule .propbox{display:none!important}
.prow{border-bottom:1px solid var(--line)}
.prisk{border-radius:999px;background:var(--surface-2)}

/* ---------- 15. Tables ---------- */
.mdtable{border-collapse:separate;border-spacing:0;font-size:calc(13px * var(--ui-fs, 1));
  border-radius:12px;overflow:hidden;box-shadow:0 0 0 1px var(--line)}
.mdtable th,.mdtable td{border:0;border-bottom:1px solid var(--line);padding:9px 12px}
.mdtable th{background:var(--surface-2);color:var(--ink-3);font-size:calc(11.5px * var(--ui-fs, 1));
  font-weight:600;letter-spacing:.03em}
.mdtable tr:last-child td{border-bottom:0}
.mdtable tbody tr:nth-child(even){background:transparent}
.mdtable tbody tr:hover{background:var(--fill-hover)}
.mdt-btn{border-radius:999px;border-color:transparent;background:var(--surface-2)}

/* ---------- 16. Chat ---------- */
#chatView.on{grid-template-columns:260px minmax(0,1fr) 320px;background:var(--surface)}
.chatconv{background:var(--nav);border-right:1px solid var(--line)}
.chatconv-head{padding:20px 16px 12px}
.chatconv-head h3{font-size:calc(13px * var(--ui-fs, 1));font-weight:600;color:var(--ink-3);letter-spacing:.02em}
.chatconv-list{padding:0 10px 16px}
.chatconv-item{border-radius:10px;padding:11px 32px 11px 11px;margin-bottom:2px;
  transition:background-color .18s var(--ease)}
.chatconv-item:hover{background:var(--fill-hover)}
.chatconv-item.on{background:var(--surface);box-shadow:var(--elev);color:var(--ink)}
.chatconv-item.on .cc-title{color:var(--ink);font-weight:600}
.cc-title{font-size:calc(13px * var(--ui-fs, 1))}
.cc-meta{font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-3)}
.chatlog{padding:28px 32px}
/* LLM 回复不套气泡、不限制宽度：像 Claude Code 一样直接铺满正文栏。 */
.chatlog > *{max-width:none}
.msg{border-radius:18px;padding:12px 17px;font-size:calc(16px * var(--ui-fs, 1));line-height:1.72;
  border:1px solid transparent}
.msg.assistant{background:transparent;border-color:transparent;
  border-radius:0;box-shadow:none;padding:0 0 2px;margin-bottom:20px;
  width:100%;max-width:none}
.msg.user{background:var(--accent-soft);border-color:transparent;color:var(--ink);
  border-bottom-right-radius:6px;max-width:min(100%,760px)}
.msg-actions{display:flex;align-items:center;gap:6px;margin-top:8px;
  opacity:.55;transition:opacity .18s var(--ease)}
.msg:hover .msg-actions,.msg:focus-within .msg-actions{opacity:1}
.msg.user .msg-actions{justify-content:flex-end}
.msg.assistant .msg-actions{justify-content:flex-start}
.msg-actions .mdt-btn{font-size:calc(11.5px * var(--ui-fs, 1));padding:2px 9px}
.msg.user .msg-edit{width:min(560px,70vw);min-height:64px;padding:10px 12px;
  border:1px solid var(--accent);border-radius:14px;background:var(--surface);
  color:var(--ink);font:inherit;font-size:calc(14.5px * var(--ui-fs, 1));line-height:1.65;resize:vertical;
  outline:none;box-shadow:var(--ring)}
.msg.user .msg-edit-actions{justify-content:flex-end}
#chatView .msg h3{font-size:calc(17px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.015em}
#chatView .msg h4{font-size:calc(15.5px * var(--ui-fs, 1));font-weight:600}
#chatView .msg code{background:var(--surface);border-radius:6px}
#chatView .msg pre{background:var(--surface);border-radius:12px;padding:12px 14px}
#chatView .msg blockquote{border-left:3px solid var(--line-2)}
.chatwelcome{max-width:780px}
#chatView .chatwelcome h2{font-size:calc(32px * var(--ui-fs, 1));font-weight:700;letter-spacing:-.035em;
  line-height:1.18;margin-bottom:10px}
#chatView .chatwelcome p{font-size:calc(14px * var(--ui-fs, 1));line-height:1.7;color:var(--ink-3)}
#chatView .cw-mark{display:none}
#chatView .cw-asks{gap:10px}
/* AI 产出标记保持克制：灰底小标签，不用强调色。 */
.projectsec .ai-tag{background:var(--surface-2);border-color:transparent;
  color:var(--ink-3);font-weight:500;font-size:calc(11px * var(--ui-fs, 1));padding:1px 8px}
#chatView .cw-card{background:var(--surface-2);border:0;border-radius:16px;
  padding:15px 17px;transition:background-color .22s var(--ease),
    box-shadow .22s var(--ease),transform .22s var(--ease)}
#chatView .cw-card:hover{background:var(--surface);border-color:transparent;
  transform:translateY(-2px);box-shadow:var(--elev-card)}
#chatView .cw-card .cw-q{font-size:calc(13.5px * var(--ui-fs, 1));line-height:1.55}
.cw-w{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3)}
.cw-config .btn{background:transparent;color:var(--ink-3)}
.cw-config .btn:hover{background:var(--fill-hover);color:var(--ink)}
.chatinput{background:var(--surface);border-top:1px solid var(--line);
  padding:14px 32px 22px}
.chatinput textarea{border:1px solid transparent;border-radius:20px;
  background:var(--surface-2);padding:14px 64px 16px 16px;font-size:calc(14.5px * var(--ui-fs, 1));
  line-height:1.7;transition:background-color .2s var(--ease),
    border-color .2s var(--ease),box-shadow .2s var(--ease)}
.chatinput textarea:focus{background:var(--surface);border-color:var(--accent);
  box-shadow:var(--ring)}
/* 发送 / 停止是**同一个圆钮**：空闲时是回车图标，生成中变成停止方块。
   一个按钮只表达一件事，不并排摆两个动作。 */
#chatSend,#chatSend.busy{position:absolute;right:10px;bottom:10px;
  width:40px;height:40px;min-width:40px;min-height:40px;padding:0;
  border-radius:50%;display:grid;place-items:center;opacity:1;pointer-events:auto;
  background:var(--ink);border:1px solid var(--ink);color:var(--surface);
  transition:background-color .2s var(--ease),transform .12s var(--ease),
    opacity .2s var(--ease)}
#chatSend .ci-ico{width:19px;height:19px;flex:none;fill:none;stroke:currentColor;
  stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
#chatSend .ci-stop{display:none}
#chatSend.busy .ci-enter{display:none}
#chatSend.busy .ci-stop{display:block}
#chatView #chatSend{background:var(--ink);border-color:var(--ink);color:var(--surface)}
#chatView #chatSend:hover{background:var(--ink);border-color:var(--ink);
  color:var(--surface);filter:brightness(1.12)}
#chatSend:active{transform:scale(.94)}
#chatSend:disabled{opacity:.4}
.cc-live{color:var(--accent-ink);font-weight:500}
.cc-live::before{content:"";display:inline-block;width:6px;height:6px;border-radius:50%;
  background:var(--accent);margin-right:5px;vertical-align:1px}
.chatside{background:var(--nav);border-left:1px solid var(--line);padding:20px}
.chatside .sec{margin-top:24px}
.chatside .sec > h3{font-size:calc(14px * var(--ui-fs, 1));font-weight:600;letter-spacing:0;color:var(--ink-3);
  border-bottom:0;padding-bottom:0;margin:0 0 9px}
.chatside .sec > h3 .hint{font-size:calc(11px * var(--ui-fs, 1));font-weight:400}
/* 档案带入的候选人资料：右侧只读参考，滚动区域固定高度，避免把产出区推走。 */
.chat-side-cand[hidden]{display:none}
.candctxbox{margin:0;max-height:210px;overflow:auto;padding:1px 2px 2px;
  white-space:pre-wrap;font-size:calc(15px * var(--ui-fs, 1));line-height:1.55;
  font-weight:600;color:var(--ink);word-break:break-word}
.candctxbox::-webkit-scrollbar{width:6px}
.candctxbox::-webkit-scrollbar-thumb{background:var(--line-2);border-radius:3px}
.ctxbar{height:9px;border-radius:999px;background:var(--surface-2)}
.ctxrow{font-size:calc(12px * var(--ui-fs, 1))}
.ask{border:0;border-radius:999px;background:var(--surface-2);color:var(--ink-2);
  font-size:calc(12.5px * var(--ui-fs, 1));padding:6px 14px}
.ask:hover{background:var(--fill-hover);border-color:transparent;color:var(--ink)}
/* The assistant page now uses the same Apple Blue accent as the rest of the app. */
#chatView .chatwrap{--accent:#0071e3;--accent-ink:#0066cc;--accent-soft:#eaf4ff;
  --accent-line:#cfe4fb;--accent-hi:#dcecfd}
:root[data-theme="dark"] #chatView .chatwrap{--accent:#2997ff;--accent-ink:#7cbfff;
  --accent-soft:#0f2a44;--accent-line:#1f4668;--accent-hi:#163a5c}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) #chatView .chatwrap{--accent:#2997ff;
    --accent-ink:#7cbfff;--accent-soft:#0f2a44;--accent-line:#1f4668;--accent-hi:#163a5c}
}
:root[data-theme="dark"] .msg.user{background:var(--accent-soft);border-color:transparent}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .msg.user{background:var(--accent-soft);
    border-color:transparent}
}

/* ---------- 17. Dialogs / popovers / toast ---------- */
.mask{background:rgba(0,0,0,.32)}
.dlg{background:var(--surface);border:0;border-radius:22px;padding:26px 28px;
  box-shadow:0 30px 90px rgba(0,0,0,.28)}
.dlg h3{font-size:calc(20px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.02em;margin-bottom:14px}
.dlg .db{font-size:calc(14px * var(--ui-fs, 1));line-height:1.72;color:var(--ink-2)}
.dlg .dbar{margin-top:24px;gap:10px}
.dlg .dbar .btn{height:36px;padding:0 18px}
/* 弹窗内的自绘选项列表：和胶囊输入框同一套圆角、底色与强调色。 */
.picklist{display:flex;flex-direction:column;gap:2px;max-height:340px;overflow-y:auto;
  padding:6px;border:1px solid var(--line);border-radius:16px;background:var(--surface)}
.pickrow{display:flex;align-items:center;gap:12px;width:100%;padding:12px 14px;
  border:0;border-radius:10px;background:transparent;text-align:left;font:inherit;
  font-size:calc(14px * var(--ui-fs, 1));color:var(--ink);cursor:pointer;
  transition:background-color .15s var(--ease),color .15s var(--ease)}
.pickrow:hover{background:var(--fill-hover)}
.pickrow.on{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}
.pickrow.placeholder{color:var(--ink-3)}
.pickrow .pickcheck{margin-left:auto;opacity:0;color:var(--accent-ink);font-weight:700}
.pickrow.on .pickcheck{opacity:1}
/* 全站单选下拉的自绘弹层：与输入框同一套圆角、底色、强调色。
   原生 <select> 仍然保留（表单值与 change 事件不变），只替换弹层外观。 */
.selMenu{position:fixed;z-index:300;display:flex;flex-direction:column;gap:2px;
  padding:6px;background:var(--surface);border:1px solid var(--line);
  border-radius:14px;box-shadow:var(--elev-2);overflow-y:auto;min-width:160px;
  max-width:360px;outline:none}
.selOpt{display:flex;align-items:center;gap:10px;width:100%;padding:9px 11px;
  border:0;border-radius:9px;background:transparent;text-align:left;font:inherit;
  font-size:calc(13px * var(--ui-fs, 1));color:var(--ink);cursor:pointer;white-space:nowrap;
  transition:background-color .14s var(--ease),color .14s var(--ease)}
.selOpt > span:first-child{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis}
.selOpt:hover{background:var(--fill-hover)}
.selOpt.on{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}
.selOpt .selChk{opacity:0;color:var(--accent-ink);font-weight:700}
.selOpt.on .selChk{opacity:1}
.selOpt.placeholder{color:var(--ink-3)}
.selOpt.placeholder.on{color:var(--accent-ink)}
.dlg-x{border-radius:999px}
.mask.on .dlg{animation:appleDlgIn .3s var(--ease-out) both}
.msel .msPanel,.morePanel,.acctMenu,.acList,.batchPanel{background:var(--surface);
  border:0;border-radius:16px;box-shadow:0 20px 60px rgba(0,0,0,.18),
    0 0 0 1px rgba(0,0,0,.04);padding:8px}
.msItem{border-radius:9px;padding:7px 10px;font-size:calc(12.5px * var(--ui-fs, 1))}
.msItem:hover{background:var(--fill-hover)}
.msItem input{accent-color:var(--accent)}
.morePanel .clearRow{border-top:1px solid var(--line);padding-top:10px}
#batchPanel .btn,#batchOpsPanel .btn{border-radius:8px;background:transparent}
#batchPanel .btn:hover,#batchOpsPanel .btn:hover{background:var(--accent-soft);
  color:var(--accent-ink)}
.toast{left:50%;bottom:30px;padding:11px 20px;border-radius:999px;font-size:calc(13px * var(--ui-fs, 1));
  background:rgba(29,29,31,.94);color:#fff;box-shadow:0 12px 32px rgba(0,0,0,.28);
  opacity:0;transform:translate(-50%,8px) scale(.98);
  transition:opacity .24s var(--ease),transform .24s var(--ease)}
.toast.on{opacity:1;transform:translate(-50%,0) scale(1)}
.toast.ok{background:rgba(29,127,67,.96);color:#fff}
.toast.warn{background:rgba(160,90,0,.96);color:#fff;border:0}
.toast.danger{background:rgba(215,0,21,.96);color:#fff}
.toast.info{background:rgba(29,29,31,.94);color:#fff}
:root[data-theme="dark"] .toast{background:rgba(44,44,46,.96);color:var(--ink)}
:root[data-theme="dark"] .toast.ok{background:rgba(29,127,67,.96);color:#fff}
:root[data-theme="dark"] .toast.danger{background:rgba(215,0,21,.96);color:#fff}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .toast{background:rgba(44,44,46,.96);color:var(--ink)}
  :root:not([data-theme="light"]) .toast.ok{background:rgba(29,127,67,.96);color:#fff}
  :root:not([data-theme="light"]) .toast.danger{background:rgba(215,0,21,.96);color:#fff}
}
.loadbar{height:3px}
.loadbar::before{background:var(--accent);border-radius:999px}

/* ---------- 18. Login ---------- */
.loginbox{width:min(380px,calc(100vw - 48px));padding:40px 36px 32px;
  background:rgba(255,255,255,.9);border:1px solid rgba(255,255,255,.75);
  border-radius:26px;box-shadow:0 40px 100px rgba(0,0,0,.22),
    inset 0 1px 0 rgba(255,255,255,.85)}
.loginbrand{font-size:calc(20px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.02em}
.logindot{width:10px;height:10px;border-radius:3px;background:var(--accent);
  box-shadow:none}
.loginlabel{font-size:calc(12px * var(--ui-fs, 1));font-weight:500;color:var(--ink-3);margin-bottom:6px;
  letter-spacing:.01em}
.logininput{height:44px;padding:0 14px;margin-bottom:16px;border-radius:12px;
  background:rgba(0,0,0,.045);border:1px solid transparent;font-size:calc(14px * var(--ui-fs, 1))}
.logininput:focus{background:var(--surface);border-color:var(--accent);
  box-shadow:var(--ring)}
.loginbtn{height:46px;border-radius:999px;font-size:calc(15px * var(--ui-fs, 1));font-weight:600;
  background:var(--accent-soft);border-color:transparent;color:var(--accent-ink);
  transition:background-color .2s var(--ease),transform .12s var(--ease)}
.loginbtn:hover{background:var(--accent-hi)}
.loginbtn:active{transform:scale(.985)}
.loginremember{display:flex;align-items:center;gap:8px;margin:-4px 0 14px;
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);cursor:pointer;user-select:none}
.loginremember input{width:15px;height:15px;margin:0;accent-color:var(--accent);flex:none}
.loginhint{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);margin-top:16px}
#loginFirstHint{margin-top:16px}
:root[data-theme="dark"] .loginbox{background:rgba(28,28,30,.76);
  border-color:rgba(255,255,255,.12);box-shadow:0 40px 100px rgba(0,0,0,.6),
    inset 0 1px 0 rgba(255,255,255,.08)}
:root[data-theme="dark"] .logininput{background:rgba(255,255,255,.06)}
:root[data-theme="dark"] .logininput:focus{background:var(--surface)}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .loginbox{background:rgba(28,28,30,.76);
    border-color:rgba(255,255,255,.12);box-shadow:0 40px 100px rgba(0,0,0,.6),
      inset 0 1px 0 rgba(255,255,255,.08)}
  :root:not([data-theme="light"]) .logininput{background:rgba(255,255,255,.06)}
  :root:not([data-theme="light"]) .logininput:focus{background:var(--surface)}
}

/* ---------- 19. Motion ---------- */
@keyframes appleViewIn{
  from{opacity:0;transform:translateY(10px)}
  to{opacity:1;transform:none}
}
@keyframes appleDlgIn{
  from{opacity:0;transform:translateY(10px) scale(.975)}
  to{opacity:1;transform:none}
}
#mailView.on,#orgView.on,#archView.on,#sysView.on,#usersView.on,
#chatView.on,#recruitView.on,#scheduleView.on{
  animation:appleViewIn .38s var(--ease-out) both
}
.detail.swap > *:not(.detail-toolbar){animation:appleViewIn .32s var(--ease-out) both}
.mask.on .dlg{animation:appleDlgIn .3s var(--ease-out) both}
@media (prefers-reduced-motion: reduce){
  #mailView.on,#orgView.on,#archView.on,#sysView.on,#usersView.on,
  #chatView.on,#recruitView.on,#scheduleView.on,
  .detail.swap > *,.mask.on .dlg{animation:none!important}
  .btn,.side button,.row,.tabs button,.seg button,.cw-card,.toast,.sched-ev,
  .chatconv-item,.loginbtn,.ciwrap,#chatSend,.chatadd-inline,.upload-card,
  .msg-att,.chatconv{transition:none!important}
  .btn:active,.side button:active,.loginbtn:active{transform:none!important}
  #chatView .cw-card:hover{transform:none}
}

/* ---------- 20. Responsive (re-declared after the final layer) ---------- */
@media (max-width:1280px){
  body{grid-template-columns:216px 1fr}
  .wrap{grid-template-columns:348px 1fr}
  .search{width:236px}
  .detail{padding:0 24px 44px}
  #chatView.on{grid-template-columns:220px minmax(0,1fr)}
  #recruitView.on,#sysView.on{padding:24px 24px 48px}
  #scheduleView.on{padding:24px 24px 18px}
  .pinned-tabs{margin:0 -24px;padding:8px 24px}
}
@media (max-width:1100px){
  body{grid-template-columns:64px 1fr}
  .side{padding:12px 6px}
  .sbrand{justify-content:center;padding:4px 0 14px}
  .sbrand span,.side button span,.side .sgroup,.side .sfoot .txt,
  .side .sfoot .chev{display:none}
  .side .sfoot .av{display:inline-flex}
  .side .sfoot .acctgear{display:grid}
  .side button{justify-content:center;padding:0}
  .wrap{grid-template-columns:1fr}
  .detail{padding:0 18px 40px}
  .top{height:auto;min-height:56px;flex-wrap:wrap;gap:8px;padding:8px 14px}
  .top .search{flex:1 1 220px;width:auto;min-width:160px}
  .top2{padding:8px 14px}
  .tabbar{padding:8px 14px}
  .chatinput{padding:12px 18px 18px}
  .chatlog{padding:20px 18px}
  #recruitView.on,#sysView.on{padding:20px 16px 40px}
  #scheduleView.on{padding:20px 14px 14px}
  .uwrap{margin:20px 16px 40px}
  .pinned-tabs{margin:0 -18px;padding:8px 18px}
}
@media (max-width:900px){
  #chatView.on{grid-template-columns:1fr}
  .cw-asks{grid-template-columns:1fr}
  .rp-cards,.rp-degrees{grid-template-columns:repeat(2,minmax(0,1fr))}
  .rh-kpis{grid-template-columns:1fr 1fr;gap:16px 0}
}
@media (max-width:720px){
  .dlg{padding:22px;border-radius:20px}
  .dname{font-size:calc(24px * var(--ui-fs, 1))}
  .rp-head h2,.sched-title,#chatView .chatwelcome h2{font-size:calc(26px * var(--ui-fs, 1))}
  .loginbox{padding:32px 24px 26px}
}
/* 输入框内置“+”上传：一个汉字大小、贴第一行左侧，不独占一行 */
.chatwrap .chatinput textarea{padding-left:42px}
.chatadd-inline{position:absolute;left:14px;top:14px;width:24px;height:24px;
  padding:0;border:0;background:transparent;color:var(--ink-3);
  font-size:calc(19px * var(--ui-fs, 1));line-height:22px;text-align:center;cursor:pointer;
  border-radius:8px;z-index:2}
.chatadd-inline:hover{background:var(--fill-hover);color:var(--ink)}
.chatadd-inline{user-select:none}
.chatwrap .chatinput{padding-bottom:6px}
/* 输入框下方的会话状态：居中一行（模式 / 对话轮数 / 整会话缓存命中率） */
.chatstatus{padding:2px 24px 6px;text-align:center;font-size:calc(13px * var(--ui-fs, 1));
  color:var(--ink-3);line-height:1.5;min-height:19px}
/* 上传卡片：图片即时预览；文档显示文件图标与解析进度 */
.upload-card{display:flex;align-items:center;gap:10px;max-width:540px;
  margin:10px 0;padding:10px;border:1px solid var(--line);border-radius:12px;
  background:var(--surface-2)}
.upload-thumb{width:56px;height:56px;border-radius:8px;object-fit:cover;flex:none;
  background:var(--surface)}
.upload-file{display:flex;align-items:center;justify-content:center;font-size:calc(24px * var(--ui-fs, 1))}
.upload-info{min-width:0;flex:1}
.upload-name{font-size:calc(13px * var(--ui-fs, 1));font-weight:600;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis}
.upload-meta{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);margin-top:2px}
.upload-bar{height:4px;background:var(--fill-hover);border-radius:2px;
  margin-top:6px;overflow:hidden}
.upload-bar i{display:block;height:100%;width:0;background:var(--accent);
  transition:width .25s}
.upload-card.done .upload-bar i{background:var(--ok)}
.upload-card.error .upload-meta{color:var(--bad)}
/* 发送前：附件小预览停在输入框上方，不再占用会话记录顶部。 */
.chatpending{display:flex;flex-wrap:wrap;gap:8px;padding:0 2px 8px}
.chatpending[hidden]{display:none}
/* 从档案带进对话的上下文提示：一行，可移除；只用主题色，不抢输入框。 */
.chataskctx{display:flex;align-items:center;gap:8px;margin:0 2px 8px;
  padding:7px 10px;border:1px solid var(--accent-line);border-radius:8px;
  background:var(--accent-soft);color:var(--accent-ink);
  font-size:calc(12.5px * var(--ui-fs, 1))}
.cac-txt{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.cac-txt b{font-weight:600}
.cac-x{margin-left:auto;flex:none;border:0;background:transparent;color:var(--accent-ink);
  font-size:calc(16px * var(--ui-fs, 1));line-height:1;padding:1px 5px;border-radius:4px;
  cursor:pointer}
.cac-x:hover{background:var(--accent-hi)}
.cac-x:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
#chatPending .upload-card{margin:0;max-width:300px;padding:5px 4px 5px 5px;
  border-radius:10px;gap:8px;background:var(--surface-2)}
#chatPending .upload-thumb{width:38px;height:38px;border-radius:6px}
#chatPending .upload-file{font-size:calc(18px * var(--ui-fs, 1))}
#chatPending .upload-name{font-size:calc(12px * var(--ui-fs, 1));max-width:180px}
#chatPending .upload-meta{font-size:calc(11px * var(--ui-fs, 1));margin-top:1px}
#chatPending .upload-bar{height:3px;margin-top:3px}
.upload-x{border:0;background:transparent;color:var(--ink-3);font-size:calc(17px * var(--ui-fs, 1));
  line-height:1;padding:2px 5px;cursor:pointer;border-radius:6px;flex:none}
.upload-x:hover{background:var(--fill-hover);color:var(--ink)}
/* 发送后：附件缩略图跟在用户消息气泡内部，克制、不抢正文。 */
.msg-atts{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 8px}
.msg-att{display:inline-flex;align-items:center;gap:6px;max-width:240px;
  padding:3px 8px 3px 3px;border:1px solid var(--line);border-radius:10px;
  background:var(--surface);font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2)}
.msg-att img{width:34px;height:34px;border-radius:7px;object-fit:cover;flex:none}
.msg-att .favi{width:34px;height:34px;display:flex;align-items:center;
  justify-content:center;border-radius:7px;background:var(--surface-2);
  font-size:calc(16px * var(--ui-fs, 1));flex:none}
.msg-att .nm{max-width:175px;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis}
/* 聊天附件「入库」：附件默认只解析、不入库，HR 点这个按钮才批准写入人才库。 */
.upload-approve{flex:none;border:1px solid var(--line);border-radius:8px;
  background:var(--surface);color:var(--ink-2);font-size:calc(11.5px * var(--ui-fs, 1));line-height:1;
  padding:5px 8px;cursor:pointer;white-space:nowrap}
.upload-approve:hover:not(:disabled){border-color:var(--accent);color:var(--accent)}
.upload-approve:disabled{opacity:.45;cursor:default}
.upload-approve.ok{color:var(--ok);border-color:transparent;background:transparent}
.msg-att-approve{flex:none;border:1px solid var(--line);border-radius:999px;
  background:var(--surface-2);color:var(--ink-2);font-size:calc(11px * var(--ui-fs, 1));line-height:1;
  padding:3px 7px;cursor:pointer;white-space:nowrap}
.msg-att-approve:hover{border-color:var(--accent);color:var(--accent)}
.msg-att-ok{flex:none;font-size:calc(11px * var(--ui-fs, 1));color:var(--ok);white-space:nowrap}

/* ---------- 22. Modern product UI refresh (2026-11-19) ----------
   目标：从“信息密集的后台表格”往现代产品界面靠 —— 更大的正文与控件、
   更松的行距/间距、统一的 10px 控件圆角与 16px 卡片圆角。
   只调视觉层，不改任何交互与信息结构。 */
:root{
  --ink-2:#52525b;
  --ink-3:#8b8f98;
  --control-h:34px;
  --r-control:6px;
  --r-card:10px;
}
/* 上面这组只用于浅色；深色必须恢复原来的次级文字色，否则深底深字不可读。 */
:root[data-theme="dark"]{--ink-2:#d4d4d8;--ink-3:#a1a1aa}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){--ink-2:#d4d4d8;--ink-3:#a1a1aa}
}
body{font-size:calc(15px * var(--ui-fs, 1));line-height:1.6;grid-template-columns:252px 1fr}
.side{padding:16px 12px 12px}
.sbrand{font-size:calc(16px * var(--ui-fs, 1));padding:4px 10px 20px}
.sgroup{font-size:calc(11.5px * var(--ui-fs, 1));letter-spacing:.1em;padding:18px 12px 8px}
.side button{height:42px;font-size:calc(14px * var(--ui-fs, 1));gap:12px;border-radius:10px}
.side button .ico{width:18px;height:18px}
.acct{height:46px}
.top{height:66px;padding:0 26px;gap:12px}
.search{width:340px;height:40px;padding:0 16px;font-size:calc(14px * var(--ui-fs, 1));
  border-radius:var(--r-control)}
.sel,.msel > .msbtn,.vsel,.stagesel{height:40px;padding:0 14px;font-size:calc(14px * var(--ui-fs, 1));
  border-radius:var(--r-control)}
.top .btn{height:38px;padding:0 18px;font-size:calc(13.5px * var(--ui-fs, 1));border-radius:var(--r-control)}
.count{font-size:calc(13px * var(--ui-fs, 1))}
.count b{font-size:calc(16px * var(--ui-fs, 1))}
.vdiv{height:22px}
.top2{padding:10px 22px;gap:7px;min-height:56px}
.top2 .btn-lg{height:38px;padding:0 14px;font-size:calc(14px * var(--ui-fs, 1));
  border-radius:var(--r-control)}
/* 动作栏只保留两个“真主操作”的强调色，其余用中性按钮，减少一屏十几颗彩色胶囊。 */
.top2 .btn{background:var(--surface);border:1px solid var(--line);
  color:var(--ink-2);font-weight:500}
.top2 .btn:hover{background:var(--surface-2);border-color:var(--line-2);
  color:var(--ink)}
.top2 #btnIngestMail,.top2 #btnProp{background:var(--accent-soft);
  border-color:transparent;color:var(--accent-ink);font-weight:600}
.top2 #btnIngestMail:hover,.top2 #btnProp:hover{background:var(--accent-hi);
  border-color:transparent;color:var(--accent-ink)}
.top2 .btn-green{background:var(--surface);border-color:var(--line);color:var(--ok)}
.top2 .btn-green:hover{background:var(--ok-soft);border-color:transparent;
  color:var(--ok)}
#batchPanel .btn,#batchOpsPanel .btn{color:var(--ink)}
/* 窄屏把次要动作收进「更多操作」，避免动作栏堆成三四行。 */
.top2-more{display:none}
@media (max-width:1000px){
  .top2{padding:8px 12px;gap:5px}
  .top2 .btn-lg{height:34px;padding:0 10px;font-size:calc(13px * var(--ui-fs, 1))}
  .top2 > .vdiv{display:none}
  .top2-more{display:block;flex:none}
  .top2-more > .morePanel{
    position:fixed;top:44px;left:0;right:auto;min-width:0;width:230px;
    max-width:none;flex-direction:column;flex-wrap:nowrap;gap:2px;padding:6px;
  }
  .top2-more > .morePanel .btn{
    width:100%;height:auto;justify-content:flex-start;text-align:left;
    padding:8px 10px;font-size:calc(13.5px * var(--ui-fs, 1));border:0;background:transparent;
  }
  .top2-more > .morePanel .allbox{width:100%;padding:8px 10px}
}
#topBar .btn.primary{font-size:calc(14px * var(--ui-fs, 1))}
.allbox{font-size:calc(13.5px * var(--ui-fs, 1));gap:7px}
.allbox input{width:16px;height:16px}
.tabbar{padding:10px 24px}
.tabs{gap:3px;padding:3px;border-radius:12px}
.tabs button{padding:7px 16px;font-size:calc(14px * var(--ui-fs, 1));border-radius:9px}
.btn{height:36px;padding:0 16px;font-size:calc(13.5px * var(--ui-fs, 1));border-radius:var(--r-control)}
.btn.sm{height:30px;padding:0 12px;font-size:calc(12.5px * var(--ui-fs, 1))}
.btn-lg{height:38px;padding:0 18px;font-size:calc(14px * var(--ui-fs, 1))}
.msel .msPanel{border-radius:12px;padding:6px}
.msItem{font-size:calc(14px * var(--ui-fs, 1));padding:8px 10px;border-radius:8px}
.morePanel{border-radius:12px;gap:10px;padding:12px 14px}
.morePanel .lbl{font-size:calc(13.5px * var(--ui-fs, 1))}
.morePanel .sel,.morePanel .msel > .msbtn{
  width:180px;min-width:180px;max-width:180px;height:38px;font-size:calc(14px * var(--ui-fs, 1))}
.morePanel .dateRange{height:38px}
.morePanel .dateRange input{height:38px;font-size:calc(14px * var(--ui-fs, 1))}
.wrap{grid-template-columns:392px 1fr}
.list{padding:10px}
.row{grid-template-columns:3px 18px 36px 1fr auto;gap:12px;
  padding:12px 14px 12px 0;border-radius:12px}
.row .nm{font-size:calc(15.5px * var(--ui-fs, 1))}
.row .sub{font-size:calc(13px * var(--ui-fs, 1));line-height:1.5}
.row .sub .flagbad,.row .sub .flagwarn,.row .sub .flagneutral{
  margin-left:5px;vertical-align:1px}
.row .rtags{display:flex;align-items:center;gap:4px;margin-top:4px;
  overflow:hidden;white-space:nowrap;min-width:0}
.row .rtags .stg,.row .rtags .jchip,.row .rtags .ochip,
.row .rtags .rtag-text{flex:none;margin:0}
.row .rtags .rtag-text{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);
  overflow:hidden;text-overflow:ellipsis}
.av{width:36px;height:36px;font-size:calc(12px * var(--ui-fs, 1))}
.rowbar{min-height:42px}
.tier{height:22px;min-width:24px;font-size:calc(12px * var(--ui-fs, 1))}
.pager{font-size:calc(13px * var(--ui-fs, 1));padding:12px 16px}
.pager .btn{height:30px;font-size:calc(12.5px * var(--ui-fs, 1))}
.detail{padding:0 clamp(24px,3.2vw,44px) 64px}
.detail > *{max-width:1200px}
.detail-toolbar{padding:18px 0 14px}
.dname{font-size:calc(30px * var(--ui-fs, 1));letter-spacing:-.025em}
.dmeta{font-size:calc(15px * var(--ui-fs, 1));gap:8px 14px}
#detail .dmeta .chipl{font-size:calc(14.5px * var(--ui-fs, 1))}
.dmeta .edv{font-size:calc(14px * var(--ui-fs, 1));padding:5px 13px}
.sec{margin-top:34px}
.sec > h3,#detail .sec > h3{font-size:calc(18px * var(--ui-fs, 1));padding-bottom:11px;margin-bottom:16px}
.sec.tier-sec > h3{font-size:calc(18px * var(--ui-fs, 1))}
.profile-layout{font-size:calc(15px * var(--ui-fs, 1))}
#detail .ev{font-size:calc(15px * var(--ui-fs, 1));line-height:1.8;padding:14px 16px}
#detail .sum{font-size:calc(16.5px * var(--ui-fs, 1));line-height:1.75}
.kv{font-size:calc(15px * var(--ui-fs, 1));grid-template-columns:104px 1fr;gap:9px 16px}
.fgroup > h4{font-size:calc(13px * var(--ui-fs, 1))}
.utable{font-size:calc(14px * var(--ui-fs, 1))}
.utable th{font-size:calc(13px * var(--ui-fs, 1))}
.utable td{padding:11px 12px}
.mdtable{font-size:calc(14px * var(--ui-fs, 1))}
.mdtable th,.mdtable td{padding:7px 10px}
.rp-table{font-size:calc(14.5px * var(--ui-fs, 1))}
.rp-table th{font-size:calc(13px * var(--ui-fs, 1))}
.rp-table td{padding:11px 10px}
.dlg{padding:28px 30px;border-radius:18px}
.dlg h3{font-size:calc(21px * var(--ui-fs, 1))}
.dlg .db{font-size:calc(15px * var(--ui-fs, 1));line-height:1.7}
.toast{font-size:calc(13.5px * var(--ui-fs, 1))}
.settingsbody{font-size:calc(14.5px * var(--ui-fs, 1))}
.settingsbody .sec > h3{font-size:calc(16px * var(--ui-fs, 1))}
.settingsnav h3{font-size:calc(17px * var(--ui-fs, 1))}
.settingsnav button{font-size:calc(14.5px * var(--ui-fs, 1));padding:11px 12px}
.settingsclose{width:36px;height:36px;font-size:calc(20px * var(--ui-fs, 1))}
/* Mail composer form: same readable scale as the rest of the app. */
.mform .sec > h3{font-size:calc(16px * var(--ui-fs, 1))}
.mrow > label{width:72px;font-size:calc(13.5px * var(--ui-fs, 1))}
.mrow input,.mrow select,.mrow > div > input,.mrow > div > select{
  height:40px;font-size:calc(14.5px * var(--ui-fs, 1))}
.mtool button{height:30px;font-size:calc(13px * var(--ui-fs, 1))}
.richeditor,#mBody{font-size:calc(15px * var(--ui-fs, 1));line-height:1.75}
.tochip{font-size:calc(14px * var(--ui-fs, 1))}
/* Overview labels were the smallest text left on the home screen. */
.ovcol > h3{font-size:calc(17px * var(--ui-fs, 1))}
.ov-jobs h3{font-size:calc(15px * var(--ui-fs, 1))}
.ov-jobs .ov-jobs-note{font-size:calc(13px * var(--ui-fs, 1))}
.rh-k{font-size:calc(12.5px * var(--ui-fs, 1))}
.anaringtip{font-size:calc(14px * var(--ui-fs, 1))}
.chatstatus{font-size:calc(13.5px * var(--ui-fs, 1))}
.chatconv-head h3{font-size:calc(15px * var(--ui-fs, 1));letter-spacing:0;color:var(--ink-2);flex:1}
.cc-title{font-size:calc(14px * var(--ui-fs, 1))}
.cc-meta{font-size:calc(12.5px * var(--ui-fs, 1))}
.cc-open{display:block;width:100%;padding:0;border:0;background:transparent;
  color:inherit;font:inherit;text-align:left;cursor:pointer}
.cc-open .cc-title,.cc-open .cc-meta{display:block}
.cc-open:focus-visible{outline:2px solid var(--accent);outline-offset:2px;
  border-radius:6px}
.chatconv-empty{font-size:calc(13px * var(--ui-fs, 1))}
.chatconv-item{padding:12px 32px 12px 12px;border-radius:10px}
.chatconv-item:focus-within .cc-del,
.chatconv-item:focus-within .cc-ren{opacity:1}
.sgroup{font-size:calc(12px * var(--ui-fs, 1))}
.acctMenu .ver{font-size:calc(12px * var(--ui-fs, 1))}
.loginhint{font-size:calc(12px * var(--ui-fs, 1))}
.tier{font-size:calc(12.5px * var(--ui-fs, 1))}
.flagneutral,.flagbad,.flagwarn,.jchip,.ochip{font-size:calc(12.5px * var(--ui-fs, 1))}
.sched-sub{font-size:calc(13.5px * var(--ui-fs, 1))}
.sched-ev{font-size:calc(13px * var(--ui-fs, 1))}
.sched-ev .meta{font-size:calc(12px * var(--ui-fs, 1))}
/* 分区正文不再单独限宽：宽窗口下荣誉/备注/面试等 .ev 与项目卡片
   必须同宽；行长由外层 `.detail > *` 的 1200px 统一兜住。 */
#detail .ev,#detail .sum{max-width:100%}
.chatmobhead,.chatconvmask{display:none}
.chatconv-close{display:none}
@media (max-width:900px){
  #chatView{position:relative}
  #chatView .chatconv{
    display:flex;position:absolute;left:0;top:0;bottom:0;
    width:min(320px,86vw);z-index:60;background:var(--nav);
    border-right:1px solid var(--line);box-shadow:8px 0 28px rgba(0,0,0,.18);
    transform:translateX(-105%);transition:transform .2s var(--ease);
    visibility:hidden;pointer-events:none;
  }
  body.chatconv-open #chatView .chatconv{
    transform:none;visibility:visible;pointer-events:auto;
  }
  .chatmobhead{display:flex;align-items:center;gap:8px;flex:none;
    padding:8px 14px;border-bottom:1px solid var(--line);background:var(--surface)}
  .chatmobhead .btn{height:30px;font-size:calc(12.5px * var(--ui-fs, 1))}
  .chatconv-close{display:inline-flex;margin-left:0}
  .chatconvmask{position:absolute;inset:0;z-index:55;background:rgba(0,0,0,.24)}
  body.chatconv-open .chatconvmask{display:block}
}
.msg-att{font-size:calc(12.5px * var(--ui-fs, 1))}
#chatView .chatwelcome h2{font-size:calc(34px * var(--ui-fs, 1))}
#chatView .chatwelcome p{font-size:calc(15px * var(--ui-fs, 1));line-height:1.7}
#selHint{display:none!important}
/* 1173–1400 的常见窗口：搜索框的 340px 基础值会盖掉前面的 1280 响应式规则，
   把「概览·待办」和人数顶出右边界。这里统一收口：搜索框收窄，顶栏允许换行。 */
@media (max-width:1400px){
  .top{height:auto;min-height:66px;flex-wrap:wrap;row-gap:8px}
  .search{width:230px}
}
/* 中型桌面：动作栏**不隐藏任何按钮**，改成 6 列等宽网格。
   11 个动作自然排成 6+5 两行，视觉上比 flex 换行留下的“半空第二行”整齐；
   窄于 1000px 时才沿用原有的「更多操作」下沉菜单。>1700 仍是一行。 */
@media (min-width:1001px) and (max-width:1700px){
  .top2{
    display:grid;
    grid-template-columns:repeat(6,minmax(0,1fr));
    gap:8px;
    overflow:visible;
  }
  .top2 > .vdiv{display:none}
  .top2 > .btn,
  .top2 > .more,
  .top2 > .allbox{width:100%;min-width:0}
  .top2 > .btn{
    height:auto;min-height:38px;padding:6px 10px;font-size:calc(13.5px * var(--ui-fs, 1));
    line-height:1.25;white-space:normal;text-align:center;justify-content:center;
  }
  .top2 > .more > .btn{width:100%;justify-content:center}
  .top2 > .allbox{min-height:38px;justify-content:center;white-space:normal;text-align:center}
}
@media (max-width:1000px){
  .top2{flex-wrap:wrap;overflow:visible;row-gap:8px}
}

@media (max-width:1280px){
  body{grid-template-columns:220px 1fr}
  .wrap{grid-template-columns:360px 1fr}
  .side{padding:12px 8px 10px}
  .sbrand{padding:4px 8px 16px;font-size:calc(15px * var(--ui-fs, 1))}
}
@media (max-width:1100px){
  body{grid-template-columns:64px 1fr}
  .wrap{grid-template-columns:1fr}
  .side{padding:10px 6px}
  .sbrand{justify-content:center;padding:4px 0 14px}
  .top{height:auto;min-height:66px;flex-wrap:wrap;padding:10px 18px;row-gap:8px}
  .search{width:min(100%,360px);flex:1 1 260px}
}

/* ---------- 23. Claude-style chat composer (2026-11-19) ----------
   一个带边框的 composer：附件预览在内部上方，下面一行 [+ 输入 发送]。
   加号/发送都改成单色线性图标，不再用大黑圆钮；发送键变小、贴右下。 */
#chatView .chatinput{
  padding:10px 24px 8px;background:transparent;border-top:0;
}
#chatView .ciwrap{
  display:flex;flex-direction:column;gap:6px;
  padding:8px 10px 8px;border:1px solid var(--line-2);border-radius:18px;
  background:var(--surface);
  transition:border-color .18s var(--ease),box-shadow .18s var(--ease);
}
#chatView .ciwrap:focus-within{
  border-color:var(--accent);box-shadow:var(--ring);
}
#chatView .ci-row{
  display:flex;align-items:flex-end;gap:6px;min-height:36px;
}
#chatView .chatadd-inline{
  position:static;width:32px;height:32px;min-width:32px;min-height:32px;
  margin:0 0 1px;padding:0;display:grid;place-items:center;
  border:0;border-radius:9px;background:transparent;color:var(--ink-3);
  font-size:calc(22px * var(--ui-fs, 1));line-height:1;font-weight:400;text-align:center;
  cursor:pointer;user-select:none;z-index:2;
  transition:background-color .16s var(--ease),color .16s var(--ease),
    transform .12s var(--ease);
}
#chatView .chatadd-inline:hover{background:var(--fill-hover);color:var(--ink)}
#chatView .chatadd-inline:active{transform:scale(.92)}
#chatView .ci-row textarea{
  flex:1;width:auto;min-height:calc(3 * 1.6em);
  max-height:calc(10 * 1.6em);
  padding:8px 2px 7px;border:0;border-radius:0;background:transparent;
  box-shadow:none;font-size:calc(15px * var(--ui-fs, 1));line-height:1.6;resize:none;
}
#chatView .ci-row textarea:focus{
  border:0;box-shadow:none;background:transparent;
}
#chatView .ci-row textarea::placeholder{color:var(--ink-3)}
#chatView .ci-row #chatSend{
  position:static;right:auto;bottom:auto;
  width:34px;height:34px;min-width:34px;min-height:34px;margin:0 0 0 2px;
  padding:0;display:grid;place-items:center;border:0;border-radius:9px;
  background:transparent;color:var(--ink);box-shadow:none;
  transition:background-color .16s var(--ease),color .16s var(--ease),
    transform .12s var(--ease),opacity .2s var(--ease);
}
#chatView .ci-row #chatSend:hover{
  background:var(--fill-hover);color:var(--ink);filter:none;
}
#chatView .ci-row #chatSend:active{transform:scale(.92)}
#chatView .ci-row #chatSend:disabled{opacity:.35}
#chatView .ci-row #chatSend.busy{background:var(--fill-hover);color:var(--bad)}
#chatView .ci-row #chatSend .ci-ico{
  width:19px;height:19px;fill:none;stroke:currentColor;stroke-width:1.85;
  stroke-linecap:round;stroke-linejoin:round;
}
#chatView .chatpending{
  display:flex;flex-wrap:wrap;gap:6px;overflow-x:hidden;overflow-y:auto;
  max-height:168px;padding:2px 1px 4px;margin:0;scrollbar-width:thin;
}
#chatView .chatpending[hidden]{display:none}
/* 发送前的附件条：横向文件 chip，贴近 DSH 的紧凑上传区，不再做 96px 竖卡。 */
#chatView #chatPending .upload-card{
  width:auto;max-width:300px;min-height:54px;
  flex:0 1 auto;flex-direction:row;align-items:center;gap:8px;
  margin:0;padding:6px 7px;position:relative;
  border:1px solid var(--line);border-radius:10px;background:var(--surface-2);
}
#chatView #chatPending .upload-thumb{
  width:38px;height:38px;border-radius:6px;object-fit:cover;flex:none;
}
#chatView #chatPending .upload-file{
  display:grid;place-items:center;background:var(--surface);color:var(--ink-3);
  font-size:0;
}
#chatView #chatPending .upload-file svg{
  width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.6;
  stroke-linecap:round;stroke-linejoin:round;
}
#chatView #chatPending .upload-info{min-width:0;width:auto;flex:1 1 auto}
#chatView #chatPending .upload-name{
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;line-height:1.35;max-width:180px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
}
#chatView #chatPending .upload-meta{
  font-size:calc(10.8px * var(--ui-fs, 1));line-height:1.3;margin-top:1px;max-width:180px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
}
#chatView #chatPending .upload-bar{
  height:2px;border-radius:999px;margin-top:4px;overflow:hidden;
}
#chatView #chatPending .upload-approve{
  width:auto;height:26px;padding:0 8px;flex:none;
  font-size:calc(10.8px * var(--ui-fs, 1));border-radius:6px;
}
#chatView #chatPending .upload-x{
  position:static;width:18px;height:18px;padding:0;flex:none;
  display:grid;place-items:center;border:0;border-radius:4px;
  background:transparent;color:var(--ink-3);
  font-size:calc(14px * var(--ui-fs, 1));line-height:1;opacity:1;z-index:auto;
}
#chatView #chatPending .upload-x:hover{background:var(--bad-soft);color:var(--bad)}
/* 拖拽文件到助手页：整块内容区给出虚线投放提示。 */
#chatView{position:relative}
#chatView.dragging-files::after{
  content:"松开导入文件";position:absolute;inset:10px;z-index:30;
  display:grid;place-items:center;pointer-events:none;
  border:2px dashed var(--accent);border-radius:14px;
  background:var(--accent-soft);color:var(--accent-ink);
  font-size:calc(14px * var(--ui-fs, 1));font-weight:600;
}
#chatView .msg-att .favi svg{
  width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.6;
  stroke-linecap:round;stroke-linejoin:round;
}
@media (max-width:900px){
  #chatView .chatinput{padding:8px 14px 6px}
  #chatView .ci-row #chatSend{width:32px;height:32px;min-width:32px;min-height:32px}
}
@media (pointer:coarse){
  #chatView .chatadd-inline{width:40px;height:40px;min-width:40px;min-height:40px}
  #chatView .ci-row #chatSend{width:40px;height:40px;min-width:40px;min-height:40px}
  #chatView #chatPending .upload-x{width:24px;height:24px;font-size:calc(15px * var(--ui-fs, 1))}
}

/* ---------- 24. Assistant answer structure (2026-11-19) ----------
   长回复不再是一整块文字：小标题有左侧色条，列表有彩色标记，
   引用块是浅色提示卡，表格有强调表头；加粗的结论/风险/通过再用语义色区分。
   只作用于对话正文，不影响其他页面。 */
#chatView .msg h3,
#chatView .msg h4,
#chatView .msg .md-sec{
  position:relative;
  margin:18px 0 8px;
  padding-left:13px;
  color:var(--ink);
  font-weight:650;
  line-height:1.45;
}
#chatView .msg h3{font-size:calc(18px * var(--ui-fs, 1));letter-spacing:-.02em}
#chatView .msg h4,#chatView .msg .md-sec{font-size:calc(16.5px * var(--ui-fs, 1));letter-spacing:-.01em}
#chatView .msg h3::before,
#chatView .msg h4::before,
#chatView .msg .md-sec::before{
  content:'';position:absolute;left:0;top:.22em;bottom:.22em;
  width:2px;border-radius:2px;background:var(--accent);opacity:.75;
}
#chatView .msg h3:first-child,
#chatView .msg h4:first-child,
#chatView .msg .md-sec:first-child{margin-top:0}
#chatView .msg p{margin:0 0 9px;line-height:1.78}
#chatView .msg p:last-child{margin-bottom:0}
#chatView .msg strong{font-weight:650;color:var(--ink)}
#chatView .msg strong.md-alert{color:var(--bad)}
#chatView .msg strong.md-good{color:var(--ok)}
#chatView .msg strong.md-key{color:var(--accent-ink)}
/* 列表保持系统标记，只给标记上一点主题色；不做自定义圆点/编号徽章。 */
#chatView .msg ul,#chatView .msg ol{margin:4px 0 12px;line-height:1.78}
#chatView .msg ul{list-style:disc;padding-left:20px}
#chatView .msg ol{list-style:decimal;padding-left:22px}
#chatView .msg li{margin:3px 0}
#chatView .msg li::marker{color:var(--accent);font-weight:600}
#chatView .msg blockquote{
  margin:10px 0;padding:9px 13px;
  border-left:2px solid var(--accent);
  border-radius:0 8px 8px 0;
  background:var(--surface-2);
  color:var(--ink-2);
}
#chatView .msg blockquote strong{color:var(--accent-ink)}
#chatView .msg blockquote p{margin:0}
#chatView .msg code{
  background:var(--surface-2);border:1px solid var(--line);border-radius:6px;
  padding:1px 6px;color:var(--ink);font-size:.92em;
}
#chatView .msg pre code{border:0;padding:0;background:none}
#chatView .msg a{
  color:var(--accent-ink);text-decoration:underline;text-underline-offset:2px;
}
#chatView .msg .md-hr{border:0;border-top:1px solid var(--line);margin:18px 0}
#chatView .msg .mdtable-wrap{
  display:inline-block;vertical-align:top;max-width:100%;overflow-x:auto;
}
#chatView .msg .mdtable{min-width:0;max-width:100%}

/* ============================================================
   2026-11-27：全局导航收成 76px 图标栏（与布局预览一致）
   颜色、按钮、账号菜单和所有入口都保留，只改排列方式。
   ============================================================ */
@media (min-width:1101px){
  body{grid-template-columns:76px minmax(0,1fr)}
  .side{padding:12px 6px 10px;align-items:center}
  .sbrand{justify-content:center;padding:2px 0 16px}
  .sbrand span{display:none}
  .sbrand img{width:32px;height:32px}
  .sgroup{display:none}
  .side button{width:64px;height:54px;padding:0;gap:4px;flex-direction:column;
    justify-content:center;border-radius:8px;font-size:calc(10.5px * var(--ui-fs, 1));
    line-height:1.1}
  .side button .ico{width:19px;height:19px;opacity:.74}
  .side button span{display:block;max-width:64px;overflow:hidden;text-overflow:ellipsis;
    white-space:nowrap}
  .side .sfoot{width:64px;flex-direction:column;gap:4px;padding:8px 0 0;align-items:center}
  .side .acct{width:42px;height:42px;flex:none;justify-content:center;padding:0}
  .side .acct .txt,.side .acct .chev{display:none}
  .side .acct .av{width:27px;height:27px}
  .side .acctgear{width:42px;height:42px;margin:0}
  .acctMenu{left:calc(100% + 8px);right:auto;bottom:0;width:190px}
  .wrap{grid-template-columns:330px minmax(0,1fr)}
}
/* 真实内容区够宽时显示右侧检查器；窄屏优先保证主内容。 */
@media (min-width:1400px){
  .cockpit-on{grid-template-columns:minmax(0,1fr) 272px}
  .cockpit-on > .cockpit-side{display:block}
  .cockpit-on .profile-layout{grid-template-columns:repeat(2,minmax(0,1fr))}
}

/* 账号菜单改成固定弹层：它原来挂在 76px 侧栏里，会被侧栏滚动容器裁掉。 */
.side .sfoot{position:relative}
.acctMenu{position:fixed;left:84px;bottom:14px;right:auto;width:190px;z-index:80}
@media (max-width:1100px){
  .acctMenu{left:72px;bottom:14px}
  .side .sfoot{width:54px;flex-direction:column;gap:4px;padding:8px 0 0;align-items:center}
  .side .acct{width:42px;height:42px;flex:none;justify-content:center;padding:0}
  .side .acctgear{width:38px;height:38px;margin:0}
}

/* 账号菜单不能继承 76px 图标栏的竖排大按钮样式。 */
.side .acctMenu button{display:block;width:100%;height:32px;padding:0 10px;
  flex-direction:row;justify-content:flex-start;text-align:left;border-radius:6px;
  font-size:calc(13px * var(--ui-fs, 1));line-height:32px}
.side .acctMenu .ver{height:auto;line-height:1.5}

/* 宽屏由右侧独立按钮承担；窄屏检查器收起时才显示姓名旁图标。 */
.namerow .askai.ai-fallback{display:none}
@media (max-width:1399px){ .namerow .askai.ai-fallback{display:inline-flex} }

/* 归档操作条允许换行，不再用固定 44px 高度把按钮裁掉。 */
#archBar{height:auto;min-height:44px;padding-top:7px;padding-bottom:7px;row-gap:7px}

/* 对比档案的内容容器不再被 1200px 上限截断，让右侧检查器贴住详情区右边。 */
.detail > .pinned-profile.cockpit-on{max-width:none;width:100%}

/* 助手页头部：默认收起右侧运行信息，主对话区拉宽（DSH 风格）；按钮可展开。 */
.chathead{flex:none;height:52px;padding:0 24px;display:flex;align-items:center;
  justify-content:space-between;border-bottom:1px solid var(--line);background:var(--surface)}
.chathead b{font-size:calc(15px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.chathead .btn{height:28px;padding:0 10px;font-size:calc(12px * var(--ui-fs, 1))}
#chatView.on.side-off{grid-template-columns:260px minmax(0,1fr)}
#chatView.on.side-off .chatside{display:none}
@media (max-width:1280px){
  #chatView.on.side-off{grid-template-columns:220px minmax(0,1fr)}
}
@media (max-width:900px){
  #chatView.on.side-off{grid-template-columns:1fr}
  .chathead{padding:0 14px}
}

@media (max-width:1280px){ #chatSideToggle{display:none} }

/* ============================================================
   25. Linear 设计系统收口（v6.6.12）
   目标：中性、克制、清晰的 Linear × Claude 视觉。
   只覆盖既有类名，不改 DOM/事件/业务结构；变量已在 :root 更新，
   这里集中处理历史层里写死的字号、圆角、阴影与灰块。
   ============================================================ */

/* ---------- 25.1 基础排版 ---------- */
body{
  font-family:var(--font-ui);
  font-size:calc(14px * var(--ui-fs, 1));
  line-height:1.55;
  background:var(--ground);
  color:var(--ink);
  -webkit-font-smoothing:antialiased;
}
h1,h2,h3,h4{letter-spacing:-.01em}
.hint{font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.6;color:var(--ink-3)}
.num,.stat-n,.rh-v,.rp-card .v,.rh-ring-center b,.count b{
  font-variant-numeric:tabular-nums;
}
button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,
[tabindex]:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
::-webkit-scrollbar{width:8px;height:8px}
::-webkit-scrollbar-thumb{background:var(--scroll-thumb);border:2px solid transparent;
  background-clip:content-box;border-radius:99px}

/* ---------- 25.2 侧栏（保留 76px 图标栏的产品决策） ---------- */
@media (min-width:1101px){
  body{grid-template-columns:76px minmax(0,1fr)}
  .side{padding:10px 6px 10px;background:var(--surface);border-right:1px solid var(--line)}
  .sbrand{padding:2px 0 14px}
  .sbrand img{width:30px;height:30px;border-radius:8px}
  .side button{width:64px;height:54px;border-radius:6px;gap:4px;
    font-size:calc(10.5px * var(--ui-fs, 1));color:var(--ink-3)}
  .side button .ico{width:19px;height:19px;opacity:.64;stroke-width:1.6}
  .side button:hover{background:var(--surface-2);color:var(--ink)}
  .side button:hover .ico{opacity:.9}
  .side button.on{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}
  .side button.on .ico{opacity:1;stroke-width:1.7}
  .side .sfoot{padding:8px 0 0}
  .side .acct:hover{background:var(--surface-2)}
  .side .acctgear{color:var(--ink-3)}
  .side .acctgear:hover{background:var(--surface-2);color:var(--ink)}
}
.side .acctMenu{background:var(--surface);border:1px solid var(--line);
  border-radius:8px;box-shadow:0 8px 24px rgba(16,24,40,.12);padding:4px}
.side .acctMenu button{height:30px;line-height:30px;border-radius:5px;font-size:calc(12.5px * var(--ui-fs, 1))}
.side .acctMenu button:hover{background:var(--surface-2)}
.side .acctMenu .ver{color:var(--ink-4);font-size:calc(10.5px * var(--ui-fs, 1))}

/* ---------- 25.3 顶栏 / 筛选 / 动作栏 / 页签 ---------- */
.top{height:56px;min-height:56px;padding:0 18px;gap:8px;background:var(--surface);
  border-bottom:1px solid var(--line)}
.search{width:300px;height:34px;padding:0 11px;border:1px solid transparent;
  border-radius:6px;background:var(--surface-2);font-size:calc(13px * var(--ui-fs, 1));
  transition:background-color .14s var(--ease),border-color .14s var(--ease),box-shadow .14s var(--ease)}
.search:hover{background:var(--surface-2);border-color:var(--line-2)}
.search:focus{background:var(--surface);border-color:var(--accent-line);box-shadow:var(--ring)}
.sel,.msel > .msbtn,.vsel,.stagesel{height:34px;padding:0 10px;border:1px solid var(--line);
  border-radius:6px;background:var(--surface);color:var(--ink-2);
  font-size:calc(13px * var(--ui-fs, 1))}
.sel:hover,.msel > .msbtn:hover,.vsel:hover,.stagesel:hover{border-color:var(--line-2)}
.sel:focus,.msel > .msbtn:focus,.vsel:focus,.stagesel:focus{
  border-color:var(--accent);box-shadow:var(--ring)}
.top .btn{height:34px;padding:0 13px;font-size:calc(13px * var(--ui-fs, 1))}
.count{font-size:calc(12px * var(--ui-fs, 1))}
.count b{font-size:calc(14px * var(--ui-fs, 1));font-weight:600}
.vdiv{background:var(--line)}

.top2{display:flex;align-items:center;flex-wrap:nowrap;overflow-x:auto;overflow-y:visible;
  min-height:46px;padding:7px 18px;gap:6px;background:var(--surface);
  border-bottom:1px solid var(--line);scrollbar-width:thin}
.top2 > .btn,.top2 > .more{width:auto;min-width:0;flex:none}
.top2 .btn-lg,.top2 .btn{height:32px;padding:0 11px;font-size:calc(12.5px * var(--ui-fs, 1));
  border-radius:6px}
.top2 .btn{background:var(--surface);border:1px solid var(--line);color:var(--ink-2);font-weight:500}
.top2 .btn:hover{background:var(--surface-2);border-color:var(--line-2);color:var(--ink)}
.top2 #btnIngestMail,.top2 #btnProp{background:var(--accent-soft);border-color:var(--accent-line);
  color:var(--accent-ink);font-weight:600}
.top2 #btnIngestMail:hover,.top2 #btnProp:hover{background:var(--accent-hi);
  border-color:var(--accent-line);color:var(--accent-ink)}
.top2 .btn-green{background:var(--surface);border-color:var(--line);color:var(--ok)}
.top2 .btn-green:hover{background:var(--ok-soft);border-color:var(--ok-line);color:var(--ok)}
/* 情境动作栏：未勾选 = 收/导/上传；勾选后整条切换为批量动作。 */
.pool-actions{display:flex;align-items:center;gap:6px;min-width:0;flex:1}
.pool-actions-sel{display:none}
body.pool-has-sel .pool-actions-idle{display:none}
body.pool-has-sel .pool-actions-sel{display:flex}
.selcount{flex:none;padding:0 10px;height:30px;display:inline-flex;align-items:center;gap:4px;
  border-radius:6px;background:var(--accent-soft);color:var(--accent-ink);
  font-size:calc(12px * var(--ui-fs, 1));white-space:nowrap}
.selcount b{font-size:calc(13px * var(--ui-fs, 1));font-weight:600}
.pool-actions-sel .btn.primary{background:var(--accent-soft);border-color:var(--accent-line);
  color:var(--accent-ink);font-weight:600}
.pool-actions-sel .btn.primary:hover{background:var(--accent-hi)}
#poolExportPanel,#poolMaintPanel{position:fixed;top:0;left:0;z-index:30;display:none;flex-direction:column;
  flex-wrap:nowrap;gap:2px;padding:5px;min-width:176px;max-width:none}
#poolExportPanel.on,#poolMaintPanel.on{display:flex}
#poolExportPanel .btn,#poolMaintPanel .btn{width:100%;justify-content:flex-start;text-align:left;
  border-color:transparent;background:transparent}
#poolExportPanel .btn:hover,#poolMaintPanel .btn:hover{background:var(--accent-soft);
  color:var(--accent-ink)}
.top2 > #btnProp{flex:none;margin-left:auto}
@media (min-width:1001px) and (max-width:1700px){
  .top2 > .btn{min-height:32px;padding:4px 8px;font-size:calc(12.5px * var(--ui-fs, 1))}
}
@media (max-width:1400px){
  .top{height:auto;min-height:56px;flex-wrap:wrap;row-gap:6px;padding:8px 16px}
  .search{width:230px}
}
@media (max-width:1000px){
  .top2{padding:7px 12px;gap:5px}
  .top2 .btn-lg,.top2 .btn{height:32px;font-size:calc(12.5px * var(--ui-fs, 1))}
  .top2 > #btnProp{margin-left:0}
  .selcount{display:none}
}

.tabbar{min-height:38px;padding:5px 18px;background:var(--surface);border-bottom:1px solid var(--line)}
.tabs{gap:2px;padding:0;background:transparent}
.tabs button{height:28px;padding:0 11px;border:1px solid transparent;border-radius:6px;
  background:transparent;color:var(--ink-2);font-size:calc(12.5px * var(--ui-fs, 1))}
.tabs button:hover{background:var(--surface-2);color:var(--ink)}
.tabs button.on{background:var(--surface-2);border-color:transparent;color:var(--ink);
  font-weight:600}
.msel .msPanel,.morePanel,.acctMenu,.acList,.selMenu{
  background:var(--surface);border:1px solid var(--line);border-radius:8px;
  box-shadow:0 8px 24px rgba(16,24,40,.12);padding:5px}
.msItem,.selOpt{border-radius:5px;font-size:calc(12.5px * var(--ui-fs, 1));padding:7px 9px}
.msItem:hover,.selOpt:hover{background:var(--surface-2)}
.msItem input,.allbox input,.ck2 input{accent-color:var(--accent)}
.morePanel .sel,.morePanel .msel > .msbtn{width:176px;min-width:176px;max-width:176px}
.morePanel .dateRange input{height:34px;font-size:calc(13px * var(--ui-fs, 1))}
#batchPanel .btn,#batchOpsPanel .btn{border-radius:5px;font-size:calc(12.5px * var(--ui-fs, 1));
  padding:7px 9px}
#batchPanel .btn:hover,#batchOpsPanel .btn:hover{background:var(--accent-soft);color:var(--accent-ink)}

/* ---------- 25.4 按钮 / 输入 / 标签 ---------- */
.btn{height:32px;padding:0 12px;border:1px solid var(--line);border-radius:6px;
  background:var(--surface);color:var(--ink-2);
  font-size:calc(13px * var(--ui-fs, 1));font-weight:500;
  transition:background-color .14s var(--ease),border-color .14s var(--ease),color .14s var(--ease)}
.btn:hover{background:var(--surface-2);border-color:var(--line-2);color:var(--ink)}
.btn.primary,.btn-primary{background:var(--accent-soft);border-color:var(--accent-line);
  color:var(--accent-ink);font-weight:600}
.btn.primary:hover,.btn-primary:hover{background:var(--accent-hi);
  border-color:var(--accent-line);color:var(--accent-ink)}
.btn-green{background:var(--ok-soft);border-color:var(--ok-line);color:var(--ok)}
.btn-green:hover{background:var(--ok-hi);border-color:var(--ok-line);color:var(--ok)}
.btn.danger,.btn-danger{background:var(--surface);border-color:var(--line);color:var(--bad)}
.btn.danger:hover,.btn-danger:hover{background:var(--bad-soft);border-color:var(--bad-line);color:var(--bad)}
.btn.ghost{background:transparent;border-color:transparent;color:var(--ink-2)}
.btn.ghost:hover{background:var(--surface-2);border-color:var(--line);color:var(--ink)}
.btn.quiet{background:var(--surface);border-color:var(--line);color:var(--ink-2)}
.btn.quiet:disabled{opacity:.72}
.btn.dirty{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
  font-weight:600}
.detail-toolbar .dact{display:flex;align-items:center;gap:6px;flex-wrap:wrap;
  justify-content:flex-end}
.detail-toolbar .dact .btn.primary{min-width:92px}
.dmore{position:relative;display:inline-block;flex:none}
.dmore > summary{list-style:none;cursor:pointer;width:30px;padding:0;justify-content:center;
  text-align:center;line-height:1}
.dmore > summary::-webkit-details-marker{display:none}
.dmore[open] > summary{background:var(--surface-2);border-color:var(--line)}
.dmore-panel{position:absolute;right:0;top:calc(100% + 6px);z-index:45;display:none;
  min-width:132px;padding:5px;background:var(--surface);border:1px solid var(--line);
  border-radius:8px;box-shadow:0 8px 24px rgba(16,24,40,.12)}
.dmore[open] .dmore-panel{display:block}
.dmore-panel .btn{width:100%;justify-content:flex-start;text-align:left;
  background:transparent;border-color:transparent}
.dmore-panel .btn:hover{background:var(--bad-soft);color:var(--bad);border-color:transparent}
.btn.sm{height:26px;padding:0 9px;font-size:calc(12px * var(--ui-fs, 1))}
.btn-lg{height:34px;padding:0 14px;font-size:calc(13px * var(--ui-fs, 1))}
.btn:disabled{opacity:.4}
.btn:active{transform:translateY(.5px)}
.seg{border:1px solid var(--line);border-radius:6px;overflow:hidden;background:var(--surface)}
.seg button{height:30px;padding:0 11px;font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2)}
.seg button:hover{background:var(--surface-2);color:var(--ink)}
.seg button.on{background:var(--surface-2);color:var(--ink);font-weight:600;box-shadow:none}
input:not([type=checkbox]):not([type=radio]),select,textarea{
  border:1px solid var(--line);border-radius:6px;background:var(--surface);
  font-size:calc(13px * var(--ui-fs, 1));color:var(--ink)}
input:not([type=checkbox]):not([type=radio]):hover,select:hover,textarea:hover{border-color:var(--line-2)}
input:not([type=checkbox]):not([type=radio]):focus,select:focus,textarea:focus{
  outline:none;border-color:var(--accent);box-shadow:var(--ring)}
input::placeholder,textarea::placeholder{color:var(--ink-4)}
input[type=checkbox],input[type=radio]{accent-color:var(--accent)}
.chipl,.jchip,.rk,.stg,.ochip,.mchip,.tochip{border-radius:5px;font-weight:500}
.chipl{font-size:calc(11.5px * var(--ui-fs, 1));padding:2px 7px}
.jchip,.stg,.ochip{font-size:calc(11.5px * var(--ui-fs, 1));padding:2px 7px}
.mchip,.tochip{font-size:calc(12px * var(--ui-fs, 1))}
.flagneutral,.flagbad,.flagwarn{border-radius:4px;font-size:calc(11.5px * var(--ui-fs, 1));
  padding:1px 6px;line-height:1.5}
.tier{border-radius:4px;font-size:calc(11.5px * var(--ui-fs, 1));height:20px;min-width:22px}
.tier.A{background:var(--ok-soft);color:var(--ok)}
.tier.B{background:var(--tier-b-soft);color:var(--tier-b)}
.tier.C{background:var(--surface-2);color:var(--ink-3)}
.mchip{border:1px solid var(--accent-line);background:var(--accent-soft);color:var(--accent-ink)}

/* ---------- 25.5 人才库列表 ---------- */
.wrap{grid-template-columns:360px minmax(0,1fr)}
.listwrap{background:var(--surface);border-right:1px solid var(--line)}
.list{padding:6px}
.row{grid-template-columns:3px 16px 32px minmax(0,1fr) auto;gap:8px;
  padding:8px 10px 8px 0;border-radius:6px;border-bottom:1px solid var(--line);
  align-items:center}
.row:hover{background:var(--surface-2)}
.row.on{background:var(--accent-soft)}
.row.on .rowbar{background:var(--accent)}
.rowmain{min-width:0}
.rowtop{display:flex;align-items:baseline;gap:8px;min-width:0}
.rowtop .nm{flex:none;max-width:58%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rowmeta{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis;flex:1;min-width:0}
.rowmeta .jchip{margin-left:6px;vertical-align:1px;max-width:52%;overflow:hidden;
  text-overflow:ellipsis;white-space:nowrap}
.rowbar{width:2px;min-height:34px;border-radius:0}
.row .nm{font-size:calc(13.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.row .sub{font-size:calc(12px * var(--ui-fs, 1));line-height:1.45;color:var(--ink-3)}
.row .rtags{margin-top:2px;gap:4px;overflow:hidden;white-space:nowrap;min-width:0}
.row .rtags > *{flex:none}
.row .rtags .rtag-text{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;margin:0}
.row .sub .flagbad,.row .sub .flagwarn,.row .sub .flagneutral{margin-right:4px}
.av{width:32px;height:32px;border-radius:6px;background:var(--surface-2);
  font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-3)}
.pager{padding:9px 12px;border-top:1px solid var(--line);background:var(--surface);
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.pager .btn{height:26px;font-size:calc(12px * var(--ui-fs, 1))}
.empty{padding:28px 16px;color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1));
  line-height:1.7;text-align:center}

/* ---------- 25.6 档案详情 ---------- */
.detail{padding:0 26px 48px;background:var(--surface)}
.detail > *{max-width:1080px}
.detail-toolbar{padding:14px 0 10px;background:var(--surface);border-bottom:1px solid var(--line);
  box-shadow:none}
.dname{font-size:calc(24px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.02em;color:var(--ink)}
.dmeta{font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink-2);gap:6px 10px}
#detail .dmeta .chipl{font-size:calc(12px * var(--ui-fs, 1))}
.dmeta .edv{font-size:calc(13px * var(--ui-fs, 1));background:var(--surface-2);padding:3px 9px}
.av-lg{border-radius:8px;background:var(--surface-2)}
.sec{margin-top:26px}
.sec > h3,#detail .sec > h3{font-size:calc(15.5px * var(--ui-fs, 1));font-weight:600;
  letter-spacing:0;color:var(--ink);border-bottom:1px solid var(--line);
  padding-bottom:8px;margin-bottom:12px}
.sec.tier-sec > h3{font-size:calc(16px * var(--ui-fs, 1));border-bottom:0;padding-bottom:0}
.profile-layout{font-size:calc(15px * var(--ui-fs, 1));gap:0 28px}
#detail .ev,.profile-layout .ev{font-size:calc(15px * var(--ui-fs, 1));line-height:1.75;
  background:transparent;border-left:2px solid var(--line);border-radius:0;
  padding:1px 0 1px 11px;color:var(--ink-2)}
#detail .ev b{color:var(--ink);font-weight:600}
#detail .sum,.profile-layout .sum{font-size:calc(16px * var(--ui-fs, 1));line-height:1.7;color:var(--ink)}
#detail .sec.quiet .ev{background:transparent;font-size:calc(14px * var(--ui-fs, 1));padding:1px 0 1px 10px}
.honosec .ev,.proj-item{background:var(--surface-2);border-left:0;border-radius:6px;padding:10px 12px}
.proj-dir{border-radius:6px;background:var(--accent-soft);border:1px solid var(--accent-line)}
.kv,#detail .kv,.profile-layout .kv{font-size:calc(14.5px * var(--ui-fs, 1));
  grid-template-columns:96px 1fr;gap:7px 14px}
#detail .sec > h3{font-size:calc(15.5px * var(--ui-fs, 1))}
#detail .chipl{font-size:calc(12px * var(--ui-fs, 1))}
#detail .rk{font-size:calc(12px * var(--ui-fs, 1))}
.skill span{font-size:calc(13.5px * var(--ui-fs, 1));padding:3px 9px;border-radius:4px}
#detail .skill span{font-size:calc(13.5px * var(--ui-fs, 1));padding:3px 9px}
.auditbox,.rawbox{border:1px solid var(--line);border-radius:6px}
.auditbox th{background:var(--surface-2);color:var(--ink-3);font-size:calc(11.5px * var(--ui-fs, 1))}
.detail.swap > *:not(.detail-toolbar){animation:v2in .14s var(--ease-out) both}

/* ---------- 25.7 概览 / 卡片 / 招聘 ---------- */
.ovcol,.rp-card,.rp-degree,.recruit-hero,.rp-wrap,.rp-health-card,
.ana-workbench,.ov-analysis,.stat,.cfgsec,.uwrap{
  background:var(--surface);border:1px solid var(--line);border-radius:8px;
  box-shadow:none}
.ovcol{padding:16px 18px}
.ovcol > h3{font-size:calc(14.5px * var(--ui-fs, 1));font-weight:600;padding-bottom:9px;
  margin-bottom:12px}
.ov-jobs h3{font-size:calc(13px * var(--ui-fs, 1))}
.stat{padding:9px 11px}
.stat-n{font-size:calc(20px * var(--ui-fs, 1));font-weight:600;line-height:1.25}
.stat-l{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2);margin-top:1px}
.stat-h{font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-3)}
.rp-head h2{font-size:calc(24px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.02em}
.rp-head .hint{font-size:calc(12.5px * var(--ui-fs, 1))}
.rp-toolbar .btn{height:32px;font-size:calc(12.5px * var(--ui-fs, 1));border-radius:6px}
.rp-more{position:relative;display:inline-block}
.rp-more > summary{list-style:none;cursor:pointer;display:inline-flex;align-items:center;
  justify-content:center;height:32px;padding:0 12px;border:1px solid var(--line);
  border-radius:6px;background:var(--surface);color:var(--ink-2);
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:500}
.rp-more > summary::-webkit-details-marker{display:none}
.rp-more > summary:hover{background:var(--surface-2);border-color:var(--line-2);color:var(--ink)}
.rp-more[open] > summary{background:var(--surface-2)}
.rp-more-panel{position:absolute;right:0;top:calc(100% + 6px);z-index:40;display:none;
  flex-direction:column;gap:4px;min-width:190px;padding:6px;background:var(--surface);
  border:1px solid var(--line);border-radius:8px;box-shadow:0 8px 24px rgba(16,24,40,.12)}
.rp-more[open] .rp-more-panel{display:flex}
.rp-more-panel .btn,.rp-more-panel .sel{width:100%;box-sizing:border-box}
.rp-more-panel .btn{justify-content:flex-start;text-align:left;background:transparent;
  border-color:transparent}
.rp-more-panel .btn:hover{background:var(--surface-2);border-color:transparent}
.rp-card{padding:14px 16px}
.rp-card::before{width:2px;opacity:.7}
.rp-card .k{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.rp-card .v{font-size:calc(28px * var(--ui-fs, 1));font-weight:700;letter-spacing:-.02em}
.rp-card .s{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3)}
.rp-card.c-purple::before{background:var(--plum)}
.rp-card.c-purple .v{color:var(--plum)}
.recruit-hero{grid-template-columns:190px minmax(0,1fr);gap:22px;padding:20px 22px}
.recruit-hero::after{display:none}
.rh-ring{width:170px;height:170px}
.rh-ring svg{width:170px;height:170px}
.rh-ring-center b{font-size:calc(28px * var(--ui-fs, 1));font-weight:700}
.rh-kpi{padding:0 14px}
.rh-k{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.rh-v{font-size:calc(20px * var(--ui-fs, 1));font-weight:600}
.ov-props{margin:0 0 10px}
.ov-props-h{display:flex;align-items:center;justify-content:space-between;gap:8px;
  margin-bottom:4px;font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.ov-props-h .pacts{display:flex;gap:4px;flex:none}
.ov-props-list{max-height:228px;overflow-y:auto;padding:0 9px;background:var(--surface);
  border:1px solid var(--line);border-radius:6px}
.ov-props .prow{flex-wrap:wrap;gap:5px;padding:7px 0}
.ov-props .ptext{flex:1 1 100%;font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.5}
.ov-props .pacts{margin-left:auto}
.ov-props .prow .btn.sm{height:26px;padding:0 9px;font-size:calc(11.5px * var(--ui-fs, 1))}
.ov-props .prisk{font-size:calc(10.5px * var(--ui-fs, 1));padding:1px 6px}
.rp-degree,.rp-health-card{padding:14px 16px}
.rp-degree{border-left-width:2px}
.rp-degree.d-doctor{border-left-color:var(--plum)}
.rp-degree.d-master{border-left-color:var(--accent)}
.rp-degree.d-bachelor{border-left-color:var(--ok)}
.rp-degree.d-college{border-left-color:var(--warn)}
.rp-table th.plan{background:#fffbeb;color:#92400e}
.rp-table th.calc{background:var(--accent-soft);color:var(--accent-ink)}
.rp-table th.sign{background:var(--plum-soft);color:var(--plum)}
.rp-table tr.has-sign td{background:#f6fdf8}
.rp-signee{border-radius:5px;background:var(--accent-soft);color:var(--accent-ink)}
.rp-table input.rp-num{height:28px;border-color:var(--line);border-radius:4px}
.rp-bar .rp-ai{display:inline-flex;align-items:center;gap:6px;margin-left:2px;
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
  font-weight:600}
.rp-bar .rp-ai:hover{background:var(--accent-hi);border-color:var(--accent-line);
  color:var(--accent-ink)}
.rp-bar .rp-ai svg{width:15px;height:15px;flex:none;fill:none;stroke:currentColor;
  stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.rp-empty{max-width:760px;margin:8px auto 0;padding:46px 24px;border:1px dashed var(--line-2);
  border-radius:8px;background:transparent;text-align:center;color:var(--ink-3)}
.rp-empty h3{font-size:calc(15px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
#archView > .empty,#archView .empty{padding:48px 16px;text-align:center;color:var(--ink-3);
  font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.7}


/* ---------- 25.8 表格 ---------- */
.mdtable{border-collapse:separate;border-spacing:0;font-size:calc(13px * var(--ui-fs, 1));
  border-radius:6px;overflow:hidden;box-shadow:0 0 0 1px var(--line)}
.mdtable th,.mdtable td{border:0;border-bottom:1px solid var(--line);padding:8px 10px;
  text-align:left;vertical-align:top}
.mdtable th{background:var(--surface-2);color:var(--ink-3);
  font-size:calc(12px * var(--ui-fs, 1));font-weight:600;letter-spacing:.02em;white-space:nowrap}
.mdtable tr:last-child td{border-bottom:0}
.mdtable tbody tr:nth-child(even){background:transparent}
.mdtable tbody tr:hover{background:var(--surface-2)}
.mdt-btn{border:0;background:var(--surface-2);color:var(--ink-3);border-radius:4px;
  padding:2px 7px;font-size:calc(11px * var(--ui-fs, 1))}
.mdt-btn:hover{background:var(--surface-2);color:var(--ink)}
.utable{font-size:calc(13px * var(--ui-fs, 1))}
.utable th{background:var(--surface-2);color:var(--ink-3);
  font-size:calc(12px * var(--ui-fs, 1));font-weight:600;letter-spacing:.02em;
  padding:8px 10px;border-bottom:1px solid var(--line)}
.utable td{padding:9px 10px;border-bottom:1px solid var(--line)}
.utable tbody tr:hover td{background:var(--surface-2)}
.rp-table,.rp-table th,.rp-table td{font-size:calc(13px * var(--ui-fs, 1))}
.rp-table th{background:var(--surface-2);color:var(--ink-3);font-size:calc(12px * var(--ui-fs, 1))}
.rp-table td{padding:9px 10px}
.tblbar{margin-top:14px}
.tblhint{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);line-height:1.7}

/* ---------- 25.9 弹窗 / 设置 / 登录 ---------- */
.mask,.settingsmask{background:rgba(9,9,11,.38)}
.dlg{background:var(--surface);border:1px solid var(--line);border-radius:10px;
  padding:22px 24px;box-shadow:0 12px 36px rgba(16,24,40,.16)}
.dlg h3{font-size:calc(17px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.01em;margin-bottom:10px}
.dlg .db{font-size:calc(13.5px * var(--ui-fs, 1));line-height:1.65;color:var(--ink-2)}
.dlg .dbar{margin-top:20px;gap:8px}
.dlg .dbar .btn{height:34px;padding:0 16px}
.dlg.wide{border-radius:10px}
.dlg-x{width:28px;height:28px;line-height:26px;border-radius:5px;font-size:calc(18px * var(--ui-fs, 1))}
.dlg-x:hover{background:var(--surface-2);color:var(--ink)}
.settingsmask{padding:20px}
.settingsdlg{width:min(1160px,96vw);height:min(820px,92vh);background:var(--surface);
  border:1px solid var(--line);border-radius:10px;
  box-shadow:0 18px 56px rgba(16,24,40,.18);grid-template-columns:210px 1fr}
.settingsnav{padding:16px 10px;border-right:1px solid var(--line);background:var(--surface-2)}
.settingsnav h3{font-size:calc(15px * var(--ui-fs, 1));margin:0 8px 12px}
.settingsnav button{font-size:calc(13px * var(--ui-fs, 1));padding:8px 10px;border-radius:6px;
  color:var(--ink-2)}
.settingsnav button:hover{background:var(--fill-hover);color:var(--ink)}
.settingsnav button.on{background:var(--surface);color:var(--ink);font-weight:600;
  box-shadow:0 1px 2px rgba(16,24,40,.05)}
.settingsbody{padding:24px 28px;background:var(--surface);font-size:calc(13.5px * var(--ui-fs, 1))}
.settingsclose{width:30px;height:30px;border-radius:6px;z-index:10;background:var(--surface);border:1px solid var(--line);box-shadow:0 1px 2px rgba(16,24,40,.05);
  color:var(--ink-3);font-size:calc(16px * var(--ui-fs, 1))}
.settingsclose:hover{background:var(--line);color:var(--ink)}
.cfgsec{background:var(--surface);border:1px solid var(--line);border-radius:8px;
  padding:18px 20px;box-shadow:none}
.cfgsec > h3{font-size:calc(14.5px * var(--ui-fs, 1));padding-bottom:10px;margin-bottom:12px}
.cfgsec .btn.sm{border-radius:6px}
.cfgsec .crow > label{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3)}
.cfgsec .crow input,.cfgsec .crow select,.cfgsec .crow textarea,
.cfgsec .cinput input,.cfgsec .cinput select,.cfgsec .cinput textarea,.cfgsec .cval .ced{
  background:var(--surface);border:1px solid var(--line);border-radius:6px;height:34px;
  font-size:calc(13px * var(--ui-fs, 1))}
.cfgsec .cval .cur{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink);line-height:1.55}
.cfgsec .cedit{background:var(--surface-2);border-radius:6px;padding:10px 12px}
.uwrap{border-radius:8px;padding:22px 24px 28px}
.utable th{background:var(--surface-2)}
.loginwrap{background:var(--ground)}
.loginbox{width:min(370px,calc(100vw - 40px));padding:36px 32px 28px;
  background:var(--surface);border:1px solid var(--line);border-radius:14px;
  box-shadow:0 20px 60px rgba(16,24,40,.14)}
.loginbrand{font-size:calc(18px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.01em}
.logindot{width:9px;height:9px;border-radius:2px;background:var(--accent)}
.loginlabel{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);margin-bottom:5px}
.logininput{height:40px;border-radius:6px;background:var(--surface);border:1px solid var(--line);
  font-size:calc(13px * var(--ui-fs, 1));margin-bottom:14px}
.logininput:focus{border-color:var(--accent);box-shadow:var(--ring)}
.loginbtn{height:40px;border-radius:6px;background:var(--accent-soft);
  border:1px solid var(--accent-line);color:var(--accent-ink);font-weight:600;
  font-size:calc(14px * var(--ui-fs, 1))}
.loginbtn:hover{background:var(--accent-hi)}
.toast{border-radius:8px;padding:10px 16px;font-size:calc(12.5px * var(--ui-fs, 1));
  box-shadow:0 8px 24px rgba(16,24,40,.18);background:rgba(24,24,27,.94)}
.toast.ok{background:rgba(22,163,74,.96)}
.toast.warn{background:rgba(217,119,6,.96)}
.toast.danger{background:rgba(220,38,38,.96)}
.loadbar{height:2px}
.loadbar::before{background:var(--accent);border-radius:99px}

/* ---------- 25.10 岗位 / JD / 日程 / 邮件 ---------- */
.jdgroup{background:var(--surface);border:1px solid var(--line);border-radius:8px;
  padding:14px 16px;margin-top:10px}
.jdgrid{gap:14px}
.jdfield{gap:6px}
.jdgroup .jdfield input,.jdgroup .jdfield select,.jdgroup .jdfield textarea{
  background:var(--surface);border:1px solid var(--line);border-radius:6px;
  font-size:calc(13px * var(--ui-fs, 1))}
.jdgroup .jdfield textarea{min-height:84px;padding:9px 10px}
.jdseg{padding:3px;border:1px solid var(--line);border-radius:6px;background:var(--surface)}
.jdseg-btn{border-radius:4px;padding:5px 9px;font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2)}
.jdseg-btn:hover{background:var(--surface-2);color:var(--ink)}
.jdseg-btn.on{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}
.sched-head{padding:2px 0 14px}
.sched-month,.sched-week{border:1px solid var(--line);border-radius:8px;background:var(--surface);
  box-shadow:none;overflow:hidden}
.pv,.dl-hero,.picklist{border-radius:8px;box-shadow:none}
.dl-hero .dl-av{border-radius:8px}
.sched-title{font-size:calc(26px * var(--ui-fs, 1));font-weight:600;letter-spacing:-.02em}
.sched-sub{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);margin-top:2px}
.sched-tools .btn{height:30px;font-size:calc(12px * var(--ui-fs, 1))}
.sched-dow{background:var(--surface-2);color:var(--ink-3);font-weight:600;
  font-size:calc(11.5px * var(--ui-fs, 1));letter-spacing:.02em}
.sched-cell{min-height:124px;border:1px solid var(--line);padding:7px 8px}
.sched-cell.out{background:var(--surface-2)}
.sched-cell:not(.out) .sched-daynum{color:var(--ink)}
.sched-daynum{font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600}
.sched-cell.today .sched-daynum{background:var(--accent);color:#fff}
.sched-ev{border-radius:5px;background:var(--accent-soft);color:var(--accent-ink);
  font-size:calc(12px * var(--ui-fs, 1));padding:3px 6px}
.sched-ev:hover{background:var(--accent-hi)}
.mform{padding:16px 20px 32px;background:var(--ground);border-right:1px solid var(--line)}
.medit{padding:16px 22px 0;background:var(--surface)}
.mrow{margin-bottom:9px;gap:8px}
.mrow > label{width:70px;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3)}
.mrow input,.mrow select,.mrow > div > input,.mrow > div > select{
  height:34px;border:1px solid var(--line);border-radius:6px;background:var(--surface);
  font-size:calc(13px * var(--ui-fs, 1));color:var(--ink)}
.mrow input:focus,.mrow select:focus{border-color:var(--accent);box-shadow:var(--ring)}
.mtool button{height:28px;border-radius:4px;font-size:calc(12px * var(--ui-fs, 1))}
.richeditor,#mBody{border:1px solid var(--line);border-radius:6px;
  font-size:calc(14px * var(--ui-fs, 1));line-height:1.7;background:var(--surface)}
.medit-actions{border-top:1px solid var(--line);background:var(--surface)}

/* ---------- 25.11 智能助手 ---------- */
#chatView.on{grid-template-columns:240px minmax(0,1fr) 300px;background:var(--surface)}
.chatconv{background:var(--surface-2);border-right:1px solid var(--line)}
.chatconv-head{padding:14px 12px 8px}
.chatconv-head h3{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);letter-spacing:.02em}
#chatNew{height:30px;padding:0 12px;font-size:calc(12.5px * var(--ui-fs, 1));
  font-weight:600;border-radius:6px}
.chatconv-list{padding:0 8px 12px}
.chatconv-item{border-radius:6px;padding:8px 28px 8px 9px;margin-bottom:1px}
.chatconv-item:hover{background:rgba(24,24,27,.05)}
.chatconv-item.on{background:var(--surface);box-shadow:0 0 0 1px var(--line)}
.cc-title{font-size:calc(12.5px * var(--ui-fs, 1))}
.cc-meta{font-size:calc(11px * var(--ui-fs, 1))}
.chatlog{padding:22px 28px}
#chatView .chatwelcome h2{font-size:calc(28px * var(--ui-fs, 1));font-weight:600;
  letter-spacing:-.03em;margin-bottom:8px}
#chatView .chatwelcome p{font-size:calc(13.5px * var(--ui-fs, 1));line-height:1.65}
#chatView .cw-card{background:var(--surface);border:1px solid var(--line);border-radius:8px;
  padding:11px 13px;box-shadow:none;transition:background-color .14s var(--ease),border-color .14s var(--ease)}
#chatView .cw-card:hover{background:var(--surface-2);transform:none;box-shadow:none;
  border-color:var(--line-2)}
.msg{border-radius:12px;padding:9px 13px;font-size:calc(14.5px * var(--ui-fs, 1));line-height:1.7}
.msg.user{background:var(--accent-soft);border:0;border-bottom-right-radius:5px;
  padding:9px 13px}
.msg.assistant{background:transparent;border:0;padding:0 0 2px;margin-bottom:18px;
  font-size:calc(14.5px * var(--ui-fs, 1))}
#chatView .msg h3{font-size:calc(16px * var(--ui-fs, 1));letter-spacing:-.01em;margin:16px 0 7px}
#chatView .msg h4,#chatView .msg .md-sec{font-size:calc(14.5px * var(--ui-fs, 1))}
#chatView .msg h3::before,#chatView .msg h4::before,#chatView .msg .md-sec::before{
  width:2px;background:var(--accent);opacity:.7}
#chatView .msg p{margin:0 0 8px;line-height:1.72}
#chatView .msg li{margin:2px 0}
#chatView .msg blockquote{margin:9px 0;padding:8px 12px;border-left:2px solid var(--accent);
  border-radius:0 6px 6px 0;background:var(--surface-2);color:var(--ink-2)}
#chatView .msg code{background:var(--surface-2);border:1px solid var(--line);border-radius:4px;
  padding:1px 5px;font-size:.9em}
.chatinput{padding:10px 28px 16px;background:var(--surface);border-top:0}
#chatView .ciwrap{padding:8px 10px;border:1px solid var(--line);border-radius:10px;
  background:var(--surface);box-shadow:none}
#chatView .ciwrap:focus-within{border-color:var(--accent);box-shadow:var(--ring)}
#chatView .ci-row textarea{font-size:calc(14px * var(--ui-fs, 1));min-height:calc(2 * 1.55em)}
#chatView .ci-row #chatSend{width:32px;height:32px;min-width:32px;min-height:32px;border-radius:6px}
#chatView .chatadd-inline{width:30px;height:30px;min-width:30px;min-height:30px;border-radius:6px}
#chatView #chatPending .upload-card{border-radius:6px;background:var(--surface-2)}
#chatView .chatside{background:var(--surface);border-left:1px solid var(--line);padding:16px}
.chatside .sec > h3{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);
  letter-spacing:.02em;font-weight:600}
.metric-row{background:var(--surface-2);border-radius:4px;padding:5px 8px}
.ask{border-radius:6px;background:var(--surface-2);font-size:calc(12px * var(--ui-fs, 1));
  padding:5px 10px}
.ask:hover{background:var(--surface-2);color:var(--accent-ink)}
.taskprog{border-radius:6px;padding:9px 11px}
.taskprog-bar>i{background:var(--accent)}
.dcard{border-radius:6px;border-color:var(--accent-line);background:var(--accent-soft)}
.dcard.prop{border-color:var(--warn-line);background:var(--warn-soft)}

/* ---------- 25.12 管道 / 提案 / 归档空状态 ---------- */
.pipe{padding:9px 18px;background:var(--surface);border-bottom:1px solid var(--line)}
.pcol{border-right:1px solid var(--line)}
.pchip{border-radius:4px;padding:3px 7px;font-size:calc(11.5px * var(--ui-fs, 1))}
.pchip:hover{background:var(--accent-soft);color:var(--accent-ink)}
.propbox{padding:10px 18px;background:var(--surface);border-bottom:1px solid var(--line)}
.prisk{border-radius:4px;background:var(--surface-2)}
#archBar{min-height:42px;padding:6px 18px;background:var(--surface)}
.arch-empty,.archView .empty{padding:48px 16px;color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1));
  text-align:center;line-height:1.7}

/* ---------- 25.13 动效与减少动效 ---------- */
.btn,.side button,.row,.tabs button,.seg button,.chatconv-item,.cw-card,
.msItem,.selOpt,.settingsnav button{transition-duration:.14s}
@media (prefers-reduced-motion: reduce){
  .btn,.side button,.row,.tabs button,.seg button,.chatconv-item,.cw-card,
  .msItem,.selOpt,.settingsnav button{transition:none!important}
  #detail .detail-toolbar{transition:none!important}
}

/* ---------- 25.14 窄屏适配 ---------- */
@media (max-width:1280px){
  .wrap{grid-template-columns:340px minmax(0,1fr)}
  .detail{padding:0 20px 40px}
  #chatView.on{grid-template-columns:220px minmax(0,1fr)}
  #chatView .chatside{display:none}
}
@media (max-width:1100px){
  .top{padding:8px 14px}
  .top2{padding:7px 12px}
  .tabbar{padding:5px 14px}
  .chatlog{padding:18px 18px}
  .wrap{grid-template-columns:1fr}
  .listwrap{border-right:0}
}
@media (max-width:900px){
  .detail{padding:0 14px 36px}
  .dname{font-size:calc(21px * var(--ui-fs, 1))}
  .settingsbody{padding:20px 18px}
  .cfgsec{padding:16px 16px}
  #chatView .chatinput{padding:8px 14px 12px}
  #chatView.on{grid-template-columns:1fr}
  .recruit-hero{grid-template-columns:1fr;gap:16px}
  .rh-ring{width:150px;height:150px;margin:0 auto}
  .rh-ring svg{width:150px;height:150px}
  .rh-kpis{grid-template-columns:1fr 1fr;gap:12px 0}
  .rh-kpi:nth-child(3){border-left:0;padding-left:0}
  .rh-degrees{grid-template-columns:1fr 1fr;gap:14px 0}
  .rh-degree:nth-child(3){border-left:0;padding-left:0}
}
@media (max-width:800px){
  .settingsdlg{grid-template-columns:1fr;height:90vh;border-radius:8px}
  .settingsnav{display:flex;gap:4px;overflow:auto;border-right:0;
    border-bottom:1px solid var(--line);padding:10px}
  .settingsnav h3{display:none}
  .settingsnav button{width:auto;white-space:nowrap}
  .settingsnav{padding-right:12px;margin-right:44px}
  .settingsbody{padding:18px 16px}
}
@media (max-width:700px){
  /* 手机上动作栏改成**一条可横向滑动**的工具栏：不删按钮、不再堆三四行。 */
  .top2{flex-wrap:nowrap;overflow-x:auto;overflow-y:hidden;
    scrollbar-width:thin;padding:6px 12px}
  .top2 > .vdiv{display:none}
  .top2 > .btn,.top2 > .more,.top2 > .allbox,.top2 > .hint{flex:none}
  .top2 .btn-lg,.top2 .btn{height:30px;font-size:calc(12px * var(--ui-fs, 1))}
  .detail-toolbar{overflow-x:auto}
  .detail-toolbar .dact{flex-wrap:nowrap;min-width:max-content}
  .dhead{display:block}
  .dhead .dact{margin-top:8px;display:flex;gap:6px;flex-wrap:wrap}
}

/* ============================================================
   26. 智能助手输出消息（2026-12-01）
   阅读优先：行长、标题、表格、代码、引用和操作区统一；
   不加气泡、不加装饰，保留 Claude/DSH 式连续正文。
   ============================================================ */
#chatView .chatlog{padding:24px 30px 10px}
#chatView .chatlog > *{max-width:900px}
#chatView .msg{max-width:900px}
#chatView .msg.assistant{width:100%;max-width:900px;margin:0 0 26px;
  font-size:calc(15px * var(--ui-fs, 1));line-height:1.8}
#chatView .chatlog .msg.user{display:block;width:fit-content;max-width:min(760px,100%);
  margin-left:auto;margin-bottom:20px;font-size:calc(14px * var(--ui-fs, 1));line-height:1.65}
#chatView .msg p{margin:0 0 10px;line-height:1.8}
#chatView .msg p:last-child{margin-bottom:0}
#chatView .msg h3{font-size:calc(17px * var(--ui-fs, 1));line-height:1.45;
  font-weight:650;letter-spacing:-.015em;margin:20px 0 8px;padding-left:12px}
#chatView .msg h4,#chatView .msg .md-sec{font-size:calc(15.5px * var(--ui-fs, 1));
  line-height:1.5;font-weight:650;margin:16px 0 6px;padding-left:12px}
#chatView .msg h3::before,#chatView .msg h4::before,#chatView .msg .md-sec::before{
  left:0;top:.24em;bottom:.24em;width:2px;border-radius:2px;background:var(--accent);opacity:.75}
#chatView .msg ul,#chatView .msg ol{margin:5px 0 13px;line-height:1.8}
#chatView .msg li{margin:4px 0}
#chatView .msg li::marker{color:var(--accent);font-weight:600}
#chatView .msg blockquote{margin:12px 0;padding:9px 13px;border-left:3px solid var(--accent);
  border-radius:0 7px 7px 0;background:var(--accent-soft);color:var(--ink-2)}
#chatView .msg blockquote strong{color:var(--accent-ink)}
#chatView .msg code{background:var(--surface-2);border:1px solid var(--line);border-radius:4px;
  padding:1px 5px;font-size:.9em}
#chatView .msg pre{background:var(--surface-2);border:1px solid var(--line);border-radius:8px;
  padding:12px 14px;font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.7;overflow:auto}
#chatView .msg pre code{border:0;background:none;padding:0}
#chatView .msg .mdtable-wrap{margin:12px 0;border:1px solid var(--line);border-radius:8px;
  background:var(--surface);overflow:auto}
#chatView .msg .mdtable-bar{padding:6px 8px 0;margin-bottom:0}
#chatView .msg .mdtable{border-radius:0;box-shadow:none;font-size:calc(13px * var(--ui-fs, 1))}
#chatView .msg .mdtable th,#chatView .msg .mdtable td{padding:8px 10px}
#chatView .msg .mdtable th{position:sticky;top:0;z-index:1}
#chatView .msg .mdtable tbody tr:nth-child(even){background:var(--surface-2)}
#chatView .msg .mdtable tbody tr:hover{background:var(--accent-soft)}
#chatView .msg .md-hr{margin:20px 0}
#chatView .msg a{color:var(--accent-ink);text-decoration:underline;text-underline-offset:2px;
  overflow-wrap:anywhere}
#chatView .msg .msg-actions{margin-top:12px;padding-top:8px;border-top:1px solid var(--line);
  justify-content:flex-start;opacity:.62}
#chatView .msg.user .msg-actions{justify-content:flex-end;border-top:0;padding-top:4px}
#chatView .msg:hover .msg-actions,#chatView .msg:focus-within .msg-actions{opacity:1}
#chatView .msg-actions .mdt-btn{height:26px;padding:0 9px;border:1px solid var(--line);
  border-radius:4px;background:var(--surface);color:var(--ink-3);
  font-size:calc(11.5px * var(--ui-fs, 1))}
#chatView .msg-actions .mdt-btn:hover{background:var(--surface-2);border-color:var(--line-2);
  color:var(--ink)}
#chatView .msg .stream-answer{min-height:0}
#chatView .msg-att{margin-top:8px;color:var(--ink-3);font-size:calc(11.5px * var(--ui-fs, 1))}
#chatView .tracebox{margin-top:10px;font-size:calc(12px * var(--ui-fs, 1))}
#chatView .tracebox summary{color:var(--ink-3)}
#chatView .thinkbox{border-radius:6px}
#chatView .thinkbox>summary{padding:6px 9px}
#chatView .dcard{margin-top:10px;border-radius:7px;padding:10px 12px}
@media (max-width:900px){
  #chatView .chatlog{padding:18px 16px 8px}
  #chatView .msg,#chatView .msg.assistant{max-width:100%}
  #chatView .msg.assistant{font-size:calc(14.5px * var(--ui-fs, 1));line-height:1.75}
}
@media (prefers-reduced-motion: reduce){
  #chatView .msg-actions{transition:none!important}
}

/* ============================================================
   27. 聊天页字号整体 +1（2026-12-01）
   只影响 #chatView，不改任何其他页面和业务结构。
   ============================================================ */
#chatView{font-size:calc(15px * var(--ui-fs, 1))}
#chatView .chatconv-head h3{font-size:calc(13.5px * var(--ui-fs, 1))}
#chatView .cc-title{font-size:calc(13.5px * var(--ui-fs, 1))}
#chatView .cc-meta{font-size:calc(12px * var(--ui-fs, 1))}
#chatView .chatwelcome h2{font-size:calc(29px * var(--ui-fs, 1))}
#chatView .chatwelcome p{font-size:calc(14.5px * var(--ui-fs, 1))}
#chatView .cw-card .cw-q{font-size:calc(14.5px * var(--ui-fs, 1))}
#chatView .chatlog .msg.user{font-size:calc(15px * var(--ui-fs, 1))}
#chatView .msg.assistant{font-size:calc(16px * var(--ui-fs, 1))}
#chatView .msg p{font-size:calc(16px * var(--ui-fs, 1));line-height:1.8}
#chatView .msg h3{font-size:calc(18px * var(--ui-fs, 1))}
#chatView .msg h4,#chatView .msg .md-sec{font-size:calc(16.5px * var(--ui-fs, 1))}
#chatView .msg li{font-size:calc(16px * var(--ui-fs, 1))}
#chatView .msg blockquote{font-size:calc(15.5px * var(--ui-fs, 1))}
#chatView .msg code{font-size:calc(14px * var(--ui-fs, 1))}
#chatView .msg pre{font-size:calc(13.5px * var(--ui-fs, 1))}
#chatView .msg .mdtable{font-size:calc(14px * var(--ui-fs, 1))}
#chatView .msg .mdtable th,#chatView .msg .mdtable td{font-size:calc(14px * var(--ui-fs, 1))}
#chatView .msg-actions .mdt-btn{font-size:calc(12.5px * var(--ui-fs, 1))}
#chatView .ci-row textarea{font-size:calc(15px * var(--ui-fs, 1))}
#chatView .ci-row textarea::placeholder{font-size:calc(15px * var(--ui-fs, 1))}
#chatView .chathead b{font-size:calc(16px * var(--ui-fs, 1))}
#chatView .chathead .btn{font-size:calc(13px * var(--ui-fs, 1))}
#chatView .chatside .sec > h3{font-size:calc(13px * var(--ui-fs, 1))}
#chatView .candctxbox{font-size:calc(16px * var(--ui-fs, 1))}
#chatView .metric-row,#chatView .metric-k,#chatView .metric-v,
#chatView .ctxrow,#chatView .ctxname,#chatView .ctxnum,#chatView .outitem{font-size:calc(13.5px * var(--ui-fs, 1))}
#chatView .ask{font-size:calc(13px * var(--ui-fs, 1))}
@media (max-width:900px){
  #chatView .msg.assistant{font-size:calc(15.5px * var(--ui-fs, 1))}
  #chatView .ci-row textarea,#chatView .ci-row textarea::placeholder{font-size:calc(15px * var(--ui-fs, 1))}
}

/* ============================================================
   28. Google Material 3 / Workspace 设计语言统一层
   对标智能体平台（NINAgentMan）视觉规范：
   - 浅蓝灰 tonal 侧栏（#f0f4f9）+ 胶囊选中态（#d3e3fd / #174ea6）
   - Google Blue（#1a73e8）实心主按钮与聚焦光环
   - Material 3 柔和圆角（8px 控件 / 12px 卡片 / 16px 弹窗与输入框 / 999px 胶囊）
   - 极轻边界线（#dadce0）与克制微阴影，兼顾浅色与深色模式
   ============================================================ */

::selection{background:var(--accent-hi);color:var(--ink)}

/* ---------- 28.1 左侧主导航栏（Google Workspace / Gemini Tonal Rail） ---------- */
.side{
  background:var(--nav);
  border-right:1px solid var(--nav-line);
  color:var(--ink-2);
  overflow-x:hidden;
}
.side .sgroup{color:var(--ink-3);font-weight:600;letter-spacing:.04em}
.side button{
  border-radius:var(--r-pill);
  color:var(--ink-2);
  transition:background-color .14s var(--ease),color .14s var(--ease);
}
.side button:hover{background:var(--nav-hover);color:var(--ink)}
.side button.on{
  background:var(--nav-active);
  color:var(--nav-active-ink);
  font-weight:600;
}
.side .sfoot{border-top:1px solid var(--nav-line)}
.side .acct:hover,.side .acctgear:hover{background:var(--nav-hover);color:var(--ink)}
.side .acct .av{
  background:var(--accent-soft);
  color:var(--accent-ink);
  border-radius:var(--r-pill);
  font-weight:600;
}
@media (min-width:1101px){
  .side{
    padding:12px 6px 10px;
    background:var(--nav);
    border-right:1px solid var(--nav-line);
  }
  .sbrand{padding:2px 0 14px}
  .sbrand img{width:32px;height:32px;border-radius:10px;box-shadow:0 1px 3px rgba(9,9,11,.08)}
  .side button{
    width:62px;height:52px;border-radius:14px;gap:4px;
    font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-2);
  }
  .side button .ico{width:19px;height:19px;opacity:.76;stroke-width:1.6}
  .side button:hover{background:var(--nav-hover);color:var(--ink)}
  .side button:hover .ico{opacity:1}
  .side button.on{background:var(--nav-active);color:var(--nav-active-ink);font-weight:600}
  .side button.on .ico{opacity:1;stroke-width:1.85}
  .side .sfoot{padding:10px 0 0;border-top:1px solid var(--nav-line)}
  .side .acct{border-radius:var(--r-pill)}
  .side .acct:hover{background:var(--nav-hover)}
  .side .acctgear{border-radius:var(--r-pill);color:var(--ink-3)}
  .side .acctgear:hover{background:var(--nav-hover);color:var(--ink)}
}
.side .acctMenu{
  background:var(--surface);border:1px solid var(--line);
  border-radius:12px;box-shadow:0 10px 30px rgba(9,9,11,.12);padding:5px;
}
.side .acctMenu button{height:32px;line-height:32px;border-radius:8px;padding:0 10px;color:var(--ink-2)}
.side .acctMenu button:hover{background:var(--surface-2);color:var(--ink)}

/* ---------- 28.2 顶栏 / 搜索 / 动作栏 / 胶囊页签 ---------- */
.top{
  height:56px;min-height:56px;padding:0 20px;gap:8px;
  background:var(--glass);
  backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
  border-bottom:1px solid var(--line-soft);
}
.search{
  width:300px;height:36px;padding:0 14px;
  border:1px solid var(--line);border-radius:var(--r-pill);
  background:var(--surface-2);color:var(--ink);
  font-size:calc(13.5px * var(--ui-fs, 1));
  transition:background-color .16s var(--ease),border-color .16s var(--ease),box-shadow .16s var(--ease);
}
.search:hover{background:var(--surface);border-color:var(--line-2)}
.search:focus{background:var(--surface);border-color:var(--accent);box-shadow:var(--ring)}
.sel,.msel > .msbtn,.vsel,.stagesel{
  height:36px;padding:0 12px;border:1px solid var(--line);border-radius:var(--r-s);
  background:var(--surface);color:var(--ink-2);font-size:calc(13px * var(--ui-fs, 1));
  line-height:normal;box-sizing:border-box;
  transition:border-color .14s var(--ease),background-color .14s var(--ease),box-shadow .14s var(--ease);
}
.msel > .msbtn{display:inline-flex;align-items:center}
.sel:hover,.msel > .msbtn:hover,.vsel:hover,.stagesel:hover{
  border-color:var(--line-2);background:var(--ground);color:var(--ink);
}
.sel:focus,.msel > .msbtn:focus,.vsel:focus,.stagesel:focus{
  border-color:var(--accent);box-shadow:var(--ring);
}
.top .btn{height:36px;padding:0 16px;border-radius:var(--r-s)}

.top2{
  min-height:48px;padding:7px 20px;gap:8px;
  background:var(--surface);border-bottom:1px solid var(--line-soft);
}
.top2 .btn-lg,.top2 .btn{height:32px;padding:0 13px;border-radius:var(--r-s);font-size:calc(13px * var(--ui-fs, 1))}
.top2 .btn{background:var(--surface);border:1px solid var(--line);color:var(--ink-2);font-weight:500}
.top2 .btn:hover{background:var(--surface-2);border-color:var(--line-2);color:var(--ink)}
.top2 #btnIngestMail,.top2 #btnProp,.pool-actions-sel .btn.primary{
  background:var(--accent);border-color:var(--accent);color:#ffffff;font-weight:500;
  box-shadow:0 1px 2px rgba(26,115,232,.20);
}
.top2 #btnIngestMail:hover,.top2 #btnProp:hover,.pool-actions-sel .btn.primary:hover{
  background:var(--accent-hover);border-color:var(--accent-hover);color:#ffffff;
  box-shadow:0 2px 6px rgba(26,115,232,.28);
}
.top2 .btn-green{
  background:var(--ok-soft);border-color:var(--ok-line);color:var(--ok-ink);font-weight:500;
}
.top2 .btn-green:hover{background:var(--ok-hi);border-color:var(--ok-line);color:var(--ok-ink)}
.selcount{
  border-radius:var(--r-pill);padding:0 12px;height:30px;
  background:var(--accent-soft);color:var(--accent-ink);font-weight:500;
}

.tabbar{min-height:42px;padding:6px 20px;background:var(--surface);border-bottom:1px solid var(--line)}
.tabs{gap:4px}
.tabs button{
  height:30px;padding:0 13px;border:1px solid transparent;border-radius:var(--r-pill);
  background:transparent;color:var(--ink-2);font-size:calc(13px * var(--ui-fs, 1));font-weight:500;
}
.tabs button:hover{background:var(--surface-2);color:var(--ink)}
.tabs button.on{
  background:var(--nav-active);border-color:transparent;color:var(--nav-active-ink);font-weight:600;
}

.msel .msPanel,.morePanel,.acList,.selMenu,.dmore-panel,.rp-more-panel{
  background:var(--surface);border:1px solid var(--line);border-radius:12px;
  box-shadow:0 10px 28px rgba(9,9,11,.12);padding:6px;
}
.msItem,.selOpt{border-radius:8px;padding:7px 10px;color:var(--ink-2)}
.msItem:hover,.selOpt:hover{background:var(--surface-2);color:var(--ink)}
.msel > .msbtn.active{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink)}

/* ---------- 28.3 按钮 / 输入 / 标签（Google Material 3） ---------- */
.btn{
  height:34px;padding:0 14px;border:1px solid var(--line);border-radius:var(--r-s);
  background:var(--surface);color:var(--ink-2);
  font-size:calc(13px * var(--ui-fs, 1));font-weight:500;
  transition:background-color .14s var(--ease),border-color .14s var(--ease),
    color .14s var(--ease),box-shadow .14s var(--ease);
}
.btn:hover{background:var(--surface-2);border-color:var(--line-2);color:var(--ink)}
.btn.primary,.btn-primary{
  background:var(--accent);border-color:var(--accent);color:#ffffff;font-weight:500;
  box-shadow:0 1px 2px rgba(26,115,232,.20);
}
.btn.primary:hover,.btn-primary:hover{
  background:var(--accent-hover);border-color:var(--accent-hover);color:#ffffff;
  box-shadow:0 2px 6px rgba(26,115,232,.26);
}
.btn-green{background:var(--ok-soft);border-color:var(--ok-line);color:var(--ok-ink);font-weight:500}
.btn-green:hover{background:var(--ok-hi);border-color:var(--ok-line);color:var(--ok-ink)}
.btn.danger,.btn-danger{background:var(--surface);border-color:var(--danger-line,var(--bad-line));color:var(--bad-ink)}
.btn.danger:hover,.btn-danger:hover{background:var(--bad);border-color:var(--bad);color:#ffffff}
.btn.dirty{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);font-weight:600}
.btn.sm{height:28px;padding:0 10px;border-radius:6px;font-size:calc(12px * var(--ui-fs, 1))}
.btn-lg{height:36px;padding:0 16px;border-radius:var(--r-s)}

/* 深色模式下实心 Google Blue 按钮用深蓝字确保 WCAG AA 对比度；
   工具栏内非实心按钮（导入本地文件夹/上传简历）保持常规文字色。 */
:root[data-theme="dark"] .btn.primary,
:root[data-theme="dark"] .btn-primary,
:root[data-theme="dark"] .top2 #btnIngestMail,
:root[data-theme="dark"] .top2 #btnProp,
:root[data-theme="dark"] .pool-actions-sel .btn.primary,
:root[data-theme="dark"] .loginbtn,
:root[data-theme="dark"] #chatView .ci-row #chatSend{color:#062e6f}
:root[data-theme="dark"] .top2 .btn:not(#btnIngestMail):not(#btnProp):not(.primary):not(.btn-green){color:var(--ink-2)}
:root[data-theme="dark"] .top2 .btn:not(#btnIngestMail):not(#btnProp):not(.primary):not(.btn-green):hover{color:var(--ink)}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .btn.primary,
  :root:not([data-theme="light"]) .btn-primary,
  :root:not([data-theme="light"]) .top2 #btnIngestMail,
  :root:not([data-theme="light"]) .top2 #btnProp,
  :root:not([data-theme="light"]) .pool-actions-sel .btn.primary,
  :root:not([data-theme="light"]) .loginbtn,
  :root:not([data-theme="light"]) #chatView .ci-row #chatSend{color:#062e6f}
  :root:not([data-theme="light"]) .top2 .btn:not(#btnIngestMail):not(#btnProp):not(.primary):not(.btn-green){color:var(--ink-2)}
  :root:not([data-theme="light"]) .top2 .btn:not(#btnIngestMail):not(#btnProp):not(.primary):not(.btn-green):hover{color:var(--ink)}
}

.seg,.jdseg{
  padding:3px;border:1px solid var(--line);border-radius:10px;background:var(--surface-2);
}
.seg button,.jdseg-btn{
  border-radius:7px;color:var(--ink-2);font-weight:500;
}
.seg button:hover,.jdseg-btn:hover{background:transparent;color:var(--ink)}
.seg button.on,.jdseg-btn.on{
  background:var(--surface);color:var(--accent-ink);font-weight:600;
  box-shadow:0 1px 2px rgba(9,9,11,.08);
}

input:not([type=checkbox]):not([type=radio]),select,textarea{
  border:1px solid var(--line);border-radius:var(--r-s);background:var(--surface);color:var(--ink);
  transition:border-color .14s var(--ease),box-shadow .14s var(--ease);
}
input:not([type=checkbox]):not([type=radio]):hover,select:hover,textarea:hover{border-color:var(--line-2)}
input:not([type=checkbox]):not([type=radio]):focus,select:focus,textarea:focus{
  border-color:var(--accent);box-shadow:var(--ring);
}

.chipl,.jchip,.rk,.stg,.ochip,.mchip,.tochip{border-radius:6px;font-weight:500}
.tier{border-radius:6px;font-weight:600}
.tier.A{background:var(--ok-soft);color:var(--ok-ink)}
.tier.B{background:var(--accent-soft);color:var(--accent-ink)}
.tier.C{background:var(--surface-2);color:var(--ink-3)}
.mchip{border:1px solid var(--accent-line);background:var(--accent-soft);color:var(--accent-ink)}

/* ---------- 28.4 人才库列表与档案详情 ---------- */
.listwrap{background:var(--surface);border-right:1px solid var(--line)}
.list{padding:8px}
.row{
  border-radius:10px;border-bottom:1px solid var(--line-soft);
  padding:9px 10px 9px 2px;margin-bottom:2px;
  transition:background-color .14s var(--ease);
}
.row:hover{background:var(--surface-2)}
.row.on{background:var(--accent-soft);border-bottom-color:transparent}
.row.on .rowbar{background:var(--accent);width:3px;border-radius:99px}
.row.on .nm{color:var(--accent-ink)}
.av,.av-lg{
  background:var(--accent-soft);color:var(--accent-ink);font-weight:600;
}
.av{border-radius:var(--r-pill)}
.av-lg{border-radius:14px}
.pager{background:var(--surface);border-top:1px solid var(--line-soft);padding:10px 14px}

.detail{background:var(--surface);padding:0 28px 52px}
.detail-toolbar{
  padding:14px 0 12px;background:var(--glass);
  backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
  border-bottom:1px solid var(--line-soft);
}
.dname{font-weight:600;letter-spacing:-.02em;color:var(--ink)}
.dmeta .edv{background:var(--surface-2);border-radius:var(--r-pill);padding:3px 11px;color:var(--ink-2)}
.sec > h3,#detail .sec > h3{border-bottom:1px solid var(--line-soft);color:var(--ink)}
.honosec .ev,.proj-item{
  background:var(--ground);border:1px solid var(--line-soft);border-left:1px solid var(--line-soft);
  border-radius:12px;padding:12px 14px;
}
.proj-dir{border-radius:10px;background:var(--accent-soft);border:1px solid var(--accent-line);color:var(--accent-ink)}
.skill span{border-radius:var(--r-pill);background:var(--surface-2);color:var(--ink-2)}
.auditbox,.rawbox{border:1px solid var(--line);border-radius:12px;overflow:hidden}
.auditbox th{background:var(--surface-2);color:var(--ink-3)}

/* ---------- 28.5 概览 / 卡片 / 招聘进度 / 日程 / 岗位 / 邮件 ---------- */
.ovcol,.rp-card,.rp-degree,.recruit-hero,.rp-wrap,.rp-health-card,
.ana-workbench,.ov-analysis,.stat,.cfgsec,.uwrap,.jdgroup,.sched-month,.sched-week,.pv,.dl-hero,.picklist{
  background:var(--surface);
  border:1px solid var(--line);
  border-radius:var(--r);
  box-shadow:var(--shadow-card);
}
.ovcol,.cfgsec{padding:18px 20px}
.rp-card,.rp-degree,.rp-health-card{
  transition:border-color .16s var(--ease),box-shadow .16s var(--ease),transform .16s var(--ease);
}
.rp-card:hover,.rp-degree:hover,.rp-health-card:hover{
  border-color:var(--line-hover);box-shadow:var(--shadow-hover);
}
.rp-card::before{width:3px;border-radius:3px}
.rp-table th.plan{background:var(--warn-soft);color:var(--warn-ink)}
.rp-table th.calc{background:var(--accent-soft);color:var(--accent-ink)}
.rp-table th.sign{background:var(--plum-soft);color:var(--plum)}
.rp-table tr.has-sign td{background:var(--ok-soft)}
.rp-signee{border-radius:var(--r-pill);background:var(--accent-soft);color:var(--accent-ink);padding:2px 8px}
.rp-bar .rp-ai{
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
  border-radius:var(--r-pill);font-weight:500;
}
.rp-bar .rp-ai:hover{background:var(--accent-hi);border-color:var(--line-hover)}
.rp-empty{border-radius:var(--r);border:1px dashed var(--line-2);background:var(--surface)}

.sched-cell{border-color:var(--line-soft)}
.sched-cell.out{background:var(--ground)}
.sched-dow{background:var(--surface-2);color:var(--ink-3)}
.sched-cell.today .sched-daynum{background:var(--accent);color:#ffffff;border-radius:var(--r-pill)}
.sched-ev{border-radius:6px;background:var(--accent-soft);color:var(--accent-ink);font-weight:500}
.sched-ev:hover{background:var(--accent-hi)}

.mform{background:var(--ground);border-right:1px solid var(--line-soft)}
.medit{background:var(--surface)}
.richeditor,#mBody{border:1px solid var(--line);border-radius:10px;background:var(--surface)}
.richeditor:focus,#mBody:focus{border-color:var(--accent);box-shadow:var(--ring)}

/* 表格 */
.mdtable{border-radius:10px;box-shadow:0 0 0 1px var(--line)}
.mdtable th,.utable th,.rp-table th{background:var(--surface-2);color:var(--ink-2);font-weight:500}
.mdtable tbody tr:hover,.utable tbody tr:hover td{background:var(--ground)}

/* ---------- 28.6 智能助手（对标 NINAgentMan /app Google Gemini 风格） ---------- */
#chatView.on{background:var(--surface)}
.chatconv{
  background:var(--nav);
  border-right:1px solid var(--nav-line);
}
.chatconv-head{padding:14px 12px 10px}
.chatconv-head h3{color:var(--ink-3);font-weight:600}
#chatNew{
  height:34px;padding:0 14px;border-radius:var(--r-pill);
  background:var(--surface);border:1px solid var(--nav-line);color:var(--accent);
  font-weight:500;box-shadow:0 1px 3px rgba(9,9,11,.05);
}
#chatNew:hover{
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
}
.chatconv-list{padding:0 8px 14px}
.chatconv-item{
  border-radius:var(--r-pill);padding:8px 30px 8px 13px;margin-bottom:2px;
  color:var(--ink-2);transition:background-color .12s var(--ease),color .12s var(--ease);
}
.chatconv-item:hover{background:var(--nav-hover);color:var(--ink)}
.chatconv-item.on{
  background:var(--nav-active);color:var(--nav-active-ink);box-shadow:none;
}
.chatconv-item.on .cc-title{color:var(--nav-active-ink);font-weight:500}
.chatconv-item.on .cc-meta{color:var(--accent-ink);opacity:.8}

.chathead{
  height:56px;padding:0 24px;
  background:var(--glass);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
  border-bottom:1px solid var(--line-soft);
}
.chathead b{color:var(--ink);font-weight:600}
.chathead .btn{border-radius:var(--r-pill);height:30px;padding:0 12px}

#chatView .chatwelcome{max-width:780px}
#chatView .chatwelcome h2{
  font-weight:600;letter-spacing:-.025em;color:var(--ink);
}
#chatView .chatwelcome p{color:var(--ink-3)}
#chatView .cw-card{
  background:var(--surface);border:1px solid var(--line);border-radius:var(--r);
  padding:13px 15px;box-shadow:var(--shadow-card);
  transition:border-color .16s var(--ease),background-color .16s var(--ease),
    box-shadow .16s var(--ease),transform .16s var(--ease);
}
#chatView .cw-card:hover{
  background:var(--ground);border-color:var(--line-hover);
  box-shadow:var(--shadow-hover);transform:translateY(-1px);
}
#chatView .cw-card:active{transform:translateY(0)}

#chatView .chatlog .msg.user{
  background:var(--accent-soft);color:var(--ink);
  border-radius:18px;border-bottom-right-radius:6px;
  padding:11px 16px;
}
#chatView .msg.assistant{color:var(--ink)}
#chatView .msg h3::before,#chatView .msg h4::before,#chatView .msg .md-sec::before{
  width:3px;border-radius:3px;background:var(--accent);opacity:.85;
}
#chatView .msg blockquote{
  border-left:3px solid var(--accent);border-radius:0 10px 10px 0;
  background:var(--accent-soft);color:var(--ink-2);
}
#chatView .msg pre{border-radius:10px;background:var(--ground);border-color:var(--line)}
#chatView .msg .mdtable-wrap{border-radius:10px;border-color:var(--line)}
#chatView .msg-actions .mdt-btn{border-radius:6px}

.chatinput{padding:10px 28px 18px;background:var(--surface)}
#chatView .ciwrap{
  padding:10px 12px;border:1px solid var(--line);border-radius:16px;
  background:var(--surface);box-shadow:0 2px 10px rgba(9,9,11,.04);
  transition:border-color .18s var(--ease),box-shadow .18s var(--ease);
}
#chatView .ciwrap:hover{border-color:var(--line-2)}
#chatView .ciwrap:focus-within{
  border-color:var(--accent-line);
  box-shadow:0 0 0 2px rgba(26,115,232,.10),0 8px 24px rgba(9,9,11,.06);
}
#chatView .ci-row #chatSend{
  width:34px;height:34px;min-width:34px;min-height:34px;
  border-radius:var(--r-pill);background:var(--accent);border-color:var(--accent);color:#ffffff;
}
#chatView .ci-row #chatSend:hover{background:var(--accent-hover);border-color:var(--accent-hover)}
#chatView .chatadd-inline{
  width:32px;height:32px;min-width:32px;min-height:32px;border-radius:var(--r-pill);
}
#chatView .chatadd-inline:hover{background:var(--surface-2);color:var(--ink)}

#chatView .chatside{background:var(--ground);border-left:1px solid var(--line-soft);padding:16px}
.metric-row{background:var(--surface);border:1px solid var(--line-soft);border-radius:8px;padding:6px 10px}
.ask{
  border-radius:var(--r-pill);background:var(--surface);border:1px solid var(--line);
  color:var(--ink-2);padding:5px 12px;
}
.ask:hover{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink)}
.dcard{border-radius:10px}
.thinkbox{border-radius:10px}

/* ---------- 28.7 弹窗 / 设置 / 登录 / Toast ---------- */
.mask,.settingsmask{background:rgba(32,33,36,.36);backdrop-filter:blur(2px)}
.dlg{
  background:var(--surface);border:1px solid var(--line);border-radius:16px;
  padding:24px 26px;box-shadow:0 16px 48px rgba(32,33,36,.18);
}
.dlg.wide{border-radius:16px}
.dlg .dbar .btn{height:36px;padding:0 18px;border-radius:var(--r-s)}

.settingsdlg{
  border-radius:16px;border:1px solid var(--line);
  box-shadow:0 20px 60px rgba(32,33,36,.20);
}
.settingsnav{background:var(--nav);border-right:1px solid var(--nav-line);padding:18px 12px}
.settingsnav button{
  border-radius:var(--r-pill);padding:8px 14px;color:var(--ink-2);font-weight:500;
}
.settingsnav button:hover{background:var(--nav-hover);color:var(--ink)}
.settingsnav button.on{
  background:var(--nav-active);color:var(--nav-active-ink);font-weight:600;box-shadow:none;
}
.settingsclose{border-radius:var(--r-pill)}

.loginwrap{background:var(--ground)}
.loginbox{
  border-radius:20px;border:1px solid var(--line);background:var(--surface);
  box-shadow:0 16px 48px rgba(32,33,36,.12);padding:38px 34px 30px;
}
.logindot{width:10px;height:10px;border-radius:var(--r-pill);background:var(--accent)}
.logininput{height:42px;border-radius:10px}
.loginbtn{
  height:42px;border-radius:10px;background:var(--accent);border:1px solid var(--accent);
  color:#ffffff;font-weight:500;box-shadow:0 1px 3px rgba(26,115,232,.24);
}
.loginbtn:hover{background:var(--accent-hover);border-color:var(--accent-hover);color:#ffffff}

.toast{
  border-radius:10px;background:#202124;color:#ffffff;
  box-shadow:0 8px 28px rgba(32,33,36,.24);
}
.toast.ok{background:var(--ok)}
.toast.warn{background:var(--warn)}
.toast.danger{background:var(--bad)}
.loadbar::before{background:var(--accent)}

/* ============================================================
   28.8 全页面布局、对齐与控件一致性深度优化
   针对 8 个主视图与设置弹窗的逐页 Review 结果集中修复：
   - 全局原生 <select> 统一自定义 Material 3 箭头与垂直居中
   - 统一各页面按钮圆角/高度节奏（标准控件 8px，导航/页签/搜索/标签 999px）
   - 修复智能助手留白与孤字、人才库「更多筛选」裁切与溢出、日程网格铺满、
     写邮件工具栏与日期框、岗位/归档空态居中与分栏线、设置字典输入框高度
   ============================================================ */

/* 1. 全局 <select> 统一高度与内边距（保持原生单箭头，避免双箭头） */
select,
.sel,
.vsel,
.stagesel,
.cfgsec select,
.mrow select,
#archBar select{
  padding:0 10px;
  line-height:normal;
  vertical-align:middle;
}

/* 2. 智能助手：欢迎区垂直居中、消除孤字、对齐输入框与按钮语言 */
#chatView .chatlog:has(.chatwelcome){
  display:flex;flex-direction:column;justify-content:center;
}
#chatView .chatlog:has(.chatwelcome) .chatwelcome{
  width:100%;max-width:780px;margin:0 auto;padding:0 0 4vh;
}
#chatView .chatwelcome p{
  max-width:720px;text-wrap:pretty;margin-bottom:24px;
}
#chatView .cw-config{margin-top:14px}
#chatView .cw-config .btn{
  height:30px;padding:0 14px;border-radius:var(--r-pill);
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);
}
#chatView .cw-config .btn:hover{color:var(--ink);background:var(--surface-2)}
#chatView .ci-row textarea{padding-left:6px}
.chatconv-empty{padding:48px 16px}

/* 3. 人才库顶栏统一控件高度/形状 + 层级置顶 + 「更多筛选」浮层防裁切与防溢出 */
.top{position:relative;z-index:35}
.top .btn,.top .sel,.top .msel > .msbtn{
  height:36px;border-radius:var(--r-s);
}
.top .btn.primary{height:36px;padding:0 18px;border-radius:var(--r-s)}
#morePanel{
  right:0;left:auto;top:calc(100% + 6px);z-index:50;
  width:404px;max-width:calc(100vw - 110px);
  padding:16px 18px 14px;
  gap:10px 12px;
}
#morePanel.on{
  display:grid;
  grid-template-columns:repeat(2,minmax(0,1fr));
  align-items:center;
}
#morePanel .sel,#morePanel .msel,#morePanel .msel > .msbtn{
  width:100%;min-width:0;max-width:none;height:36px;border-radius:var(--r-s);
}
#morePanel .dateRange{
  grid-column:1 / -1;height:36px;gap:8px;
}
#morePanel .dateRange input{
  flex:1;width:auto;min-width:0;height:36px;border-radius:var(--r-s);padding:0 10px;
}
#morePanel .clearRow{
  grid-column:1 / -1;margin-top:4px;padding-top:10px;
}
.pager select{height:28px;padding:0 8px;border-radius:6px}

/* 4. 日程安排：统一工具栏按钮形状 + 7 列月视图自适应填满视口高度 */
.sched-head{padding:2px 0 16px}
.sched-title{margin-bottom:4px}
.sched-tools{gap:6px}
.sched-tools .btn{
  height:32px;padding:0 12px;border-radius:var(--r-s);
  font-size:calc(12.5px * var(--ui-fs, 1));
}
.sched-tools .seg{border-radius:var(--r-s);padding:2px}
.sched-tools .seg button{height:26px;border-radius:6px}
.sched-month{
  display:grid;
  grid-template-columns:repeat(7,minmax(0,1fr));
  grid-template-rows:auto repeat(5,minmax(120px,1fr));
  flex:1 1 auto;min-height:0;
}
.sched-cell{min-height:0}

/* 5. 写邮件：统一表单宽、单行现代富文本工具栏（.bar / .mtool）、拉伸右侧编辑区 */
.mform .hint,.medit .hint{max-width:none;text-wrap:pretty}
.mrow > div{flex:1;min-width:0}
.mrow input[type="date"],#mv_面试时间{
  display:block;flex:1;width:100%!important;max-width:none;min-width:0;height:36px;padding:0 10px;
}
.mrow input,.mrow select,.mrow > div > input,.mrow > div > select{height:36px}
.mtool,.medit .bar,.dlg .editor-bar{
  display:flex!important;align-items:center;gap:2px!important;
  flex-wrap:nowrap!important;overflow-x:auto;
  padding:4px 6px;margin-bottom:8px!important;
  background:var(--surface-2);border:1px solid var(--line-soft);border-radius:10px;
  scrollbar-width:none;
}
.mtool::-webkit-scrollbar,.medit .bar::-webkit-scrollbar,.dlg .editor-bar::-webkit-scrollbar{display:none}
.mtool button,.medit .bar button,.dlg .editor-bar button{
  flex:none;white-space:nowrap;height:28px;min-width:28px;padding:0 8px;
  border:1px solid transparent;border-radius:6px;
  background:transparent;color:var(--ink-2);
  font-size:calc(12px * var(--ui-fs, 1));font-weight:500;box-shadow:none;
}
.mtool button:hover,.medit .bar button:hover,.dlg .editor-bar button:hover{
  background:var(--surface);border-color:var(--line);color:var(--ink);
}
.mtool .btn-primary,.medit .bar .btn-primary,.dlg .editor-bar .btn-primary{
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
  box-shadow:none;font-weight:500;
}
.mtool .btn-primary:hover,.medit .bar .btn-primary:hover,.dlg .editor-bar .btn-primary:hover{
  background:var(--accent-hi);border-color:var(--line-hover);color:var(--accent-ink);
  box-shadow:none;
}
.medit{display:flex;flex-direction:column;min-height:0}
.medit .richeditor,.medit #mBody{flex:1;min-height:320px}

/* 6. 招聘进度：空态居中比例更均衡 */
.rp-empty{
  max-width:560px;margin:16vh auto 0;padding:44px 32px;
  border-radius:16px;border:1px dashed var(--line-2);background:var(--surface);
}
.rp-empty h3{margin-bottom:8px}
.rp-empty p{margin-bottom:20px;color:var(--ink-3)}

/* 7. 岗位管理与归档：清晰分栏线、空态居中、统一工具栏控件形状 */
#jobDetail > .hint:only-child,
#archDetail > .hint:only-child{
  display:flex;align-items:center;justify-content:center;
  min-height:calc(100% - 24px);padding:48px 24px;
  font-size:calc(14px * var(--ui-fs, 1));color:var(--ink-3);
}
#orgView .orgleft .empty{padding:48px 16px}
#archView #archList{border-right:1px solid var(--line);background:var(--surface)}
#archBar{
  gap:8px;padding:8px 20px;border-bottom:1px solid var(--line);background:var(--surface);
}
#archBar .btn{height:34px;border-radius:var(--r-s)}
#archBar select{height:34px;border-radius:var(--r-s);min-width:96px}

/* 8. 设置弹窗：修复业务字典输入框（input.dict-add）压扁、统一直线分隔、优化内联字段宽度 */
.settingsbody{padding:26px 32px 32px}
.dict-row{border-top:1px solid var(--line-soft);padding:14px 0}
input.dict-add,.dictrow .dict-add,.cfgsec .dictrow input.dict-add{
  flex:0 0 36px!important;
  width:100%;height:36px!important;min-height:36px!important;padding:0 12px;
  border:1px solid var(--line);border-radius:var(--r-s);
  background:var(--surface);color:var(--ink);
  font-size:calc(13px * var(--ui-fs, 1));box-sizing:border-box;
}
input.dict-add:focus,.dictrow .dict-add:focus{border-color:var(--accent);box-shadow:var(--ring)}
.cfgsec .btn.sm{height:30px;padding:0 12px;border-radius:var(--r-s)}
.cfgsec .cval input[type="number"].ced{flex:0 0 110px;max-width:110px}
.cfgsec .cval select.ced{flex:0 1 220px;max-width:260px}

/* ============================================================
   28.9 写邮件工作台与面试字典重构样式（Google Workspace / M3）
   ============================================================ */

/* --- 写邮件：双栏卡片化 + 2 列参数网格 + 顶部可点变量条 --- */
#mailView.on{
  grid-template-columns:minmax(420px,460px) minmax(520px,1fr);
  background:var(--ground);
}
.mform{
  padding:18px 20px 28px;
  background:var(--ground);
  border-right:1px solid var(--line);
  overflow-y:auto;
  display:flex;flex-direction:column;gap:12px;
}
.mail-head{margin-bottom:2px}
.mail-head-top{
  display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;
  margin-bottom:4px;
}
.mail-head .dname{font-size:calc(20px * var(--ui-fs, 1));line-height:1.3}
.mail-smtp-ok,.mail-smtp-warn{
  display:inline-flex;align-items:center;gap:8px;
  padding:4px 6px 4px 10px;border-radius:var(--r-pill);
  font-size:calc(12px * var(--ui-fs, 1));
}
.mail-smtp-ok{
  background:var(--ok-soft);border:1px solid var(--ok-line);color:var(--ok-ink);
}
.mail-smtp-ok .dot{width:7px;height:7px;border-radius:50%;background:var(--ok);flex:none}
.mail-smtp-warn{
  background:var(--bad-soft);border:1px solid var(--bad-line);color:var(--bad-ink);
  font-weight:500;
}
.mail-smtp-warn .btn.sm{
  height:24px;padding:0 10px;border-radius:var(--r-pill);
  background:var(--surface);border-color:var(--bad-line);color:var(--bad-ink);font-weight:600;
}
.mail-smtp-warn .btn.sm:hover{background:var(--bad);border-color:var(--bad);color:#ffffff}

.mail-card{
  background:var(--surface);border:1px solid var(--line);border-radius:var(--r);
  padding:14px 16px;box-shadow:var(--shadow-card);
}
.mail-card-h{
  display:flex;align-items:center;justify-content:space-between;gap:8px;
  margin-bottom:10px;padding-bottom:8px;border-bottom:1px solid var(--line-soft);
}
.mail-card-h b{font-size:calc(13.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.mail-link{
  border:0;background:transparent;padding:2px 6px;border-radius:6px;
  color:var(--accent);font-size:calc(12px * var(--ui-fs, 1));font-weight:500;cursor:pointer;
}
.mail-link:hover{background:var(--accent-soft);color:var(--accent-ink)}
.mail-to-list{margin:6px 0 10px;display:flex;flex-wrap:wrap;gap:6px}
.mail-to-list:empty{display:none}
.mvar-grid{
  display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 12px;
}
.mvar-field{display:flex;flex-direction:column;gap:4px;min-width:0}
.mvar-field label{
  font-size:calc(12px * var(--ui-fs, 1));font-weight:500;color:var(--ink-3);
}
.mvar-field input,.mvar-field select{
  width:100%!important;height:34px;padding:0 10px;
  border:1px solid var(--line);border-radius:var(--r-s);
  background:var(--surface);color:var(--ink);font-size:calc(13px * var(--ui-fs, 1));
  box-sizing:border-box;
}
.mvar-field input:focus,.mvar-field select:focus{
  border-color:var(--accent);box-shadow:var(--ring);
}
.mail-card-foot{
  display:flex;align-items:center;gap:8px;flex-wrap:wrap;
  margin-top:12px;padding-top:12px;border-top:1px solid var(--line-soft);
}
.mail-att-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}

.medit{
  padding:18px 24px 16px;
  background:var(--surface);
  display:flex;flex-direction:column;min-height:0;overflow:hidden;
}
.medit-head{
  display:flex;align-items:baseline;justify-content:space-between;gap:12px;
  margin-bottom:12px;padding-bottom:10px;border-bottom:1px solid var(--line-soft);
  flex:none;
}
.medit-head h3{margin:0;font-size:calc(15.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.medit .mrow{flex:none;margin-bottom:10px}
.medit .mrow > label{width:46px;font-weight:500;color:var(--ink-2)}

.mvar-bar{
  flex:none;display:flex;align-items:flex-start;gap:8px;
  padding:8px 10px;margin-bottom:8px;
  background:var(--ground);border:1px solid var(--line-soft);border-radius:10px;
}
.mvar-bar-lbl{
  flex:none;font-size:calc(12px * var(--ui-fs, 1));font-weight:500;color:var(--ink-3);
  line-height:24px;white-space:nowrap;
}
.mvar-bar-list{display:flex;flex-wrap:wrap;gap:5px;min-width:0}
.mvar-chip{
  height:24px;padding:0 8px;border:1px solid var(--line);border-radius:var(--r-pill);
  background:var(--surface);color:var(--ink-2);
  font-family:var(--font-ui);font-size:calc(11.5px * var(--ui-fs, 1));font-weight:500;
  cursor:pointer;transition:background-color .12s var(--ease),border-color .12s var(--ease),color .12s var(--ease);
}
.mvar-chip:hover{
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
}
.medit .richeditor,.medit #mBody{
  flex:1 1 auto;min-height:240px;overflow-y:auto;padding:14px 16px;
}
.medit-actions{
  flex:none;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;
  margin-top:12px;padding-top:12px;border-top:1px solid var(--line-soft);
}
.medit-actions-l,.medit-actions-r{display:flex;align-items:center;gap:8px}
@media (max-width:1180px){
  #mailView.on{grid-template-columns:1fr;overflow-y:auto}
  .mform{border-right:0;border-bottom:1px solid var(--line);overflow:visible}
  .medit{overflow:visible}
}

/* --- 面试字典：2 列卡片网格 + 预设胶囊 + 结构化联系人表 --- */
.dict-sec{background:transparent!important;border:0!important;padding:0!important;box-shadow:none!important}
.dict-sec > h3{
  display:flex;align-items:baseline;flex-wrap:wrap;
  font-size:calc(16px * var(--ui-fs, 1));font-weight:600;
  border-bottom:0;margin:0 0 14px;padding:0;
}
.dict-grid{
  display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;
  margin-bottom:14px;
}
@media (max-width:860px){
  .dict-grid{grid-template-columns:1fr}
}
.dict-card{
  background:var(--surface);border:1px solid var(--line);border-radius:var(--r);
  padding:16px 18px;box-shadow:var(--shadow-card);
  display:flex;flex-direction:column;gap:10px;
}
.dict-card.dict-wide{margin-bottom:14px}
.dict-card-head{
  display:flex;align-items:center;gap:8px;
}
.dict-card-head b{font-size:calc(14px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.dict-cnt{
  padding:1px 8px;border-radius:var(--r-pill);
  background:var(--surface-2);color:var(--ink-3);
  font-size:calc(11.5px * var(--ui-fs, 1));font-weight:500;
}
.dict-empty{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-4)}
.dict-presets{
  display:flex;align-items:center;flex-wrap:wrap;gap:6px;
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);
}
.dict-preset{
  height:24px;padding:0 10px;border:1px dashed var(--accent-line);border-radius:var(--r-pill);
  background:var(--accent-soft);color:var(--accent-ink);
  font-size:calc(12px * var(--ui-fs, 1));font-weight:500;cursor:pointer;
}
.dict-preset:hover{background:var(--accent-hi);border-style:solid}
.dict-add-bar{
  display:flex;align-items:center;gap:8px;margin-top:auto;
}
.dict-add-bar input.dict-add{
  flex:1 1 auto!important;min-width:0;height:36px!important;
}
.dict-add-btn{
  flex:none;height:36px!important;padding:0 14px!important;
  border-radius:var(--r-s)!important;
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
  font-weight:500;
}
.dict-add-btn:hover{background:var(--accent-hi);color:var(--accent-ink)}

.dict-contact-list{
  display:flex;flex-direction:column;border:1px solid var(--line-soft);
  border-radius:10px;overflow:hidden;background:var(--ground);
}
.dict-contact-row{
  display:grid;grid-template-columns:120px minmax(0,1fr) 150px 32px;
  align-items:center;gap:10px;padding:9px 12px;
  background:var(--surface);border-bottom:1px solid var(--line-soft);
  font-size:calc(13px * var(--ui-fs, 1));
}
.dict-contact-row:last-child{border-bottom:0}
.dict-contact-row:hover{background:var(--ground)}
.dc-name{font-weight:600;color:var(--ink)}
.dc-dept{color:var(--ink-2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dc-phone{color:var(--ink-3)}
.dc-del{
  width:26px;height:26px;border:0;border-radius:6px;background:transparent;
  color:var(--ink-3);font-size:16px;line-height:1;cursor:pointer;
}
.dc-del:hover{background:var(--bad-soft);color:var(--bad-ink)}
.dict-contact-form{
  display:grid;grid-template-columns:1fr 0.8fr 1fr auto;gap:8px;align-items:center;
}
.dict-contact-form input{
  height:36px;padding:0 12px;border:1px solid var(--line);border-radius:var(--r-s);
  background:var(--surface);color:var(--ink);font-size:calc(13px * var(--ui-fs, 1));
}
.dict-contact-form .btn{height:36px!important;padding:0 16px!important;white-space:nowrap}
@media (max-width:760px){
  .dict-contact-form{grid-template-columns:1fr 1fr}
}

.dict-meet-bar{display:flex;align-items:center;gap:10px}
.dict-meet-bar input{
  flex:1;min-width:0;height:36px;padding:0 12px;
  border:1px solid var(--line);border-radius:var(--r-s);
  background:var(--surface);color:var(--ink);font-size:calc(13px * var(--ui-fs, 1));
}
.dict-meet-bar .btn{height:36px!important;padding:0 16px!important;flex:none}

/* ============================================================
   28.10 人才库顶栏层级 + 候选人详情页与右侧 AI 检查器深度优化
   ============================================================ */

/* --- 1. 人才库三层顶栏建立清晰视觉层级（白底检索 → 浅灰动作条 → 下划线页签） --- */
.top{height:52px;min-height:52px;background:var(--surface);border-bottom:1px solid var(--line-soft)}
.top2{
  min-height:42px;padding:5px 20px;gap:6px;
  background:var(--ground);border-bottom:1px solid var(--line-soft);
}
.top2 .btn-lg,.top2 .btn{height:30px;padding:0 11px;font-size:calc(12.5px * var(--ui-fs, 1))}
.tabbar{
  min-height:38px;padding:0 20px;
  background:var(--surface);border-bottom:1px solid var(--line);
}
.tabs{gap:4px;align-items:stretch}
.tabs button{
  height:38px;padding:0 12px;border:0;border-bottom:2px solid transparent;border-radius:0;
  background:transparent;color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1));font-weight:500;
}
.tabs button:hover{background:transparent;color:var(--ink)}
.tabs button.on{
  background:transparent;border-color:transparent;border-bottom-color:var(--accent);
  color:var(--accent);font-weight:600;
}

/* 左侧名单底部分页器收紧，释放更多候选人可视高度 */
.pager{
  padding:8px 12px;gap:6px;
  background:var(--ground);border-top:1px solid var(--line);
}
.pager .btn{height:26px;padding:0 9px;border-radius:6px}

/* --- 2. 候选人详情页：Hero 卡片 + 阶段进度条 + 下划线子页签 + 教育/项目卡片 --- */
.cockpit-on{
  grid-template-columns:minmax(0,1fr) 296px;
  gap:24px;
}
.cockpit-on > .cockpit-main > .detail-toolbar{
  padding:10px 0;
  background:var(--glass);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
  border-bottom:1px solid var(--line-soft);
}
.dhead.profile-head{
  margin-top:14px;padding:18px 20px;
  background:var(--surface);border:1px solid var(--line);border-radius:14px;
  box-shadow:var(--shadow-card);
}
.dhead .dhead-act{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.dhead .dhead-act .btn{height:30px;padding:0 11px;font-size:calc(12.5px * var(--ui-fs, 1));border-radius:var(--r-s)}
.dmeta .edv{
  border-radius:var(--r-pill);background:var(--surface-2);border:1px solid var(--line-soft);
  padding:2px 10px;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);
  max-width:100%;min-width:0;overflow:hidden;text-overflow:ellipsis;
  transition:border-color .14s var(--ease),background-color .14s var(--ease);
}
.dmeta .edv:hover{border-color:var(--line-hover);background:var(--surface)}

.hireprog{
  margin-top:14px;padding:12px 16px;
  background:var(--ground);border:1px solid var(--line-soft);border-radius:12px;
}
.cockpit-tabs{
  display:flex;align-items:center;gap:8px;
  margin:16px 0 6px;padding:0;
  border-bottom:1px solid var(--line);
}
.cockpit-tab{
  height:36px;padding:0 12px;border:0;border-bottom:2px solid transparent;border-radius:0;
  background:transparent;color:var(--ink-3);
  font-size:calc(13.5px * var(--ui-fs, 1));font-weight:500;cursor:pointer;
  transition:color .14s var(--ease),border-color .14s var(--ease);
}
.cockpit-tab:hover{color:var(--ink)}
.cockpit-tab.on{color:var(--accent);border-bottom-color:var(--accent);font-weight:600}

.edu-list{
  background:var(--surface);border:1px solid var(--line);border-radius:12px;
  padding:6px 14px;box-shadow:var(--shadow-card);
}
.proj-dir{
  border-left:3px solid var(--accent);border-radius:10px;padding:10px 14px;
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
}
.proj-item{
  background:var(--surface);border:1px solid var(--line);border-radius:12px;
  padding:14px 16px;box-shadow:var(--shadow-card);
  transition:border-color .14s var(--ease),box-shadow .14s var(--ease);
}
.proj-item:hover{border-color:var(--line-hover);box-shadow:var(--shadow-hover)}

/* --- 3. 右侧 AI 检查器：浅灰 tonal 面板 + 独立白底卡片 + 修复风险提示文字裁切 --- */
.cockpit-on > .cockpit-side{
  height:calc(100vh - 134px);max-height:calc(100vh - 134px);
  margin-right:-28px;padding:16px 18px 32px;
  background:var(--ground);border-left:1px solid var(--line);
}
.cockpit-askai{
  height:38px;padding:0 14px;margin-bottom:12px;
  border-radius:10px;background:var(--accent-soft);border:1px solid var(--accent-line);
  color:var(--accent-ink);font-weight:600;box-shadow:var(--shadow-card);
}
.cockpit-askai:hover{background:var(--accent-hi);border-color:var(--line-hover)}
.cockpit-ai,.cockpit-similar{
  background:var(--surface);border:1px solid var(--line);border-radius:12px;
  padding:14px 16px;box-shadow:var(--shadow-card);
}
.cockpit-similar{margin-top:12px;padding-top:14px;border-top:1px solid var(--line)}
.cockpit-side-h{border-bottom:1px solid var(--line-soft);padding-bottom:9px}
.cockpit-next{border-bottom:1px solid var(--line-soft);padding:9px 0}
.cockpit-risk{
  margin-top:12px;padding:10px 12px;
  border:1px solid var(--warn-line);border-radius:10px;
  background:var(--warn-soft);color:var(--warn-ink);
  font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.65;
}
/* 风险提示属于关键决策依据，禁止 -webkit-line-clamp 把最后一行从中间切开 */
.cockpit-ai.has-more:not(.expanded) .cockpit-risk{
  display:block!important;-webkit-line-clamp:unset!important;overflow:visible!important;
}
.cockpit-ai-actions{border-top:1px solid var(--line-soft);margin-top:12px;padding-top:10px}
.cockpit-ai-actions .btn{border-radius:var(--r-s)}
.sim-item{padding:8px 10px;border-radius:8px;margin-bottom:2px}
.sim-item:hover{background:var(--ground);border-color:var(--line-soft)}
.sim-score{
  right:10px;top:8px;padding:1px 7px;border-radius:var(--r-pill);
  background:var(--accent-soft);color:var(--accent-ink);font-weight:600;
}

/* ============================================================
   28.11 智能助手回复消息排版升级（对标 Google Gemini / NINAgentMan）
   - 居中 780px 最佳阅读列宽，与底部输入框完全对齐
   - 去除标题左侧杂乱装饰竖线，建立干净清晰的字重与间距层级
   - 优化表格、代码块、引用块、思考过程与底部操作栏
   ============================================================ */
#chatView .chatlog{
  padding:24px max(24px, calc((100% - 780px) / 2)) 16px;
}
#chatView .chatlog > *,
#chatView .msg,
#chatView .msg.assistant{
  width:100%;max-width:780px;margin-left:auto;margin-right:auto;
}
#chatView .chatinput{
  padding:10px max(24px, calc((100% - 780px) / 2)) 18px;
}
#chatView .ciwrap{max-width:780px;margin:0 auto}

#chatView .chatlog .msg.user{
  width:fit-content;max-width:min(620px, 82%);
  margin-left:auto;margin-right:0;margin-bottom:20px;
  padding:11px 16px;border-radius:18px 18px 6px 18px;
  background:var(--accent-soft);color:var(--ink);
  font-size:calc(15px * var(--ui-fs, 1));line-height:1.65;
}
#chatView .msg.assistant{
  margin-bottom:28px;padding:0;
  color:var(--ink);font-size:calc(15.5px * var(--ui-fs, 1));line-height:1.78;
}
#chatView .msg.assistant p{
  margin:0 0 12px;font-size:calc(15.5px * var(--ui-fs, 1));line-height:1.78;color:var(--ink);
}
#chatView .msg.assistant p:last-child{margin-bottom:0}
#chatView .msg.assistant strong{font-weight:600;color:var(--ink)}

/* 去除标题左侧蓝竖线，采用干净的 Google 编辑排版层级 */
#chatView .msg h1,#chatView .msg h2,#chatView .msg h3,#chatView .msg h4,#chatView .msg .md-sec{
  padding-left:0!important;font-weight:600;color:var(--ink);letter-spacing:-.015em;
}
#chatView .msg h3::before,#chatView .msg h4::before,#chatView .msg .md-sec::before{
  display:none!important;
}
#chatView .msg h2{
  font-size:calc(18px * var(--ui-fs, 1));line-height:1.4;
  margin:24px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line-soft);
}
#chatView .msg h3{
  font-size:calc(16.5px * var(--ui-fs, 1));line-height:1.45;margin:20px 0 8px;
}
#chatView .msg h4,#chatView .msg .md-sec{
  font-size:calc(15.5px * var(--ui-fs, 1));line-height:1.5;margin:16px 0 6px;
}

#chatView .msg ul,#chatView .msg ol{
  margin:6px 0 14px;padding-left:22px;line-height:1.78;
}
#chatView .msg li{
  margin:5px 0;font-size:calc(15.5px * var(--ui-fs, 1));line-height:1.78;
}
#chatView .msg li::marker{color:var(--ink-3);font-weight:500}

#chatView .msg blockquote{
  margin:14px 0;padding:10px 14px;
  border-left:3px solid var(--line-2);border-radius:0 10px 10px 0;
  background:var(--ground);color:var(--ink-2);
  font-size:calc(14.5px * var(--ui-fs, 1));line-height:1.7;
}
#chatView .msg code{
  font-family:"JetBrains Mono","Cascadia Code","SFMono-Regular",Consolas,monospace;
  background:var(--surface-2);border:0;border-radius:5px;
  padding:2px 6px;font-size:.88em;color:var(--ink);
}
#chatView .msg pre{
  margin:14px 0;padding:14px 16px;
  background:var(--ground);border:1px solid var(--line);border-radius:12px;
  font-family:"JetBrains Mono","Cascadia Code","SFMono-Regular",Consolas,monospace;
  font-size:calc(13px * var(--ui-fs, 1));line-height:1.65;overflow:auto;
}
#chatView .msg pre code{background:transparent;padding:0;font-size:inherit}

#chatView .msg .mdtable-wrap{
  margin:14px 0;border:1px solid var(--line);border-radius:12px;
  background:var(--surface);box-shadow:var(--shadow-card);overflow:auto;
}
#chatView .msg .mdtable{font-size:calc(13.5px * var(--ui-fs, 1))}
#chatView .msg .mdtable th{
  background:var(--ground);color:var(--ink-2);font-weight:600;
  padding:9px 12px;border-bottom:1px solid var(--line);
}
#chatView .msg .mdtable td{
  padding:9px 12px;border-bottom:1px solid var(--line-soft);color:var(--ink);
}
#chatView .msg .mdtable tbody tr:nth-child(even){background:transparent}
#chatView .msg .mdtable tbody tr:hover{background:var(--ground)}

#chatView .thinkbox,#chatView .tracebox{
  margin:8px 0 12px;border:1px solid var(--line-soft);border-radius:10px;
  background:var(--ground);padding:4px 10px;
}
#chatView .thinkbox > summary,#chatView .tracebox > summary{
  padding:5px 2px;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);font-weight:500;
}
#chatView .msg .msg-actions{
  margin-top:8px;padding-top:0;border-top:0;gap:4px;opacity:.55;
}
#chatView .msg:hover .msg-actions,#chatView .msg:focus-within .msg-actions{opacity:1}
#chatView .msg-actions .mdt-btn{
  height:26px;padding:0 10px;border:0;border-radius:var(--r-pill);
  background:transparent;color:var(--ink-3);font-size:calc(12px * var(--ui-fs, 1));
}
#chatView .msg-actions .mdt-btn:hover{background:var(--surface-2);color:var(--ink)}

/* 四六级通过状态绿色高亮与徽标 */
.honosec .cetrow{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.honosec .cetrow.cet-pass{
  background:var(--ok-soft);border:1px solid var(--ok-line);border-radius:10px;
}
.honosec .cetrow.cet-pass select{
  color:var(--ok-ink);border-color:var(--ok-line);background:var(--surface);font-weight:600;
}
.cet-badge{
  display:inline-flex;align-items:center;gap:3px;
  padding:2px 9px;margin-left:4px;border-radius:var(--r-pill);
  background:var(--ok);color:#ffffff;
  font-size:calc(11.5px * var(--ui-fs, 1));font-weight:600;line-height:1.4;
}
.cet-badge[hidden]{display:none!important}
:root[data-theme="dark"] .cet-badge{color:#072711}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .cet-badge{color:#072711}
}

/* 任务进度弹窗（Google Material 3 清晰层次） */
.prog-box{display:flex;flex-direction:column;gap:12px;margin-top:4px}
.prog-head{display:flex;align-items:center;justify-content:space-between;gap:12px}
.prog-desc{font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink-2)}
.prog-pct{
  flex:none;padding:2px 9px;border-radius:var(--r-pill);
  background:var(--accent-soft);color:var(--accent-ink);
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;
}
.prog-box .progtrack{height:8px;margin:0;border-radius:var(--r-pill);background:var(--surface-2)}
.prog-status{
  display:flex;align-items:center;justify-content:space-between;gap:12px;
  padding:10px 14px;border:1px solid var(--line-soft);border-radius:10px;
  background:var(--ground);
}
.prog-status .progmeta{min-width:0;color:var(--ink);font-size:calc(13px * var(--ui-fs, 1))}
.prog-count{flex:none;font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2)}
.prog-foot{
  display:flex;align-items:center;justify-content:space-between;gap:12px;
  margin-top:4px;padding-top:12px;border-top:1px solid var(--line-soft);
}
.prog-foot .btn{flex:none;height:34px;padding:0 16px;border-radius:var(--r-s)}

/* 超大附件 / 外链未自动抓取标识与下载提示卡片 */
.cloud-att-pill{
  border:1px solid var(--warn-line);border-radius:var(--r-pill);
  background:var(--warn-soft);color:var(--warn-ink);font-weight:600;
  padding:2px 10px;cursor:pointer;font-size:calc(12px * var(--ui-fs, 1));
}
.cloud-att-pill:hover{background:#fde293;border-color:var(--warn)}
.cloud-att-box{
  width:100%;margin-top:8px;padding:12px 14px;
  border:1px solid var(--warn-line);border-radius:12px;
  background:var(--warn-soft);
  display:flex;flex-direction:column;gap:8px;
}
.cloud-att-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.cloud-att-tag{
  display:inline-flex;align-items:center;gap:4px;
  padding:2px 9px;border-radius:var(--r-pill);
  background:var(--warn);color:#ffffff;
  font-size:calc(11.5px * var(--ui-fs, 1));font-weight:600;
}
.cloud-att-files{display:flex;flex-wrap:wrap;gap:6px}
.cloud-att-file{
  padding:3px 9px;border-radius:6px;
  background:var(--surface);border:1px solid var(--warn-line);
  color:var(--ink);font-size:calc(12.5px * var(--ui-fs, 1));font-weight:500;
}
.cloud-att-acts{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.cloud-att-acts a.btn{text-decoration:none;display:inline-flex;align-items:center}

/* ============================================================
   28.12 今日概览仪表盘与智能助手对话体验精细优化
   ============================================================ */

/* --- 1. 智能助手：用户气泡紧凑化 + 悬浮操作浮出气泡外 + 右侧上下文卡片化 --- */
.chatconv-item{
  border-radius:12px!important;
  padding:9px 30px 9px 12px!important;
  margin-bottom:3px;
}
#chatView .chatlog .msg.user{
  position:relative;
  display:block;width:fit-content;max-width:min(620px, 82%);
  margin-left:auto;margin-right:max(0px, calc((100% - 780px) / 2));
  margin-bottom:28px;
  padding:10px 16px;
  border-radius:18px 18px 6px 18px;
  background:var(--accent-soft);color:var(--ink);
  font-size:calc(15px * var(--ui-fs, 1));line-height:1.6;
}
/* 「编辑重发」浮出蓝色气泡外下方，悬停时才出现，绝不撑高气泡。
   操作栏紧贴气泡底边并保留透明命中区（pointer-events:auto），
   鼠标从气泡移到按钮时不会因为缝隙丢失 :hover 导致按钮消失。 */
#chatView .msg.user .msg-actions{
  position:absolute;right:0;top:100%;
  margin:0;padding:4px 0 0;border:0;
  opacity:0;pointer-events:auto;
  transition:opacity .14s var(--ease);
}
#chatView .msg.user:hover .msg-actions,
#chatView .msg.user:focus-within .msg-actions,
#chatView .msg.user .msg-actions:hover,
#chatView .msg.user .msg-actions:focus-within{
  opacity:1;pointer-events:auto;
}
#chatView .msg.user .msg-actions .mdt-btn{
  height:28px;padding:0 12px;
}
/* 助手消息操作栏默认隐藏，悬停或最后一条时轻柔显示 */
#chatView .msg.assistant .msg-actions{opacity:0;transition:opacity .14s var(--ease)}
#chatView .msg.assistant:last-child .msg-actions{opacity:.6}
#chatView .msg.assistant:hover .msg-actions,
#chatView .msg.assistant:focus-within .msg-actions{opacity:1}

/* 右侧上下文/产出/调用轨迹面板卡片化 */
#chatView .chatside{
  background:var(--ground);border-left:1px solid var(--line);
  padding:14px 16px 24px;
}
#chatView .chatside .sec{
  margin:0 0 12px;padding:14px 16px;
  background:var(--surface);border:1px solid var(--line);border-radius:12px;
  box-shadow:var(--shadow-card);
}
#chatView .chatside .sec > h3{
  margin:0 0 10px;padding:0 0 8px;border-bottom:1px solid var(--line-soft);
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink-3);
}
#chatView .chatfoot{padding:6px 16px 10px;color:var(--ink-4);font-size:calc(11.5px * var(--ui-fs, 1))}

/* --- 2. 今日概览：提案列表轻量化 + 待办行悬停反馈 + 岗位条形图轨道 --- */
.ov-props-list{
  background:var(--ground);border:1px solid var(--line-soft);border-radius:10px;
  padding:4px 12px;max-height:256px;
}
.ov-props .prow{border-bottom:1px solid var(--line-soft);padding:9px 0}
.ov-props .prow:last-child{border-bottom:0}
.ov-props .prow .btn.primary{
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
  box-shadow:none;font-weight:600;
}
.ov-props .prow .btn.primary:hover{background:var(--accent-hi);color:var(--accent-ink)}
.ov-todos .todo{
  border-radius:10px;padding:11px 12px;margin:0;
  border-bottom:1px solid var(--line-soft);
  transition:background-color .14s var(--ease);
}
.ov-todos .todo:last-child{border-bottom:0}
.ov-todos .todo:hover{background:var(--ground)}
.ov-jobs .bar,.ov-jobs .jbar,.ov-jobs .job-bar{
  background:var(--surface-2);border-radius:999px;overflow:hidden;
}

/* 今日概览满宽自适应仪表盘 + 顶部 4 列 KPI 条（对标 NINAgentMan 控制台总览） */
.detail > .ov-dashboard{
  max-width:none!important;width:100%;
  padding-top:16px;
}
.ov-head{margin:0 0 14px!important;padding:0!important}
.ov-kpis{
  display:grid;grid-template-columns:repeat(4,minmax(0,1fr));
  background:var(--surface);border:1px solid var(--line);border-radius:var(--r);
  box-shadow:var(--shadow-card);overflow:hidden;margin-bottom:16px;
}
.ov-kpi{
  padding:16px 20px;border-left:1px solid var(--line-soft);
  display:flex;flex-direction:column;gap:4px;
  transition:background-color .14s var(--ease);
}
.ov-kpi-top{display:flex;align-items:center;justify-content:space-between;gap:8px}
.ov-kpi-go{
  font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-4);font-weight:500;
  transition:color .14s var(--ease),transform .14s var(--ease);
}
.ov-kpi.is-click:hover .ov-kpi-go{color:var(--accent);transform:translateX(2px)}
.ov-kpi.is-click{cursor:pointer}
.ov-kpi.is-click:hover{background:var(--ground)}
.ov-kpi:first-child{border-left:0}
.ov-kpi-k{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);font-weight:500}
.ov-kpi-v{
  font-size:calc(28px * var(--ui-fs, 1));font-weight:700;line-height:1.2;
  letter-spacing:-.02em;color:var(--ink);
}
.ov-kpi-v.c-blue{color:var(--accent)}
.ov-kpi-v.c-ok{color:var(--ok)}
.ov-kpi-v.c-warn{color:var(--warn)}
.ov-kpi-s{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.ov-active-flow{
  margin-top:14px;padding-top:12px;border-top:1px solid var(--line-soft);
}
.ov-af-head{
  display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);font-weight:500;
}
.ov-af-head b{color:var(--ink);font-weight:600}
.ov-af-pills{display:flex;flex-wrap:wrap;gap:6px}
.ov-af-pill{
  display:inline-flex;align-items:center;gap:5px;
  padding:4px 9px;border-radius:8px;cursor:pointer;
  border:1px solid var(--line);background:var(--ground);color:var(--ink-2);
  font-size:calc(11.5px * var(--ui-fs, 1));transition:all .12s var(--ease);
}
.ov-af-pill:hover{border-color:var(--accent-line);background:var(--accent-soft);color:var(--accent-ink)}
.ov-af-pill i{width:7px;height:7px;border-radius:50%;flex:none}
.ov-af-pill b{color:var(--ink);font-weight:600}
.ovjob-pct{font-style:normal;font-weight:400;color:var(--ink-3);font-size:calc(11.5px * var(--ui-fs, 1))}
.ov-dashboard .ovrow{
  margin-top:0;
  display:grid;grid-template-columns:minmax(290px,0.72fr) minmax(520px,1.55fr);
  gap:16px;align-items:start;
}
.ov-todo-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}
.ov-todo-head h3{margin:0;font-size:calc(15px * var(--ui-fs, 1));font-weight:700;color:var(--ink)}
.ov-todo-head #ovTodoCount{font-size:calc(12.5px * var(--ui-fs, 1));font-weight:500;color:var(--ink-3)}
.ov-ftabs{
  display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;
  padding-bottom:10px;border-bottom:1px solid var(--line-soft);
}
.ov-ftab{
  display:inline-flex;align-items:center;gap:6px;
  height:30px;padding:0 11px;border-radius:999px;
  border:1px solid var(--line);background:var(--surface);
  color:var(--ink-2);font-size:calc(12.5px * var(--ui-fs, 1));font-weight:500;
  cursor:pointer;transition:all .14s var(--ease);
}
.ov-ftab:hover{border-color:var(--accent-line);color:var(--ink);background:var(--ground)}
.ov-ftab.on{
  background:var(--accent-soft);border-color:var(--accent-line);
  color:var(--accent-ink);font-weight:600;
}
.ov-ftab em{
  font-style:normal;font-size:calc(11px * var(--ui-fs, 1));font-weight:600;
  min-width:18px;height:18px;line-height:18px;padding:0 5px;border-radius:999px;
  background:var(--ground);color:var(--ink-3);text-align:center;
}
.ov-ftab.on em{background:var(--accent);color:#fff}
.ov-minor-bar{
  display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;
  padding:9px 12px;margin-bottom:12px;border-radius:10px;
  background:var(--ground);border:1px dashed var(--line);
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2);
}
.ov-minor-bar b{color:var(--ink);font-weight:600}
.ov-minor-acts{display:flex;gap:6px;flex:none}
.ov-sec-block{margin-bottom:14px}
.ov-sec-block:last-child{margin-bottom:0}
.ov-sec-h{
  display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;
  margin-bottom:8px;font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2);
}
.ov-sec-h .pacts{display:flex;gap:6px;flex-wrap:wrap}
.ov-tag{
  display:inline-flex;align-items:center;height:20px;padding:0 8px;border-radius:6px;
  font-size:calc(11px * var(--ui-fs, 1));font-weight:600;letter-spacing:.01em;
}
.ov-tag.tag-amber{background:var(--warn-soft);color:var(--warn-ink)}
.ov-tag.tag-blue{background:var(--accent-soft);color:var(--accent-ink)}
.ov-tag.tag-indigo{background:var(--plum-soft);color:var(--plum)}
.ov-tag.tag-green{background:var(--ok-soft);color:var(--ok-ink)}
.ov-tag.tag-muted{background:var(--surface-2);color:var(--ink-3)}
.ov-tcards{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px;align-items:stretch}
.ov-tcards.is-odd > .ov-tcard:first-child{grid-column:1 / -1}
.ov-tcard{
  position:relative;overflow:hidden;
  background:var(--surface);border:1px solid var(--line);
  border-radius:11px;padding:12px 14px 12px 17px;display:flex;flex-direction:column;height:100%;
  --ov-bar:var(--accent);
  transition:border-color .14s var(--ease),box-shadow .14s var(--ease);
}
.ov-tcard::before{
  content:'';position:absolute;left:0;top:0;bottom:0;width:3.5px;
  background:var(--ov-bar);
}
.ov-tcard:hover{border-color:var(--accent-line);box-shadow:var(--shadow-card)}
.ov-tcard.tone-amber{--ov-bar:#d97706}
.ov-tcard.tone-blue{--ov-bar:var(--accent)}
.ov-tcard.tone-indigo{--ov-bar:#6366f1}
.ov-tcard.tone-green{--ov-bar:#16a34a}
.ov-tcard.tone-muted{--ov-bar:var(--line-2)}
.ov-tcard.is-minor{--ov-bar:var(--line-2);background:var(--ground)}
.ov-tcard-top{display:flex;align-items:center;gap:8px;margin-bottom:6px}
.ov-prio-dot{
  font-size:calc(11px * var(--ui-fs, 1));font-weight:600;color:#b45309;
  display:inline-flex;align-items:center;gap:4px;
}
.ov-prio-dot::before{content:'';width:6px;height:6px;border-radius:50%;background:#f59e0b}
.ov-prio-dot.minor{color:var(--ink-3);font-weight:500}
.ov-prio-dot.minor::before{background:#94a3b8}
.ov-cnt-pill{
  font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-3);
  background:var(--ground);padding:1px 7px;border-radius:999px;
}
.ov-dismiss{
  margin-left:auto;border:0;background:transparent;color:var(--ink-4);
  font-size:calc(11.5px * var(--ui-fs, 1));cursor:pointer;padding:2px 6px;border-radius:6px;
}
.ov-dismiss:hover{background:var(--ground);color:var(--ink-2)}
.ov-tcard-title{font-size:calc(14px * var(--ui-fs, 1));font-weight:600;color:var(--ink);line-height:1.4}
.ov-tcard-why{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);margin-top:4px;line-height:1.45}
.ov-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:9px;margin-bottom:10px}
.ov-chip{
  border:1px solid var(--line);background:var(--ground);color:var(--ink);
  font-size:calc(11.5px * var(--ui-fs, 1));padding:2px 9px;border-radius:999px;
  cursor:pointer;transition:all .12s var(--ease);
}
.ov-chip:hover{border-color:var(--accent-line);background:var(--accent-soft);color:var(--accent-ink)}
.ov-chip-more{font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);align-self:center;padding-left:2px}
.ov-tcard-acts{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:auto;padding-top:10px;border-top:1px solid var(--line-soft)}
.ov-pager{
  display:flex;align-items:center;justify-content:center;gap:12px;
  margin-top:10px;padding-top:10px;border-top:1px solid var(--line-soft);
}
.ov-pager-info{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.ov-plist{
  display:flex;flex-direction:column;gap:8px;
  max-height:440px;overflow-y:auto;padding-right:2px;
}
.ov-pitem{
  display:flex;align-items:center;justify-content:space-between;gap:12px;
  padding:10px 12px;border-radius:10px;
  background:var(--surface);border:1px solid var(--line);
  transition:border-color .14s var(--ease),background-color .14s var(--ease);
}
.ov-pitem:hover{border-color:var(--accent-line);background:var(--ground)}
.ov-pitem.is-minor{background:#fafbfc;border-color:var(--line-soft)}
.ov-pitem-main{min-width:0;flex:1}
.ov-pitem-meta{display:flex;align-items:center;gap:6px;margin-bottom:4px}
.ov-pitem .ptext{font-size:calc(13px * var(--ui-fs, 1));line-height:1.48;color:var(--ink)}
.ov-pitem-acts{display:flex;align-items:center;gap:5px;flex:none}
.ov-pitem-acts .btn.sm{height:28px;padding:0 10px;font-size:calc(12px * var(--ui-fs, 1))}
.ov-pmore{padding:8px 4px;text-align:center;font-size:calc(12px * var(--ui-fs, 1))}
.ov-empty{
  text-align:center;padding:34px 16px;border-radius:12px;
  background:var(--ground);border:1px dashed var(--line);
}
.ov-empty-ico{
  width:38px;height:38px;line-height:38px;margin:0 auto 10px;border-radius:50%;
  background:#dcfce7;color:#15803d;font-size:18px;font-weight:700;
}
.ov-empty-t{font-size:calc(14.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink)}
.ov-empty-s{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);margin-top:4px}

/* 写邮件页：全量上下文 AI 发信建议面板 */
.mail-ai-bar{
  margin:0 0 10px;padding:9px 11px;border-radius:10px;
  background:var(--ground);border:1px solid var(--line);
}
.mail-ai-bar-top{display:flex;align-items:center;gap:8px}
.mail-ai-badge{
  flex:none;padding:2px 8px;border-radius:6px;
  background:var(--accent-soft);color:var(--accent-ink);
  font-size:calc(11.5px * var(--ui-fs, 1));font-weight:600;
}
.mail-ai-bar-top input{
  flex:1;min-width:0;height:30px;padding:0 10px;border-radius:7px;
  border:1px solid var(--line);background:var(--surface);color:var(--ink);
  font-size:calc(12.5px * var(--ui-fs, 1));
}
.mail-ai-card{
  margin-top:10px;padding:11px 12px;border-radius:9px;
  background:var(--surface);border:1px solid var(--accent-line);
}
.mail-ai-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px}
.mail-ai-head b{font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink)}
.mail-ai-src{
  margin-left:8px;font-size:calc(11px * var(--ui-fs, 1));font-weight:600;
  padding:1px 6px;border-radius:999px;background:var(--ground);color:var(--ink-3);
}
.mail-ai-ctx{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:6px}
.mail-ai-ctx span{
  font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-2);
  background:var(--ground);padding:2px 7px;border-radius:999px;
}
.mail-ai-reason{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);line-height:1.5;margin-bottom:8px}
.mail-ai-warns{display:flex;flex-direction:column;gap:4px;margin-bottom:8px}
.mail-ai-warn{
  font-size:calc(12px * var(--ui-fs, 1));color:#92400e;
  background:#fffbeb;border:1px solid #fde68a;border-radius:7px;padding:6px 9px;line-height:1.45;
}
.mail-ai-prev{
  background:var(--ground);border:1px solid var(--line-soft);border-radius:8px;
  padding:8px 10px;margin-bottom:8px;
}
.mail-ai-prev-s{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink);margin-bottom:5px}
.mail-ai-prev-b{
  margin:0;white-space:pre-wrap;word-break:break-word;font-family:inherit;
  font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.55;color:var(--ink-2);
  max-height:180px;overflow-y:auto;
}
.mail-ai-acts{display:flex;align-items:center;gap:6px;flex-wrap:wrap}

@media (max-width:1180px){
  .ov-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}
  .ov-kpi:nth-child(3){border-left:0}
  .ov-kpi:nth-child(n+3){border-top:1px solid var(--line-soft)}
  .ov-dashboard .ovrow{grid-template-columns:1fr}
  .ov-pitem{flex-direction:column;align-items:stretch}
  .ov-pitem-acts{justify-content:flex-end}
}

/* ==========================================================================
   29. DUDUskills 极净工作台体系统一层（agent-platform-ui）
   极净白底 (#ffffff) + 浅灰侧栏 (#f9f9fa) + 极细分割线 (#f0f0f2)
   曜石黑 (#18181b) 主结构 + 品牌天蓝 (#93c5fd -> #60a5fa -> #2563eb) 克制强调
   ========================================================================== */

/* 29.1 全站无衬线品牌字体统一 & 极净白底 */
html,body{background:var(--surface);color:var(--ink)}
.sbrand,.sbrand b,.loginbrand,.chathead b,.chatwelcome h2,h1,h2,h3{
  font-family:var(--font-ui);letter-spacing:-.02em;
}
.side{
  background:var(--nav);border-right:1px solid var(--nav-line);
}
.side > button{
  color:var(--ink-3);
}
.side > button:hover{background:var(--nav-hover);color:var(--ink)}
.side > button.on{
  background:var(--nav-active);color:var(--nav-active-ink);font-weight:600;
}
.side > button.on .ico{color:var(--ink)}
.top,.tabbar{background:var(--surface);border-bottom-color:var(--line-soft)}
.top2{background:#fafafa;border-bottom-color:var(--line-soft)}
:root[data-theme="dark"] .top2{background:var(--nav)}

/* 29.2 智能助手左侧会话栏：像素锁定、默认折叠前6条、顶部小图标与三点菜单 */
#chatView .chatconv{
  background:var(--nav);border-right:1px solid var(--nav-line);
  padding:12px 10px;
}
#chatView .chatconv-head{
  height:32px;min-height:32px;padding:0 4px 0 8px;margin-bottom:6px;
  border-bottom:0;display:flex;align-items:center;gap:4px;
}
#chatView .chatconv-head h3{
  margin:0;flex:1;font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;
  color:var(--ink-3);line-height:1;
}
.chatconv-head-act{
  width:22px;height:22px;padding:0;border:0;border-radius:6px;
  background:transparent;color:var(--ink-3);cursor:pointer;
  display:inline-flex;align-items:center;justify-content:center;
  transition:background-color .14s var(--ease),color .14s var(--ease);
}
.chatconv-head-act:hover,.chatconv-head-act.on{
  background:var(--nav-hover);color:var(--ink);
}
.chatconv-head-act svg{width:14px;height:14px;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.chatconv-search-wrap{padding:0 2px 8px}
.chatconv-search-wrap[hidden]{display:none!important}
.chatconv-search{
  width:100%;height:30px;padding:0 10px;border:1px solid var(--line);
  border-radius:8px;background:var(--surface);color:var(--ink);
  font-size:calc(12.5px * var(--ui-fs, 1));outline:none;
}
.chatconv-search:focus{border-color:var(--accent);box-shadow:var(--ring)}

#chatView .chatconv-list{padding:0}
#chatView .chatconv-item{
  position:relative;height:34px;line-height:34px;padding:0;margin-bottom:2px;
  border-radius:8px;display:flex;align-items:center;
  transition:background-color .12s var(--ease);
}
#chatView .chatconv-item:hover{background:var(--nav-hover)}
#chatView .chatconv-item.on{
  background:var(--nav-active);color:var(--nav-active-ink);box-shadow:none;
}
#chatView .chatconv-item .cc-open{
  flex:1;min-width:0;height:34px;line-height:34px;padding:0 30px 0 10px;
  display:flex;align-items:center;gap:6px;text-align:left;
  background:transparent;border:0;color:inherit;cursor:pointer;
}
#chatView .chatconv-item .cc-title{
  flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  font-size:calc(13px * var(--ui-fs, 1));font-weight:450;color:var(--ink);
  line-height:34px;
}
#chatView .chatconv-item.on .cc-title{color:var(--ink);font-weight:600}
#chatView .chatconv-item .cc-meta{
  flex:0 0 auto;font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-4);
  line-height:1;transition:opacity .12s var(--ease);
}
#chatView .chatconv-item:hover .cc-meta,
#chatView .chatconv-item:focus-within .cc-meta,
#chatView .chatconv-item.menu-open .cc-meta{opacity:0}
#chatView .chatconv-item .cc-more{
  position:absolute;right:4px;top:50%;transform:translateY(-50%);
  width:24px;height:24px;border:0;border-radius:6px;padding:0;
  background:transparent;color:var(--ink-3);cursor:pointer;
  display:inline-flex;align-items:center;justify-content:center;
  opacity:0;pointer-events:none;font-size:15px;line-height:1;
  transition:opacity .12s var(--ease),background-color .12s var(--ease),color .12s var(--ease);
}
#chatView .chatconv-item:hover .cc-more,
#chatView .chatconv-item:focus-within .cc-more,
#chatView .chatconv-item.menu-open .cc-more{opacity:1;pointer-events:auto}
#chatView .chatconv-item .cc-more:hover{background:rgba(24,24,27,.08);color:var(--ink)}
#chatView .chatconv-foldbar{padding:4px 0 0;border-top:0}
#chatView .chatconv-fold{
  width:100%;height:28px;line-height:28px;padding:0 10px;border:0;border-radius:8px;
  background:transparent;color:var(--ink-4);font-size:calc(12px * var(--ui-fs, 1));
  display:flex;align-items:center;justify-content:space-between;cursor:pointer;
}
#chatView .chatconv-fold:hover{background:var(--nav-hover);color:var(--ink)}

/* 三点菜单（挂载在 document.body，position:fixed 防 overflow 裁切） */
.cc-float-menu{
  position:fixed;z-index:9999;min-width:136px;padding:4px;
  background:var(--surface);border:1px solid var(--line);border-radius:10px;
  box-shadow:0 4px 16px rgba(9,9,11,.10),0 1px 3px rgba(9,9,11,.05);
  display:flex;flex-direction:column;gap:2px;
}
.cc-float-menu button{
  width:100%;height:32px;padding:0 10px;border:0;border-radius:7px;
  background:transparent;color:var(--ink);font-size:13px;text-align:left;
  display:flex;align-items:center;gap:8px;cursor:pointer;
}
.cc-float-menu button:hover{background:var(--nav-hover)}
.cc-float-menu button.danger{color:var(--bad)}
.cc-float-menu button.danger:hover{background:var(--bad-soft)}

/* 29.3 智能助手主区与右侧栏极净白底 + 细分割线 */
#chatView .chatwrap{background:var(--surface)}
#chatView .chathead{border-bottom:1px solid var(--line-soft);background:var(--surface)}
#chatView .chatside{
  background:var(--nav);border-left:1px solid var(--nav-line);
}
#chatView .chatside .sec{
  background:var(--surface);border:1px solid var(--line-soft);border-radius:12px;
  box-shadow:none;
}
#chatView .msg.user .mb{
  background:#f4f4f5;color:var(--ink);border:1px solid var(--line-soft);
}
:root[data-theme="dark"] #chatView .msg.user .mb{
  background:var(--surface-2);color:var(--ink);border-color:var(--line);
}

/* 29.4 全平台统一发送按钮（34x34 圆形：天蓝 #93c5fd -> #60a5fa -> #3b82f6，空态置灰 disabled） */
#chatView .chatinput{
  position:relative;
}
#chatView .ciwrap{
  background:var(--surface);border:1px solid var(--line);border-radius:20px;
  box-shadow:0 1px 3px rgba(9,9,11,.04);
  transition:border-color .15s var(--ease),box-shadow .15s var(--ease);
}
#chatView .ciwrap:focus-within{
  border-color:#93c5fd;box-shadow:0 0 0 3px rgba(37,99,235,.08);
}
#chatSend{
  width:34px!important;height:34px!important;min-width:34px!important;
  padding:0!important;border-radius:50%!important;border:0!important;
  background:#93c5fd!important;color:#09090b!important;
  box-shadow:none!important;
  display:inline-flex;align-items:center;justify-content:center;
  transition:background-color .14s var(--ease),color .14s var(--ease),transform .1s var(--ease);
}
#chatSend svg{width:17px;height:17px;stroke:currentColor;fill:none;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}
#chatSend:hover:not(:disabled):not(.busy){background:#60a5fa!important;color:#09090b!important}
#chatSend:active:not(:disabled):not(.busy){background:#3b82f6!important;color:#ffffff!important;transform:scale(.96)}
#chatSend:disabled,#chatSend.is-empty{
  background:#e4e4e7!important;color:#a1a1aa!important;
  cursor:not-allowed!important;opacity:1!important;transform:none!important;
}
:root[data-theme="dark"] #chatSend:disabled,
:root[data-theme="dark"] #chatSend.is-empty{
  background:#27272a!important;color:#52525b!important;
}
#chatSend.busy{
  background:#18181b!important;color:#ffffff!important;cursor:pointer!important;
}
#chatSend.busy svg.ci-stop rect{fill:currentColor;stroke:none}
:root[data-theme="dark"] #chatSend.busy{background:#f4f4f5!important;color:#09090b!important}

/* 29.5 对话一键回到底部按钮（36x36 圆形，锚定在输入框正上方 12px 居中） */
.chat-scroll-btn{
  position:absolute;left:50%;bottom:calc(100% + 12px);z-index:20;
  width:36px;height:36px;padding:0;border-radius:50%;
  border:1px solid var(--line);background:var(--surface);color:var(--ink-2);
  box-shadow:0 2px 10px rgba(9,9,11,.08);
  display:inline-flex;align-items:center;justify-content:center;
  cursor:pointer;opacity:0;pointer-events:none;
  transform:translateX(-50%) translateY(6px);
  transition:opacity .18s var(--ease),transform .18s var(--ease),background-color .14s var(--ease),color .14s var(--ease);
}
.chat-scroll-btn.show{
  opacity:1;pointer-events:auto;transform:translateX(-50%) translateY(0);
}
.chat-scroll-btn:hover{
  background:var(--nav-hover);color:var(--ink);border-color:var(--line-2);
}
.chat-scroll-btn svg{width:17px;height:17px;stroke:currentColor;fill:none;stroke-width:1.85;stroke-linecap:round;stroke-linejoin:round}

/* 29.6 智能助手近期对话栏「+」新建图标配色 */
#chatView .chatconv #chatNew{
  width:22px!important;height:22px!important;min-width:22px!important;
  padding:0!important;border:0!important;border-radius:6px!important;box-shadow:none!important;
  background:rgba(37,99,235,.10)!important;color:#2563eb!important;
}
#chatView .chatconv #chatNew:hover{
  background:rgba(37,99,235,.18)!important;color:#1d4ed8!important;
}

/* 29.7 智能助手空白欢迎态垂直居中（标题 + 快捷卡片 + 输入框整体居中，有消息后平滑归底） */
#chatView .chatwrap:has(.chatwelcome){
  overflow-y:auto;
}
#chatView .chatwrap:has(.chatwelcome) .chatlog{
  flex:0 0 auto!important;overflow:visible!important;
  margin-top:auto!important;padding:24px 28px 18px!important;
  display:block!important;
}
#chatView .chatwrap:has(.chatwelcome) .chatwelcome{
  max-width:740px!important;width:100%!important;
  margin:0 auto!important;padding:0!important;text-align:center;
}
#chatView .chatwrap:has(.chatwelcome) .chatwelcome h2{
  text-align:center;font-size:calc(28px * var(--ui-fs, 1));
  font-weight:650;margin:0 0 22px;color:var(--ink);
}
#chatView .chatwrap:has(.chatwelcome) .cw-asks{
  justify-content:center;text-align:left;
}
#chatView .chatwrap:has(.chatwelcome) .cw-brief{text-align:left}
#chatView .chatwrap:has(.chatwelcome) .cw-config{
  display:flex;justify-content:center;margin-top:12px;
}
#chatView .chatwrap:has(.chatwelcome) .chatinput{
  flex:0 0 auto!important;width:100%!important;max-width:780px!important;
  margin:0 auto!important;padding:6px 24px 10px!important;
}
#chatView .chatwrap:has(.chatwelcome) .chatstatus{
  margin-bottom:auto!important;padding-bottom:8vh!important;text-align:center;
}

/* 29.8 顶部「智能助手」旁新建会话图标按钮 */
#chatView .chathead{
  display:flex;align-items:center;justify-content:flex-start!important;gap:8px;
}
.chathead-new{
  display:inline-flex;align-items:center;justify-content:center;
  width:32px;height:32px;padding:0;border:0;border-radius:8px;
  background:transparent;color:var(--ink);cursor:pointer;
  transition:background-color .14s var(--ease),opacity .14s var(--ease);
}
.chathead-new:hover{background:var(--nav-hover);color:var(--ink)}
.chathead-new svg{
  width:19px;height:19px;stroke:currentColor;fill:none;
  stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round;
}

/* 29.9 智能助手「近期对话」：按 Claude Code 的列表密度重做 */
#chatView .chatconv{padding:14px 12px}
#chatView .chatconv-head{
  height:36px;min-height:36px;padding:0 4px 0 8px;margin-bottom:8px;
}
#chatView .chatconv-head h3{
  font-size:calc(14px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2);
  letter-spacing:0;
}
.chatconv-head-act{width:26px;height:26px;border-radius:7px}
.chatconv-head-act svg{width:15px;height:15px}
.chatconv-search{height:34px;font-size:calc(13px * var(--ui-fs, 1))}

#chatView .chatconv-list{padding:0}
#chatView .chatconv-item{
  height:auto;min-height:48px;line-height:normal;margin-bottom:3px;
  border-radius:9px;display:flex;align-items:stretch;
}
#chatView .chatconv-item .cc-open{
  flex:1;min-width:0;height:auto;min-height:48px;line-height:normal;
  padding:7px 34px 7px 11px;display:flex;flex-direction:column;
  align-items:flex-start;justify-content:center;gap:3px;text-align:left;
}
#chatView .chatconv-item .cc-title{
  width:100%;flex:none;font-size:calc(14px * var(--ui-fs, 1));
  font-weight:500;line-height:1.35;color:var(--ink);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
}
#chatView .chatconv-item.on .cc-title{font-weight:600;color:var(--ink)}
#chatView .chatconv-item .cc-meta{
  flex:none;font-size:calc(11.5px * var(--ui-fs, 1));line-height:1.2;
  color:var(--ink-4);opacity:1;
}
#chatView .chatconv-item.on .cc-meta{color:var(--accent-ink);opacity:.85}
#chatView .chatconv-item:hover .cc-meta,
#chatView .chatconv-item:focus-within .cc-meta,
#chatView .chatconv-item.menu-open .cc-meta{opacity:1}
#chatView .chatconv-item .cc-more{
  right:5px;width:26px;height:26px;border-radius:7px;font-size:17px;
}
#chatView .chatconv-empty{
  padding:32px 12px;font-size:calc(13px * var(--ui-fs, 1));line-height:1.8;
}
.chatconv-fold{height:32px;line-height:32px;font-size:calc(12.5px * var(--ui-fs, 1))}

/* ==========================================================================
   30. 人才库顶栏拆分 + 人选侧栏三层降噪 + 智能助手 NINAgentMan 12-11 升级
   ========================================================================== */

/* 30.1 人才库顶部栏：左筛选视图组 + 右组合式搜索胶囊（语义左右拆分） */
.top{
  display:flex;align-items:center;justify-content:space-between;gap:12px;
  height:56px;min-height:56px;padding:0 20px;
}
.top-left{
  display:flex;align-items:center;gap:8px;min-width:0;flex:1 1 auto;flex-wrap:nowrap;
}
.top-left .count{
  margin-left:4px;padding:0 10px;height:28px;border-radius:999px;
  background:var(--surface-2);color:var(--ink-3);
  display:inline-flex;align-items:center;gap:3px;
  font-size:calc(12.5px * var(--ui-fs, 1));white-space:nowrap;
}
.top-left .count .num{color:var(--ink);font-weight:600}
.top-right{
  display:flex;align-items:center;flex:0 0 auto;margin-left:auto;
}
.search-group{
  display:flex;align-items:center;gap:6px;
  width:clamp(260px, 24vw, 350px);height:36px;padding:0 4px 0 12px;
  border:1px solid var(--line);border-radius:999px;
  background:var(--surface-2);
  transition:background-color .15s var(--ease),border-color .15s var(--ease),box-shadow .15s var(--ease);
}
.search-group:hover{background:var(--surface);border-color:var(--line-2)}
.search-group:focus-within{
  background:var(--surface);border-color:var(--accent);
  box-shadow:0 0 0 3px rgba(37,99,235,.10);
}
.search-group .search-ico{
  width:15px;height:15px;flex:none;color:var(--ink-3);
  fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round;
}
.search-group .search{
  flex:1 1 auto;width:auto!important;min-width:0;height:100%!important;
  padding:0 4px!important;border:0!important;border-radius:0!important;
  background:transparent!important;box-shadow:none!important;
  font-size:calc(13px * var(--ui-fs, 1));color:var(--ink);
}
.search-group .search:focus{outline:none;box-shadow:none!important}
.search-group .search-go{
  flex:none;height:28px;padding:0 13px;border:0;border-radius:999px;
  background:var(--ink);color:#ffffff;
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:500;cursor:pointer;
  transition:background-color .14s var(--ease),opacity .14s var(--ease);
}
.search-group .search-go:hover{background:#27272a}
:root[data-theme="dark"] .search-group .search-go{background:#f4f4f5;color:#09090b}
:root[data-theme="dark"] .search-group .search-go:hover{background:#e4e4e7}

/* 30.2 动作栏 (.top2)：单主色克制（仅收取邮箱简历为品牌蓝）+ 左右拆分 */
.top2 .pool-actions-idle{display:flex;align-items:center;gap:8px;width:100%}
.top2 .top2-spacer{flex:1 1 auto;min-width:8px}
.top2 #btnIngestDir,.top2 #btnUpload{
  background:var(--surface);border:1px solid var(--line);color:var(--ink);
  font-weight:500;box-shadow:none;
}
.top2 #btnIngestDir:hover,.top2 #btnUpload:hover{
  background:var(--surface-2);border-color:var(--line-2);color:var(--ink);
}
.top2 .allbox{
  display:inline-flex;align-items:center;gap:6px;height:32px;padding:0 10px;
  border-radius:var(--r-s);color:var(--ink-2);font-size:calc(12.5px * var(--ui-fs, 1));
  white-space:nowrap;cursor:pointer;
}
.top2 .allbox:hover{background:var(--surface-2);color:var(--ink)}

@media (max-width:1180px){
  .top{height:auto;min-height:54px;padding:8px 16px;flex-wrap:wrap;gap:8px}
  .top-left{flex-wrap:wrap}
  .top-right{width:100%;margin-left:0}
  .search-group{width:100%}
}

/* 30.3 人选侧边栏：收紧到约 345–374px，给右侧档案留更多阅读空间 */
.wrap{grid-template-columns:clamp(336px, 24vw, 374px) minmax(0, 1fr)}
@media (max-width:1280px){
  .wrap{grid-template-columns:330px minmax(0, 1fr)}
}
@media (max-width:1100px){
  .wrap{grid-template-columns:1fr}
}
.list{padding:8px 8px 12px}
.row{
  grid-template-columns:3px 16px 34px minmax(0, 1fr) auto;
  gap:10px;padding:11px 12px 11px 2px;
  border-radius:10px;border-bottom:1px solid var(--line-soft);
  align-items:flex-start;
  transition:background-color .13s var(--ease);
}
.row .rowbar{min-height:54px;border-radius:999px;margin-top:2px}
.row .chk{margin-top:9px}
.row .av{
  width:34px;height:34px;border-radius:8px;margin-top:2px;
  font-size:calc(12px * var(--ui-fs, 1));font-weight:600;
}
.row .tier{margin-top:2px}
.rowmain{display:flex;flex-direction:column;gap:4px;min-width:0}

/* 第 1 行：姓名 + 学历·院校（不再与岗位互相挤压） */
.rowtop{display:flex;align-items:baseline;gap:8px;min-width:0;line-height:1.35}
.rowtop .nm{
  flex:none;max-width:46%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  font-size:calc(14.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink);
}
.rowmeta{
  flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  font-size:calc(13.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2);
}

/* 第 2 行：岗位归属 + 可选检索匹配分 */
.rowjob{
  display:flex;align-items:center;gap:6px;min-width:0;line-height:1.3;
}
.rowjob .jchip{
  display:inline-flex;align-items:center;max-width:100%;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  padding:2px 8px;border-radius:6px;
  font-size:calc(11.5px * var(--ui-fs, 1));font-weight:500;
  background:var(--surface-2);color:var(--ink-2);border:1px solid var(--line-soft);
}
.rowjob .jchip.job{
  background:var(--accent-soft);color:var(--accent-ink);border-color:var(--accent-line);
}
.rowjob .jchip.sug{
  background:var(--warn-soft);color:var(--warn);border-color:var(--warn-line);
}
.rowjob .jchip.none{
  background:var(--warn-soft);color:var(--warn);border:1px solid var(--warn-line);
  font-weight:600;
}
.rowjob .rtag-text{
  flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);
}

/* 第 3 行：状态与警示标签（允许换行但紧凑克制，不生硬截断） */
.row .rtags{
  display:flex;align-items:center;flex-wrap:wrap;gap:5px;
  margin-top:1px;white-space:normal;overflow:visible;min-width:0;
}
.row .rtags .stg,.row .rtags .ochip,
.row .rtags .flagbad,.row .rtags .flagwarn,.row .rtags .flagneutral{
  display:inline-flex;align-items:center;height:20px;line-height:1;
  padding:0 7px;margin:0;border-radius:5px;
  font-size:calc(11px * var(--ui-fs, 1));font-weight:500;
}
.row .rtags .flagwarn{
  background:rgba(217,119,6,.09);color:#b45309;border:1px solid rgba(217,119,6,.18);
}
.row .rtags .flagbad{
  background:rgba(220,38,38,.08);color:#b91c1c;border:1px solid rgba(220,38,38,.18);
}
.row .rtags .flagneutral{
  background:var(--surface-2);color:var(--ink-3);border:1px solid var(--line-soft);
}
:root[data-theme="dark"] .rowjob .jchip.sug{background:rgba(96,165,250,.14);color:#93c5fd;border-color:rgba(96,165,250,.24)}
:root[data-theme="dark"] .row .rtags .flagwarn{background:rgba(245,158,11,.14);color:#fbbf24;border-color:rgba(245,158,11,.25)}
:root[data-theme="dark"] .row .rtags .flagbad{background:rgba(239,68,68,.15);color:#f87171;border-color:rgba(239,68,68,.26)}

/* 30.4 智能助手页：对齐 NINAgentMan 12-11 策略（欢迎态居中隐右栏 + 丝滑入场 + 顶栏开关） */
:root{
  --font-ui:-apple-system,BlinkMacSystemFont,"Inter","PingFang SC","Hiragino Sans GB","Segoe UI","Microsoft YaHei","Noto Sans SC",sans-serif;
}
#chatView.on.welcome-mode:not(.side-force-on){
  grid-template-columns:240px minmax(0, 1fr)!important;
}
#chatView.on.welcome-mode:not(.side-force-on) .chatside{
  display:none!important;
}
#chatView.on.side-force-on{
  grid-template-columns:240px minmax(0, 1fr) 300px!important;
}
#chatView.on.side-force-on .chatside{
  display:block!important;
}
@media (max-width:1280px){
  #chatSideToggle{display:inline-flex!important}
  #chatView.on:not(.side-off):not(.welcome-mode),
  #chatView.on.side-force-on{
    grid-template-columns:220px minmax(0, 1fr) 280px!important;
  }
  #chatView.on:not(.side-off):not(.welcome-mode) .chatside,
  #chatView.on.side-force-on .chatside{
    display:block!important;
  }
}
@media (max-width:1080px){
  #chatView.on.welcome-mode:not(.side-force-on),
  #chatView.on:not(.side-force-on){
    grid-template-columns:220px minmax(0, 1fr)!important;
  }
}
@media (max-width:900px){
  #chatSideToggle{display:none!important}
  #chatView.on.welcome-mode:not(.side-force-on),
  #chatView.on.side-force-on{
    grid-template-columns:1fr!important;
  }
  #chatView.on .chatside{display:none!important}
}

#chatView .chathead{
  display:flex;align-items:center;justify-content:space-between!important;gap:10px;
  height:52px;min-height:52px;padding:0 20px;
}
.chathead-l{display:inline-flex;align-items:center;gap:6px}
.chathead-l b{
  font-family:var(--font-ui);font-size:calc(15px * var(--ui-fs, 1));
  font-weight:600;letter-spacing:-.02em;color:var(--ink);
}
.chathead-side{
  display:inline-flex;align-items:center;gap:6px;height:30px;padding:0 10px;
  border:1px solid var(--line-soft);border-radius:8px;
  background:transparent;color:var(--ink-3);
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:500;cursor:pointer;
  transition:background-color .14s var(--ease),color .14s var(--ease),border-color .14s var(--ease);
}
.chathead-side svg{
  width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:1.8;
  stroke-linecap:round;stroke-linejoin:round;
}
.chathead-side:hover{background:var(--nav-hover);color:var(--ink);border-color:var(--line)}
.chathead-side.is-open{background:var(--surface-2);color:var(--ink);border-color:var(--line)}

/* 欢迎舞台：NINAgentMan 丝滑 blur-fade 标题 + 轻量胶囊快捷提问 */
#chatView .chatwrap:has(.chatwelcome) .chatwelcome{
  max-width:760px!important;width:100%!important;
}
#chatView .chatwrap:has(.chatwelcome) .cw-hero{
  font-family:var(--font-ui);
  font-size:clamp(30px, 3vw, 38px)!important;font-weight:600!important;
  line-height:1.28;letter-spacing:.015em;color:var(--ink);
  margin:0 auto 26px!important;text-align:center;
}
.kimi-ch{
  display:inline-block;opacity:0;transform:translateY(6px);filter:blur(4px);
  will-change:transform,opacity,filter;
  transition:opacity .52s cubic-bezier(.22,1,.36,1),
             transform .52s cubic-bezier(.22,1,.36,1),
             filter .52s cubic-bezier(.22,1,.36,1);
}
.kimi-ch.in{opacity:1;transform:translateY(0);filter:blur(0)}
@media (prefers-reduced-motion:reduce){
  .kimi-ch{opacity:1!important;transform:none!important;filter:none!important;transition:none!important}
}

#chatView .chatwrap:has(.chatwelcome) .cw-asks{
  display:flex!important;flex-wrap:wrap!important;justify-content:center!important;
  gap:9px!important;max-width:740px;margin:0 auto;
}
#chatView .chatwrap:has(.chatwelcome) .cw-card{
  flex:0 1 auto;width:auto!important;max-width:100%;
  padding:9px 15px!important;border-radius:999px!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;
  box-shadow:none!important;text-align:left;
  transition:background-color .15s var(--ease),border-color .15s var(--ease),color .15s var(--ease);
}
#chatView .chatwrap:has(.chatwelcome) .cw-card:hover{
  background:var(--surface-2)!important;border-color:var(--line-2)!important;
}
#chatView .chatwrap:has(.chatwelcome) .cw-card .cw-q{
  font-size:calc(13px * var(--ui-fs, 1))!important;font-weight:450;
  color:var(--ink-2);line-height:1.4;
}
#chatView .chatwrap:has(.chatwelcome) .cw-card:hover .cw-q{color:var(--ink)}
#chatView .chatwrap:has(.chatwelcome) .cw-brief{
  max-width:680px;margin:18px auto 0;text-align:left;
}
#chatView .chatwrap:has(.chatwelcome) .cw-brief .cw-brief-card{
  display:flex;flex-direction:column;gap:2px;width:100%!important;
  border-radius:12px!important;padding:10px 14px!important;margin-top:6px;
}
.cw-cfg-link{
  border:0;background:transparent;padding:4px 8px;border-radius:6px;
  color:var(--ink-4);font-size:calc(12px * var(--ui-fs, 1));cursor:pointer;
  transition:color .14s var(--ease),background-color .14s var(--ease);
}
.cw-cfg-link:hover{color:var(--ink-2);background:var(--surface-2)}

/* 34. 顶部搜索主位化 + 列表两行紧凑布局 */
#topBar{display:flex;align-items:center;gap:10px}
#topBar .top-right{order:-1;margin-left:0;margin-right:4px;flex:0 0 auto}
#topBar .top-left{flex:1 1 auto;min-width:0}
#topBar .search-group{
  width:clamp(320px,30vw,460px);height:38px;padding:0 4px 0 13px;
  background:var(--surface);border:1px solid var(--line-2);
  box-shadow:0 1px 2px rgba(24,24,27,.04);
}
#topBar .search-group:hover{border-color:var(--ink-4);background:var(--surface)}
#topBar .search-group:focus-within{
  border-color:var(--accent);box-shadow:0 0 0 3px rgba(37,99,235,.12);
}
#topBar .search-group .search-ico{width:16px;height:16px}
#topBar .search-group .search{font-size:calc(13.5px * var(--ui-fs, 1))}
#topBar .search-group .search-go{height:30px;padding:0 15px;font-size:calc(13px * var(--ui-fs, 1))}

.rowmain{gap:5px}
.rowjob{flex-wrap:wrap;gap:4px 6px;line-height:1.3;align-items:center}
.rowjob .jchip{max-width:58%;flex:0 1 auto;font-size:calc(12px * var(--ui-fs, 1));padding:2px 8px}
.rowjob .stg,
.rowjob .ochip,
.rowjob .flagbad,
.rowjob .flagwarn,
.rowjob .flagneutral{
  flex:none;margin:0;font-size:calc(12.5px * var(--ui-fs, 1));
  line-height:1.25;padding:2px 7px;
}
.rowjob .rtag-text{font-size:calc(12px * var(--ui-fs, 1))}
@media (max-width:1100px){
  #topBar .top-right{order:0;width:100%;margin:0}
  #topBar .search-group{width:100%}
}

/* 35. 复核按钮：未复核橙黄提醒，已复核置灰 */
.btn.review-pending{
  background:var(--warn-soft);border-color:var(--warn-line);color:var(--warn);
  font-weight:600;
}
.btn.review-pending:hover{
  background:#fef3c7;border-color:#fcd34d;color:var(--warn-ink);
}
.btn.reviewed{
  background:var(--surface-2);border-color:var(--line);color:var(--ink-3);
  font-weight:500;
}
.btn.reviewed:hover{
  background:var(--surface-2);border-color:var(--line-2);color:var(--ink-2);
}

/* 36. 欢迎区快捷提问：提高可见度，贴合招聘业务 */
#chatView .chatwrap:has(.chatwelcome) .cw-card{
  background:var(--surface)!important;
  border:1px solid var(--line-2)!important;
  box-shadow:0 1px 2px rgba(24,24,27,.05);
  padding:10px 17px!important;
}
#chatView .chatwrap:has(.chatwelcome) .cw-card .cw-q{
  font-size:calc(14px * var(--ui-fs, 1))!important;
  font-weight:500;color:var(--ink);
}
#chatView .chatwrap:has(.chatwelcome) .cw-card:hover{
  background:var(--accent-soft)!important;
  border-color:var(--accent-line)!important;
  box-shadow:0 2px 8px rgba(37,99,235,.12);
}
#chatView .chatwrap:has(.chatwelcome) .cw-card:hover .cw-q{color:var(--accent-ink)}
#chatView .chatwrap:has(.chatwelcome) .cw-cfg-link{
  color:var(--ink-2);font-size:calc(12.5px * var(--ui-fs, 1));
  background:var(--surface);border:1px solid var(--line);
  padding:5px 11px;border-radius:999px;
}
#chatView .chatwrap:has(.chatwelcome) .cw-cfg-link:hover{
  color:var(--ink);background:var(--surface-2);border-color:var(--line-2);
}

/* 37. 新建会话图标移到左侧栏「+」位置 */
#chatView .chatconv #chatNew{
  width:26px!important;height:26px!important;min-width:26px!important;border-radius:7px!important;
}
#chatView .chatconv #chatNew svg{width:16px;height:16px}
#chatView .chathead-l{display:flex;align-items:center}

/* 38. 欢迎态：Gemini 式居中圆角输入框，位于快捷提问与今日建议之间 */
#chatView .cw-input-slot{width:100%;margin:18px auto 0}
#chatView .chatinput.chatinput-welcome{
  position:static!important;width:100%!important;max-width:740px!important;
  margin:0 auto!important;padding:0!important;background:transparent!important;border:0!important;
}
#chatView .chatinput-welcome .ciwrap{
  padding:10px 12px;border-radius:30px;
  border:1px solid rgba(24,24,27,.10);
  background:var(--surface);
  box-shadow:0 2px 12px rgba(24,24,27,.08),0 1px 3px rgba(24,24,27,.04);
}
#chatView .chatinput-welcome .ciwrap:hover{border-color:rgba(24,24,27,.18)}
#chatView .chatinput-welcome .ciwrap:focus-within{
  border-color:#93c5fd;box-shadow:0 0 0 4px rgba(37,99,235,.10),0 2px 12px rgba(24,24,27,.06);
}
#chatView .chatinput-welcome .ci-row{align-items:center;min-height:40px;gap:8px}
#chatView .chatinput-welcome .ci-row textarea{
  min-height:28px;max-height:calc(6 * 1.6em);padding:4px 2px;
  font-size:calc(15.5px * var(--ui-fs, 1));line-height:1.5;
}
#chatView .chatinput-welcome .chatadd-inline{
  width:36px;height:36px;min-width:36px;min-height:36px;margin:0;border-radius:50%;
  font-size:calc(24px * var(--ui-fs, 1));
}
#chatView .chatinput-welcome .ci-row #chatSend{
  width:38px;height:38px;min-width:38px;min-height:38px;margin:0;border-radius:50%;
}
#chatView .chatinput-welcome .chat-scroll-btn{display:none!important}
#chatView .chatwrap:has(.chatwelcome) .cw-brief{
  margin-top:24px!important;
}
:root[data-theme="dark"] #chatView .chatinput-welcome .ciwrap{
  border-color:rgba(255,255,255,.12);
  box-shadow:0 2px 12px rgba(0,0,0,.35);
}

/* 39. 聊天区淡灰背景区分，欢迎输入框纯白无轮廓 */
#chatView .chatwrap{background:#f7f7f8!important}
#chatView .chatlog{background:transparent!important}
#chatView .chatinput{background:transparent!important}
#chatView .chatinput-welcome .ciwrap{
  border:0!important;background:var(--surface)!important;
  box-shadow:0 2px 12px rgba(24,24,27,.10),0 1px 3px rgba(24,24,27,.05);
}
#chatView .chatinput-welcome .ciwrap:hover{border:0!important}
#chatView .chatinput-welcome .ciwrap:focus-within{
  border:0!important;
  box-shadow:0 2px 16px rgba(37,99,235,.18),0 1px 3px rgba(24,24,27,.05);
}
:root[data-theme="dark"] #chatView .chatwrap{background:#111113!important}

/* 40. 欢迎态输入框单行化（Gemini 同款水平胶囊） */
#chatView .chatinput-welcome .ci-row{align-items:center;min-height:38px;gap:8px}
#chatView .chatinput-welcome .ci-row textarea{
  height:36px!important;min-height:36px!important;max-height:36px!important;
  padding:6px 2px!important;line-height:24px!important;overflow-y:hidden;
}

/* 41. 输入框加号改为矢量图标，修复 hover 圆形与字符错位 */
#chatView .chatadd-inline{
  display:flex!important;align-items:center!important;justify-content:center!important;
  font-size:0!important;line-height:0!important;
}
#chatView .chatadd-inline svg{
  width:18px;height:18px;display:block;flex:none;
  fill:none;stroke:currentColor;stroke-width:1.9;
  stroke-linecap:round;stroke-linejoin:round;
}

/* 42. 近期对话头部搜索/新建图标放大 */
#chatView .chatconv-head-act{
  width:30px!important;height:30px!important;min-width:30px!important;border-radius:8px!important;
}
#chatView .chatconv-head-act svg{width:18px!important;height:18px!important}
#chatView .chatconv #chatNew{
  width:30px!important;height:30px!important;min-width:30px!important;border-radius:8px!important;
}
#chatView .chatconv #chatNew svg{width:19px!important;height:19px!important}

/* 43. 顶部搜索框后：独立「清空筛选」按钮 */
#topBar #btnClearFilters{
  flex:none;height:38px!important;min-height:38px;padding:0 14px!important;
  border-radius:10px!important;font-size:calc(13px * var(--ui-fs, 1))!important;
  color:var(--bad)!important;background:var(--bad-soft)!important;
  border:1px solid var(--bad-line)!important;font-weight:600;
}
#topBar #btnClearFilters:hover{
  background:var(--bad)!important;color:#fff!important;border-color:var(--bad)!important;
}
@media (max-width:1100px){
  #topBar #btnClearFilters{height:36px!important;min-height:36px}
}

/* 44. 顶部两行工具栏统一规格：36px 高 / 10px 圆角 / 统一间距 */
#topBar{gap:8px;padding:0 16px}
#topBar .top-right{gap:8px;margin-right:0}
#topBar .top-left{gap:8px}
#topBar .btn,
#topBar .sel,
#topBar .msbtn,
#topBar #btnClearFilters{
  height:36px!important;min-height:36px!important;padding:0 14px!important;
  border-radius:10px!important;font-size:calc(13.5px * var(--ui-fs, 1))!important;
  font-weight:500!important;line-height:1!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;
  color:var(--ink-2)!important;box-shadow:none!important;
}
#topBar .btn:hover,
#topBar .sel:hover,
#topBar .msbtn:hover{
  background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important;
}
#topBar #btnClearFilters{
  color:var(--bad)!important;border-color:var(--line)!important;
}
#topBar #btnClearFilters:hover{
  background:var(--bad-soft)!important;border-color:var(--bad-line)!important;color:var(--bad)!important;
}
#topBar .search-group{
  width:clamp(320px,28vw,420px);height:36px;padding:0 4px 0 12px;
  border-radius:10px;border:1px solid var(--line);background:var(--surface);
  box-shadow:none;
}
#topBar .search-group:focus-within{border-color:var(--accent);box-shadow:0 0 0 3px rgba(37,99,235,.10)}
#topBar .search-group .search{font-size:calc(13.5px * var(--ui-fs, 1))}
#topBar .search-group .search-go{
  height:28px;padding:0 14px;border-radius:7px;background:var(--accent)!important;color:#fff!important;
  font-size:calc(13px * var(--ui-fs, 1));font-weight:500;
}
#topBar .search-group .search-go:hover{background:var(--accent-hover)!important}

#poolActions{padding:8px 16px;gap:8px}
#poolActions .pool-actions-idle{gap:8px}
#poolActions .btn{
  height:36px!important;min-height:36px!important;padding:0 14px!important;
  border-radius:10px!important;font-size:calc(13.5px * var(--ui-fs, 1))!important;
  font-weight:500!important;line-height:1!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;
  color:var(--ink-2)!important;box-shadow:none!important;
}
#poolActions .btn:hover{background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important}
#poolActions #btnIngestMail{
  background:var(--accent)!important;border-color:var(--accent)!important;color:#fff!important;font-weight:600!important;
}
#poolActions #btnIngestMail:hover{background:var(--accent-hover)!important;border-color:var(--accent-hover)!important;color:#fff!important}
#poolActions .btn.btn-green{
  background:var(--surface)!important;border-color:var(--line)!important;color:var(--ink-2)!important;
}
#poolActions .btn.btn-green:hover{background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important}
#poolActions .vdiv{height:20px;margin:0 4px}
#poolActions .allbox{height:36px;display:inline-flex;align-items:center;gap:6px;padding:0 4px;font-size:calc(13px * var(--ui-fs, 1))}

/* 45. 检查器顺序：相似候选人在上，AI 判断在下，避免互相挤压 */
.cockpit-similar{margin-top:0!important;padding-top:0!important;border-top:0!important}
.cockpit-ai-block{margin-top:18px;padding-top:14px;border-top:1px solid var(--line)}

/* 46. 详情页 NINAgentMan 风格收敛：中性灰白 + 单一品牌蓝 */
/* 对比固定标签 */
.detail .pinned-tabs{
  margin:0;padding:10px 0 8px;background:var(--surface);
  border-bottom:1px solid var(--line);gap:8px;
}
.pinned-tab{
  border:1px solid transparent!important;border-radius:8px!important;
  background:transparent!important;color:var(--ink-3)!important;
  padding:6px 10px!important;font-size:calc(12.5px * var(--ui-fs, 1));
}
.pinned-tab:hover{background:var(--surface-2)!important;color:var(--ink)!important}
.pinned-tab.on{
  background:var(--surface-2)!important;color:var(--ink)!important;
  border-color:var(--line)!important;font-weight:600!important;
}
.pinned-tab.on .pt-name{color:var(--ink)!important}
.pinned-tab-actions .btn.danger,
button[onclick*="closeCompareAll"]{
  height:28px!important;padding:0 9px!important;border-radius:7px!important;
  background:transparent!important;border:1px solid transparent!important;
  color:var(--ink-3)!important;font-size:calc(12px * var(--ui-fs, 1))!important;
  box-shadow:none!important;
}
.pinned-tab-actions .btn.danger:hover,
button[onclick*="closeCompareAll"]:hover{
  background:var(--bad-soft)!important;color:var(--bad)!important;border-color:var(--bad-line)!important;
}

/* 详情操作条 */
.detail-toolbar,
.cockpit-on > .cockpit-main > .detail-toolbar{
  padding:10px 0!important;background:var(--surface)!important;
  backdrop-filter:none!important;border-bottom:1px solid var(--line)!important;
}
.detail-toolbar .dact{gap:8px!important;justify-content:flex-end}
.detail-toolbar .btn,
.detail-toolbar .stagesel{
  height:34px!important;min-height:34px!important;padding:0 12px!important;
  border-radius:8px!important;font-size:calc(12.5px * var(--ui-fs, 1))!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;
  color:var(--ink-2)!important;box-shadow:none!important;
}
.detail-toolbar .btn:hover,
.detail-toolbar .stagesel:hover{background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important}
.detail-toolbar .btn.primary:not(:disabled){
  background:var(--accent)!important;border-color:var(--accent)!important;color:#fff!important;font-weight:600!important;
}
.detail-toolbar .btn.primary:not(:disabled):hover{background:var(--accent-hover)!important;border-color:var(--accent-hover)!important}
.detail-toolbar .btn.primary:disabled{background:var(--surface-2)!important;border-color:var(--line)!important;color:var(--ink-4)!important}
.detail-toolbar .btn.danger{background:var(--surface)!important;color:var(--ink-3)!important;border-color:var(--line)!important}
.detail-toolbar .btn.danger:hover{background:var(--bad-soft)!important;color:var(--bad)!important;border-color:var(--bad-line)!important}

/* 档案头部卡 */
.dhead.profile-head{
  margin-top:12px!important;padding:16px 18px!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;
  border-radius:12px!important;box-shadow:none!important;
}
.detail .av-lg{background:var(--surface-2)!important;color:var(--ink-2)!important}
.dhead .dhead-act{gap:6px!important}
.dhead .dhead-act .btn{
  height:30px!important;padding:0 10px!important;border-radius:7px!important;
  font-size:calc(12px * var(--ui-fs, 1))!important;font-weight:500!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;color:var(--ink-2)!important;
}
.dhead .dhead-act .btn:hover{background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important}
.dhead .dhead-act .btn.primary{
  background:var(--accent-soft)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important;font-weight:600!important;
}
.dhead .dhead-act .btn.btn-green{
  background:var(--surface)!important;border-color:var(--line)!important;color:var(--ok-ink)!important;font-weight:600!important;
}
.dhead .dhead-act .btn.btn-green:hover{
  background:var(--ok-soft)!important;border-color:var(--ok-line)!important;color:var(--ok-ink)!important;
}
.dhead .dhead-act .btn.review-pending{
  background:var(--warn-soft)!important;border-color:var(--warn-line)!important;color:var(--warn)!important;font-weight:600!important;
}
.dhead .dhead-act .btn.reviewed{
  background:var(--surface-2)!important;border-color:var(--line)!important;color:var(--ink-3)!important;
}

/* 右侧检查器 */
.cockpit-on > .cockpit-side{
  background:var(--surface)!important;border-left:1px solid var(--line)!important;
  padding:14px 14px 28px!important;
}
.cockpit-askai{
  background:var(--accent-soft)!important;border:1px solid var(--accent-line)!important;
  color:var(--accent-ink)!important;font-weight:600!important;box-shadow:none!important;
}
.cockpit-askai:hover{background:var(--accent-hi)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important}
.cockpit-ai,.cockpit-similar{
  background:var(--surface)!important;border:1px solid var(--line)!important;
  border-radius:10px!important;box-shadow:none!important;padding:12px 14px!important;
}
.cockpit-risk{
  background:var(--surface-2)!important;border:1px solid var(--line)!important;
  border-left:3px solid var(--warn)!important;border-radius:8px!important;color:var(--ink-2)!important;
}
.cockpit-risk b{color:var(--warn-ink)!important}
.sim-score{background:var(--surface-2)!important;color:var(--ink-3)!important;font-weight:500!important}
.cockpit-ai-actions .btn{
  height:30px!important;padding:0 10px!important;border-radius:7px!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;color:var(--ink-2)!important;
}
.cockpit-ai-actions .btn:hover{background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important}

/* 47. 对比模式标签栏与操作条同列对齐 */
.pinned-profile{padding-top:10px!important}
.cockpit-main > .pinned-tabs{
  margin:0 0 8px!important;padding:6px 0!important;
  background:var(--surface)!important;border-bottom:1px solid var(--line)!important;
  min-height:40px;align-items:center!important;
}
.cockpit-main > .pinned-tabs .pinned-tab-list{flex:1;min-width:0;gap:4px}
.cockpit-main > .pinned-tabs .pinned-tab{
  padding:6px 9px!important;border-radius:8px!important;
  border:1px solid transparent!important;background:transparent!important;
}
.cockpit-main > .pinned-tabs .pinned-tab.on{
  background:var(--surface-2)!important;border-color:var(--line)!important;
}
.cockpit-main > .pinned-tabs .pinned-tab-actions{margin-left:auto;gap:6px}
.cockpit-main > .pinned-tabs + .detail-toolbar{padding-top:8px!important}

/* 48. 对比标签：姓名全黑、选中浅灰底、全部关闭保持淡红 */
.cockpit-main > .pinned-tabs .pinned-tab,
.cockpit-main > .pinned-tabs .pinned-tab .pt-name{
  color:var(--ink)!important;font-weight:500!important;
}
.cockpit-main > .pinned-tabs .pinned-tab:hover{background:var(--surface-2)!important;color:var(--ink)!important}
.cockpit-main > .pinned-tabs .pinned-tab.on{
  background:var(--surface-2)!important;border-color:var(--line)!important;
  color:var(--ink)!important;font-weight:600!important;
}
.cockpit-main > .pinned-tabs .pinned-tab.on .pt-name{color:var(--ink)!important}
.cockpit-main > .pinned-tabs .pinned-tab-actions .btn.danger,
.cockpit-main > .pinned-tabs button[onclick*="closeCompareAll"]{
  background:var(--bad-soft)!important;color:var(--bad)!important;
  border:1px solid var(--bad-line)!important;
}
.cockpit-main > .pinned-tabs .pinned-tab-actions .btn.danger:hover,
.cockpit-main > .pinned-tabs button[onclick*="closeCompareAll"]:hover{
  background:var(--bad-soft)!important;color:var(--bad-ink)!important;border-color:var(--bad)!important;
}

/* 49. 布局优化：Tab 收进左栏、动作并入档案头部、三栏分层、紧凑分页 */
/* 49.1 左栏顶部 Tab */
.listwrap > .tabbar{
  flex:none;min-height:40px!important;padding:0 10px!important;
  background:var(--surface)!important;border-bottom:1px solid var(--line)!important;
  overflow-x:auto!important;overflow-y:hidden!important;scrollbar-width:none;
}
.listwrap > .tabbar::-webkit-scrollbar{display:none}
.listwrap > .tabbar .tabs{
  height:40px;width:100%;min-width:0;flex-wrap:nowrap;gap:4px!important;align-items:stretch;
  justify-content:space-between;
}
.listwrap > .tabbar .tabs button{
  flex:0 0 auto;height:40px!important;padding:0 6px!important;border:0!important;
  border-bottom:2px solid transparent!important;border-radius:0!important;
  background:transparent!important;color:var(--ink-3)!important;
  font-size:calc(12px * var(--ui-fs, 1))!important;font-weight:500!important;
  white-space:nowrap;
}
.listwrap > .tabbar .tabs button:hover{color:var(--ink)!important;background:transparent!important}
.listwrap > .tabbar .tabs button.on{
  color:var(--accent)!important;border-bottom-color:var(--accent)!important;
  background:transparent!important;font-weight:600!important;
}

/* 49.2 档案头部：动作收进卡片内，取消独立工具栏行 */
.dhead.profile-head{
  margin-top:8px!important;padding:14px 16px!important;border-radius:12px!important;
}
.dhead .namerow{display:flex;align-items:center;gap:8px;flex-wrap:nowrap;min-width:0}
.dhead .dhead-act{
  margin-left:auto;display:flex;align-items:center;justify-content:flex-end;
  gap:6px;flex-wrap:wrap;max-width:100%;
}
.dhead .dhead-flow{margin-left:auto;flex-wrap:nowrap;flex:none}
.dhead .dmeta.dmeta2{
  display:flex;align-items:center;justify-content:space-between;
  gap:8px 12px;flex-wrap:wrap;margin-top:8px!important;
}
.dhead .dmeta2-tags{display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0}
.dhead .dhead-quick{margin-left:auto;flex:none}
.dhead .dhead-quick .dact{flex-wrap:wrap;justify-content:flex-end}
@media (max-width:1180px){
  .dhead .namerow{flex-wrap:wrap}
  .dhead .dhead-flow{flex-wrap:wrap}
}
.dhead-act .dact{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:0;width:auto}
.dhead-act .hact-sep{width:1px;height:22px;background:var(--line);flex:none;margin:0 2px}
.dhead .dhead-act .btn,
.dhead .dhead-act .stagesel{
  height:30px!important;min-height:30px!important;padding:0 10px!important;
  border-radius:8px!important;font-size:calc(12px * var(--ui-fs, 1))!important;
  font-weight:500!important;line-height:1!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;
  color:var(--ink-2)!important;box-shadow:none!important;
}
.dhead .dhead-act .btn:hover,
.dhead .dhead-act .stagesel:hover{
  background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important;
}
.dhead .dhead-act #btnSaveAll:not(:disabled){
  background:var(--accent)!important;border-color:var(--accent)!important;
  color:#fff!important;font-weight:600!important;
}
.dhead .dhead-act #btnSaveAll:disabled{
  background:var(--surface-2)!important;border-color:var(--line)!important;color:var(--ink-4)!important;
}
.dhead .dhead-act .btn.primary:not(#btnSaveAll){
  background:var(--accent)!important;border-color:var(--accent)!important;color:#fff!important;font-weight:600!important;
}
.dhead .dhead-act .btn.danger{color:var(--ink-3)!important}
.dhead .dhead-act .btn.danger:hover{
  background:var(--bad-soft)!important;color:var(--bad)!important;border-color:var(--bad-line)!important;
}
.dhead .dhead-act .stagesel{min-width:94px;max-width:132px}
body.readonly #btnSaveAll,
body.readonly .dhead-act .btn.danger,
body.readonly .dhead-act .btn.primary{display:none!important}

/* 49.4 详情间距收紧 */
.profile-layout{margin-top:10px!important;gap:0 22px!important}
.profile-layout > .hireprog{margin:8px 0 14px!important;padding:0 2px!important}
.hireprog .hp-label{margin-top:6px!important}
.cockpit-tab{height:40px!important}
.sec{margin-top:20px!important}

/* 49.5 顶部栏更紧凑、清空筛选按需出现 */
#topBar{padding:8px 16px!important;min-height:52px!important}
#poolActions{padding:6px 16px!important;min-height:48px!important}
#topBar #btnClearFilters[hidden]{display:none!important}

/* 49.6 左栏分页单行化 */
#pager.pager{
  padding:7px 10px!important;gap:4px 5px!important;flex-wrap:nowrap!important;
  overflow:hidden;white-space:nowrap;background:var(--surface)!important;
  border-top:1px solid var(--line-soft)!important;
  font-size:calc(11.5px * var(--ui-fs, 1))!important;
}
#pager .pginfo{
  flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;
  color:var(--ink-3)!important;font-size:calc(11.5px * var(--ui-fs, 1))!important;
}
#pager .btn{
  flex:none;height:26px!important;padding:0 8px!important;border-radius:6px!important;
  font-size:calc(11.5px * var(--ui-fs, 1))!important;
}
#pager .pgarr{width:26px!important;padding:0!important;font-size:15px!important;line-height:1!important}
#pager .pgsel{flex:none}
#pager .pgjump{
  flex:none;width:34px!important;height:26px!important;padding:0!important;
  text-align:center;font-size:calc(11.5px * var(--ui-fs, 1))!important;border-radius:6px!important;
}
#pager .pgwrap{
  flex:none;margin-left:auto;display:inline-flex;align-items:center;gap:2px;
  color:var(--ink-3);font-size:calc(11.5px * var(--ui-fs, 1));white-space:nowrap;
}
#pager .pgwrap .sel{
  height:26px!important;padding:0 4px!important;max-width:56px;
  font-size:calc(11.5px * var(--ui-fs, 1))!important;border-radius:6px!important;
}
#pager .pgbreak,#pager .pgjumpwrap{display:none!important}

/* 49.7 列表阶段标签降噪：普通阶段用文字，异常/结论仍用彩色标签 */
.row .rowjob .stg{
  background:transparent!important;border:0!important;padding:2px 0!important;
  color:var(--ink-3)!important;font-weight:500!important;
  font-size:calc(12px * var(--ui-fs, 1))!important;
}
.row.on .rowjob .stg{color:var(--ink-2)!important}

/* 50. 右侧检查器：重新分析 / 面试提纲移到 AI 判断上方，改为双色操作按钮 */
.cockpit-act-row{
  display:grid;grid-template-columns:1fr 1fr;gap:8px;
  margin:0 0 12px;padding-bottom:12px;border-bottom:1px solid var(--line-soft);
}
.cockpit-act-btn{
  height:34px;border-radius:9px;display:inline-flex;align-items:center;
  justify-content:center;gap:6px;border:1px solid transparent;cursor:pointer;
  font:inherit;font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;line-height:1;
  transition:background-color .14s var(--ease),border-color .14s var(--ease),color .14s var(--ease);
}
.cockpit-act-btn svg{width:14px;height:14px;flex:none}
.cockpit-act-btn.act-reanalyze{
  background:var(--accent-soft)!important;border-color:var(--accent-line)!important;
  color:var(--accent-ink)!important;
}
.cockpit-act-btn.act-reanalyze:hover{
  background:var(--accent-hi)!important;border-color:var(--accent)!important;
  color:var(--accent-ink)!important;
}
.cockpit-act-btn.act-outline{
  background:var(--ok-soft)!important;border-color:var(--ok-line)!important;
  color:var(--ok)!important;
}
.cockpit-act-btn.act-outline:hover{
  background:var(--ok-hi)!important;border-color:var(--ok)!important;color:var(--ok)!important;
}
.cockpit-act-btn:focus-visible{outline:2px solid var(--accent);outline-offset:2px}

/* 51. 投递来源条：去掉整条绿色，只保留标题与「在线打开」按钮为蓝色 */
.srcbar{
  background:var(--surface-2)!important;border:1px solid var(--line)!important;
  border-radius:10px!important;color:var(--ink-2)!important;
}
.srcbar > .srck{color:var(--accent-ink)!important;font-weight:600!important}
.srcbar > .srck .subcount{
  color:var(--ink-2)!important;background:var(--surface)!important;
  border:1px solid var(--line-soft)!important;
}
.srcbar > .srck .subcount.dup{
  color:var(--warn)!important;background:var(--warn-soft)!important;
  border-color:var(--warn-line)!important;
}
.srcbar .srcsub{color:var(--accent-ink)!important;font-weight:600!important}
.srcbar .srcmeta{color:var(--ink-3)!important}
.srcbar .srcfile .srcwhen{color:var(--ink-3)!important}
.srcbar .srcfile .srcnow{color:var(--ink-2)!important;font-weight:600!important}
.srcbar .srcfile .srcdup{
  color:var(--ink-3)!important;background:var(--surface)!important;
  border:1px solid var(--line-soft)!important;
}
.srcbar .srcfile .fn{color:var(--ink-2)!important}
.srcbar .srcfile{border-left-color:var(--line)!important}
.srcbar > .srcfiles{border-left-color:var(--line)!important;border-top-color:var(--line)!important}
.srcbar .btn{
  background:var(--surface)!important;border:1px solid var(--line)!important;
  color:var(--ink-2)!important;font-weight:500!important;border-radius:7px!important;
}
.srcbar .btn:hover{
  background:var(--surface-2)!important;border-color:var(--line-2)!important;
  color:var(--ink)!important;
}
.srcbar .btn[onclick*=",1)"]{
  background:var(--accent-soft)!important;border-color:var(--accent-line)!important;
  color:var(--accent-ink)!important;font-weight:600!important;
}
.srcbar .btn[onclick*=",1)"]:hover{
  background:var(--accent)!important;border-color:var(--accent)!important;color:#fff!important;
}

/* 52. 面试提纲弹窗：加宽、内容区独立滚动，底部支持一键复制 / 带入 AI 对话 / 关闭 */
.dlg.outline-dlg-modal{
  width:min(780px,calc(100% - 48px))!important;
  max-height:calc(100vh - 56px);display:flex;flex-direction:column;
}
.dlg.outline-dlg-modal #edDlgBody{overflow:hidden}
.outline-dlg{
  max-height:60vh;overflow-y:auto;padding-right:4px;
  white-space:normal;text-align:left;
}
.outline-dlg .ivqwrap{margin-top:0}
.outline-actions .btn{min-width:92px}

/* 53. 相似候选人面板：整体放大一号，提升可读性 */
.cockpit-similar .cockpit-side-h h2{font-size:calc(14.5px * var(--ui-fs, 1))!important}
.cockpit-similar .cockpit-side-h .hint{font-size:calc(11.5px * var(--ui-fs, 1))!important}
.sim-list{gap:2px!important}
.sim-item{padding:9px 10px!important}
.sim-name{
  font-size:calc(14.5px * var(--ui-fs, 1))!important;
  max-width:calc(100% - 54px)!important;
}
.sim-meta{font-size:calc(12.5px * var(--ui-fs, 1))!important;line-height:1.5!important}
.sim-why{
  font-size:calc(12px * var(--ui-fs, 1))!important;line-height:1.5!important;
  white-space:normal!important;overflow:visible!important;text-overflow:clip!important;
}
.sim-score{
  font-size:calc(11.5px * var(--ui-fs, 1))!important;
  padding:2px 7px!important;border-radius:999px!important;
}
.sim-empty,.sim-tray-t{font-size:calc(12.5px * var(--ui-fs, 1))!important}
.sim-pin{font-size:calc(12px * var(--ui-fs, 1))!important}

/* 54. 档案头部身份信息行放大一号 */
.dhead .dmeta{
  font-size:calc(15.5px * var(--ui-fs, 1))!important;gap:8px 12px!important;
}
.dhead .dmeta .chipl{
  font-size:calc(15px * var(--ui-fs, 1))!important;padding:4px 11px!important;
}
.dhead .dmeta .edv{
  font-size:calc(15.5px * var(--ui-fs, 1))!important;
  padding:5px 13px!important;min-height:34px!important;height:34px!important;
  line-height:1.2!important;
}
.dhead .dmeta.dmeta2 .chipl{font-size:calc(14px * var(--ui-fs, 1))!important}

/* 55. 右侧 AI 副驾 */
@media (min-width:1400px){
  .cockpit-on{grid-template-columns:minmax(0,1fr) 320px!important;gap:22px!important}
}
.cockpit-side-in{display:flex;flex-direction:column;gap:12px;min-width:0}
.copilot-head{
  display:flex;align-items:flex-start;justify-content:space-between;gap:8px;
  padding:2px 2px 10px;border-bottom:1px solid var(--line);
}
.copilot-head-main{min-width:0}
.copilot-title{font-size:calc(15px * var(--ui-fs, 1));font-weight:700;color:var(--ink);line-height:1.3}
.copilot-sub{
  margin-top:3px;font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);
  line-height:1.45;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
}
.copilot-iconbtn{
  width:30px;height:30px;flex:none;display:inline-flex;align-items:center;justify-content:center;
  border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--ink-2);
  cursor:pointer;padding:0;
}
.copilot-iconbtn:hover{background:var(--surface-2);color:var(--accent-ink);border-color:var(--accent-line)}
.copilot-iconbtn svg{width:15px;height:15px}
.copilot-acts{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.copilot-act{
  height:36px;border-radius:9px;border:1px solid transparent;cursor:pointer;
  display:inline-flex;align-items:center;justify-content:center;gap:6px;
  font:inherit;font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;line-height:1;
  transition:background-color .14s var(--ease),border-color .14s var(--ease),color .14s var(--ease);
}
.copilot-act svg{width:14px;height:14px;flex:none}
.copilot-act.act-summary{background:var(--accent-soft)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important}
.copilot-act.act-summary:hover{background:var(--accent-hi)!important;border-color:var(--accent)!important}
.copilot-act.act-next{background:var(--warn-soft)!important;border-color:var(--warn-line)!important;color:var(--warn)!important}
.copilot-act.act-next:hover{background:#fef3c7!important;border-color:var(--warn)!important}
.copilot-act.act-outline{background:var(--ok-soft)!important;border-color:var(--ok-line)!important;color:var(--ok)!important}
.copilot-act.act-outline:hover{background:var(--ok-hi)!important;border-color:var(--ok)!important}
.copilot-act.act-mail{background:var(--surface)!important;border-color:var(--line)!important;color:var(--ink-2)!important}
.copilot-act.act-mail:hover{background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important}
.copilot-result{
  background:var(--surface);border:1px solid var(--line);border-radius:10px;
  padding:10px 12px;min-width:0;
}
.copilot-result[hidden]{display:none!important}
.copilot-result-head{
  display:flex;align-items:center;justify-content:space-between;gap:8px;
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2);
  margin-bottom:6px;
}
.copilot-x{
  width:22px;height:22px;border:0;background:transparent;border-radius:6px;
  color:var(--ink-3);cursor:pointer;font-size:16px;line-height:1;
}
.copilot-x:hover{background:var(--surface-2);color:var(--ink)}
.copilot-answer{
  font-size:calc(13px * var(--ui-fs, 1));line-height:1.65;color:var(--ink-2);
  max-height:300px;overflow-y:auto;word-break:break-word;
}
.copilot-answer p{margin:0 0 8px}
.copilot-answer p:last-child{margin-bottom:0}
.copilot-answer ul,.copilot-answer ol{margin:4px 0 8px;padding-left:18px}
.copilot-answer h1,.copilot-answer h2,.copilot-answer h3,.copilot-answer h4{
  font-size:calc(13.5px * var(--ui-fs, 1));margin:8px 0 4px;color:var(--ink);
}
.copilot-evidence{margin-top:8px}
.copilot-ev{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.copilot-ev summary{cursor:pointer;color:var(--ink-3);user-select:none}
.copilot-ev-item{
  margin-top:6px;padding:6px 8px;background:var(--surface-2);border-radius:7px;
  line-height:1.5;display:flex;flex-direction:column;gap:2px;
}
.copilot-ev-item b{font-weight:600;color:var(--ink-2);font-size:calc(11.5px * var(--ui-fs, 1))}
.copilot-result-actions{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px;padding-top:8px;border-top:1px solid var(--line-soft)}
.copilot-result-actions .btn{height:28px!important;padding:0 10px!important;font-size:calc(12px * var(--ui-fs, 1))!important;border-radius:7px!important}
.copilot-ask{display:flex;align-items:center;gap:6px}
.copilot-ask input{
  flex:1;min-width:0;height:34px;padding:0 10px;border:1px solid var(--line);
  border-radius:9px;background:var(--surface);font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink);
}
.copilot-ask input:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.copilot-send{
  width:34px;height:34px;flex:none;display:inline-flex;align-items:center;justify-content:center;
  border:0;border-radius:9px;background:var(--accent);color:#fff;cursor:pointer;padding:0;
}
.copilot-send:hover{background:var(--accent-hover)}
.copilot-send svg{width:15px;height:15px}
.cockpit-similar{margin-top:2px!important;padding-top:12px!important;border-top:1px solid var(--line)!important}
.sim-head{gap:8px}
.sim-fold-btn{
  border:0;background:transparent;color:var(--ink-3);font:inherit;font-size:calc(11.5px * var(--ui-fs, 1));
  cursor:pointer;padding:2px 4px;border-radius:5px;
}
.sim-fold-btn:hover{background:var(--surface-2);color:var(--ink)}
.sim-hint{font-size:calc(11.5px * var(--ui-fs, 1))!important;margin:2px 0 4px}
.cockpit-similar.collapsed .sim-body,
.cockpit-similar.collapsed .sim-hint{display:none}

/* 56. 招聘进度页布局优化 */
#recruitView.on{background:var(--ground)}
#recruitView.on > *{max-width:1480px;margin-left:auto;margin-right:auto}
.rh-v.neutral{color:var(--ink)!important}
.rh-v.blue{color:var(--accent-ink)!important}
.rh-v.green{color:var(--ok)!important}
.rh-v.amber{color:var(--warn)!important}
.rh-v.red{color:var(--bad)!important}
.rh-dot,.rh-dot.doctor,.rh-dot.master,.rh-dot.bachelor,.rh-dot.college{background:#94a3b8!important}
.rh-dstat-line{
  display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;
  margin-top:4px;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);
}
.rh-dstat-line b{font-size:calc(15px * var(--ui-fs, 1));color:var(--ink);font-variant-numeric:tabular-nums}
.rh-dstat-line .gap.pos b{color:var(--warn)}
.rh-dstat-line .gap.zero b{color:var(--ok)}
.rh-dstat-line .gap.neg b{color:var(--bad)}
.recruit-hero{padding-top:16px!important;padding-bottom:16px!important}
.rh-ring{width:168px!important;height:168px!important}
.rh-ring svg{width:168px!important;height:168px!important}
.rh-kpis{padding-bottom:10px!important}
.rh-degrees{padding-top:10px!important}
.rp-tabs{margin-top:0!important}
.rp-table th.plan,.rp-table th.calc,.rp-table th.sign{
  background:var(--surface-2)!important;color:var(--ink-2)!important;
}
.rp-table td.zero,.rp-table td.rate-none,.rp-table td.rate-zero{color:var(--ink-4)!important}
.rp-table tr.has-sign td{background:#f8fcfa!important}
.rp-table td.signee-cell{max-width:360px;white-space:normal}
.rp-table tfoot td{
  position:sticky;bottom:0;z-index:2;background:var(--surface-2);
  border-top:1px solid var(--line-2);font-weight:600;padding:9px 8px;
}
.rp-table tfoot .sticky-seq{text-align:center}
.rp-wrap{max-height:calc(100vh - 360px)}

/* 57. Agent 导出内容预览 */
.dlprev-card{
  margin-top:10px;background:var(--surface);border:1px solid var(--line);
  border-radius:10px;padding:10px 12px;max-width:100%;
}
.dlprev-head{
  display:flex;align-items:baseline;justify-content:space-between;gap:8px;
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);margin-bottom:6px;
}
.dlprev-head b{color:var(--ink);font-weight:600}
.dlprev-wrap{
  overflow:auto;max-height:260px;border:1px solid var(--line-soft);
  border-radius:8px;background:var(--surface);
}
.dlprev-table{
  border-collapse:separate;border-spacing:0;width:100%;min-width:520px;
  font-size:calc(12px * var(--ui-fs, 1));
}
.dlprev-table th{
  position:sticky;top:0;z-index:1;background:var(--surface-2);color:var(--ink-2);
  font-weight:600;text-align:left;padding:7px 9px;white-space:nowrap;
  border-bottom:1px solid var(--line);
}
.dlprev-table td{
  padding:6px 9px;border-bottom:1px solid var(--line-soft);color:var(--ink-2);
  white-space:nowrap;max-width:240px;overflow:hidden;text-overflow:ellipsis;
}
.dlprev-table tr:last-child td{border-bottom:0}
.dlprev-table tbody tr:hover td{background:var(--surface-2)}
.dlprev-actions{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.dlprev-actions .btn{height:28px!important;padding:0 10px!important;font-size:calc(12px * var(--ui-fs, 1))!important;border-radius:7px!important}
.dlprev-sub{
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);
  margin-bottom:8px;
}
.dlprev-dlg .dlprev-wrap{max-height:54vh}
.dlprev-dlg .dlprev-table{min-width:680px}


/* 58. 智能助手页面底色仿 DeepSeek：主区纯白、会话侧栏极浅灰、输入框白底细边轻阴影 */
#chatView.on{background:var(--surface)!important}
#chatView .chatwrap{background:#ffffff!important;--accent:#2563eb;--accent-ink:#1d4ed8;--accent-soft:rgba(37,99,235,.08);--accent-line:rgba(37,99,235,.22);--accent-hi:rgba(37,99,235,.14)}
#chatView .chatlog{background:#ffffff!important}
#chatView .chatinput{background:#ffffff!important}
#chatView .chatconv{background:#f9fafb!important;border-right:1px solid #ececf0!important}
#chatView .chatconv-head h3{color:#111827}
#chatView .chatconv-item{border-radius:10px!important}
#chatView .chatconv-item:hover{background:#f0f1f4!important}
#chatView .chatconv-item.on{background:#ffffff!important;color:#111827!important;
  box-shadow:0 1px 2px rgba(15,23,42,.06),0 0 0 1px rgba(15,23,42,.06)!important}
#chatView .chatconv-item.on .cc-title{color:#111827!important}
#chatView .chatconv-foldbar{background:#f9fafb!important}
#chatView .chatside{background:#ffffff!important;border-left:1px solid #ececf0!important}
#chatView .chatwrap .ciwrap,
#chatView .chatinput-welcome .ciwrap,
#chatView .chatinput .ciwrap{
  background:#ffffff!important;border:1px solid #e2e5ea!important;
  box-shadow:0 2px 10px rgba(15,23,42,.05),0 1px 2px rgba(15,23,42,.03)!important;
}
#chatView .chatwrap .ciwrap:hover,
#chatView .chatinput-welcome .ciwrap:hover,
#chatView .chatinput .ciwrap:hover{border:1px solid #cfd5df!important}
#chatView .chatwrap .ciwrap:focus-within,
#chatView .chatinput-welcome .ciwrap:focus-within,
#chatView .chatinput .ciwrap:focus-within{
  border:1px solid #93b4fb!important;
  box-shadow:0 0 0 4px rgba(37,99,235,.09),0 2px 10px rgba(15,23,42,.05)!important;
}
#chatView .cw-card{background:#ffffff!important;border-color:#e7e8ec!important;
  box-shadow:0 1px 2px rgba(15,23,42,.03)!important}
#chatView .cw-card:hover{background:#fafbfc!important;border-color:#cfd8e8!important}
#chatView .cw-brief-card{background:#ffffff!important;border-color:#e7e8ec!important}
#chatView .msg.assistant{background:#ffffff!important}
:root[data-theme="dark"] #chatView .chatwrap,
:root[data-theme="dark"] #chatView .chatlog,
:root[data-theme="dark"] #chatView .chatinput{background:#111113!important}
:root[data-theme="dark"] #chatView .chatconv,
:root[data-theme="dark"] #chatView .chatconv-foldbar{background:#17171a!important;border-right-color:#2a2b30!important}
:root[data-theme="dark"] #chatView .chatside{background:#111113!important;border-left-color:#2a2b30!important}
:root[data-theme="dark"] #chatView .chatconv-item:hover{background:#202126!important}
:root[data-theme="dark"] #chatView .chatconv-item.on{background:#23242a!important;color:#f4f4f5!important;
  box-shadow:0 0 0 1px #34363d!important}
:root[data-theme="dark"] #chatView .chatconv-item.on .cc-title{color:#f4f4f5!important}
:root[data-theme="dark"] #chatView .chatwrap .ciwrap,
:root[data-theme="dark"] #chatView .chatinput-welcome .ciwrap,
:root[data-theme="dark"] #chatView .chatinput .ciwrap{
  background:#18181b!important;border-color:#303238!important;
  box-shadow:0 2px 12px rgba(0,0,0,.35)!important;
}
:root[data-theme="dark"] #chatView .cw-card,
:root[data-theme="dark"] #chatView .cw-brief-card,
:root[data-theme="dark"] #chatView .msg.assistant{background:#18181b!important;border-color:#2e3036!important}

/* 59. 自然语言搜索条件 Chip */
.nlchips{
  display:flex;align-items:center;flex-wrap:wrap;gap:6px;
  padding:6px 18px 8px;margin:0;background:var(--surface);
  border-bottom:1px solid var(--line-soft);
  font-size:calc(12.5px * var(--ui-fs, 1));
}
.nlchips[hidden]{display:none!important}
.nlchips .nlchips-lead{color:var(--ink-3);font-size:calc(12px * var(--ui-fs, 1));margin-right:2px}
.nlchips .nlchips-load{color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1))}
.nlchip{
  display:inline-flex;align-items:center;gap:4px;
  padding:3px 4px 3px 10px;border-radius:999px;
  background:var(--accent-soft);border:1px solid var(--accent-line);
  color:var(--accent-ink);font-weight:500;line-height:1.35;
}
.nlchip button{
  width:18px;height:18px;padding:0;border:0;border-radius:50%;
  background:transparent;color:var(--accent-ink);cursor:pointer;
  font-size:calc(14px * var(--ui-fs, 1));line-height:1;
  display:inline-flex;align-items:center;justify-content:center;
}
.nlchip button:hover{background:rgba(37,99,235,.16);color:var(--bad)}
.nlchips .nlchips-clear{
  margin-left:4px;padding:4px 9px;border-radius:999px;cursor:pointer;
  border:1px solid var(--line);background:var(--surface);
  color:var(--ink-2);font:inherit;font-size:calc(12px * var(--ui-fs, 1));
}
.nlchips .nlchips-clear:hover{border-color:var(--line-2);color:var(--ink);background:var(--surface-2)}

/* 60. 副驾快捷动作：重新分析（主色实心，更醒目） */
.copilot-act.act-reanalyze{
  background:var(--accent)!important;border-color:var(--accent)!important;color:#ffffff!important;
  box-shadow:0 2px 8px rgba(37,99,235,.26);
}
.copilot-act.act-reanalyze:hover{background:var(--accent-hover)!important;border-color:var(--accent-hover)!important;color:#ffffff!important}
.copilot-act.act-reanalyze svg{stroke-width:2}



/* 61. 点击 AI 副驾/开始对话时自动折叠左侧候选人名单，把空间让给右侧副驾 */
@media (min-width:1101px){
  .wrap{position:relative;transition:grid-template-columns .22s cubic-bezier(.2,.7,.2,1)}
  .listwrap{transition:opacity .16s ease}
  body.copilot-expand .wrap{grid-template-columns:0 minmax(0,1fr)!important}
  body.copilot-expand .listwrap{
    width:0!important;min-width:0!important;overflow:hidden!important;
    opacity:0;visibility:hidden;pointer-events:none;
    border-right:0!important;padding:0!important;
  }
  body.copilot-expand #btnListToggle{display:inline-flex!important;position:absolute!important;right:16px;top:10px;z-index:36}
}



/* 62. Material 3 风格副驾快捷按钮：统一浅底细边，仅主操作使用实心主色 */
.copilot-acts{gap:8px!important}
.copilot-act{
  height:36px!important;border-radius:999px!important;padding:0 12px!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;
  color:var(--ink-2)!important;font-weight:500!important;
  box-shadow:none!important;
  transition:background-color .16s var(--ease),border-color .16s var(--ease),color .16s var(--ease),transform .12s var(--ease)!important;
}
.copilot-act svg{width:15px!important;height:15px!important;opacity:.72;stroke-width:1.8!important}
.copilot-act:hover{
  background:var(--surface-2)!important;border-color:var(--line-2)!important;
  color:var(--ink)!important;
}
.copilot-act:active{transform:scale(.98)}
.copilot-act:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.copilot-act.act-summary,.copilot-act.act-next,.copilot-act.act-outline{
  background:var(--surface)!important;border-color:var(--line)!important;color:var(--ink-2)!important;
}
.copilot-act.act-summary:hover,.copilot-act.act-next:hover,.copilot-act.act-outline:hover{
  background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important;
}
.copilot-act.act-reanalyze{
  background:var(--accent)!important;border-color:var(--accent)!important;color:#fff!important;
  box-shadow:none!important;
}
.copilot-act.act-reanalyze svg{opacity:1;stroke-width:2!important}
.copilot-act.act-reanalyze:hover{
  background:var(--accent-hover)!important;border-color:var(--accent-hover)!important;color:#fff!important;
}
:root[data-theme="dark"] .copilot-act{background:var(--surface)!important;border-color:var(--line)!important}
:root[data-theme="dark"] .copilot-act:hover{background:var(--surface-2)!important}
:root[data-theme="dark"] .copilot-act.act-reanalyze{background:var(--accent)!important;border-color:var(--accent)!important;color:#0b1220!important}



/* 61.1 折叠候选人列表后，同时加宽右侧 AI 副驾（320px → 约 480px） */
@media (min-width:1101px){
  .cockpit-on{transition:grid-template-columns .22s cubic-bezier(.2,.7,.2,1)}
  body.copilot-expand .cockpit-on{
    grid-template-columns:minmax(0,1fr) clamp(420px, 40vw, 580px)!important;
    gap:24px!important;
  }
  body.copilot-expand .copilot-act{height:38px!important;font-size:calc(13px * var(--ui-fs, 1))!important}
  body.copilot-expand .copilot-answer{font-size:calc(14px * var(--ui-fs, 1));line-height:1.7}
}



/* 63. AI 结论来源标识 / 反馈按钮 / Agent 记忆管理 */
.copilot-head-right{display:inline-flex;align-items:center;gap:6px;flex:none}
.copilot-source{
  display:inline-flex;align-items:center;height:20px;padding:0 8px;border-radius:999px;
  font-size:calc(11px * var(--ui-fs, 1));font-weight:500;line-height:1;white-space:nowrap;
  border:1px solid var(--line);background:var(--surface-2);color:var(--ink-3);
}
.copilot-source.is-model{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink)}
.copilot-source.is-rule{background:var(--warn-soft);border-color:var(--warn-line);color:var(--warn)}
.copilot-source[hidden]{display:none!important}
.copilot-result-actions{flex-wrap:wrap}
.copilot-fb{
  display:inline-flex;align-items:center;justify-content:center;
  width:28px;height:28px;padding:0;border-radius:8px;border:1px solid transparent;
  background:transparent;color:var(--ink-3);cursor:pointer;
  transition:all .14s var(--ease);
}
.copilot-fb svg{width:15px;height:15px}
.copilot-fb:hover{background:var(--surface-2);border-color:var(--line);color:var(--ink)}
.copilot-fb.fb-up.on{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink)}
.copilot-fb.fb-down.on{background:#fef2f2;border-color:#fecaca;color:#dc2626}
.agent-mem-row{
  display:flex;align-items:center;justify-content:space-between;gap:10px;
  padding:8px 12px;margin-bottom:6px;border:1px solid var(--line-soft);border-radius:10px;
  background:var(--surface);font-size:calc(13px * var(--ui-fs, 1));color:var(--ink);
}
.agent-mem-row span{min-width:0;flex:1;line-height:1.5}
.agent-mem-row .btn{flex:none}



/* 64. 面试评分表 */
.ivscore{width:100%;border-collapse:collapse;font-size:calc(13px * var(--ui-fs, 1));color:var(--ink)}
.ivscore th{background:var(--surface-2);color:var(--ink-2);font-weight:600;text-align:left;
  padding:8px 9px;border-bottom:1px solid var(--line);white-space:nowrap}
.ivscore td{padding:9px;border-bottom:1px solid var(--line-soft);vertical-align:top;line-height:1.55}
.ivscore th:nth-child(1),.ivscore td:nth-child(1){width:44px;text-align:center}
.ivscore th:nth-child(4),.ivscore td:nth-child(4){width:72px;text-align:center}
.ivscore th:nth-child(5),.ivscore td:nth-child(5){width:120px}



/* 65. 副驾追问输入框加高 + 自然语言无结果放宽建议 */
.copilot-ask{gap:8px!important;align-items:center}
.copilot-ask input{
  height:44px!important;padding:0 13px!important;
  font-size:calc(13.5px * var(--ui-fs, 1))!important;
  border-radius:11px!important;
}
.copilot-send{
  width:44px!important;height:44px!important;border-radius:11px!important;
}
.copilot-send svg{width:17px!important;height:17px!important}
.nlrelax{margin-top:8px;color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1))}
.nlrelax-btns{display:flex;flex-wrap:wrap;gap:6px;justify-content:center;margin-top:8px}



/* 66. 面试面评整理弹窗 */
.ivrev-wrap{font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink-2)}
.ivrev-input{
  width:100%;min-height:150px;padding:10px 12px;border:1px solid var(--line);
  border-radius:10px;background:var(--surface);color:var(--ink);font:inherit;
  line-height:1.65;resize:vertical;outline:none;
}
.ivrev-input:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.ivrev-result{border:1px solid var(--line-soft);border-radius:12px;padding:12px 14px;background:var(--surface)}
.ivrev-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:8px}
.ivrev-head b{font-size:calc(14px * var(--ui-fs, 1));color:var(--ink)}
.ivrev-rec{padding:2px 10px;border-radius:999px;font-size:calc(12px * var(--ui-fs, 1));font-weight:600}
.ivrev-rec.ok{background:var(--ok-soft);color:var(--ok)}
.ivrev-rec.warn{background:var(--warn-soft);color:var(--warn)}
.ivrev-rec.bad{background:var(--bad-soft);color:var(--bad)}
.ivrev-sec{margin-top:10px;line-height:1.65}
.ivrev-sec b{display:block;color:var(--ink);font-size:calc(12.5px * var(--ui-fs, 1));margin-bottom:2px}
.ivrev-sec ul{margin:2px 0 0;padding-left:18px}



/* 67. 邮件 Agent 收件分类与待办 */
.mag-wrap{max-height:58vh;overflow-y:auto;padding-right:2px}
.mag-item{
  border:1px solid var(--line-soft);border-radius:12px;padding:10px 12px;
  margin-bottom:8px;background:var(--surface);
}
.mag-head{display:flex;align-items:center;justify-content:space-between;gap:10px}
.mag-subj{flex:1;min-width:0;font-size:calc(13.5px * var(--ui-fs, 1));color:var(--ink);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mag-intent{
  flex:none;padding:2px 9px;border-radius:999px;font-size:calc(11.5px * var(--ui-fs, 1));
  background:var(--surface-2);color:var(--ink-3);border:1px solid var(--line);
}
.mag-intent.intent-application{background:var(--accent-soft);color:var(--accent-ink);border-color:var(--accent-line)}
.mag-intent.intent-supplement{background:var(--warn-soft);color:var(--warn);border-color:var(--warn-line)}
.mag-intent.intent-reschedule{background:var(--accent-soft);color:var(--accent-ink);border-color:var(--accent-line)}
.mag-intent.intent-offer_accept{background:var(--ok-soft);color:var(--ok);border-color:var(--ok-line)}
.mag-intent.intent-offer_decline{background:var(--bad-soft);color:var(--bad);border-color:var(--bad-line)}
.mag-intent.intent-inquiry{background:var(--surface-2);color:var(--ink-2);border-color:var(--line)}
.mag-meta{margin-top:3px;font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3)}
.mag-summary{margin-top:6px;font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);line-height:1.55}
.mag-todo{margin-top:5px;padding:6px 8px;border-radius:8px;background:var(--surface-2);
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2);line-height:1.5}
.mag-who{margin-top:4px;font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.mag-actions{display:flex;align-items:center;gap:6px;margin-top:8px}
.mag-done{font-size:calc(12px * var(--ui-fs, 1));color:var(--ok);font-weight:500}



/* 68. 招聘进度页统一对齐、单层滚动与现代清爽表格 */
#recruitView.on{background:var(--ground);padding:22px 28px 40px!important}
#recruitView.on > *{max-width:none;margin-left:0;margin-right:0}
.rp-page{max-width:1440px;width:100%;margin:0 auto}
.rp-page .rp-head{margin-bottom:14px}
.rp-page .recruit-hero{
  grid-template-columns:164px minmax(0,1fr)!important;
  gap:22px!important;padding:16px 22px!important;
  border-radius:14px!important;margin-bottom:16px!important;
}
.rp-page .rh-ring{width:148px!important;height:148px!important}
.rp-page .rh-ring svg{width:148px!important;height:148px!important}
.rp-page .rh-ring-center b{font-size:calc(24px * var(--ui-fs, 1))!important}
.rp-page .rh-kpis{padding-bottom:10px!important}
.rp-page .rh-degrees{padding-top:10px!important}
.rp-tabs-row{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}
.rp-tabs-row .rp-tabs{margin:0!important;padding:3px;border-radius:10px}
.rp-page .rp-bar{
  margin-bottom:12px;padding:10px 14px;border-radius:12px;
  background:var(--surface);border:1px solid var(--line);
}
.rp-page .rp-wrap{
  max-height:none!important;overflow-x:auto!important;overflow-y:visible!important;
  border-radius:12px!important;border:1px solid var(--line)!important;
  box-shadow:var(--shadow-card);
}
.rp-table th{
  background:var(--surface-2)!important;color:var(--ink-2)!important;
  border-bottom:1px solid var(--line)!important;border-top:2px solid transparent!important;
  font-weight:600;padding:10px 10px!important;
}
.rp-table th.plan{border-top-color:#f59e0b!important;color:var(--ink-2)!important}
.rp-table th.calc{border-top-color:#2563eb!important;color:var(--accent-ink)!important}
.rp-table th.sign{border-top-color:#8b5cf6!important;color:var(--ink-2)!important}
.rp-table tbody tr td{background:var(--surface)!important;padding:9px 10px!important}
.rp-table tbody tr.unit-even td{background:#fafbfd!important}
.rp-table tbody tr.unit-even td.unit{background:#fafbfd!important}
.rp-table tbody tr.unit-even .sticky-edu{background:#fafbfd!important}
.rp-table tbody tr.unit-start td{border-top:1px solid var(--line)!important}
.rp-table tbody tr.has-sign td{background:#f5fbf7!important}
.rp-table tbody tr.has-sign td.unit{background:#f5fbf7!important}
.rp-table tbody tr.has-sign .sticky-edu{background:#f5fbf7!important}
.rp-table td.unit{font-weight:600;color:var(--ink);vertical-align:middle}
.rp-table tbody tr:hover td{background:#f1f6fe!important}
.rp-table tbody tr.has-sign:hover td{background:#eaf7ef!important}
.rp-table tfoot td{
  position:static!important;background:#f4f6f9!important;color:var(--ink)!important;
  border-top:1.5px solid var(--line-2)!important;padding:10px!important;
}
.rp-table td.signed-pos{color:var(--ok)!important;font-weight:600}
.rp-table td.gap-pos{color:var(--warn)!important;font-weight:600}
.rp-table td.gap-neg{color:var(--bad)!important;font-weight:600}
.rp-table td.rate-good{color:var(--ok)!important;font-weight:600}
.rp-table td.rate-mid{color:var(--accent-ink)!important;font-weight:600}
:root[data-theme="dark"] .rp-table th{background:#1c1f24!important;color:#cbd5e1!important}
:root[data-theme="dark"] .rp-table tbody tr td{background:var(--surface)!important}
:root[data-theme="dark"] .rp-table tbody tr.unit-even td,
:root[data-theme="dark"] .rp-table tbody tr.unit-even td.unit{background:#1a1d22!important}
:root[data-theme="dark"] .rp-table tbody tr.has-sign td,
:root[data-theme="dark"] .rp-table tbody tr.has-sign td.unit{background:#14261b!important}
:root[data-theme="dark"] .rp-table tfoot td{background:#22262c!important}

/* 69. Sprint 1+2：副驾动作芯片与轻量 Agent 脉搏胶囊 */
.copilot-suggested-acts{
  display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 6px;
}
.copilot-act-chip{
  border:1px solid var(--accent-line);background:var(--accent-soft);color:var(--accent-ink);
  font-size:calc(12px * var(--ui-fs, 1));font-weight:600;padding:4px 10px;border-radius:999px;
  cursor:pointer;transition:all .14s var(--ease);
}
.copilot-act-chip:hover{background:var(--accent);color:#fff;border-color:var(--accent)}
.agent-pulse{
  display:inline-flex;align-items:center;gap:6px;
  font-size:calc(12px * var(--ui-fs, 1));padding:4px 10px;border-radius:999px;
}
.agent-pulse.is-err{background:#fef2f2;border:1px solid #fecaca;color:#b91c1c}
.agent-pulse.is-err button{
  border:0;background:transparent;color:inherit;font:inherit;font-weight:600;cursor:pointer;padding:0;
}
.agent-pulse.is-ok{background:#f0fdf4;border:1px solid #bbf7d0;color:#15803d}

/* 70. Sprint 3：面评 JD 维度网格与联动动作勾选区 */
.ivrev-dims{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:6px}
.ivrev-dim{padding:8px 10px;border-radius:8px;background:var(--ground);border:1px solid var(--line-soft)}
.ivrev-dim-h{display:flex;align-items:center;justify-content:space-between;gap:6px;font-weight:600;color:var(--ink)}
.ivrev-dim-c{margin-top:4px;font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2);line-height:1.45}
.ivrev-actions-box{
  margin-top:12px;padding:10px 12px;border-radius:10px;
  background:var(--ground);border:1px solid var(--line);
  display:flex;flex-direction:column;gap:6px;
}
.ivrev-chk{
  display:flex;align-items:center;gap:8px;cursor:pointer;
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink);
}

/* 71. AI 副驾区域布局：默认保持较窄，点击副驾/开始对话后再自动加宽 */
@media (min-width:1400px){
  .cockpit-on{
    grid-template-columns:minmax(0,1fr) clamp(370px, 28vw, 440px)!important;
    gap:20px!important;
  }
}
.cockpit-on > .cockpit-side{
  padding:16px 18px 28px!important;
}
.cockpit-side-in{gap:14px!important}
.copilot-head{padding:2px 0 12px!important}
.copilot-acts{
  display:grid!important;
  grid-template-columns:repeat(2, minmax(0, 1fr))!important;
  gap:8px!important;
}
.copilot-act{
  height:36px!important;border-radius:10px!important;padding:0 10px!important;
  font-size:calc(12.5px * var(--ui-fs, 1))!important;white-space:nowrap;
}
.copilot-result{
  padding:12px 14px!important;border-radius:12px!important;
}
.copilot-answer{
  max-height:380px!important;font-size:calc(13.5px * var(--ui-fs, 1))!important;line-height:1.68!important;
}
.copilot-result-actions{
  align-items:center!important;gap:6px!important;
}
.copilot-result-actions .fb-up{margin-left:auto}
@media (min-width:1101px){
  body.copilot-expand .cockpit-on{
    grid-template-columns:minmax(0,1fr) clamp(560px, 50vw, 780px)!important;
    gap:22px!important;
  }
  body.copilot-expand .copilot-acts{
    grid-template-columns:repeat(4, minmax(0, 1fr))!important;
    gap:8px!important;
  }
  body.copilot-expand .copilot-act{
    height:34px!important;padding:0 8px!important;
    font-size:calc(12.5px * var(--ui-fs, 1))!important;
  }
  body.copilot-expand .copilot-answer{
    max-height:clamp(340px, calc(100vh - 380px), 560px)!important;
    font-size:calc(14px * var(--ui-fs, 1))!important;line-height:1.72!important;
  }
}

/* 72. 邮件页：发件 / 收件双模块顶栏与整页收件箱布局 */
#mailView.on{
  display:flex!important;flex-direction:column!important;overflow:hidden!important;
  background:var(--ground)!important;
}
.mail-topbar{
  flex:none;display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;
  padding:10px 24px;background:var(--surface);border-bottom:1px solid var(--line);
}
.mail-topbar-l{display:flex;align-items:center;gap:16px}
.mail-topbar-l .dname{font-size:calc(18px * var(--ui-fs, 1));margin:0}
.mail-mod-tabs{
  display:inline-flex;gap:3px;padding:3px;border-radius:10px;
  background:var(--surface-2);border:1px solid var(--line-soft);
}
.mail-mod-tab{
  display:inline-flex;align-items:center;gap:6px;height:30px;padding:0 16px;
  border:0;border-radius:7px;background:transparent;color:var(--ink-2);
  font:inherit;font-size:calc(13px * var(--ui-fs, 1));font-weight:500;cursor:pointer;
  transition:all .14s var(--ease);
}
.mail-mod-tab:hover{color:var(--ink)}
.mail-mod-tab.on{
  background:var(--surface);color:var(--ink);font-weight:600;
  box-shadow:0 1px 2px rgba(15,23,42,.08);
}
.mail-mod-tab em{
  font-style:normal;font-size:11px;font-weight:600;
  min-width:17px;height:17px;line-height:17px;padding:0 5px;border-radius:999px;
  background:var(--accent);color:#fff;text-align:center;
}
.mail-send-pane{
  flex:1;min-height:0;display:grid;
  grid-template-columns:minmax(400px,450px) minmax(520px,1fr);
}
.mail-send-pane[hidden],.mail-inbox-pane[hidden]{display:none!important}
.mail-inbox-pane{
  flex:1;min-height:0;overflow-y:auto;padding:18px 28px 36px;
}
.mail-inbox-bar{
  max-width:100%;margin:0 auto 14px;
  display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;
}
.mail-inbox-tabs{display:flex;gap:6px}
.mail-inbox-acts{display:flex;gap:6px}
.mail-inbox-list{max-width:100%;margin:0 auto}
.mail-inbox-grid{
  display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:14px;
}
.mag-unmatched{
  display:inline-flex;align-items:center;padding:1px 7px;border-radius:999px;
  background:#f1f3f4;color:#5f6368;font-size:calc(11px * var(--ui-fs, 1));font-weight:500;
}
.mail-inbox-grid .mag-item{margin-bottom:0;display:flex;flex-direction:column}
.mail-inbox-grid .mag-actions{margin-top:auto;padding-top:10px}
/* 防止发件编辑器工具栏和正文被顶部元素挤压 */
.mail-send-pane .medit{
  display:flex!important;flex-direction:column!important;min-height:0!important;
  overflow-y:auto!important;padding:18px 26px 22px!important;
}
.mail-send-pane .medit > *{flex-shrink:0}
.mail-send-pane .medit #mBody{flex:1 0 260px!important;min-height:260px!important}
.mail-ai-bar{
  margin:0 0 12px!important;padding:12px 14px!important;border-radius:16px!important;
  background:#f8faff!important;
  border:1px solid #d3e3fd!important;
  box-shadow:0 1px 2px rgba(60,64,67,0.06)!important;
  transition:border-color .2s,box-shadow .2s,background .2s;
}
.mail-ai-bar.is-loading{
  border-color:#1a73e8!important;
  box-shadow:0 1px 3px rgba(26,115,232,0.12),0 0 0 3px rgba(26,115,232,0.10)!important;
}
.mail-ai-bar.is-loading .mail-ai-spark svg{
  animation:mailSparkSpin 1.6s ease-in-out infinite;
}
@keyframes mailSparkSpin{
  0%,100%{transform:scale(1) rotate(0deg);opacity:1}
  50%{transform:scale(1.14) rotate(18deg);opacity:.72}
}
.mail-ai-bar.is-loading .mail-ai-dot{
  animation:mailAiPulse 1.1s ease-in-out infinite;
}
@keyframes mailAiPulse{
  0%,100%{transform:scale(1);opacity:1}
  50%{transform:scale(1.35);opacity:.45}
}
.mail-ai-pill{
  display:flex;align-items:center;gap:8px;width:100%;
  padding:4px 5px 4px 6px;border-radius:999px;
  background:var(--surface);border:1px solid var(--line-2);
  box-shadow:0 1px 2px rgba(60,64,67,0.08);
  transition:border-color .16s,box-shadow .16s;
}
.mail-ai-pill:focus-within{
  border-color:var(--accent);
  box-shadow:0 1px 4px rgba(26,115,232,0.16),0 0 0 2px rgba(26,115,232,0.12);
}
.mail-ai-brand{
  display:inline-flex;align-items:center;gap:5px;flex:none;
  height:30px;padding:0 11px 0 9px;border-radius:999px;
  background:var(--accent-soft);color:var(--accent-ink);
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;letter-spacing:.1px;
}
.mail-ai-spark{
  display:inline-flex;align-items:center;justify-content:center;flex:none;
}
.mail-ai-bar-top .mail-ai-pill input{
  flex:1;min-width:0;height:32px!important;padding:0 6px!important;
  border:0!important;border-radius:0!important;background:transparent!important;box-shadow:none!important;
  font-size:calc(13.5px * var(--ui-fs, 1))!important;color:var(--ink)!important;
}
.mail-ai-bar-top .mail-ai-pill input::placeholder{color:var(--ink-3)}
.mail-ai-bar-top .mail-ai-pill input:focus{outline:none!important;border:0!important;box-shadow:none!important}
.mail-ai-go{
  flex:none;height:32px!important;padding:0 16px!important;border-radius:999px!important;
  border:none!important;color:#fff!important;font-weight:500!important;
  font-size:calc(13px * var(--ui-fs, 1))!important;cursor:pointer;
  background:#0b57d0!important;
  transition:background .15s,box-shadow .15s;
}
.mail-ai-go:hover:not(:disabled){
  background:#0842a0!important;box-shadow:0 1px 3px rgba(11,87,208,0.3);
}
.mail-ai-go:disabled{opacity:.65;cursor:wait}
.mail-ai-chips{
  display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:9px;padding-left:2px;
}
.mail-ai-chip{
  height:28px;padding:0 11px;border-radius:8px;cursor:pointer;
  border:1px solid var(--line-2);background:var(--surface);color:var(--ink-2);
  font-size:calc(12px * var(--ui-fs, 1));font-weight:500;line-height:1;
  display:inline-flex;align-items:center;
  transition:background .14s,border-color .14s,color .14s;
}
.mail-ai-chip:hover{
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
}
.mail-ai-chip-edit{
  border-style:dashed;background:transparent;color:var(--ink-3);
}
.mail-ai-chip-edit:hover{
  border-style:solid;background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
}
.mail-preset-rows{display:flex;flex-direction:column;gap:8px;max-height:46vh;overflow-y:auto;padding-right:2px}
.mail-preset-row{display:grid;grid-template-columns:130px 1fr auto;gap:8px;align-items:center}
.mail-preset-row input{
  height:32px;padding:0 10px;border:1px solid var(--line);border-radius:8px;
  background:var(--surface);color:var(--ink);font-size:calc(12.5px * var(--ui-fs, 1));
}
.mail-ai-note{margin-top:9px}
.mail-ai-note-in{
  display:flex;align-items:center;gap:8px;flex-wrap:wrap;
  padding:7px 12px;border-radius:10px;
  background:var(--surface);border:1px solid var(--accent-line);
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2);
}
.mail-ai-dot{
  width:7px;height:7px;border-radius:999px;flex:none;
  background:var(--accent);box-shadow:0 0 0 3px rgba(26,115,232,0.16);
}
.mail-ai-mode-tag{
  flex:none;padding:2px 8px;border-radius:999px;
  background:var(--accent-soft);color:var(--accent-ink);font-weight:500;
  font-size:calc(11px * var(--ui-fs, 1));
}
.mail-ai-note-txt{flex:1;min-width:180px;line-height:1.45;color:var(--ink)}
.mail-send-pill{
  height:36px!important;padding:0 24px!important;border-radius:999px!important;
  border:none!important;background:#0b57d0!important;color:#fff!important;
  font-size:calc(13.5px * var(--ui-fs, 1))!important;font-weight:500!important;
  box-shadow:0 1px 2px rgba(11,87,208,0.22);
  transition:background .15s,box-shadow .15s;
}
.mail-send-pill:hover:not(:disabled){
  background:#0842a0!important;box-shadow:0 2px 6px rgba(11,87,208,0.32);
}
.mail-send-pill:disabled{opacity:.6;cursor:not-allowed}
.mail-sec-pill{
  height:36px!important;padding:0 16px!important;border-radius:999px!important;
  border:1px solid var(--line-2)!important;background:var(--surface)!important;color:var(--ink-2)!important;
  font-size:calc(13px * var(--ui-fs, 1))!important;font-weight:500!important;
  transition:background .15s,border-color .15s,color .15s;
}
.mail-sec-pill:hover{
  background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important;
}
.mail-composer{
  flex:1 1 auto;min-height:0;display:flex;flex-direction:column;
  background:var(--surface);border:1px solid var(--line);border-radius:16px;
  overflow:hidden;box-shadow:0 1px 3px rgba(60,64,67,0.06);
}
.mail-composer .mail-subj-row{
  margin:0!important;padding:11px 16px!important;border-bottom:1px solid var(--line-soft);
  display:flex;align-items:center;gap:10px;background:var(--surface);
}
.mail-composer .mail-subj-row label{
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:500;color:var(--ink-3);min-width:34px;
}
.mail-composer .mail-subj-row input{
  border:none!important;background:transparent!important;padding:2px 0!important;height:auto!important;
  font-size:calc(14.5px * var(--ui-fs, 1))!important;font-weight:500;color:var(--ink);
  box-shadow:none!important;
}
.mail-tb-wrap{
  display:flex;align-items:center;gap:8px;flex-wrap:wrap;
  padding:6px 12px;background:var(--ground);border-bottom:1px solid var(--line-soft);
}
.mail-tb-wrap .editor-bar{
  margin:0!important;padding:0!important;border:none!important;background:transparent!important;flex:1;
}
.mail-var-toggle{
  flex:none;font-size:calc(11.5px * var(--ui-fs, 1))!important;color:var(--ink-2)!important;
  border:1px solid var(--line-2)!important;background:var(--surface)!important;border-radius:8px!important;
}
.mail-var-toggle.on{
  border-color:var(--accent-line)!important;background:var(--accent-soft)!important;color:var(--accent-ink)!important;
}
.mail-var-fold{
  margin:0!important;padding:8px 12px!important;border:none!important;border-radius:0!important;
  border-bottom:1px solid var(--line-soft)!important;background:var(--ground)!important;
}
.mail-composer .mail-body-ed{
  flex:1 1 280px!important;min-height:280px!important;border:none!important;border-radius:0!important;
  padding:16px 18px!important;background:var(--surface)!important;
  font-size:calc(13.5px * var(--ui-fs, 1));line-height:1.72;overflow-y:auto;
}
.mail-composer .mail-body-ed:empty::before{
  content:attr(data-placeholder);color:var(--ink-4);pointer-events:none;
}
.mail-composer-foot{
  margin:0!important;padding:10px 16px!important;border-top:1px solid var(--line-soft);
  background:var(--surface);
}
:root[data-theme="dark"] .mail-ai-bar{
  background:linear-gradient(135deg,rgba(37,99,235,0.16) 0%,rgba(99,102,241,0.14) 55%,rgba(14,165,233,0.12) 100%)!important;
  border-color:rgba(129,140,248,0.35)!important;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .mail-ai-bar{
    background:linear-gradient(135deg,rgba(37,99,235,0.16) 0%,rgba(99,102,241,0.14) 55%,rgba(14,165,233,0.12) 100%)!important;
    border-color:rgba(129,140,248,0.35)!important;
  }
}
.mail-ai-wfold{position:relative}
.mail-ai-wfold summary{
  cursor:pointer;list-style:none;color:var(--warn-ink);font-weight:600;
  background:var(--warn-soft);border:1px solid var(--warn-line);border-radius:999px;padding:1px 8px;
}
.mail-ai-wfold[open] .mail-ai-warn{margin-top:4px}
.mag-full-meta{
  display:flex;flex-wrap:wrap;gap:12px;margin-bottom:10px;padding:8px 10px;
  border-radius:8px;background:var(--ground);border:1px solid var(--line-soft);
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);
}
.mag-full-body{
  margin:0;padding:12px 14px;border-radius:8px;background:var(--surface);
  border:1px solid var(--line);max-height:52vh;overflow-y:auto;
  white-space:pre-wrap;word-break:break-word;font-family:inherit;
  font-size:calc(13px * var(--ui-fs, 1));line-height:1.68;color:var(--ink);
}
.mag-full-body.is-html{white-space:normal;background:#fff;color:#1f2328}
.mag-full-body.is-html img{max-width:100%;height:auto}
.mag-full-body.is-html table{max-width:100%;border-collapse:collapse}
:root[data-theme="dark"] .mag-full-body.is-html{background:#18181b;color:#e4e4e7}
@media (max-width:1100px){
  .mail-send-pane{grid-template-columns:1fr;overflow-y:auto}
  .mail-inbox-grid{grid-template-columns:1fr}
}

/* 岗位管理 / 归档 / 招聘进度 / 邮件收件 宽屏布局统一优化 */
.mail-inbox-search-pill{
  flex:1 1 320px;max-width:540px;display:flex;align-items:center;gap:8px;
  height:38px;padding:0 5px 0 14px;border-radius:999px;
  background:var(--surface-2);border:1px solid var(--line-soft);
  transition:background .15s,border-color .15s,box-shadow .15s;
}
.mail-inbox-search-pill:focus-within{
  background:var(--surface);border-color:var(--accent-line);
  box-shadow:0 1px 4px rgba(26,115,232,0.16);
}
.mail-search-ico{color:var(--ink-3);flex:none}
.mail-inbox-search-pill input{
  flex:1;min-width:0;border:0!important;background:transparent!important;
  box-shadow:none!important;padding:0!important;height:34px!important;
  font-size:calc(13px * var(--ui-fs, 1));color:var(--ink);
}
.mail-inbox-search-pill input:focus{outline:none}
.mail-search-clr{
  border:0;background:transparent;color:var(--ink-3);font-size:16px;line-height:1;
  width:24px;height:24px;border-radius:999px;cursor:pointer;flex:none;
}
.mail-search-clr:hover{background:var(--line-soft);color:var(--ink)}
.mail-search-go{
  flex:none;height:28px;padding:0 13px;border-radius:999px;border:1px solid var(--line-soft);cursor:pointer;
  background:var(--surface);color:var(--ink-2);font-size:calc(12px * var(--ui-fs, 1));font-weight:500;
  box-shadow:0 1px 2px rgba(60,64,67,0.08);transition:background .14s,color .14s;
}
.mail-search-go:hover{background:var(--accent-soft);color:var(--accent-ink)}
.mail-inbox-ai-btn{
  display:inline-flex;align-items:center;gap:5px;height:34px!important;padding:0 16px!important;
}
.mail-inbox-ref-btn{height:34px!important;padding:0 14px!important}

#orgView .detail{background:var(--ground)}
#orgView .detail > *{max-width:1160px!important}
#orgView .dhead{
  background:var(--surface);border:1px solid var(--line);border-radius:14px;
  padding:18px 22px;margin-bottom:14px;box-shadow:0 1px 2px rgba(15,23,42,0.03);
}
#orgView .dact .btn{border-radius:999px!important;padding:0 16px!important;height:34px!important}
.jd-sec{margin-top:0!important;padding-top:0!important;border-top:none!important}
.jd-card{
  background:var(--surface)!important;border:1px solid var(--line)!important;border-radius:14px!important;
  padding:18px 20px!important;margin-bottom:14px!important;
  box-shadow:0 1px 2px rgba(15,23,42,0.03);
}
.jd-card-h{
  display:flex;align-items:center;gap:8px;margin-bottom:14px;
  font-size:calc(13.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink);
}
.jd-dot{width:8px;height:8px;border-radius:999px;flex:none}
.jd-dot.dot-blue{background:#1a73e8}
.jd-dot.dot-indigo{background:#6366f1}
.jd-card .jdfield > span:first-child{
  font-size:calc(12px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2);margin-bottom:6px;
}
#orgView .jd-card .jdinline{
  display:flex!important;align-items:center;gap:6px;height:38px!important;padding:0 12px!important;
  border:1px solid var(--line-2)!important;border-radius:10px!important;background:var(--ground)!important;
  box-sizing:border-box!important;
  transition:border-color .15s,background .15s,box-shadow .15s;
}
#orgView .jd-card .jdinline:focus-within{
  background:var(--surface)!important;border-color:var(--accent)!important;
  box-shadow:0 0 0 3px rgba(26,115,232,0.12)!important;
}
#orgView .jd-card .jdinline input{
  flex:1;min-width:0;border:0!important;background:transparent!important;
  padding:0!important;height:34px!important;box-shadow:none!important;
  font-size:calc(13.5px * var(--ui-fs, 1));font-weight:500;color:var(--ink);
}
#orgView .jd-card .jdinline i{font-style:normal;color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1))}
.jd-card textarea{
  background:var(--ground)!important;border:1px solid var(--line)!important;border-radius:10px!important;
  padding:10px 12px!important;line-height:1.6!important;color:var(--ink)!important;
  transition:background .15s,border-color .15s,box-shadow .15s;
}
.jd-card textarea:focus{
  background:var(--surface)!important;border-color:var(--accent)!important;
  box-shadow:0 0 0 3px rgba(26,115,232,0.12)!important;outline:none;
}
.jd-meta-foot{
  display:flex;align-items:center;gap:24px;flex-wrap:wrap;
  padding:10px 16px;border-radius:10px;background:var(--surface);border:1px solid var(--line);
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);
}
.jd-meta-foot b{color:var(--ink-2);font-weight:500}
.jdgrid-2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
@media (max-width:1040px){.jdgrid-2{grid-template-columns:1fr}}

#archView{grid-template-columns:360px 1fr!important}
.archbar{
  display:flex;align-items:center;gap:10px;flex-wrap:wrap;
  padding:10px 20px!important;background:var(--surface);border-bottom:1px solid var(--line);
}
.arch-year-sel{
  height:30px;padding:0 10px;border:1px solid var(--line-2);
  border-radius:8px;background:var(--surface);color:var(--ink);
}
input[type="date"].arch-year-sel{font-family:inherit;min-width:146px;cursor:pointer}
#archDetail{background:var(--ground);padding-top:18px!important}
#archDetail .arch-kv{display:grid;grid-template-columns:max-content minmax(0,1fr) max-content minmax(0,1fr);
  gap:8px 14px;font-size:calc(13.5px * var(--ui-fs, 1))}
#archDetail .arch-kv dt{color:var(--ink-3);white-space:nowrap}
#archDetail .arch-kv dd{margin:0;color:var(--ink);overflow-wrap:anywhere}
@media (max-width:900px){#archDetail .arch-kv{grid-template-columns:max-content minmax(0,1fr)}}
.arch-bi-row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;padding:6px 0;
  border-bottom:1px solid var(--line-soft);font-size:calc(13.5px * var(--ui-fs, 1))}
.arch-bi-row:last-child{border-bottom:0}
.arch-bi-row .bi-main{font-weight:600;color:var(--ink)}
.arch-bi-row .bi-sub{color:var(--ink-3)}
.arch-bi-chips{display:flex;flex-wrap:wrap;gap:6px}
.arch-empty-box{
  max-width:340px;margin:14vh auto 0;padding:28px 24px;text-align:center;
  background:var(--surface);border:1px solid var(--line);border-radius:14px;
  box-shadow:0 1px 3px rgba(15,23,42,0.04);
}
.arch-empty-t{font-size:calc(14.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink);margin-bottom:6px}
.mag-unmatched{
  display:inline-flex;align-items:center;padding:1px 7px;border-radius:999px;
  background:var(--surface-2);color:var(--ink-3);font-size:calc(11px * var(--ui-fs, 1));font-weight:500;
}
/* 深色模式主按钮对比度修复（Google Material 3: 浅蓝底 #8ab4f8 配深蓝字 #062e6f） */
:root[data-theme="dark"] .btn.primary,
:root[data-theme="dark"] .top2 .btn.primary,
:root[data-theme="dark"] .cockpit-acts .btn.primary{
  color:#062e6f!important;font-weight:600!important;
}
/* soft 底主按钮（概览提案同意 / 招聘进度「让助手总结」）：背景是暗色 accent-soft，
   文字必须保持 accent-ink，不能被上面的实心主按钮深蓝字规则覆盖。 */
:root[data-theme="dark"] .ov-props .prow .btn.primary,
:root[data-theme="dark"] .rp-bar .btn.primary.rp-ai{
  background:var(--accent-soft)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important;
}
:root[data-theme="dark"] .ov-props .prow .btn.primary:hover,
:root[data-theme="dark"] .rp-bar .btn.primary.rp-ai:hover{
  background:var(--accent-hi)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important;
}
/* 档案头部主按钮：原规则带 :not(#btnSaveAll) 的 ID 特异性，这里同样带上才能覆盖 */
:root[data-theme="dark"] .dhead .dhead-act .btn.primary:not(#btnSaveAll),
:root[data-theme="dark"] .dhead .dhead-act #btnSaveAll:not(:disabled){
  background:var(--accent-soft)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important;
}
:root[data-theme="dark"] .dhead .dhead-act .btn.primary:not(#btnSaveAll):hover{
  background:var(--accent-hi)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important;
}
:root[data-theme="dark"] .dhead .dhead-act .btn.btn-green{
  background:var(--ok-soft)!important;border-color:var(--ok-line)!important;color:var(--ok)!important;
}
/* disabled 主按钮保持灰色不可用态，不能被上面的 color !important 染成深蓝 */
:root[data-theme="dark"] .detail-toolbar .btn.primary:disabled,
:root[data-theme="dark"] .dhead .dhead-act #btnSaveAll:disabled{
  background:var(--surface-2)!important;border-color:var(--line)!important;color:var(--ink-4)!important;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .btn.primary,
  :root:not([data-theme="light"]) .top2 .btn.primary,
  :root:not([data-theme="light"]) .cockpit-acts .btn.primary{
    color:#062e6f!important;font-weight:600!important;
  }
  :root:not([data-theme="light"]) .ov-props .prow .btn.primary,
  :root:not([data-theme="light"]) .rp-bar .btn.primary.rp-ai{
    background:var(--accent-soft)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important;
  }
  :root:not([data-theme="light"]) .ov-props .prow .btn.primary:hover,
  :root:not([data-theme="light"]) .rp-bar .btn.primary.rp-ai:hover{
    background:var(--accent-hi)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important;
  }
  :root:not([data-theme="light"]) .dhead .dhead-act .btn.primary:not(#btnSaveAll),
  :root:not([data-theme="light"]) .dhead .dhead-act #btnSaveAll:not(:disabled){
    background:var(--accent-soft)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important;
  }
  :root:not([data-theme="light"]) .dhead .dhead-act .btn.primary:not(#btnSaveAll):hover{
    background:var(--accent-hi)!important;border-color:var(--accent-line)!important;color:var(--accent-ink)!important;
  }
  :root:not([data-theme="light"]) .dhead .dhead-act .btn.btn-green{
    background:var(--ok-soft)!important;border-color:var(--ok-line)!important;color:var(--ok)!important;
  }
  :root:not([data-theme="light"]) .detail-toolbar .btn.primary:disabled,
  :root:not([data-theme="light"]) .dhead .dhead-act #btnSaveAll:disabled{
    background:var(--surface-2)!important;border-color:var(--line)!important;color:var(--ink-4)!important;
  }
}
.rp-bar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;width:100%}
.rp-bar-acts{margin-left:auto;display:flex;align-items:center;gap:8px;flex-wrap:wrap}



/* 73. AI 副驾面板贴合视口高度：结果区内部滚动，追问框始终可见，不把底部顶出页面 */
.cockpit-on > .cockpit-side{overflow:hidden!important}
.cockpit-side-in{height:100%;min-height:0;display:flex!important;flex-direction:column;gap:12px}
.copilot-head,.copilot-acts,.copilot-ask{flex:0 0 auto}
.copilot-result{
  flex:1 1 0!important;min-height:0!important;
  display:flex;flex-direction:column;overflow:hidden;
}
.copilot-result[hidden]{display:none!important}
.copilot-result-head,.copilot-result-actions{flex:0 0 auto}
.copilot-answer{
  flex:1 1 auto!important;min-height:0!important;
  max-height:none!important;overflow-y:auto!important;
}
.copilot-evidence{flex:0 0 auto;max-height:120px;overflow-y:auto}
.cockpit-similar{flex:1 1 0!important;min-height:0;max-height:none!important;overflow-y:auto}
.cockpit-similar.collapsed{flex:0 0 auto!important;overflow:visible!important}
@media (max-width:1100px){
  .cockpit-side-in{height:auto}
  .copilot-result{flex:0 0 auto!important}
  .copilot-answer{max-height:45vh!important}
  .cockpit-similar{max-height:none;overflow-y:visible}
}



/* 74. AI 副驾生成中停止按钮 */
.copilot-stop-btn[hidden]{display:none!important}
.copilot-result.is-running .copilot-result-actions .btn:not(.copilot-stop-btn),
.copilot-result.is-running .copilot-result-actions .copilot-fb{display:none!important}
.copilot-result.is-running .copilot-result-actions{margin-top:10px}
.copilot-result-actions .copilot-stop-btn{
  background:var(--bad-soft)!important;border-color:var(--bad-line)!important;
  color:var(--bad)!important;font-weight:600!important;min-width:112px;
}
.copilot-result-actions .copilot-stop-btn:hover{
  background:#fee2e2!important;border-color:var(--bad)!important;color:var(--bad)!important;
}



/* 75. AI 副驾对话形式：保留提问与所有历史回答 */
.copilot-thread{
  flex:1 1 auto!important;min-height:0;overflow-y:auto;display:flex;flex-direction:column;
  gap:10px;padding:2px 2px 8px;overscroll-behavior:contain;
}
.cp-msg{max-width:100%;min-width:0;word-break:break-word;font-size:calc(13.5px * var(--ui-fs, 1));line-height:1.7}
.cp-msg.cp-user{
  align-self:flex-end;max-width:86%;padding:7px 13px;border-radius:14px 14px 4px 14px;
  background:var(--accent-soft);border:1px solid var(--accent-line);color:var(--ink);font-weight:500;
}
.cp-msg.cp-assistant{align-self:stretch;color:var(--ink-2)}
.cp-a{min-width:0;word-break:break-word}
.cp-a p{margin:0 0 8px}
.cp-a p:last-child{margin-bottom:0}
.cp-a ul,.cp-a ol{margin:4px 0 8px;padding-left:18px}
.cp-a h1,.cp-a h2,.cp-a h3,.cp-a h4{font-size:calc(13.5px * var(--ui-fs, 1));margin:8px 0 4px;color:var(--ink)}
.cp-a pre{max-width:100%;overflow:auto}
.cp-a table{max-width:100%}
/* 副驾里的待确认提案/草稿卡：窄栏下按钮自动换行，别挤出面板 */
.cp-msg.cp-assistant .dcard{margin-top:8px;border-radius:8px;padding:10px 12px}
.cp-msg.cp-assistant .dcard-t{font-size:calc(13px * var(--ui-fs, 1))}
.cp-msg.cp-assistant .dcard .dcard-a,
.cp-msg.cp-assistant .proprow-a{flex-wrap:wrap}



/* 76. 档案头部「人员基本信息」区域统一规范：按钮/标签/字段同高同圆角同字号 */
.dhead.profile-head{
  padding:16px 18px 14px!important;container-type:inline-size;
}
.dhead.profile-head .dmain{
  flex:1;min-width:0;display:flex;flex-direction:column;gap:8px;
}
.dhead.profile-head .namerow{
  gap:8px!important;align-items:center!important;min-width:0;flex-wrap:wrap!important;
}
.dhead.profile-head .dname{white-space:nowrap;flex:0 0 auto}
.dhead.profile-head .dhead-flow{
  margin-left:auto;display:flex;align-items:center;gap:8px!important;
}
.dhead.profile-head .dhead-act{
  gap:8px!important;align-items:center!important;
}
.dhead.profile-head .dhead-act .dact{
  display:flex;align-items:center;gap:8px!important;flex-wrap:wrap;margin:0;
}
.dhead.profile-head .dhead-act .btn,
.dhead.profile-head .dhead-act .stagesel{
  height:32px!important;min-height:32px!important;line-height:1!important;
  padding:0 12px!important;border-radius:8px!important;
  display:inline-flex!important;align-items:center!important;justify-content:center!important;gap:4px!important;
  font-size:calc(13px * var(--ui-fs, 1))!important;font-weight:500!important;
  box-sizing:border-box!important;vertical-align:middle;
}
.dhead.profile-head .dhead-act .btn.primary,
.dhead.profile-head .dhead-act .btn.review-pending,
.dhead.profile-head .dhead-act .btn.btn-green{
  font-weight:600!important;
}
/* 宽屏右侧副驾已有「重新分析」入口，头部兜底按钮保持按断点显隐 */
.dhead.profile-head .dhead-act .btn.ai-fallback{display:none!important}
@media (max-width:1399px){
  .dhead.profile-head .dhead-act .btn.ai-fallback{display:inline-flex!important}
}
.dhead.profile-head .dhead-flow .stagesel{
  min-width:104px!important;max-width:136px!important;
}
.dhead.profile-head .dhead-flow .btn{min-width:72px}
.dhead.profile-head .dhead-flow{min-width:0}
.dhead.profile-head .dhead-quick{width:100%;margin-left:0}
.dhead.profile-head .dhead-quick .dact{
  display:flex!important;flex-wrap:wrap!important;gap:8px!important;width:100%;
  justify-content:flex-start!important;
}
.dhead.profile-head .dhead-quick .btn{
  flex:0 1 calc(50% - 4px);min-width:0!important;width:auto;
}
.dhead.profile-head .dhead-quick .dact[data-count="1"] .btn{
  flex:1 1 100%;width:auto;min-width:0!important;
}
@container (min-width:480px){
  .dhead.profile-head .dhead-quick .dact[data-count="2"] .btn,
  .dhead.profile-head .dhead-quick .dact[data-count="3"] .btn{
    flex:1 1 0;width:auto;min-width:0!important;
  }
}
@container (min-width:700px){
  .dhead.profile-head .dhead-flow{margin-left:auto}
  .dhead.profile-head .dhead-quick{
    width:auto;margin-left:auto;flex:0 0 auto;
  }
  .dhead.profile-head .dhead-quick .dact{
    width:auto;flex-wrap:nowrap!important;justify-content:flex-end!important;
  }
  .dhead.profile-head .dhead-quick .dact .btn{
    flex:0 0 auto;width:104px;min-width:104px!important;
  }
}
.dhead.profile-head .dmeta{
  gap:8px 12px!important;align-items:center!important;
}
.dhead.profile-head .dmeta .edv{
  height:32px!important;min-height:32px!important;line-height:1!important;
  padding:0 12px!important;border-radius:999px!important;
  display:inline-flex!important;align-items:center!important;
  font-size:calc(14px * var(--ui-fs, 1))!important;
  box-sizing:border-box!important;
}
.dhead.profile-head .dmeta .chipl,
#detail .dhead.profile-head .dmeta.dmeta2 .chipl{
  height:32px!important;line-height:1!important;
  padding:0 12px!important;border-radius:8px!important;
  display:inline-flex!important;align-items:center!important;
  font-size:calc(13px * var(--ui-fs, 1))!important;
  margin:0!important;box-sizing:border-box!important;
}
.dhead.profile-head .dmeta.dmeta2{
  margin-top:4px!important;gap:8px 12px!important;
}
.dhead.profile-head .dmeta2-tags{
  gap:8px!important;align-items:center!important;
}

/* 77. 备注区域通栏显示，输入框更宽、可纵向拖动 */
.profile-layout > .note-sec{grid-column:1/-1;width:100%}
.profile-layout .note-sec textarea,
#detail .profile-layout .note-sec textarea{
  width:100%!important;max-width:none!important;min-height:96px;
  padding:10px 12px;line-height:1.7;resize:vertical;box-sizing:border-box;
}


/* 78. 档案自动保存成功：页面顶部居中小胶囊，不遮挡、不阻断持续编辑 */
.save-ok-mask{
  position:fixed;left:50%;top:16px;z-index:9999;
  transform:translate(-50%,-16px);opacity:0;pointer-events:none;
  transition:transform .22s cubic-bezier(.2,.9,.3,1.15),opacity .18s ease;
}
.save-ok-mask.on{transform:translate(-50%,0);opacity:1}
.save-ok-card{
  display:flex;flex-direction:row;align-items:center;gap:8px;
  padding:8px 16px 8px 12px;border-radius:999px;
  background:var(--surface);border:1px solid var(--line);
  box-shadow:0 8px 24px rgba(15,23,42,.16);
  white-space:nowrap;
}
.save-ok-ico{
  width:22px;height:22px;border-radius:50%;display:flex;align-items:center;justify-content:center;
  background:var(--ok-soft);color:var(--ok);flex:none;
}
.save-ok-ico svg{width:13px;height:13px}
.save-ok-txt{
  font-size:calc(13px * var(--ui-fs, 1));font-weight:600;color:var(--ink);letter-spacing:.01em;
}



/* 79. 导出完整预览弹窗：更大更宽，表格区域更高，减少横向/纵向滚动 */
.dlg.outline-dlg-modal.export-preview-modal{
  width:min(1280px, calc(100vw - 48px))!important;
  max-width:calc(100vw - 48px)!important;
  max-height:calc(100vh - 40px)!important;
  padding:24px 28px!important;
}
.dlg.export-preview-modal #edDlgBody{overflow:hidden}
.dlg.export-preview-modal .dlprev-dlg{display:flex;flex-direction:column;min-height:0}
.dlg.export-preview-modal .dlprev-wrap{
  max-height:calc(100vh - 230px)!important;min-height:340px;
}
.dlg.export-preview-modal .dlprev-table{
  min-width:960px;font-size:calc(13px * var(--ui-fs, 1));
}
.dlg.export-preview-modal .dlprev-table th,
.dlg.export-preview-modal .dlprev-table td{padding:8px 11px;max-width:420px}
.dlg.export-preview-modal .dlprev-sub{font-size:calc(13px * var(--ui-fs, 1))}
.dlg.export-preview-modal .dlprev-actions{margin-top:14px;flex:0 0 auto}
.dlg.export-preview-modal .dlprev-actions .btn{height:34px!important;padding:0 16px!important;font-size:calc(13px * var(--ui-fs, 1))!important}



/* 80. 收件箱顶部搜索与翻页 */
.mail-inbox-search{
  display:flex;align-items:center;gap:6px;flex:1;min-width:260px;max-width:600px;
}
.mail-inbox-search input{
  flex:1;min-width:0;height:34px;padding:0 12px;border-radius:9px;
  border:1px solid var(--line);background:var(--surface);color:var(--ink);
  font-size:calc(13px * var(--ui-fs, 1));
}
.mail-inbox-search input:focus{
  outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft);
}
.mail-inbox-pager{
  max-width:1360px;margin:0 auto 10px;display:flex;align-items:center;
  justify-content:space-between;gap:10px;flex-wrap:wrap;
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);
}
.mail-inbox-pager .mail-pager-acts{display:flex;gap:6px}
.mail-inbox-pager .btn.sm{height:28px;padding:0 12px;font-size:calc(12px * var(--ui-fs, 1))}
@media (max-width:760px){
  .mail-inbox-search{max-width:none;width:100%;order:3}
}

/* 81. 智能助手页：右侧候选人档案面板（打开时自动折叠左右两侧侧边栏） */
#chatView{position:relative}
.chat-cand-panel{display:none;flex-direction:column;min-width:0;min-height:0;
  background:var(--surface);border-left:1px solid var(--line);overflow:hidden}
.chat-cand-panel[hidden]{display:none!important}
#chatView#chatView.on.cand-open{
  grid-template-columns:minmax(0,1fr) minmax(520px,54%)!important;
}
#chatView#chatView.on.cand-open .chatconv,
#chatView#chatView.on.cand-open .chatside,
#chatView#chatView.on.cand-open .chathead-side,
#chatView#chatView.on.cand-open .chatmobhead,
#chatView#chatView.on.cand-open .chatconvmask{display:none!important}
#chatView#chatView.on.cand-open .chat-cand-panel{display:flex}
.chat-cand-topbar{flex:none;display:flex;align-items:center;justify-content:space-between;gap:8px;
  padding:8px 12px 8px 16px;border-bottom:1px solid var(--line);background:var(--surface)}
.chat-cand-topbar b{font-size:calc(13px * var(--ui-fs, 1));font-weight:600;color:var(--ink-2);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.chat-cand-tb-acts{display:flex;align-items:center;gap:6px;flex:none}
.chat-cand-detail-host{flex:1;min-height:0;overflow:hidden;display:flex;min-width:0}
#chatCandPanel #detail{
  flex:1;width:100%;min-width:0;min-height:0;height:100%;overflow-y:auto;
  padding:0 20px 34px;background:var(--surface);box-sizing:border-box;
}
#chatCandPanel #detail.cockpit-on{display:block!important}
#chatCandPanel #detail > .cockpit-side{display:none!important}
#chatCandPanel #detail .profile-layout{grid-template-columns:1fr!important}
#chatCandPanel #detail > *{max-width:none!important}
#chatCandPanel #detail .pinned-tabs{margin:0 -20px!important;padding:8px 20px!important}
#chatCandPanel #detail .dhead.profile-head{margin-top:10px!important}
@media (max-width:980px){
  #chatCandPanel #detail{padding:0 14px 28px}
  #chatCandPanel #detail .pinned-tabs{margin:0 -14px!important;padding:8px 14px!important}
}
/* 四六级通过高亮：原先 .honosec .cetrow.cet-pass 的选择器优先级低于
   #detail .ev / .profile-layout .ev，导致背景/圆角/内边距被覆盖成透明、
   方角、左贴边（只剩绿色边框看起来像坏掉的输入框）。这里用更高优先级恢复。 */
#detail .honosec .ev:not(.cetrow){
  background:var(--ground);border:1px solid var(--line-soft);border-left:1px solid var(--line-soft);
  border-radius:12px;padding:12px 14px;
}
#detail .honosec .ev.cetrow{
  background:var(--surface-2);border:0;border-left:0;border-radius:6px;padding:8px 12px;
}
#detail .honosec .ev.cetrow.cet-pass{
  background:var(--ok-soft);border:1px solid var(--ok-line);border-left:1px solid var(--ok-line);
  border-radius:10px;padding:8px 12px;
}
.chat-cand-head{flex:none;display:flex;align-items:center;gap:12px;padding:14px 16px;
  border-bottom:1px solid var(--line);background:var(--surface)}
.chat-cand-av{width:48px;height:48px;border-radius:12px;overflow:hidden;flex:none;
  background:var(--surface-2);display:flex;align-items:center;justify-content:center;
  font-size:calc(18px * var(--ui-fs, 1));font-weight:700;color:var(--ink-2)}
.chat-cand-av img{width:100%;height:100%;object-fit:cover;display:block}
.chat-cand-headmain{min-width:0;flex:1}
.chat-cand-name{font-size:calc(16px * var(--ui-fs, 1));font-weight:700;color:var(--ink);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chat-cand-sub{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3);margin-top:2px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chat-cand-x{flex:none;width:30px;height:30px;border-radius:8px;border:1px solid var(--line);
  background:var(--surface);color:var(--ink-3);font-size:18px;line-height:1;cursor:pointer}
.chat-cand-x:hover{background:var(--surface-2);color:var(--ink)}
.chat-cand-body{flex:1;min-height:0;overflow-y:auto;padding:14px 16px 28px;
  display:flex;flex-direction:column;gap:12px}
.chat-cand-card{background:var(--ground);border:1px solid var(--line-soft);
  border-radius:12px;padding:12px 14px;min-width:0}
.chat-cand-card h4{margin:0 0 9px;font-size:calc(12.5px * var(--ui-fs, 1));
  font-weight:600;color:var(--ink-3)}
.chat-cand-ctl{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px}
.chat-cand-ctl > label{font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-3);flex:none;min-width:42px}
.chat-cand-ctl select{height:32px;min-width:130px;max-width:100%;border:1px solid var(--line);
  border-radius:8px;background:var(--surface);color:var(--ink);padding:0 8px;
  font-size:calc(13px * var(--ui-fs, 1))}
.chat-cand-ctl .seg{flex-wrap:wrap}
.chat-cand-row{display:flex;align-items:flex-start;gap:10px;padding:5px 0;
  font-size:calc(13px * var(--ui-fs, 1));line-height:1.5}
.chat-cand-row .k{color:var(--ink-3);flex:none;min-width:62px}
.chat-cand-row .v{color:var(--ink);min-width:0;word-break:break-word;text-align:right;flex:1}
.chat-cand-note textarea{width:100%;box-sizing:border-box;min-height:84px;resize:vertical;
  border:1px solid var(--line);border-radius:10px;background:var(--surface);color:var(--ink);
  padding:9px 10px;font-size:calc(13px * var(--ui-fs, 1));line-height:1.55;font-family:inherit}
.chat-cand-note textarea:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.chat-cand-note-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:8px}
.chat-cand-acts{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.msg-cands{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:10px}
.msg-cands-lbl{font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-3)}
.msg-cand-chip{display:inline-flex;align-items:center;gap:3px;height:28px;padding:0 10px;
  border-radius:999px;border:1px solid var(--accent-line);background:var(--accent-soft);
  color:var(--accent-ink);font-size:calc(12.5px * var(--ui-fs, 1));font-weight:500;cursor:pointer}
.msg-cand-chip:hover{background:var(--accent-hi)}
@media (max-width:980px){
  #chatView#chatView.on.cand-open{grid-template-columns:1fr!important}
  #chatView#chatView.on.cand-open .chatwrap{display:none!important}
  #chatView#chatView.on.cand-open .chat-cand-panel{border-left:0}
}

/* ==========================================================================
   82. 页面布局与视觉重心精修（顶栏平衡 / 单主色克制 / 详情三栏比例 / 概览紧致化）
   ========================================================================== */

/* 82.3 候选人详情页：收窄右侧候选人助手栏，把阅读空间还给中间档案 */
@media (min-width:1400px){
  .cockpit-on{
    grid-template-columns:minmax(0, 1fr) clamp(304px, 21vw, 340px)!important;
    gap:18px!important;
  }
}
.cockpit-on > .cockpit-side{
  padding:14px 16px 24px!important;
  background:var(--nav)!important;border-left:1px solid var(--line-soft)!important;
}
.cockpit-side-in{gap:12px!important}
.copilot-head{padding:0 0 8px!important;border-bottom:1px solid var(--line-soft)}
.copilot-acts{
  display:grid!important;grid-template-columns:repeat(2, minmax(0, 1fr))!important;
  gap:6px!important;
}
.copilot-act{
  height:32px!important;border-radius:8px!important;padding:0 9px!important;
  font-size:calc(12px * var(--ui-fs, 1))!important;font-weight:500!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;
  color:var(--ink-2)!important;box-shadow:none!important;
}
.copilot-act:hover{
  background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important;
}
/* 取消「重新分析」的高饱和纯蓝填充，避免与中间「推进初筛通过」抢焦点 */
.copilot-act.act-reanalyze{
  background:var(--surface)!important;border:1px solid var(--accent-line)!important;
  color:var(--accent-ink)!important;box-shadow:none!important;
}
.copilot-act.act-reanalyze:hover{
  background:var(--accent-soft)!important;border-color:var(--accent)!important;color:var(--accent-ink)!important;
}
:root[data-theme="dark"] .copilot-act.act-reanalyze{
  background:rgba(59,130,246,.12)!important;border-color:rgba(96,165,250,.32)!important;color:#93c5fd!important;
}

/* 82.4 候选人头部操作区：去黄/绿/蓝/白四色拼盘，仅保留「推进初筛通过」为唯一主蓝 CTA */
.dhead.profile-head .dhead-act .btn.review-pending,
.dhead.profile-head .dhead-act .btn.btn-green{
  background:var(--surface)!important;border:1px solid var(--line)!important;
  color:var(--ink-2)!important;font-weight:500!important;box-shadow:none!important;
}
.dhead.profile-head .dhead-act .btn.review-pending:hover,
.dhead.profile-head .dhead-act .btn.btn-green:hover{
  background:var(--surface-2)!important;border-color:var(--line-2)!important;color:var(--ink)!important;
}
.dhead.profile-head .dhead-act .btn.review-pending::before{
  content:'';display:inline-block;width:6px;height:6px;border-radius:50%;
  background:#f59e0b;margin-right:6px;vertical-align:1px;
}

/* ==========================================================================
   83. 融合定稿布局：方案 1 内嵌预览 + 方案 2 进度条 + 方案 3 简历/相似卡 & Tab 副驾
   ========================================================================== */

/* 83.1 修复「名单」按钮位置：始终贴在顶栏最左侧，绝不飞到屏幕右上角 */
body.copilot-expand #btnListToggle{
  position:static!important;right:auto!important;top:auto!important;
  order:-1!important;display:inline-flex!important;align-items:center;gap:5px;
  height:32px!important;padding:0 10px!important;
}

/* 83.2 候选人头部：彻底干掉 2x2 巨型按钮，收口为单行精致操作条 + 紧致头像 */
.dhead.profile-head{
  /* 头像与姓名行顶部对齐（居中/拉伸都会让头像跑偏或过大） */
  padding:14px 16px!important;gap:14px!important;align-items:flex-start!important;
}
.dhead.profile-head .av-lg{
  width:120px!important;height:120px!important;align-self:flex-start!important;
  min-width:0!important;flex:0 0 auto!important;border-radius:12px!important;
  font-size:calc(40px * var(--ui-fs, 1))!important;
}
.dhead.profile-head .dhead-act{
  margin-top:0!important;
}
.dhead.profile-head .dhead-act .dact{
  display:flex!important;flex-wrap:wrap!important;align-items:center!important;
  justify-content:flex-end!important;gap:6px!important;width:auto!important;
}
.dhead.profile-head .dhead-act .btn,
.dhead.profile-head .dhead-act .stagesel{
  flex:none!important;width:auto!important;min-width:0!important;
  height:32px!important;padding:0 12px!important;border-radius:8px!important;
  font-size:calc(12.5px * var(--ui-fs, 1))!important;
}
.dhead.profile-head .dhead-act .btn.primary{
  padding:0 15px!important;font-weight:600!important;
}

/* 83.3 方案 2 风格横向进度条：圆角卡片容器 + 完成对勾 + 当前双环高亮 */
.hireprog{
  background:var(--surface)!important;border:1px solid var(--line)!important;
  border-radius:12px!important;padding:12px 18px!important;margin:10px 0 12px!important;
}
.hireprog .hp-steps{
  display:flex;align-items:flex-start;justify-content:space-between;gap:0;
}
.hireprog .hp-step{
  position:relative;flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;min-width:0;
}
.hireprog .hp-step::before,
.hireprog .hp-step::after{
  content:'';position:absolute;top:9px;height:1.5px;background:var(--line);z-index:0;
}
.hireprog .hp-step::before{left:0;right:50%}
.hireprog .hp-step::after{left:50%;right:0}
.hireprog .hp-step.first::before{display:none}
.hireprog .hp-step.last::after{display:none}
.hireprog .hp-step.passed::before,
.hireprog .hp-step.passed::after,
.hireprog .hp-step.current::before{background:#94a3b8}
.hireprog .hp-dot{
  position:relative;z-index:1;width:20px!important;height:20px!important;border-radius:50%!important;
  background:var(--surface)!important;border:1.5px solid #cbd5e1!important;
  display:inline-flex;align-items:center;justify-content:center;
  box-shadow:none!important;font-style:normal;font-size:11px;font-weight:700;color:#fff;
}
.hireprog .hp-dot svg{
  width:11px;height:11px;fill:none;stroke:#ffffff;stroke-width:2.2;
  stroke-linecap:round;stroke-linejoin:round;
}
.hireprog .hp-step.passed .hp-dot{
  background:#64748b!important;border-color:#64748b!important;
}
.hireprog .hp-step.current .hp-dot{
  background:#2563eb!important;border:3px solid var(--surface)!important;
  box-shadow:0 0 0 2px #2563eb!important;
}
.hireprog .hp-step.rejected .hp-dot{
  background:#dc2626!important;border-color:#dc2626!important;box-shadow:none!important;
}
.hireprog .hp-label{
  font-size:calc(12px * var(--ui-fs, 1))!important;color:var(--ink-3)!important;
  font-weight:450;white-space:nowrap;line-height:1.25;
}
.hireprog .hp-step.passed .hp-label{color:var(--ink-2)!important;font-weight:500}
.hireprog .hp-step.current .hp-label{color:var(--ink)!important;font-weight:650!important}
.hireprog .hp-ok{font-style:normal;color:#16a34a;font-weight:700;margin-left:1px}
.hireprog .hp-cur-tag{font-style:normal;font-size:calc(11px * var(--ui-fs, 1));color:var(--accent-ink);font-weight:500}

/* 83.4 方案 1 + 方案 3 融合「简历」模块：双列质控/要点卡 + 内嵌原件预览 */
.sr-only{
  position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;
  clip:rect(0,0,0,0);white-space:nowrap;border:0;
}
.resume-suite{padding:0!important;border:0!important;background:transparent!important;box-shadow:none!important}
.resume-meta-grid{
  display:grid;grid-template-columns:repeat(2, minmax(0, 1fr));gap:12px;margin-bottom:14px;
}
@media (max-width:860px){.resume-meta-grid{grid-template-columns:1fr}}
.rm-card{
  background:var(--surface);border:1px solid var(--line);border-radius:12px;
  padding:14px 16px;display:flex;flex-direction:column;gap:8px;min-width:0;
}
.rm-card-h{
  font-size:calc(13.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink);
  padding-bottom:8px;border-bottom:1px solid var(--line-soft);
}
.rm-file-pill{
  display:inline-flex;align-items:center;gap:7px;max-width:100%;
  padding:7px 11px;border-radius:8px;background:var(--ground);border:1px solid var(--line);
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink);font-weight:500;
}
.rm-file-pill svg{
  width:15px;height:15px;flex:none;fill:none;stroke:var(--ink-3);stroke-width:1.8;
  stroke-linecap:round;stroke-linejoin:round;
}
.rm-file-pill span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rm-kv{
  display:flex;align-items:baseline;justify-content:space-between;gap:10px;
  font-size:calc(12.5px * var(--ui-fs, 1));
}
.rm-kv span{color:var(--ink-3);flex:none}
.rm-kv b{color:var(--ink);font-weight:500;text-align:right;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rm-bullets{
  margin:0;padding-left:16px;display:flex;flex-direction:column;gap:5px;
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);line-height:1.5;
}
.rm-bullets b{color:var(--ink);font-weight:600}
.rm-card .rawbox{margin-top:auto}

/* 内嵌原件预览器（PDF / 图片 / 纯文本，直接页内查看不跳新页） */
.resume-preview-card{
  background:var(--surface);border:1px solid var(--line);border-radius:12px;overflow:hidden;
}
.resume-preview-card .rp-head{
  display:flex;align-items:center;justify-content:space-between;gap:10px;
  padding:9px 14px;background:var(--nav);border-bottom:1px solid var(--line-soft);
}
.resume-preview-card .rp-title{
  display:inline-flex;align-items:center;gap:7px;min-width:0;
  font-size:calc(12.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink);
}
.resume-preview-card .rp-title svg{
  width:15px;height:15px;flex:none;fill:none;stroke:var(--ink-3);stroke-width:1.8;
  stroke-linecap:round;stroke-linejoin:round;
}
.resume-preview-card .rp-title span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.resume-preview-card .rp-acts{display:flex;align-items:center;gap:6px;flex:none}
.resume-preview-card .rp-stage{
  height:560px;background:var(--ground);overflow:auto;position:relative;
  transition:height .2s var(--ease);
}
.resume-preview-card.is-tall .rp-stage{height:82vh}
.resume-embed-frame{width:100%;height:100%;border:0;display:block;background:#ffffff}
.rp-img-wrap{padding:16px;text-align:center}
.resume-embed-img{max-width:100%;height:auto;border-radius:8px;box-shadow:0 2px 12px rgba(9,9,11,.08)}
.resume-embed-text{
  margin:0;padding:18px 22px;font-family:var(--font-ui);
  font-size:calc(13px * var(--ui-fs, 1));line-height:1.75;color:var(--ink);
  white-space:pre-wrap;word-break:break-word;background:var(--surface);min-height:100%;box-sizing:border-box;
}
.rp-loading{
  height:100%;display:flex;align-items:center;justify-content:center;gap:8px;
  color:var(--ink-3);font-size:calc(13px * var(--ui-fs, 1));
}
.rp-spin{
  width:16px;height:16px;border-radius:50%;border:2px solid var(--line);
  border-top-color:var(--accent);animation:rpSpin .7s linear infinite;
}
@keyframes rpSpin{to{transform:rotate(360deg)}}

/* 83.5 右侧锁宽 Tab 化副驾（候选人助手 | 相似候选人）+ 方案 3 相似候选人独立卡片 */
@media (min-width:1101px){
  /* 收起名单/展开对话时也锁死右侧最大宽度，绝不再拉成 700px+ 巨型宽栏 */
  body.copilot-expand .cockpit-on{
    grid-template-columns:minmax(0, 1fr) clamp(380px, 32vw, 480px)!important;
    gap:18px!important;
  }
}
.copilot-seg{
  display:grid;grid-template-columns:repeat(2, minmax(0, 1fr));gap:3px;
  padding:3px;border-radius:10px;background:var(--surface-2);border:1px solid var(--line-soft);
  flex:none;
}
.copilot-seg .cseg-btn{
  height:30px;border:0;border-radius:7px;background:transparent;
  color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1));font-weight:500;
  cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:4px;
  transition:background-color .14s var(--ease),color .14s var(--ease),box-shadow .14s var(--ease);
}
.copilot-seg .cseg-btn:hover{color:var(--ink)}
.copilot-seg .cseg-btn.on{
  background:var(--surface);color:var(--ink);font-weight:600;
  box-shadow:0 1px 2px rgba(9,9,11,.06);
}
.copilot-seg .cseg-btn em{font-style:normal;font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3)}
.copilot-pane{
  flex:1 1 auto;min-height:0;display:flex;flex-direction:column;gap:10px;overflow:hidden;
}
.copilot-pane[hidden]{display:none!important}
.copilot-spacer{flex:1 1 auto;min-height:8px}
.cockpit-similar{
  border-top:0!important;padding-top:0!important;margin-top:0!important;
}
.sim-pane-head{
  font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);padding:2px 2px 0;
}
.cockpit-similar .sim-body{flex:1 1 auto;min-height:0;overflow-y:auto;padding-right:2px}
.cockpit-similar .sim-list{display:flex;flex-direction:column;gap:8px}

/* 方案 3 相似候选人独立卡片 */
.sim-item.sim-card-v2{
  display:grid!important;grid-template-columns:34px minmax(0, 1fr) auto!important;
  align-items:flex-start!important;gap:10px!important;
  padding:11px 12px!important;border-radius:11px!important;
  background:var(--surface)!important;border:1px solid var(--line)!important;
  cursor:default!important;transition:border-color .14s var(--ease),box-shadow .14s var(--ease);
}
.sim-item.sim-card-v2:hover{border-color:var(--line-2)!important;box-shadow:0 2px 6px rgba(9,9,11,.04)}
.sim-item.sim-card-v2.on{border-color:var(--accent-line)!important;background:var(--accent-soft)!important}
.sim-card-v2 .sim-av{
  width:34px;height:34px;border-radius:50%;background:var(--surface-2);
  color:var(--ink-2);font-size:calc(13px * var(--ui-fs, 1));font-weight:600;
  display:flex;align-items:center;justify-content:center;flex:none;
}
.sim-card-v2 .sim-main{min-width:0;display:flex;flex-direction:column;gap:3px}
.sim-card-v2 .sim-top{display:flex;align-items:center;gap:6px;min-width:0}
.sim-card-v2 .sim-name{
  font-size:calc(13.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
}
.sim-card-v2 .sim-score{
  position:static!important;right:auto!important;top:auto!important;
  flex:none;padding:1px 6px;border-radius:6px;
  background:var(--surface-2);color:var(--ink-2);
  font-size:calc(11px * var(--ui-fs, 1));font-weight:600;
}
.sim-card-v2 .sim-meta{
  font-size:calc(12px * var(--ui-fs, 1));color:var(--ink-2);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
}
.sim-card-v2 .sim-why{
  font-size:calc(11.5px * var(--ui-fs, 1));color:var(--ink-3);line-height:1.4;
}
.sim-card-v2 .sim-acts{
  display:flex;flex-direction:column;gap:4px;flex:none;
}
.sim-card-v2 .sim-btn{
  height:25px;padding:0 9px;border-radius:6px;border:1px solid var(--line);
  background:var(--surface);color:var(--ink-2);
  font-size:calc(11.5px * var(--ui-fs, 1));font-weight:500;cursor:pointer;white-space:nowrap;
}
.sim-card-v2 .sim-btn:hover{background:var(--surface-2);color:var(--ink);border-color:var(--line-2)}
.sim-card-v2 .sim-btn.on{background:var(--accent);border-color:var(--accent);color:#ffffff}
.sim-card-v2 .sim-btn.ghost{border-color:transparent;background:transparent;color:var(--ink-3)}
.sim-card-v2 .sim-btn.ghost:hover{background:var(--surface-2);color:var(--ink)}
/* ==========================================================================
   84. 详情页反馈精修：AI 助手身份 / 无边框大输入框 / 活动记录时间线 /
       概览分析方式提示 / 简历内嵌预览加高
   ========================================================================== */

/* 84.1 右侧 AI 候选人助手：去掉生硬边框，补上 AI 品牌头与空态引导 */
.cockpit-on > .cockpit-side{
  background:var(--surface)!important;
  border-left:0!important;
  padding:14px 16px 22px!important;
}
.copilot-seg{
  background:transparent!important;border:0!important;padding:0!important;gap:4px!important;
}
.copilot-seg .cseg-btn{
  height:34px!important;border-radius:10px!important;gap:6px!important;
  color:var(--ink-3)!important;
}
.copilot-seg .cseg-btn.on{
  background:var(--accent-soft)!important;color:var(--accent-ink)!important;
  font-weight:600!important;box-shadow:none!important;
}
.copilot-seg .cseg-btn .cseg-ai-ic{
  display:inline-flex;align-items:center;justify-content:center;
  width:14px;height:14px;color:#6366f1;
}
.cseg-ai-ic svg{width:14px;height:14px;display:block}
.copilot-head{
  display:flex!important;align-items:center!important;gap:10px!important;
  padding:4px 2px 10px!important;border-bottom:0!important;
}
.copilot-brand-ic{
  width:34px;height:34px;border-radius:11px;flex:none;
  display:inline-flex;align-items:center;justify-content:center;
  color:#ffffff;background:linear-gradient(135deg,#6366f1,#2563eb);
  box-shadow:0 4px 10px rgba(37,99,235,.18);
}
.copilot-brand-ic svg{width:18px;height:18px;display:block}
.copilot-title{
  font-size:calc(15px * var(--ui-fs, 1))!important;font-weight:650!important;
  line-height:1.3!important;color:var(--ink)!important;
}
.copilot-sub{margin-top:2px!important}
.copilot-empty{
  flex:1 1 auto;min-height:0;display:flex;flex-direction:column;
  align-items:center;justify-content:center;gap:8px;padding:16px 10px 20px;
  text-align:center;
}
.copilot-empty[hidden]{display:none!important}
.copilot-empty-orb{
  width:48px;height:48px;border-radius:16px;
  display:flex;align-items:center;justify-content:center;
  color:#ffffff;background:linear-gradient(135deg,#6366f1,#2563eb);
  box-shadow:0 6px 16px rgba(37,99,235,.22);margin-bottom:2px;
}
.copilot-empty-orb svg{width:25px;height:25px;display:block}
.copilot-empty-title{
  font-size:calc(14px * var(--ui-fs, 1));font-weight:650;color:var(--ink);
}
.copilot-empty-desc{
  max-width:280px;font-size:calc(12.5px * var(--ui-fs, 1));
  line-height:1.65;color:var(--ink-3);
}
.copilot-empty-asks{display:flex;flex-wrap:wrap;justify-content:center;gap:6px;margin-top:4px}
.copilot-ask-chip{
  height:30px;padding:0 11px;border-radius:999px;
  border:1px solid var(--line);background:var(--surface);
  color:var(--ink-2);font:inherit;font-size:calc(12px * var(--ui-fs, 1));
  cursor:pointer;transition:background-color .14s var(--ease),border-color .14s var(--ease),color .14s var(--ease);
}
.copilot-ask-chip:hover{
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
}
.copilot-ask{gap:8px!important;align-items:center!important}
.copilot-ask input{
  flex:1;min-width:0;height:60px!important;padding:0 18px!important;
  border:0!important;border-radius:18px!important;
  background:var(--surface-2)!important;
  font-size:calc(14px * var(--ui-fs, 1))!important;color:var(--ink)!important;
  box-shadow:none!important;
}
.copilot-ask input::placeholder{color:var(--ink-3)}
.copilot-ask input:focus{
  outline:none!important;border:0!important;
  box-shadow:0 0 0 3px var(--accent-soft)!important;background:var(--surface)!important;
}
.copilot-send{
  width:50px!important;height:50px!important;border-radius:16px!important;
}
.copilot-send svg{width:18px!important;height:18px!important}
@media (min-width:1101px){
  body.copilot-expand .copilot-ask input{height:62px!important}
}

/* 84.2 活动记录 / 动态：卡片头 + 时间线圆点 */
.audit-host{font-size:calc(13px * var(--ui-fs, 1));color:var(--ink-3)}
.audit-card{
  background:var(--surface);border:1px solid var(--line);border-radius:12px;overflow:hidden;
}
.audit-card-head{
  display:flex;align-items:center;justify-content:space-between;gap:10px;
  list-style:none;cursor:pointer;user-select:none;
  padding:11px 16px;background:var(--surface-2);
  font-size:calc(13.5px * var(--ui-fs, 1));font-weight:600;color:var(--ink);
}
.audit-card-head::-webkit-details-marker{display:none}
.audit-card-head:hover{background:var(--line-soft)}
.audit-chev{
  width:18px;height:18px;flex:none;display:inline-flex;align-items:center;justify-content:center;
  color:var(--ink-3);transition:transform .15s ease;
}
.audit-chev svg{
  width:14px;height:14px;fill:none;stroke:currentColor;stroke-width:2;
  stroke-linecap:round;stroke-linejoin:round;
}
.audit-card:not([open]) .audit-chev{transform:rotate(180deg)}
.audit-tl{padding:7px 16px 10px}
.audit-tl-row{
  position:relative;display:flex;align-items:flex-start;gap:10px;
  padding:8px 0 8px 16px;
  font-size:calc(12.5px * var(--ui-fs, 1));line-height:1.55;
}
.audit-tl-row:not(:last-child)::before{
  content:'';position:absolute;left:3px;top:18px;bottom:-8px;width:1px;
  background:var(--line);
}
.audit-tl-dot{
  position:absolute;left:0;top:14px;width:7px;height:7px;border-radius:50%;
  background:#cbd5e1;border:1px solid #94a3b8;box-sizing:border-box;
}
.audit-tl-time{
  flex:0 0 auto;color:var(--ink-2);white-space:nowrap;
  font-variant-numeric:tabular-nums;
}
.audit-tl-text{flex:1 1 auto;min-width:0;color:var(--ink);word-break:break-word}
.audit-tl-text b{font-weight:600}
.audit-empty{
  padding:14px 16px;color:var(--ink-3);font-size:calc(12.5px * var(--ui-fs, 1));
}

/* 84.3 概览页：分析方式提示（模型分析 / 规则分析），不再显示置信度 */
.analysis-mode-sec{margin:2px 0 10px}
.analysis-mode-tip{
  display:flex;align-items:center;gap:8px;flex-wrap:wrap;
  padding:9px 12px;border-radius:10px;
  background:var(--ground);border:1px solid var(--line-soft);
  font-size:calc(12.5px * var(--ui-fs, 1));color:var(--ink-2);
}
.am-dot{width:7px;height:7px;border-radius:50%;background:#94a3b8;flex:none}
.am-label{color:var(--ink-3)}
.am-val{font-weight:600;color:var(--ink)}
.am-desc{color:var(--ink-3);font-weight:400}
.analysis-mode-tip.is-model{
  background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);
}
.analysis-mode-tip.is-model .am-dot{background:var(--accent)}
.analysis-mode-tip.is-model .am-label,.analysis-mode-tip.is-model .am-desc{color:var(--accent-ink);opacity:.78}
.analysis-mode-tip.is-model .am-val{color:var(--accent-ink)}
.analysis-mode-tip.is-rule{
  background:var(--warn-soft);border-color:var(--warn-line);color:var(--warn-ink);
}
.analysis-mode-tip.is-rule .am-dot{background:var(--warn)}
.analysis-mode-tip.is-rule .am-label,.analysis-mode-tip.is-rule .am-desc{color:var(--warn-ink);opacity:.78}
.analysis-mode-tip.is-rule .am-val{color:var(--warn-ink)}

/* 84.4 简历内嵌预览稍微加高 */
.resume-preview-card .rp-stage{height:640px}
.resume-preview-card.is-tall .rp-stage{height:88vh}

/* 84.5 相似候选人卡片：恢复整卡可点（后台打开对比、不跳转刷新） */
.sim-item.sim-card-v2{cursor:pointer!important}
.sim-card-v2 .sim-acts{align-items:center;justify-content:center}
.sim-card-v2 .sim-score{white-space:nowrap}
.sim-card-v2:focus-visible{outline:2px solid var(--accent);outline-offset:1px}

/* 84.6 进度条终止节点：用统一的 SVG × 图标，去掉旧样式 ::after 造成的双 × */
.hireprog .hp-step.rejected .hp-dot,
.hireprog .hp-step.rejected.current .hp-dot{
  transform:none!important;background:#dc2626!important;border-color:#dc2626!important;
  box-shadow:0 0 0 2px rgba(220,38,38,.16)!important;
}
.hireprog .hp-step.rejected .hp-dot::after{content:none!important;display:none!important}
.hireprog .hp-step.rejected .hp-dot svg{
  width:11px;height:11px;fill:none;stroke:#ffffff;stroke-width:2.2;
  stroke-linecap:round;stroke-linejoin:round;display:block;
}

/* 84.7 右侧「重新分析」按钮增强为主操作，提醒仅非模型分析时显示 */
.copilot-act.act-reanalyze{
  background:var(--accent)!important;border-color:var(--accent)!important;
  color:#ffffff!important;font-weight:600!important;
  box-shadow:0 2px 6px rgba(37,99,235,.18)!important;
}
.copilot-act.act-reanalyze:hover{
  background:var(--accent-hover)!important;border-color:var(--accent-hover)!important;
  color:#ffffff!important;
}
:root[data-theme="dark"] .copilot-act.act-reanalyze{
  background:#2563eb!important;border-color:#2563eb!important;color:#ffffff!important;
}
:root[data-theme="dark"] .copilot-act.act-reanalyze:hover{
  background:#3b82f6!important;border-color:#3b82f6!important;color:#ffffff!important;
}

/* 84.8 相似候选人头像 + 右侧输入框更高与底部留白 */
.sim-card-v2 .sim-av{position:relative;overflow:hidden}
.sim-card-v2 .sim-av img{
  position:absolute;inset:0;width:100%;height:100%;object-fit:cover;
  opacity:0;transition:opacity .15s ease;
}
.sim-card-v2 .sim-av img.in{opacity:1}
.cockpit-on > .cockpit-side{padding-bottom:34px!important}
.copilot-ask{padding-bottom:2px}
.copilot-ask input{
  height:72px!important;padding:0 20px!important;border-radius:22px!important;
  font-size:calc(14.5px * var(--ui-fs, 1))!important;
}
.copilot-send{width:56px!important;height:56px!important;border-radius:18px!important}
.copilot-send svg{width:19px!important;height:19px!important}
@media (min-width:1101px){
  body.copilot-expand .copilot-ask input{height:74px!important}
}

/* 84.9 右侧 AI 输入框：对齐主聊天 composer（白底细边圆角大卡片 + 多行输入 + 圆形发送键） */
.cockpit-on > .cockpit-side{padding-bottom:40px!important}
.copilot-ask{display:block!important;padding:2px 0 0!important}
.copilot-ask-card{
  display:flex;flex-direction:column;gap:4px;min-width:0;
  padding:10px 10px 8px 12px;
  background:#ffffff;border:1px solid #e2e5ea;border-radius:18px;
  box-shadow:0 2px 10px rgba(15,23,42,.05),0 1px 2px rgba(15,23,42,.03);
  transition:border-color .18s var(--ease),box-shadow .18s var(--ease);
}
.copilot-ask-card:hover{border-color:#cfd5df}
.copilot-ask-card:focus-within{
  border-color:#93b4fb;
  box-shadow:0 0 0 4px rgba(37,99,235,.09),0 2px 10px rgba(15,23,42,.05);
}
.copilot-ask textarea{
  width:100%;min-height:72px;max-height:150px;margin:0;padding:2px 4px;
  border:0!important;border-radius:0;background:transparent!important;
  box-shadow:none!important;outline:none!important;resize:none;
  font:inherit;font-size:calc(14px * var(--ui-fs, 1));line-height:1.6;
  color:var(--ink);overflow-y:auto;box-sizing:border-box;
}
.copilot-ask textarea::placeholder{color:var(--ink-3)}
.copilot-ask-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:34px}
.copilot-ask-hint{font-size:calc(11px * var(--ui-fs, 1));color:var(--ink-3);padding-left:2px}
.copilot-ask .copilot-send{
  width:36px!important;height:36px!important;min-width:36px!important;min-height:36px!important;
  margin:0;border:0!important;border-radius:50%!important;padding:0!important;
  display:inline-flex!important;align-items:center!important;justify-content:center!important;
  background:var(--accent)!important;color:#ffffff!important;
  box-shadow:0 2px 6px rgba(37,99,235,.22)!important;
}
.copilot-ask .copilot-send:hover{background:var(--accent-hover)!important;color:#ffffff!important}
.copilot-ask .copilot-send:active{transform:scale(.93)}
.copilot-ask .copilot-send svg{width:17px!important;height:17px!important}
:root[data-theme="dark"] .copilot-ask-card{
  background:#18181b;border-color:#303238;
  box-shadow:0 2px 12px rgba(0,0,0,.35);
}
:root[data-theme="dark"] .copilot-ask-card:hover{border-color:#3f424a}
:root[data-theme="dark"] .copilot-ask-card:focus-within{
  border-color:#3b82f6;box-shadow:0 0 0 4px rgba(59,130,246,.15);
}

/* 84.10 进度条：去掉外层卡片框线，末节点（待入职）后不再画横线 */
.hireprog{
  background:transparent!important;border:0!important;border-radius:0!important;
  box-shadow:none!important;padding:6px 0!important;
}
.hireprog .hp-steps::after{display:none!important;content:none!important}
.hireprog .hp-step.last::after{display:none!important;content:none!important}

/* 84.11 进度条连接线精确到节点中心，修正旧规则 width:100% 溢出与垂直偏移 */
.hireprog .hp-step{padding-top:0!important;gap:8px!important}
.hireprog .hp-step::before,
.hireprog .hp-step::after{
  top:9.25px!important;height:1.5px!important;width:auto!important;
}
.hireprog .hp-step::before{left:0!important;right:50%!important}
.hireprog .hp-step::after{left:50%!important;right:0!important}
.hireprog .hp-step.first::before{display:none!important}
.hireprog .hp-step.last::after{display:none!important}
.hireprog .hp-label{margin-top:0!important}

/* 84.12 相似候选人直接跳转卡片：去掉对比按钮/选中态，右侧显示进入箭头 */
.sim-card-v2 .sim-go{
  align-self:center;display:inline-flex;align-items:center;justify-content:center;
  width:20px;height:20px;flex:none;color:var(--ink-3);
  font-size:calc(20px * var(--ui-fs, 1));line-height:1;font-weight:400;
  transition:color .14s var(--ease),transform .14s var(--ease);
}
.sim-item.sim-card-v2:hover .sim-go{color:var(--accent-ink);transform:translateX(2px)}

/* 84.13 未复核按钮整体淡黄色（不再白底+小黄点） */
.dhead.profile-head .dhead-act .btn.review-pending{
  background:#fef3c7!important;border:1px solid #fde68a!important;
  color:#b45309!important;font-weight:600!important;box-shadow:none!important;
}
.dhead.profile-head .dhead-act .btn.review-pending:hover{
  background:#fde68a!important;border-color:#fcd34d!important;color:#92400e!important;
}
.dhead.profile-head .dhead-act .btn.review-pending::before{background:#f59e0b!important}
:root[data-theme="dark"] .dhead.profile-head .dhead-act .btn.review-pending{
  background:rgba(245,158,11,.18)!important;border-color:rgba(251,191,36,.38)!important;
  color:#fcd34d!important;
}
:root[data-theme="dark"] .dhead.profile-head .dhead-act .btn.review-pending:hover{
  background:rgba(245,158,11,.28)!important;border-color:rgba(251,191,36,.55)!important;
  color:#fde68a!important;
}

/* 84.14 档位并入岗位后的下拉选择；头部信息行字体放大加粗 */
.dhead.profile-head .dmeta{
  font-size:calc(17px * var(--ui-fs, 1))!important;font-weight:600!important;
}
.dhead.profile-head .dmeta .chipl,
#detail .dhead.profile-head .dmeta .chipl{
  font-size:calc(17px * var(--ui-fs, 1))!important;font-weight:700!important;
  height:36px!important;min-height:36px!important;color:var(--ink)!important;
}
.dhead.profile-head .dmeta .chipl.jchip.none{color:var(--warn)!important}
.dhead.profile-head .dmeta .edv{
  font-size:calc(16.5px * var(--ui-fs, 1))!important;font-weight:650!important;
  height:36px!important;min-height:36px!important;color:var(--ink)!important;
}
.dhead.profile-head .dmeta .edv.empty{color:var(--ink-2)!important;font-weight:550!important}
.tierwrap{position:relative;display:inline-flex;align-items:center}
.tierwrap::after{
  content:'';position:absolute;right:10px;top:50%;width:6px;height:6px;
  border-right:1.8px solid var(--ink-3);border-bottom:1.8px solid var(--ink-3);
  transform:translateY(-70%) rotate(45deg);pointer-events:none;
}
.dmeta .tiersel{
  appearance:none;-webkit-appearance:none;-moz-appearance:none;
  height:36px;padding:0 28px 0 12px;margin:0;box-sizing:border-box;
  border:1px solid var(--line);border-radius:9px;background:var(--surface-2);
  font-family:inherit;font-size:calc(17px * var(--ui-fs, 1))!important;
  font-weight:700!important;line-height:1.2;color:var(--ink);cursor:pointer;
  transition:border-color .14s var(--ease),background-color .14s var(--ease);
}
.dmeta .tiersel:hover{border-color:var(--accent-line);background:var(--accent-soft);color:var(--accent-ink)}
.dmeta .tiersel:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.dmeta .tiersel:disabled{opacity:.55;cursor:not-allowed}
:root[data-theme="dark"] .dmeta .tiersel{background:#23242a;border-color:#3a3c44;color:#f4f4f5}

/* 84.15 右侧页签切换按钮更明显：分段容器 + 未选中白底描边按钮 + 选中实心蓝 */
.copilot-seg{
  background:var(--surface-2)!important;border:1px solid var(--line)!important;
  border-radius:12px!important;padding:4px!important;gap:4px!important;
}
.copilot-seg .cseg-btn{
  height:36px!important;border-radius:9px!important;
  background:var(--surface)!important;border:1px solid var(--line-soft)!important;
  color:var(--ink-2)!important;font-size:calc(13px * var(--ui-fs, 1))!important;
  font-weight:600!important;gap:5px!important;
  box-shadow:none!important;
}
.copilot-seg .cseg-btn:hover{
  background:var(--surface)!important;border-color:var(--accent-line)!important;
  color:var(--accent-ink)!important;
}
.copilot-seg .cseg-btn.on{
  background:var(--accent)!important;border-color:var(--accent)!important;
  color:#ffffff!important;font-weight:700!important;
  box-shadow:0 2px 6px rgba(37,99,235,.24)!important;
}
.copilot-seg .cseg-btn.on:hover{
  background:var(--accent-hover)!important;border-color:var(--accent-hover)!important;
  color:#ffffff!important;
}
.copilot-seg .cseg-btn.on .cseg-ai-ic{color:#ffffff!important}
.copilot-seg .cseg-btn .cseg-ai-ic{color:var(--accent-ink)}
.copilot-seg .cseg-btn em{color:inherit!important;opacity:.82}

/* 84.16 性别与档位下拉去掉底色/边框，和岗位按钮保持一致（纯文字 + 下拉箭头） */
.dhead.profile-head .dmeta .dfacts .edv{
  background:transparent!important;border-color:transparent!important;
  padding:0 2px!important;height:36px!important;min-height:36px!important;
  font-size:calc(17px * var(--ui-fs, 1))!important;font-weight:700!important;
  color:var(--ink)!important;display:inline-flex!important;align-items:center!important;
}
.dhead.profile-head .dmeta .dfacts .edv:hover{
  background:transparent!important;border-color:transparent!important;
  color:var(--accent-ink)!important;text-decoration:underline;
}
.dhead.profile-head .dmeta .dfacts .edv.empty{color:var(--ink-2)!important;font-weight:600!important}
.dhead.profile-head .dmeta .dfacts .edv.empty:hover{color:var(--accent-ink)!important}
.dmeta .tiersel{
  background:transparent!important;border-color:transparent!important;
  padding:0 20px 0 4px!important;
  font-size:calc(17px * var(--ui-fs, 1))!important;font-weight:700!important;
  color:var(--ink)!important;
}
.dmeta .tiersel:hover{
  background:transparent!important;border-color:transparent!important;
  color:var(--accent-ink)!important;
}
.dmeta .tiersel:focus{
  background:transparent!important;border-color:transparent!important;
  box-shadow:0 0 0 3px var(--accent-soft)!important;border-radius:6px!important;
}
.dmeta .tierwrap::after{right:6px}
:root[data-theme="dark"] .dmeta .tiersel{background:transparent!important;border-color:transparent!important;color:#f4f4f5}
:root[data-theme="dark"] .dmeta .tiersel:hover{color:var(--accent-ink)!important}

/* 84.17 电话与邮箱也改为无底色纯文字，与岗位/性别/档位保持一致 */
.dhead.profile-head .dmeta .dcontact .edv{
  background:transparent!important;border-color:transparent!important;
  padding:0 2px!important;height:36px!important;min-height:36px!important;
  min-width:0!important;font-size:calc(17px * var(--ui-fs, 1))!important;
  font-weight:700!important;color:var(--ink)!important;
  display:inline-flex!important;align-items:center!important;
}
.dhead.profile-head .dmeta .dcontact .edv:hover{
  background:transparent!important;border-color:transparent!important;
  color:var(--accent-ink)!important;text-decoration:underline;
}
.dhead.profile-head .dmeta .dcontact .edv.empty{color:var(--ink-2)!important;font-weight:600!important}
.dhead.profile-head .dmeta .dcontact .edv.empty:hover{color:var(--accent-ink)!important}
/* 头部电话/邮箱/年龄空态：字号与整行一致，并标明是哪一项（不再并排两个小号「未填」） */
.dhead.profile-head .dmeta .dcontact .edv.empty::after,
.dhead.profile-head .dmeta .dfacts .edv.empty::after{
  content:attr(data-empty);font-size:inherit;font-weight:inherit;
}
.dhead.profile-head .dmeta .dcontact{gap:12px!important}

/* 84.18 头部字段原地直接编辑：隐藏展示文本时用 editing 类压过 !important，输入框就地替换 */
.edv.editing,
.dhead.profile-head .dmeta .edv.editing,
.dhead.profile-head .dmeta .dfacts .edv.editing,
.dhead.profile-head .dmeta .dcontact .edv.editing{
  display:none!important;
}
.dhead.profile-head .dmeta .dfacts input[data-ed="1"],
.dhead.profile-head .dmeta .dcontact input[data-ed="1"]{
  height:36px!important;padding:0 6px!important;margin:0!important;
  border:1px solid var(--accent-line)!important;border-radius:7px!important;
  background:var(--surface)!important;color:var(--ink)!important;
  font-family:inherit!important;font-size:calc(17px * var(--ui-fs, 1))!important;
  font-weight:700!important;outline:none!important;box-sizing:border-box!important;
  box-shadow:0 0 0 3px var(--accent-soft)!important;
}
.dhead.profile-head .dmeta .dfacts select[data-ed="1"]{
  height:36px!important;padding:0 6px!important;margin:0!important;
  width:auto!important;min-width:84px!important;
  border:1px solid var(--accent-line)!important;border-radius:7px!important;
  background:var(--surface)!important;color:var(--ink)!important;
  font-family:inherit!important;font-size:calc(17px * var(--ui-fs, 1))!important;
  font-weight:700!important;outline:none!important;box-sizing:border-box!important;
  box-shadow:0 0 0 3px var(--accent-soft)!important;
}

/* 84.19 头部三个下拉改用自绘菜单，避免系统原生 select 弹窗错位/裁切 */
.metaselect{position:relative;display:inline-flex;align-items:center}
.metaselect .metasel-native{display:none!important}
.metabtn{
  display:inline-flex;align-items:center;gap:5px;height:36px;padding:0 4px;margin:0;
  border:0;border-radius:7px;background:transparent;color:var(--ink);
  font-family:inherit;font-size:calc(17px * var(--ui-fs, 1));font-weight:700;line-height:1.2;
  cursor:pointer;white-space:nowrap;
}
.metabtn:hover{color:var(--accent-ink)}
.metabtn:focus-visible{outline:none;box-shadow:0 0 0 3px var(--accent-soft)}
.metabtn:disabled{opacity:.55;cursor:not-allowed}
.metabtn-caret{
  width:6px;height:6px;flex:none;margin-left:4px;
  border-right:1.8px solid var(--ink-3);border-bottom:1.8px solid var(--ink-3);
  transform:rotate(45deg) translateY(-2px);transition:transform .15s var(--ease);
}
.metaselect.open .metabtn-caret{transform:rotate(-135deg) translateY(-2px)}
.metamenu{
  position:absolute;left:0;top:calc(100% + 6px);z-index:90;
  min-width:max(100%, 172px);max-height:290px;overflow-y:auto;padding:6px;
  background:var(--surface);border:1px solid var(--line);border-radius:12px;
  box-shadow:0 12px 32px rgba(15,23,42,.16),0 2px 8px rgba(15,23,42,.07);
}
.metamenu[hidden]{display:none!important}
.metaopt{
  display:flex;align-items:center;justify-content:space-between;gap:12px;width:100%;
  min-height:38px;padding:0 12px;margin:0;border:1px solid transparent;border-radius:9px;
  background:transparent;color:var(--ink);font-family:inherit;
  font-size:calc(15px * var(--ui-fs, 1));font-weight:500;text-align:left;
  cursor:pointer;white-space:nowrap;
}
.metaopt:hover{background:var(--surface-2)}
.metaopt.on{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent-ink);font-weight:650}
.metaopt.on::after{content:'✓';margin-left:auto;color:var(--accent);font-weight:700;font-size:calc(14px * var(--ui-fs, 1))}
:root[data-theme="dark"] .metamenu{background:#18181b;border-color:#303238;box-shadow:0 12px 32px rgba(0,0,0,.5)}
:root[data-theme="dark"] .metaopt:hover{background:#23242a}

/* 84.20 当前阶段圆点缩小一档：取消旧规则 scale(1.33)，与其它节点更协调 */
.hireprog .hp-step.current .hp-dot{
  transform:none!important;
  width:20px!important;height:20px!important;
  border:2px solid var(--surface)!important;
  box-shadow:0 0 0 1.5px #2563eb!important;
  background:#2563eb!important;
}

/* 84.21 相似候选人已加入对比时箭头显示勾选高亮 */
.sim-item.sim-card-v2.on .sim-go{color:var(--accent-ink);font-weight:700}

/* 84.22 深色模式（含系统跟随 prefers-color-scheme）对比度与表面色补齐 */
:root[data-theme="dark"] .copilot-seg .cseg-btn.on,
:root[data-theme="dark"] .copilot-ask .copilot-send{
  background:#2563eb!important;color:#ffffff!important;border-color:#2563eb!important;
}
:root[data-theme="dark"] .copilot-ask .copilot-send:hover{background:#3b82f6!important}
:root[data-theme="dark"] .copilot-stop-btn:hover{background:rgba(239,68,68,.2)!important;color:#fca5a5!important}
:root[data-theme="dark"] .hireprog .hp-step:not(.passed):not(.current):not(.rejected) .hp-dot{border-color:#475569!important}
:root[data-theme="dark"] .audit-tl-dot{background:#475569!important;border-color:#64748b!important}

@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]) .copilot-ask-card{
    background:var(--surface)!important;border-color:var(--line)!important;
  }
  :root:not([data-theme="light"]) .dhead.profile-head .dhead-act .btn.review-pending{
    background:rgba(245,158,11,.14)!important;border-color:rgba(245,158,11,.35)!important;color:#fbbf24!important;
  }
  :root:not([data-theme="light"]) .metamenu{
    background:#18181b!important;border-color:#303238!important;box-shadow:0 12px 32px rgba(0,0,0,.5)!important;
  }
  :root:not([data-theme="light"]) .metaopt:hover{background:#23242a!important}
  :root:not([data-theme="light"]) .copilot-seg .cseg-btn.on,
  :root:not([data-theme="light"]) .copilot-ask .copilot-send{
    background:#2563eb!important;color:#ffffff!important;border-color:#2563eb!important;
  }
  :root:not([data-theme="light"]) .copilot-ask .copilot-send:hover{background:#3b82f6!important}
  :root:not([data-theme="light"]) .copilot-stop-btn:hover{background:rgba(239,68,68,.2)!important;color:#fca5a5!important}
  :root:not([data-theme="light"]) .hireprog .hp-step:not(.passed):not(.current):not(.rejected) .hp-dot{border-color:#475569!important}
  :root:not([data-theme="light"]) .audit-tl-dot{background:#475569!important;border-color:#64748b!important}
}

"""
