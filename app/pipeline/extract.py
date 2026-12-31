"""抽取层：把简历文本变成结构化字段。管道中唯一调用模型的节点。

三道保护，缺一不可：

1. **合规屏蔽**（`sanitize`）：送出前剔除民族/婚姻/生育/宗教/健康/身份证/住址等敏感属性，
   模型实际拿到的文本里这些取值已被替换为占位符；模型返回结果里的敏感键也会被丢弃。
2. **双通道**：`llm`（OpenAI 兼容）可用时，字段/证书/荣誉/教育经历**一律以模型结果为准**，
   不再用规则补字段或覆盖院校；只有模型不可用/调用失败时才回退 `heuristic`，
   保证流水线不中断——任何简历都不会因抽取失败而消失。
3. **证据强制**（`normalize`）：每条技能都要有简历原文片段；
   模型声称的片段会被逐字核对，对不上则 `verified=0`，**不计入岗位命中**。

输出契约（供 tier / ingest 消费）::

    {
      "name", "education", "years", "school", "major", "current_org",
      "certificates", "contact": {"phone","email"}, "gender",
      "cet",                                 # 英语四六级：简历原文表述（见 `_cet_from_llm`）
      "skills": [canonical, ...],            # 仅含 verified=1
      "skill_detail": [{canonical, category, evidence, verified, level}],
      "unverified_skills": [...],            # 未通过证据校验的，留待人工核对
      "unverified_fields": [...],            # 模型给了但原文核实不了的字段（含 cet）
      "extract_mode", "confidence", "sensitive_found": {类别: 次数}
    }

英语四六级（`cet`）的取值口径（v1.27.1）：**模型判定优先，正则兜底**。
模型给档位 + 原文证据，两者能对上且证据在原文里逐字存在才采信；
对不上或模型没给，退回规则抽取，并在 `unverified_fields` 里留痕。
"""
from __future__ import annotations

import copy
import hashlib
import http.client
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from .. import net
from .. import univ as univ_mod
from ..logs import get_logger, log_fields
from . import normalize as nz
from . import sanitize

_LOG = get_logger("extract")

EDU_RANK = {"大专": 1, "专科": 1, "本科": 2, "学士": 2, "研究生": 3, "硕士": 3, "博士": 4}

#: 抽取结果缓存：同一份简历、同一个模型、同一个岗位方向，重复分析/重试时不必再烧一次 token。
#: 键里带 prompt 版本，改提示词时手工 bump，避免旧缓存掩盖新逻辑。
_LLM_PROMPT_VERSION = "2026-12-31-campus-llm-first-contact"
_LLM_CACHE: dict[tuple, dict] = {}
_LLM_CACHE_LOCK = threading.Lock()
_LLM_CACHE_MAX = 64

#: 学历同义写法 → 标准档位。
#: 简历里写「工学学士」「硕士研究生」「专科」都是常事，不归一会有两个后果：
#: ① 该条教育经历被整行丢弃（原来词表里没有「学士」）；
#: ② 即使认出来，`degree` 存成「学士」，下游按 `== "本科"` 找第一学历的代码会漏掉人。
#: 归一之后全链路只有 大专/本科/硕士/博士 四种取值，与 `EDU_RANK` 的键保持一致。
_DEGREE_ALIAS = {
    "学士": "本科", "大学本科": "本科",
    "研究生": "硕士", "硕士研究生": "硕士",
    "博士研究生": "博士",
    "专科": "大专", "高职": "大专",
}


def normalize_degree(value: str | None) -> str | None:
    """把简历/模型里的学历写法归一成 大专/本科/硕士/博士。

    模型经常返回“硕士研究生”“博士研究生”“工学学士”这类完整写法；
    不归一会被 `EDU_RANK`/`DEGREE_WORDS` 的白名单挡掉，表现为学历空白或
    教育经历整段丢失。规则通道与模型通道共用这一张表。
    """
    s = str(value or "").strip()
    if not s:
        return None
    s = _DEGREE_ALIAS.get(s, s)
    if s in EDU_RANK:
        return _DEGREE_ALIAS.get(s, s)
    # “工学学士”“管理学硕士”这类带前缀的写法：取包含的学位词。
    for raw, canon in (("博士", "博士"), ("硕士", "硕士"),
                       ("本科", "本科"), ("学士", "本科"),
                       ("大专", "大专"), ("专科", "大专")):
        if raw in s:
            return canon
    return None


#: 证据校验时，归一后的学历还允许在原文里以这些同义写法出现。
#: 否则“原文写研究生、模型归一成硕士”会被误判成原文没有这个值。
_DEGREE_EVIDENCE_FORMS = {
    "大专": ("大专", "专科", "高职"),
    "本科": ("本科", "学士", "大学本科"),
    "硕士": ("硕士", "研究生"),
    "博士": ("博士", "博士研究生"),
}

# 证书词表（与技能本体分开：证书属于"资格"而非"能力"）
CERT_LEXICON = [
    "中级职称", "高级职称", "正高级职称", "助理工程师", "高级工程师",
    "计量员证", "计量师", "注册安全工程师", "注册质量工程师",
    "英语六级", "英语四级", "计算机二级", "计算机三级",
    "六西格玛绿带", "六西格玛黑带", "内审员", "PMP",
    "特种设备作业证", "焊接工程师", "无损检测资格证", "保密资格证",
]

_YEARS_PATTERNS = [
    r"(\d{1,2})\s*年(?:以上)?(?:的)?(?:相关)?(?:工作)?经验",
    r"工作年限[:：]?\s*(\d{1,2})",
    r"从业\s*(\d{1,2})\s*年",
    r"(\d{1,2})\s*年(?:以上的)?(?:研发|工艺|行业|相关)经验",
    r"(\d{1,2})\+?\s*年(?:以上)?(?:工作)?经历",
]

# ---- 工作年限：必须把「教育背景」整段排除在外 ----
#
# 简历里教育经历与工作经历的年份区间长得**一模一样**（都是 `2021.09-2025.06`），
# 不区分段落就会把「本科四年」也累加进工作年限。后果不是少算而是**多算**：
# 年限是岗位的硬性门槛，虚高会让明显不够年限的人误过门槛——对招聘来说，
# 假通过比漏判更危险。因此先定位教育段落，再把落在其中的年份区间剔除。
_EDU_HEADS = ("教育背景", "教育经历", "学习经历", "学历背景", "求学经历",
              "教育与培训", "教育及培训")
_OTHER_HEADS = ("工作经历", "工作经验", "工作与实习经历", "工作及实习经历",
                "实习经历", "实践经历", "工作履历", "职业经历", "职业发展",
                "项目经历", "科研经历", "专业技能", "技能特长", "技能清单",
                "证书", "荣誉", "获奖", "自我评价", "个人评价", "论文", "专利",
                "联系方式", "基本信息", "兴趣爱好", "语言能力", "培训经历")

_DATE_RANGE = re.compile(
    r"(\d{4})\s*[.\-/年]?\s*\d{0,2}\s*[-–—~至到]\s*(\d{4}|至今|现在|今)")


def _edu_span(text: str) -> tuple[int, int] | None:
    """定位「教育背景」所在段落的字符区间（从该标题起，到下一个标题为止）。

    找不到教育标题时返回 None——此时不做排除，保持旧行为，宁可多算也不错杀。
    """
    start = -1
    for head in _EDU_HEADS:
        i = text.find(head)
        if i != -1 and (start == -1 or i < start):
            start = i
    if start == -1:
        return None
    stop = len(text)
    for head in _OTHER_HEADS:
        i = text.find(head, start + len(head) if head in _EDU_HEADS else start + 1)
        if i != -1:
            stop = min(stop, i)
    if stop <= start:
        stop = len(text)
    return start, stop


def _sanity_years(text: str, years) -> tuple[int | None, str]:
    """工作年限口径。返回（可用值, 说明）。

    为什么需要：模型会把**出生年份当工作年限**。实测：校招简历写着
    「出生年份：1999」「2026年6月毕业」，模型算出 years=27（2026-1999）——
    一个"27 年经验的应届硕士"。

    **应届生口径（HR 明确要求）**：毕业时间在**当年或次年**的都算应届生，
    工作年限按 **0 年**记，不是 1 年也不是 2 年 —— 应届生的实习/项目
    不构成"工作年限"，记成 1-2 年会让分级与统计失真。
    简历自称「校招 / 应届 / 应届生」同样按应届处理。

    当前是**校招场景**：凡校招简历一律按应届归 0，不推断工作年限
    （判档本就不看年限，tier.py 不引用 years_exp；界面也不展示）。
    故 `years` 参数仅保留签名、不再参与计算，避免误读成"还会做上限质检"。
    """
    cur = datetime.now().year
    fresh_grad = False
    # ① 毕业时间在当年或次年 → 应届
    g = re.search(r"毕业时间[:：]?\s*(\d{4})|(\d{4})\s*年\s*\d{0,2}\s*月?\s*毕业", text)
    if g:
        gy = int(g.group(1) or g.group(2))
        if gy >= cur - 1:                     # 当年或次年毕业
            fresh_grad = True
    # ② 自称校招 / 应届
    if re.search(r"校招|应届", text):
        fresh_grad = True
    if fresh_grad:
        # 应届生一律记 0 年。简历若明写了工作经验（如"1 年研发"）也仍按应届处理——
        # HR 的口径是"毕业当年/次年 = 应届"，不按简历自己写的年数。
        return 0, "应届生（毕业当年或次年 / 自称校招应届），工作年限按 0 年记"
    # 校招口径：**一律按应届处理，不推断工作年限**（HR 明确要求）。
    # 判档本来就不看年限（tier.py 不引用 years_exp），这里归 0 不影响档位；
    # 界面上也不展示年限（见 ui.expBadge / CSV 表头）。
    # 因此 `years` 参数（模型抽取的年限值）在当前口径下不再参与质检——
    # 无论模型算出多少，都按应届归 0，此分支之后没有可执行的代码。
    return 0, "校招口径：不推断工作年限，统一按应届（0 年）处理"


def _find_years(text: str) -> int | None:
    """工作年限（整数年）。显式表述优先，否则按**工作经历的年份跨度**推算。"""
    for pat in _YEARS_PATTERNS:
        m = re.search(pat, text)
        if m:
            return int(m.group(1))

    edu = _edu_span(text)
    current = datetime.now().year
    spans: list[tuple[int, int]] = []
    for m in _DATE_RANGE.finditer(text):
        if edu and edu[0] <= m.start() < edu[1]:
            continue                      # 落在教育段落里，不算工作年限
        start = int(m.group(1))
        end = current if m.group(2) in ("至今", "现在", "今") else int(m.group(2))
        if 1990 <= start <= end <= current + 1:
            spans.append((start, end))
    if not spans:
        return None
    # 取整体跨度而非各段相加：相邻/重叠的履历相加会重复计数
    return max(end for _s, end in spans) - min(start for start, _e in spans)


_NAME_REJECT_RE = re.compile(
    r"大学|学院|学校|公司|集团|单位|简历|教育|工作|实习|硕士|本科|博士|在读|"
    r"大专|研究生|中专|职高|学历|学位|"
    r"荣誉|奖项|科研|项目|技能|评价|经历")
_NAME_REJECT_LEAD = re.compile(
    r"^(?:基于|通过|针对|面向|负责|参与|担任|研究|项目|系统|个人|本校|该|"
    r"发表|利用|开展|搭建|掌握|熟悉|具备|熟练|参加|获得|完成|进行|从事|"
    r"撰写|编写|组织|主持|设计|开发|建立|构建|分析|学习|毕业|就读|使用|"
    r"采用|主导|协助|配合|支持|独立|长期|多次|主要|拥有|具有|能够|可以)")

#: 脱敏/兜底过程中可能出现、但永远不是真实姓名的占位值。
_NAME_PLACEHOLDERS = {"候选人", "【已屏蔽】", "已屏蔽"}


def _valid_person_name(name: str | None) -> bool:
    value = str(name or "").strip()
    return (bool(re.fullmatch(r"[\u4e00-\u9fa5·]{2,4}", value))
            and value not in _NAME_PLACEHOLDERS
            and not _NAME_REJECT_RE.search(value)
            and not _NAME_REJECT_LEAD.search(value)
            and value not in SECTION_HEADS)


def _find_name(text: str) -> str | None:
    """从正文抽姓名：显式「姓名：」标签 > 首行。

    首行兜底必须**排除段落标题**：不少 PDF 的姓名在图片/页眉里，解析出来的
    第一行是「教育经历」这类标题——曾经被当成姓名建档，整个档案变成"教育经历"。
    """
    m = re.search(r"姓名\s*[:：]\s*([\u4e00-\u9fa5·]{2,4})", text)
    if m and _valid_person_name(m.group(1)):
        return m.group(1)
    # 「姓名 + 空格 + 英文缩写」的写法只在**简历头部**采信：正文里
    # 「发表 SCI 论文」「利用 TEM 表征」同样符合这个形状，扫全文必然误报
    # （2026-11-16 实测把「发表/利用/开展/搭建」当成了姓名）。
    head = "\n".join(text.strip().split("\n")[:8])
    m = re.search(
        r"(?m)^\s*([\u4e00-\u9fa5·]{2,4})(?=\s*[A-Z][A-Z\s]{2,})", head)
    if m and _valid_person_name(m.group(1)):
        return m.group(1)
    first = (text.strip().split("\n") or [""])[0].strip()
    first = re.sub(r"^(个人简历|简历|应聘简历)[\s:：]*", "", first)
    if _valid_person_name(first):
        return first
    return None


# 简历的段落标题词表：它们长得像人名（2-4 个汉字），但永远不是人名。
# 与 _EDU_HEADS/_OTHER_HEADS（年限排除用）合并并补充若干常见变体。
SECTION_HEADS = set(_EDU_HEADS) | set(_OTHER_HEADS) | {
    "求职意向", "个人信息", "个人资料", "基本情况", "教育", "工作", "实习",
    "技能", "擅长", "校园经历", "社会经历", "学术成果", "获奖情况", "荣誉奖项",
    "自我介绍", "个人优势", "代表作品", "研究方向", "业务方向", "专业方向",
    "主讲课程", "承担项目", "发表论文", "授权专利", "联系方式", "个人荣誉",
    "荣誉奖项", "获奖情况", "教育背景", "科研经历", "实习实践", "项目经历",
    "技能特长", "自我评价",
}


def _fix_name_from_filename(out: dict, filename: str | None) -> None:
    """姓名缺失（或误取了段落标题）时按文件名兜底，并如实标注来源供 HR 核对。"""
    nm = str(out.get("name") or "").strip()
    if nm in _NAME_PLACEHOLDERS:
        nm = ""
    if not nm or nm in SECTION_HEADS:
        guess = name_from_filename(filename)
        if guess:
            out["name"] = guess
            out["name_source"] = "文件名"


def _name_is_email_local(name: str | None, contact: dict | None) -> bool:
    """姓名其实是从邮箱地址里抠出来的（实测：`zhangsan` ← zhangsan@example.com）。

    为什么没被挡住：简历里本来就写了那个邮箱，**"原文里能找到这个字符串"**
    所以证据校验反而放行了它。证据校验只管"有没有出处"，
    不管"这个值合不合理"——这是两件事，得分开判。
    """
    if not name or not contact:
        return False
    em = str(contact.get("email") or "").strip().lower()
    if "@" not in em:
        return False
    local = em.split("@")[0].strip().lower()
    if not local:
        return False
    n = str(name).strip().lower()
    variants = {local, local.replace(".", ""), local.replace("_", ""), local.replace(".", "_")}
    return n in variants


# 文件名兜底要排除的"不是姓名"的词：在线/工具/模板 这类取出来会是「在线工具」这种
_NOT_A_NAME_WORDS = ("在线", "工具", "模板", "表格", "下载", "生成", "网站", "官网",
                     "制作", "免费", "简易", "通用", "示例", "样本", "demo", "test")


#: 文件名里常见、但**不是姓名**的专业/岗位词。像人名的两字专业（化学/物理）
#: 在这一层必须挡掉，否则「…_化学_张彤_女.pdf」会先命中「化学」。
_FILENAME_NOT_NAME_WORDS = (
    "化学", "物理", "材料", "数学", "经济", "金融", "会计", "法学", "机械",
    "电子", "通信", "计算机", "软件", "人工智能", "自动化", "管理", "英语",
    "临床", "药学", "护理", "土木", "建筑", "环境", "生物", "食品", "冶金",
    "地质", "采矿", "教育", "新闻", "设计", "美术", "音乐", "体育", "统计",
    "工艺", "科研", "科学", "研究", "工程", "技术", "专业", "方向", "岗位",
    "附件", "材料所", "研究所", "大专", "研究生", "中专", "职高",
)


def _clean_filename_token(token: str) -> str | None:
    """把文件名的一段清洗成可能的姓名；洗不出/不像人名就返回 None。"""
    t = re.sub(r"(个人|求职)?简历|resume|cv|报名表|应聘", "", str(token),
               flags=re.IGNORECASE)
    for w in _NOT_A_NAME_WORDS:
        t = t.replace(w, "")
    t = re.sub(r"[\d（）()【】\[\]]+", "", t).strip()
    if not _valid_person_name(t):
        return None
    if any(w in t for w in _FILENAME_NOT_NAME_WORDS):
        return None
    return t


def name_from_filename(filename: str | None) -> str | None:
    """从文件名猜姓名（正文识别不出时的兜底）。

    两种常见写法都要支持：
      ① `张三-简历.pdf`、`张三_数字IC工程师_硕士.pdf`（姓名在最前）；
      ② `科研工艺技术_硕士_昆明理工大学_冶金工程_杨华成_男.pdf`
         （本单位批量简历：`方向_学历_学校_专业_姓名_性别`，姓名在性别前一段）。
    清洗后恰好是 2-4 个汉字才采纳——**猜不出就返回 None，绝不硬凑**。
    """
    if not filename:
        return None
    stem = os.path.splitext(os.path.basename(filename))[0]
    stem = re.sub(r"(个人|求职)??简历|resume|cv", "", stem, flags=re.IGNORECASE)
    for w in _NOT_A_NAME_WORDS:
        stem = stem.replace(w, "")
    parts = [p for p in re.split(r"[-_—\s·（）()【】\[\],，、.]+", stem) if p.strip()]
    # ① 性别标记前一段几乎一定是姓名；也接受「姓名男」连写
    for i, part in enumerate(parts):
        if part in ("男", "女") and i > 0:
            guess = _clean_filename_token(parts[i - 1])
            if guess:
                return guess
        m = re.fullmatch(r"([\u4e00-\u9fa5·]{2,4})(?:男|女)", part)
        if m and _valid_person_name(m.group(1)):
            return m.group(1)
    # ② 退回到"逐段找第一个像人名的段"（学校/专业/学历词会被挡掉）
    for part in parts:
        guess = _clean_filename_token(part)
        if guess:
            return guess
    return None


def _find_education(text: str) -> str | None:
    entries = _structured_edu_entries(text)
    if entries:
        return max(entries, key=lambda item: _EDU_RANK.get(item.get("degree"), 9))["degree"]
    best: tuple[str, int] | None = None
    for kw, rank in EDU_RANK.items():
        if kw in text and (best is None or rank > best[1]):
            best = (kw, rank)
    return best[0] if best else None


# ---- 性别（校招简历常有；**只做本地规则抽取，不送模型、不采纳模型结果**）----
#
# 为什么坚持规则通道：性别属于《就业促进法》第 27 条、《妇女权益保障法》第 43 条
# 明确禁止在招聘中设限的属性，让模型"顺便读一下"既无必要也不可控。这里只认
# 简历上**明写的**标签行（如「性别：女」），不做任何推测；抽不到就是 None。
# 另有一道结构性约束：性别**绝不进入 `tier.grade()`**，不参与评分、分级与排序。
_GENDER_LABEL = re.compile(
    r"(?:性别|性\s*别|sex|gender)\s*(?:要求|填写|备注)?\s*[:：]?\s*"
    r"(男|女|男性|女性|male|female)",
    re.IGNORECASE)


def _find_gender(text: str) -> str | None:
    """从简历原文抽性别标签，抽不到返回 None（不做任何推断）。"""
    m = _GENDER_LABEL.search(text or "")
    if not m:
        return None
    v = m.group(1)
    if v in ("男", "男性"):
        return "男"
    if v in ("女", "女性"):
        return "女"
    low = v.lower()
    if low == "male":
        return "男"
    if low == "female":
        return "女"
    return None


# ---- 年龄（从简历原文读取，只用于档案头部展示，不参与评分/筛选） ----
_BIRTH_LABEL_RE = re.compile(
    r"(?:出生(?:年份|年月|日期)?|生日)\s*[:：]?\s*((?:19|20)\d{2})"
    r"(?:\s*[年.\-/]\s*(\d{1,2}))?")
_BIRTH_SUFFIX_RE = re.compile(
    r"((?:19|20)\d{2})\s*年\s*(?:(\d{1,2})\s*月)?\s*(?:出生|生人?)")
_AGE_LABEL_RE = re.compile(r"(?:年龄|岁数|年\s*龄)\s*[:：]?\s*(\d{1,2})\s*岁?")
_AGE_SUFFIX_RE = re.compile(
    r"(?<![\d:：.\-/])(\d{1,2})\s*岁(?!\s*(?:以下|以上|以内|左右))")


def resume_age(text: str | None, birth_year: int | None = None,
               today: datetime | None = None) -> int | None:
    """从简历原文/出生年份计算年龄；取不到或超出合理范围返回 None。

    仅用于档案展示；不写入评分、筛选或身份键。
    """
    today = today or datetime.now()
    age: int | None = None
    by = None
    month = 0
    if birth_year is not None:
        try:
            by = int(birth_year)
        except (TypeError, ValueError):
            by = None
    if by is None and text:
        m = _BIRTH_LABEL_RE.search(text) or _BIRTH_SUFFIX_RE.search(text)
        if m:
            try:
                by = int(m.group(1))
                month = int(m.group(2) or 0)
            except (TypeError, ValueError):
                by = None
                month = 0
    if by is not None:
        age = today.year - by
        if month and 1 <= month <= 12 and today.month < month:
            age -= 1
    if age is None and text:
        m = _AGE_LABEL_RE.search(text) or _AGE_SUFFIX_RE.search(text)
        if m:
            try:
                age = int(m.group(1))
            except (TypeError, ValueError):
                age = None
    if age is not None and 15 <= age <= 75:
        return age
    return None


#: 院校名（中文写法）。抽成常量供 `_find_school` 与 `_find_first_degree_school` 共用 ——
#: 两处各写一份的话，改一处（比如加上「分校」「校区」）另一处就悄悄漏了。
#: 分校/校区后缀（中国石油大学（华东）、哈尔滨工业大学(深圳)、东北大学秦皇岛分校）是校名的一部分，
#: 必须一起抽出来，否则分校被截断、院校层次/排名/学科分析全跟着错。
#: 括号里是学历/办学性质标注（本科、硕士、中外合作办学…）的不算校区，不吞进校名。
_CAMPUS_ANN = (r"(?![^（()）]*(?:培养|办学|合作|联合|本科|硕士|博士|研究生(?!院)|学士|大专|专科|"
               r"全日制|统招|在读|应届|往届|班|方向|专业|学位|学历)[^（()）]*[）)])")
_CAMPUS_SUFFIX = (r"(?:[（(]" + _CAMPUS_ANN + r"[\u4e00-\u9fa5A-Za-z]{2,10}[）)]"
                  r"|[\u4e00-\u9fa5]{2,8}(?:分校|校区))?")
_SCHOOL_NAME_PAT = (r"[\u4e00-\u9fa5]{2,15}(?:大学|学院|研究院|研究所|职业技术学院)"
                    + _CAMPUS_SUFFIX)
_SCHOOL_RE = re.compile(r"(" + _SCHOOL_NAME_PAT + r")")

#: 教育经历行通常带起止年月。只有带时间段的院校才用于“第一学历/最高学历”判断，
#: 避免把“在本科期间担任材料学院通讯员”这类校园经历误当学校。
_EDU_RANGE_RE = re.compile(
    r"((?:19|20)\d{2}\s*[./-]\s*\d{1,2})\s*(?:-|–|—|~|至|到)\s*"
    r"((?:19|20)\d{2}\s*[./-]\s*\d{1,2}|至今|现在|今)")
_ACTIVITY_CONTEXT_RE = re.compile(
    r"担任|负责|参与|实习|工作|通讯社|学生助理|研究生会|就职|任职|"
    r"对接|合作(?!办学)|共建|所在|所属|辅导员")
_GENERIC_COLLEGE_RE = re.compile(
    r"^(?:材料|机械|电子|计算机|化学|物理|管理|外国语|艺术|体育|医学)学院$")
#: 校内二级院系后缀（可安全并回院校本体）；独立学院（如“现代科技学院”）不在内。
#: 由多个学科词拼成的院系名（经济管理学院 / 材料科学与工程学院 / 计算机与信息工程学院）
#: 也要认出来，否则「XX大学 经济管理学院 会计学」会把「经济管理学院」当成学校。
_FACULTY_KW = (
    r"(?:材料|机械|电子信息|电子|电气|计算机|软件|网络空间安全|网络|化工|化学|物理|"
    r"数学|管理|经济|金融|会计|统计|商务|商|法学|外国语|外语|人文|艺术|音乐|美术|医学|"
    r"药学|护理|生命科学|生命|生物|环境|能源|动力|航空|航天|自动化|仪器|光电|信息|通信|"
    r"土木|建筑|交通|食品|农学|安全|矿业|冶金|马克思主义|体育|新闻|传播|教育|哲学|历史|"
    r"文学|研究生|本科|继续教育|公共|国际|科学|工程|技术|与|及|和)")
_FACULTY_COLLEGE_RE = re.compile(r"^(?:" + _FACULTY_KW + r"){1,6}学院$")
_EDU_RANK = {"大专": 0, "本科": 1, "硕士": 2, "博士": 3}
_MAJOR_HINTS = (
    "工程", "科学", "技术", "材料", "机械", "计算机", "软件", "电子", "通信",
    "自动化", "电气", "网络", "信息", "人工智能", "数据", "统计", "化学", "物理",
    "数学", "经济", "管理", "金融", "会计", "财务", "审计", "营销", "法学",
    "医学", "药学", "护理", "生物", "环境", "能源", "动力", "土木", "建筑",
    "水利", "交通", "航空", "航天", "船舶", "海洋", "食品", "冶金", "工业",
    "设计", "新闻", "传媒", "教育", "心理", "艺术", "音乐", "美术", "体育",
    "哲学", "文学", "历史", "农学", "生态", "地理", "地质", "测绘", "安全",
    "英语", "日语", "俄语", "德语", "法语", "西班牙语", "朝鲜语", "翻译",
    "师范", "汉语", "中文", "广告", "物流", "电子商务", "人力资源", "行政",
    "社会", "政治", "力学", "测控", "遥感", "动画", "舞蹈", "戏剧",
)
_MAJOR_REJECT = re.compile(
    r"大学|学院|奖学金|课题|项目|研究|辅导|助理|担任|负责|参与|获得|获评|"
    r"绩点|排名|至今|在读|毕业|学校|学历|学位|四级|六级|雅思|托福|GRE|"
    r"证书|资格|考试|成绩|学生会|社团|党员", re.I)

#: 「这是本科段」的关键词。**「学士」也算** —— 简历里常写「XX大学 工学学士」。
_BACHELOR_KW = ("本科", "学士")

#: 显式标签写法（最强信号，"第一学历"就是 HR 想要的那个东西）
_FIRST_DEGREE_LABEL_RE = re.compile(
    r"(?:第一学历|本科院校|本科学校|本科毕业于|本科就读于|本科学校为)\s*[:：]?\s*"
    r"(" + _SCHOOL_NAME_PAT + r")")


def _valid_school_name(name: str | None) -> str:
    sch = univ_mod.clean_school_name(name)
    sch = re.sub(r"^(?:获评|获|年)+", "", sch).strip()
    if not sch or sch == "学院":
        return ""
    if (_ACTIVITY_CONTEXT_RE.search(sch) or _GENERIC_COLLEGE_RE.match(sch)
            or _FACULTY_COLLEGE_RE.match(sch)):
        return ""
    # 院系名统一落到院校本体（“兰州大学材料学院”→“兰州大学”），
    # 但**独立学院不能并到母体**（“太原理工大学现代科技学院”≠“太原理工大学”），
    # 否则第一学历会被误判成 211/985。只折叠明确是校内院系的常见后缀。
    # 母体校名可带分校/校区括号后缀（“中国石油大学（华东）经济管理学院”→“中国石油大学（华东）”）。
    base = re.match(
        r"^([\u4e00-\u9fa5]{2,20}(?:大学|研究院|研究所)"
        r"(?:[（(][^（）()]{1,10}[）)])?)(.+?(?:学院|研究院|研究所))$", sch)
    if base and _FACULTY_COLLEGE_RE.match(base.group(2)):
        sch = base.group(1)
    return sch


def _prefer_independent_college(sch: str, text: str) -> str:
    """模型若只写了母体校名，而原文/证据里是独立学院全称（避免误标 211/985）。"""
    if not sch:
        return sch
    for m in _SCHOOL_RE.finditer(text or ""):
        full = _valid_school_name(m.group(0))
        if not full or full == sch or not full.startswith(sch):
            continue
        rest = full[len(sch):]
        if rest and not _FACULTY_COLLEGE_RE.match(rest):
            return full
    return sch


#: 联合培养/合作办学的标记：同一学历可能同时出现两个学校，必须区分
#: 「学位授予/学籍单位」与「联合培养单位」。
_JOINT_MARK_RE = re.compile(r"联合培养|联合办学|合作培养|联合招生|联合项目")
_JOINT_SCHOOL_RE = re.compile(
    r"[一-龥]{2,20}(?:大学|学院|学校|研究院|研究所)")


def _joint_school_names(text: str) -> set[str]:
    """找出原文中与“联合培养”同行的校名（用于防止把联培单位当成 school）。"""
    out: set[str] = set()
    for line in (text or "").splitlines():
        if not _JOINT_MARK_RE.search(line):
            continue
        for match in _JOINT_SCHOOL_RE.finditer(line):
            sch = _valid_school_name(match.group(0))
            if sch:
                out.add(sch)
    return out


def _prefer_degree_granting_school(fields: dict, text: str) -> None:
    """同层次有多所学校时，school 不能选“联合培养单位”。

    例：「西安交通大学（联合培养硕士）」+「西安科技大学（硕士）」。
    两所学校都真实出现在原文里，逐字证据校验拦不住；这里用“联合培养”
    这一行做角色区分，优先取**非联培**的学位授予单位。
    """
    school = str(fields.get("school") or "").strip()
    joint = _joint_school_names(text)
    if not school or school not in joint:
        return
    degree = normalize_degree(fields.get("education"))
    for item in (fields.get("education_history") or []):
        if not isinstance(item, dict):
            continue
        if normalize_degree(item.get("degree")) != degree:
            continue
        alt = str(item.get("school") or "").strip()
        if alt and alt not in joint:
            fields["school"] = alt
            fields["school_joint"] = school
            return


def _looks_like_major(token: str) -> bool:
    if len(token) < 2 or _MAJOR_REJECT.search(token):
        return False
    return any(hint in token for hint in _MAJOR_HINTS)


def _major_from_edu_line(line: str, school: str, degree: str,
                         raw_school: str | None = None) -> str:
    body = _EDU_RANGE_RE.sub(" ", line)
    if raw_school:
        body = body.replace(raw_school, " ")
    body = body.replace(school, " ")
    body = re.sub(r"（[^）]*）|\([^)]*\)", " ", body)
    body = re.split(
        r"绩点|GPA|排名|前\s*\d|研究方向|主修课程|奖学金|荣誉|获评|获得|项目|课题",
        body, maxsplit=1)[0]
    body = re.sub(r"博士|硕士|本科|大专|学士|研究生|推荐免试|在读|全日制", " ", body)
    for token in re.findall(r"[\u4e00-\u9fa5A-Za-z]{2,30}", body):
        token = token.strip("　 、，,。；;：:（）()【】[]")
        if token.endswith("专业") and len(token) > 4:
            token = token[:-2]
        if token != degree and _looks_like_major(token):
            return token[:40]
    return ""


def _structured_edu_entries(text: str) -> list[dict]:
    """从带时间段的学历行抽 `{degree, school, major}`，同一学校不同学历各保留一条。"""
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for line in (text or "").split("\n"):
        if _ACTIVITY_CONTEXT_RE.search(line):
            continue
        date_match = _EDU_RANGE_RE.search(line)
        if not date_match:
            continue
        # 学历词表必须含**简历里真会写的同义说法**（见 _DEGREE_ALIAS）。
        # 原来只认 博士/硕士/本科/大专，写成「工学学士」的那一行**整条被丢弃** ——
        # 不是学历显示成"学士"，而是这条教育经历根本不存在（业务方 2026-10-21 反馈）。
        # 顺序仍然从高到低：「博士研究生」要先命中「博士」，「硕士研究生」先命中「硕士」。
        raw_degree = next((d for d in ("博士", "硕士", "研究生", "本科", "学士", "大专", "专科")
                           if d in line), None)
        if not raw_degree:
            continue
        degree = _DEGREE_ALIAS.get(raw_degree, raw_degree)
        schools = []
        for match in _SCHOOL_RE.finditer(line):
            school = _valid_school_name(match.group(1))
            if school:
                schools.append((match.start(), school, match.group(1)))
        if not schools:
            continue
        degree_pos = line.find(raw_degree)
        chosen = min(schools, key=lambda item: abs(item[0] - degree_pos))
        school = chosen[1]
        key = (degree, school)
        if key in seen:
            continue
        seen.add(key)
        start = re.sub(r"\s+", "", date_match.group(1)).replace("/", ".").replace("-", ".")
        end = re.sub(r"\s+", "", date_match.group(2)).replace("/", ".").replace("-", ".")
        if end in ("现在", "今"):
            end = "至今"
        out.append({
            "degree": degree,
            "school": school,
            "major": _major_from_edu_line(line, school, degree, chosen[2]),
            "start": start,
            "end": end,
        })
    out.sort(key=lambda item: _EDU_RANK.get(item.get("degree"), 9))
    return out


def _find_school(text: str) -> str | None:
    entries = _structured_edu_entries(text)
    if entries:
        return max(entries, key=lambda item: _EDU_RANK.get(item.get("degree"), 9))["school"]
    for line in (text or "").split("\n"):
        if _ACTIVITY_CONTEXT_RE.search(line):
            continue
        for match in _SCHOOL_RE.finditer(line):
            school = _valid_school_name(match.group(1))
            if school:
                return school
    return None


#: v1.29.2：学历层次白名单（与 `EDU_RANK` 的键一致，模型给别的词就丢那一项）
DEGREE_WORDS = ("大专", "本科", "硕士", "博士")


def _same_school(name: str, seen: set) -> bool:
    """这个校名是不是 `seen` 里某所学校的**同一个**（含"同校不同院系"）。

    为什么不能只比全名：简历常写「北京航空航天大学」又写
    「北京航空航天大学仪器学院」（在职读研时），两句话是同一所学校。
    只比全名会把它列成两段，HR 看到重复的学校会以为数据有问题 ——
    而这份表是要给用人单位看的。

    判据：**一方是另一方的前缀**（保留短的那个，它才是院校名单里认的形式，
    长的那个查层次查不到：`uni_tier('北航仪器学院')` 是 None，
    `uni_tier('北京航空航天大学')` 才是 985）。
    """
    n = _valid_school_name(name)
    if not n:
        return False
    if n in seen:
        return True
    for prev in seen:
        p = _valid_school_name(prev)
        if p and (n == p or (n.startswith(p) and _FACULTY_COLLEGE_RE.match(n[len(p):]))
                  or (p.startswith(n) and _FACULTY_COLLEGE_RE.match(p[len(n):]))):
            return True
    return False


def _edu_history_heuristic(text: str) -> list[dict]:
    """规则版学历院校经历：逐行找「院校 + 层次词」，按出现顺序。

    刻意保守：**同一行必须既有院校名又有层次词**才算一段（只写校名不写层次的行
    无法判断是不是本科段 —— 与 `_find_first_degree_school` 同一个纪律）。
    """
    structured = _structured_edu_entries(text)
    if structured:
        return structured
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for line in (text or "").split("\n"):
        if _ACTIVITY_CONTEXT_RE.search(line):
            continue
        schools = [m.group(1) for m in _SCHOOL_RE.finditer(line)]
        if not schools:
            continue
        deg = next((d for d in ("博士", "硕士", "本科", "大专") if d in line), None)
        if not deg:
            continue
        sch = _valid_school_name(schools[0])
        if not sch:
            continue
        key = (deg, sch)
        if key in seen:
            continue
        seen.add(key)
        mjr = None
        mm = re.search(r"(?:专业|所学专业)\s*[:：]?\s*([\u4e00-\u9fa5A-Za-z]{2,20})", line)
        if mm:
            mjr = mm.group(1)
        if not mjr:
            mjr = _major_from_edu_line(line, sch, deg)
        out.append({"degree": deg, "school": sch, "major": mjr or ""})
    return out


def _norm_edu_date(v) -> str:
    """模型给的起止时间 → `YYYY.MM` / `YYYY` / `至今`；认不出返回空串。"""
    s = str(v or "").strip()
    if not s:
        return ""
    if s in ("现在", "目前", "今", "迄今"):
        return "至今"
    m = re.search(r"((?:19|20)\d{2})(?:[.\-/年]\s*(\d{1,2}))?", s)
    if not m:
        return ""
    year, month = m.group(1), m.group(2)
    if month and 1 <= int(month) <= 12:
        return f"{year}.{int(month):02d}"
    return year


def _edu_history_from_llm(raw, text: str) -> list[dict]:
    """模型给的 `education_history` → 可入库的列表（每段都必须在原文里）。

    三道闸门，缺一不可：
      ① **结构**：`{degree, school, major, start, end}`，缺 `degree`/`school` 的整项丢掉；
         `degree` 必须在 `DEGREE_RANGES` 的白名单里（模型自造"研究生"这类词不算）。
      ② **校名在原文里**（与基本信息同一道关）：原文没有的院校直接丢。
         宁可少一段，也不要一个编出来的学校 —— HR 会拿它做取舍。
         起止时间同理：年份不在原文里就留空，不让模型编时间段。
      ③ **去重**：同一所学校重复出现只留一条（模型偶尔会把同一段输出两遍）。

    返回空列表 = 抽不到（界面显示「教育经历未识别」，**不编**）。
    """
    src = str(text or "")
    src_norm = _norm_for_search(src)
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for item in (raw if isinstance(raw, list) else []):
        if not isinstance(item, dict):
            continue
        deg = normalize_degree(item.get("degree"))
        # v2.0.8：**校名必须先清洗**再进闸门。模型会把"在……就读""本硕……"整段当校名
        # （实测脏样本：`在太原理工大学`、`本硕太原理工大学`），这些值既能通过
        # "在原文里"这道闸，又匹配不上院校名单 → 层次/排名全空、同一所学校显示成多条。
        sch = _valid_school_name(item.get("school"))
        if not deg or not sch or deg not in DEGREE_WORDS:
            continue
        # 比对走规范化（全/半角括号、空白差异不算"原文里没有"——分校名常带括号）。
        # 校名保持模型抽取结果，不再用规则正则从原文补全/改写（规则只在兜底通道用）。
        if _norm_for_search(sch) not in src_norm:   # ② 编出来的院校
            continue
        key = (deg, sch)
        if key in seen:                        # ③ 同一学历同一学校只留一条
            continue
        seen.add(key)
        major = str(item.get("major") or "").strip()[:40]
        start = _norm_edu_date(item.get("start"))
        end = _norm_edu_date(item.get("end"))
        if start and start != "至今" and start[:4] not in src_norm:
            start = ""
        if end == "至今":
            if not any(w in src_norm for w in ("至今", "现在", "目前", "迄今")):
                end = ""
        elif end and end[:4] not in src_norm:
            end = ""
        out.append({"degree": deg, "school": sch,
                    "major": major, "start": start, "end": end})
    return out


def _work_history_from_llm(raw, text: str) -> list[dict]:
    """模型给的 `work_history` → [{org,title,kind,start,end}]。

    只用于时间线检查（在读期间工作 / 教育断档期间是否在工作），不参与评分。
    `kind` 由模型结合上下文判断（正式/实习/兼职/不明）；判断不出来时留“不明”，
    交给界面提示 HR 复核，而不是用正则硬猜。
    单位或岗位至少要有一个在原文里出现过；起止时间年份不在原文就留空，
    不让模型编造时间段。
    """
    src = str(text or "")
    src_norm = _norm_for_search(src)
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for item in (raw if isinstance(raw, list) else []):
        if not isinstance(item, dict):
            continue
        org = str(item.get("org") or "").strip()[:80]
        title = str(item.get("title") or "").strip()[:60]
        if not org and not title:
            continue
        # 反幻觉：单位和岗位都不在原文里 → 整条丢掉
        if org and org not in src and (not title or title not in src):
            continue
        if title and title not in src and (not org or org not in src):
            continue
        _k = str(item.get("kind") or "").strip()
        kind = _k if _k in ("正式", "实习", "兼职", "不明") else "不明"
        start = _norm_edu_date(item.get("start"))
        end = _norm_edu_date(item.get("end"))
        if start and start != "至今" and start[:4] not in src_norm:
            start = ""
        if end == "至今":
            if not any(w in src_norm for w in ("至今", "现在", "目前", "迄今")):
                end = ""
        elif end and end[:4] not in src_norm:
            end = ""
        key = (org, start)
        if key in seen:
            continue
        seen.add(key)
        out.append({"org": org, "title": title, "kind": kind,
                    "start": start, "end": end})
    return out



def _merge_edu_history(primary, fallback) -> list[dict]:
    """按「学历 + 学校」合并模型与规则结果；同项补空字段，不按学校粗暴去重。"""
    out: list[dict] = []
    index: dict[tuple[str, str], dict] = {}
    for item in list(primary or []) + list(fallback or []):
        if not isinstance(item, dict):
            continue
        degree = normalize_degree(item.get("degree"))
        school = _valid_school_name(item.get("school"))
        if degree not in DEGREE_WORDS or not school:
            continue
        key = (degree, school)
        if key not in index:
            index[key] = {"degree": degree, "school": school,
                          "major": str(item.get("major") or "").strip()[:40],
                          "start": str(item.get("start") or "").strip()[:10],
                          "end": str(item.get("end") or "").strip()[:10]}
            out.append(index[key])
        elif not index[key].get("major") and item.get("major"):
            index[key]["major"] = str(item.get("major") or "").strip()[:40]
        if not index[key].get("start") and item.get("start"):
            index[key]["start"] = str(item.get("start") or "").strip()[:10]
        if not index[key].get("end") and item.get("end"):
            index[key]["end"] = str(item.get("end") or "").strip()[:10]
    out.sort(key=lambda item: _EDU_RANK.get(item.get("degree"), 9))
    return out


def _find_first_degree_school(text: str) -> str | None:
    """从教育经历里取**本科那一段**的院校（取不到返回 None）。

    ⚠️ 为什么必须单独抽，不能拿 `school` 顶替：
    `school` 是**最高学历**院校。校招简历常见写法是——

        2019.09-2023.06  XX学院   材料成型及控制工程  本科
        2023.09-2026.06  YY大学   材料科学与工程      硕士

    这时 `school` = YY大学（985），但第一学历是双非。**拿 school 当第一学历，
    会把"本科双非、只有硕士是 985"的人筛进「本科985」名单** ——
    而 HR 是拿这个名单做取舍的，筛错人比筛不到人严重得多。

    识别口径（**只认"同一段里既有院校名又有本科/学士"**）：
      ① 显式标签优先：「第一学历：XX大学」「本科院校：XX大学」；
      ② 否则按行找：该行含「本科」或「学士」，且含院校名 → 取离「本科/学士」**最近**的院校。
         为什么要"最近"：简历常把本硕写在同一行
         （「2019-2023 XX大学 本科；2023-2026 YY大学 硕士」），
         简单取第一个学校在这类写法下会取错。
      ③ 一行只写校名不写层次 → **不认**（无法判断那是不是本科段）。

    取不到就返回 None → 界面显示「第一学历院校未识别（可补录）」、
    筛选里落**独立的「未识别」档**。绝不能退回 `school`：
    那等于用一个已知不可靠的值冒充事实，而 HR 看不出来。
    """
    src = text or ""
    if not src.strip():
        return None
    # ① 显式标签
    m = _FIRST_DEGREE_LABEL_RE.search(src)
    if m:
        school = _valid_school_name(m.group(1))
        if school:
            return school
    entries = _structured_edu_entries(src)
    bachelor = [item for item in entries if item.get("degree") == "本科"]
    if bachelor:
        return bachelor[0]["school"]
    # ② 逐行找「本科/学士」段
    for line in src.split("\n"):
        if _ACTIVITY_CONTEXT_RE.search(line):
            continue
        kws = [line.find(k) for k in _BACHELOR_KW if k in line]
        if not kws:
            continue
        schools = [(m2.start(), _valid_school_name(m2.group(1)))
                   for m2 in _SCHOOL_RE.finditer(line)]
        schools = [item for item in schools if item[1]]
        if not schools:
            continue
        # 取离任一「本科/学士」关键词最近的院校
        best = min(schools, key=lambda s: min(abs(s[0] - k) for k in kws))
        if best[1]:
            return best[1]
    return None


def _find_major(text: str) -> str | None:
    entries = _structured_edu_entries(text)
    if entries:
        best = max(entries, key=lambda item: _EDU_RANK.get(item.get("degree"), 9))
        if best.get("major"):
            return best["major"]
    m = re.search(r"(?:专业|所学专业)[:：]\s*([\u4e00-\u9fa5A-Za-z]{2,20})", text)
    if m:
        return m.group(1)
    m = re.search(
        r"\d{4}[.\-/]\d{2}\s*[-–~至到]\s*\d{4}[.\-/]\d{2}\s+\S+\s+(\S+)\s+(?:硕士|本科|博士|学士)",
        text)
    return m.group(1) if m else None


def _find_org(text: str) -> str | None:
    m = re.search(r"(?:现单位|目前就职于|工作单位|所在单位|就职于)[:：]?\s*([^\n，,。;；]{2,30})", text)
    if m:
        return m.group(1).strip()
    m = re.search(r"([\u4e00-\u9fa5]{2,20}(?:有限)?(?:公司|集团|研究院|研究所|厂))", text)
    return m.group(1) if m else None


def _find_certs(text: str) -> list[str]:
    return [c for c in CERT_LEXICON if c in text]


# ---------------------------------------------------------------- 英语四六级（v1.27）
#
# 为什么单独抽一个字段而不是靠 `certificates` 里那两条「英语四级/英语六级」：
#  ① 筛选要能比 —— certificates 是**数组**，界面上只能当标签展示，不能当筛选条件；
#  ② 表述千变万化 ——「大学英语六级」「CET-6」「英语6级」「通过全国英语等级考试六级」
#     「英语专业八级」「雅思 6.5」，而 certificates 走的是 `CERT_LEXICON` 的字面包含，
#     只能认出「英语四级」「英语六级」这两种写法，其余全漏。
#
# 归一后的档位（存 `candidates.cet` 的**原文**，归一在读取时做，见 `cet_level`）：
#     "六级" / "四级" / "专业八级" / "专业四级" / "考研英语" / "无" / ""
# 取"最高"的一档：同一个人既写了四级又写了六级（六级通常是后考的），存六级。

#: 归一后的可比等级。数值越大 = 水平越高，用于"取最高档"与界面排序。
CET_RANK: dict[str, int] = {
    "无": 0, "四级": 1, "专业四级": 2, "考研英语": 3, "六级": 4, "专业八级": 5,
}
#: 人才库筛选下拉用（顺序 = 从高到低，与 `CET_RANK` 同源，别在两处各写一份）
CET_FILTER_LEVELS = ["六级", "四级", "专业八级", "专业四级", "考研英语"]
#: 「未通过/未取得/没有」这类表述 → 归一后的 '无'（与"没写"的 '' 严格区分）
#: ⚠️ 「无四六级」必须单列：它是简历里很常见的写法（「无四六级证书」），
#: 但 `[四六]\s*级` 那条命中正则会从「无**四六**级」里抠出「六级」，
#: 而这组负判里原本只有"未通过/未取得"——于是写了"无四六级"的人被判成六级。
#: 这是写 v1.27.1 的 `_cet_from_llm` 用例时才撞出来的（规则通道的兜底路径）。
_CET_NEG_RE = re.compile(
    r"未通过|未取得|没有.{0,3}英语|无(?:英语)?等级"
    r"|无\s*四\s*[、,，和及]?\s*六\s*级|无\s*四六级|无\s*六级|无\s*四级")

#: 候选表述的正则。**顺序无关**（取最高档靠 `CET_RANK`），
#: 但每条都要能覆盖一种真实写法 —— 这组是靠 `cet_level` 的 15 条用例逐条试出来的：
#:   漏「专八」「专业四级」「考研英语」时，"非985/211强势院校+四六级"这种
#:   HR 常问的组合就会漏人；而漏「考研英语」是因为它不带"级"字，
#:   只匹配 `[1-8]\s*[级]?` 那几条永远抓不到。
_CET_HIT_PATS = (
    r"TEM\s*-?\s*8",                       # TEM-8
    r"TEM\s*-?\s*4",                       # TEM-4
    r"英语专业[^，,。;；\n]{0,6}",          # 英语专业八级
    # 「专业四级」「专八」「专4」—— 专业/简称、数字与汉字四种组合都要
    # （`cet_level` 同理，漏任何一种都会归一成空 → 界面上是空标签、筛选永远 0 人）
    r"专\s*业\s*[4四8八]\s*[级]?",
    r"专\s*[8八]\s*[级]?",
    r"专\s*[4四]\s*[级]?",
    r"考研[^，,。;；\n]{0,3}英语|英语[^，,。;；\n]{0,3}考研",   # 考研英语
    r"(?:大学|全国)?英语\s*(?:等级考试)?\s*[1-8一二三四五六七八]\s*[级]?",
    r"CET\s*-?\s*[1-8]\b",
    r"(?:英语|英文)\s*[1-8一二三四五六七八]\s*[级]?",
    # v1.27：裸的「四级」「六级」「4级」「6级」，**但必须带英语上下文**。
    # 为什么必须有：「通过大学英语四级**和六级**」里第二个"六级"前面是"和"、
    # 不是"英语"，上面几条都抓不到 → 取最高档时只剩"四级"，存成四级，
    # HR 筛"六级"就漏掉这个实际过了六级的人。
    # 为什么必须带上下文：裸 `[1-8]` 会把简历里**所有**数字都命中 ——
    # 出生年份、工作年限、专利号、电话，全被判成"六级/四级"。这就是为什么
    # 这里写成「英语/四六级/通过…和…」这类**锚定**形式，而不是一个宽泛的数字。
    r"(?:英语|四六级|级英语)[^，,。;；\n]{0,6}?[1-8一二三四五六七八]\s*[级]?",
    # v1.27：裸的「四级」「六级」（**必须带"级"字**）。
    # 为什么安全：「四级」「六级」带"级"在简历里没有第二种含义，
    # 而「四节」「六项」之类的假阳性被"级"字挡掉了。
    # ⚠️ 绝不放行不带"级"的裸「四/六」或阿拉伯数字 —— 那样会把
    # 「周四面试」「3年经验」之类全部误判，而**数字版本**更致命：
    # 出生年份 1994、工作年限 6、专利号、电话都会被当成英语等级。
    r"[四六]\s*级",
    # 带上下文的**阿拉伯数字**：CET-6 / 6级 / 考试6 —— 必须有"级"或"考试"收尾，
    # 否则「6人团队」「6年经验」全是误报。
    r"(?:CET\s*-?\s*[48]|英语\s*[48]\s*[级]|考试\s*[48]\s*[级]|[48]\s*级)",
    r"[1-8一二三四五六七八]\s*[级]\s*(?:和|及|、|,|，|/|＋|\+)?\s*[1-8一二三四五六七八]\s*[级]",
)


def _find_cet(text: str) -> str | None:
    """从简历原文抽英语等级，返回**原文表述**（抽不到返回 None）。

    原文表述存库、归一在读取时做（`cet_level`）：库里保持"简历上写了什么"，
    HR 打开档案看到的与原件一致；筛选与展示要的那一档由 `cet_level()` 算。

    v1.27.1 定位：**兜底通道**。模型可用时四六级以模型判定为准
    （见 `_cet_from_llm`），这里只在两种情况下被调用：
      ① 模型不可用 / 抽取失败（规则通道、`mode="failed"`）；
      ② 模型给了档位但没通过原文证据自证，退回这里取。
    仍然保留它而不是删掉：模型挂了的时候字段不能整个消失，
    而"抽不到"的代价（界面显示 —、HR 可手填）远小于"给个错值"。
    拿不准就返回 None —— 界面显示"—"，HR 可以手填，不会拿到错值。
    """
    src = text or ""
    if not src.strip():
        return None
    # 收集候选表述：每命中一个正则就把那一段原文存起来（存原文是为了可追溯）
    hits: list[str] = []
    for pat in _CET_HIT_PATS:
        for m in re.finditer(pat, src, re.I):
            got = m.group(0).strip()
            hits.append(got)
            # 「四级和六级」这类并列：整串归一只会认出靠前的"四级"，
            # 必须把并列的**每一项单独**也作为候选塞进去，取最高档才对。
            # 用 `[1-8一二三四五六七八]级` 在**命中串内部**切，不看整篇原文，
            # 所以不会把工作年限「3年」之类误当等级。
            for one in re.findall(r"[1-8一二三四五六七八]\s*[级]", got):
                hits.append(one)
    # v1.27：**「未通过」优先于任何正等级，且必须在这里、归一之前判**。
    # 两个坑叠在一起过：
    # ① 这里原来写成"先算 best、只在没命中时才看未通过" → 「英语六级 未通过」
    #    被当成六级；
    # ② `cet_level` 原来又把负判放在最后 → 即使这里返回了带"未通过"的原文，
    #    归一时仍会先命中"六级"分支。
    # 现在两边都是"负判优先"，口径才真正一致。
    # 误判代价不对称：漏认只是少一个人，误判会把没通过的人放进面谈名单。
    _neg = _CET_NEG_RE.search(src)
    if _neg:
        # 存**命中的那一段原文**（不是硬编码"未通过"）——简历写的是「无四六级证书」
        # 就存「无四六级」，HR 打开档案看到的才与原件一致。
        return _neg.group(0)
    if hits:
        # 同一次抽取里可能同时命中「四级」与「六级」，取**等级最高**的那段原文 ——
        # 与 `cet_level` 的"最高档优先"口径一致，否则库里存了四级、
        # 归一后却是六级，两边对不上（同一个值两套口径 = 迟早分叉）。
        best = max(hits, key=lambda h: (CET_RANK.get(cet_level(h), 0), len(h)))
        if CET_RANK.get(cet_level(best), 0) > 0:
            return best
    return None


def cet_level(raw: str | None) -> str:
    """英文/等级表述 → 归一档位。

    返回值取值范围：`'专业八级' / '专业四级' / '考研英语' / '六级' / '四级' / '无' / ''`
    - `''`  = 简历里没写（**不是**"没有证书"）——筛选时算"未提供"，
              必须与 `'无'`（简历明写"未通过"）分开，两者对 HR 的含义完全相反；
    - `'无'` = 简历明确写了没通过。

    **最高档优先**：`专业八级 > 六级 > 考研英语 > 专业四级 > 四级`。
    一个人既写了四级又写了六级（六级通常是后考的），展示与筛选都该按六级 ——
    否则 HR 筛"六级"会漏掉这个人，而对 HR 而言他就是六级。

    读取侧唯一口径：`server` 的筛选与 `ui` 的展示都调它，不在别处重写归一规则。
    """
    s = (raw or "").strip()
    if not s:
        return ""
    # v1.27：「未通过」必须**最先判**。
    # 原来放在最后，于是「英语六级 未通过」先命中下面的"六级"分支直接返回
    # —— 归一成六级，HR 筛"六级"会把一个没通过的人筛进来。这比漏一个严重得多：
    # 漏只是少一个人，误判是把不该要的人排进了面谈名单。
    if _CET_NEG_RE.search(s):
        return "无"
    # 往下按"最高档优先"扫，一旦命中即返回 —— 顺序即优先级。
    # ⚠️ 每一档都必须同时认**阿拉伯数字与汉字**（「专八」/「专8」、「四级」/「四」）。
    # 原来只写 `[8]` 时「专八」匹配不上、`cet_level` 返回 "" → 界面上是空标签、
    # 筛选"专业八级"永远 0 人，而数据其实是抽到了的。
    if re.search(r"专业\s*八|专\s*八|专\s*8|tem\s*-?\s*8", s, re.I):
        return "专业八级"
    if re.search(r"六级|六\s*级|cet\s*-?\s*6|(?:^|[^\d])6(?:[^\d]|$)", s, re.I):
        return "六级"
    if re.search(r"考研.{0,4}英语|英语.{0,4}考研", s):
        return "考研英语"
    if re.search(r"专业\s*四|专\s*四|专\s*4|tem\s*-?\s*4", s, re.I):
        return "专业四级"
    if re.search(r"四级|四\s*级|cet\s*-?\s*4|(?:^|[^\d])4(?:[^\d]|$)", s, re.I):
        return "四级"
    return ""


#: **不是**四六级的英语考试（雅思/托福/托业/剑桥商务/全国英语等级考试 PETS）。
#: 为什么必须显式排除：提示词里已经写了"别往档位里套"，但弱模型不听；
#: 而 `cet_level` 的裸数字分支 `(?:^|[^\d])6(?:[^\d]|$)` 会把「雅思 6.5」
#: 里的 6 直接判成"六级" —— 光靠"模型自证"拦不住（它引的原文自己也会被判成六级）。
#: 这是一条**排除**规则，不是抽取规则：它不会让谁被判成六级，只会挡掉误套。
#: ⚠️ 只列英文/缩写与雅思托福这类专名，**不要**把"全国英语等级考试"的中文名
#: 写进来 —— 简历里「通过全国英语等级考试六级」实际就是指六级，排掉会漏人。
_CET_NOT_ENGLISH_RE = re.compile(
    r"雅思|ielts|托福|toefl|托业|toeic|bec\b|剑桥商务|商务英语|pets", re.I)


def _cet_from_llm(level, evidence, text: str) -> tuple[str | None, bool]:
    """四六级**以模型判定为准**，正则（`_find_cet`）只当兜底。

    返回 `(存库的原文表述, 模型值是否被拒)`。

    v1.27.1：由「正则优先、模型值一律不采信」改为「模型优先」。
    为什么改：四六级是**硬筛选条件**，而简历上的写法规则穷举不完 ——
    「CET6 已过」「英语六级 520 分」「考研英语一 78」「TEM-8（良好）」
    「通过全国英语等级考试六级」……每遇到一种就得补一条正则，
    补错了还会误判（裸数字会把出生年份、工作年限、专利号全当成等级）。
    语义理解正是模型的强项，所以判定交给模型。

    但模型值**不能裸用** —— 与 `verify_profile_against_text` 同款纪律，
    必须同时满足三条，缺一即退回规则值：
      1. 档位在白名单里（`CET_RANK` 的键，挡住模型自造的档位）；
      2. 给了 `cet_evidence` 证据片段；
      3. 证据能在简历**原文**里逐字找到（证明它不是凭空编的）。
    再加一条**模型自证**：它给的档位必须能由它自己引的原文片段推出
    （`cet_level(证据) == 档位`），对不上就当它没给。

    ⚠️ 这里的 `cet_level()` 只做**一致性校验**，不是抽取手段 ——
    在整篇简历里「找」英语等级这件事由模型完成，它不在原文里扫数字。

    存库的是**证据原文**而不是档位字符串：与"库里保持简历上写了什么"一致，
    HR 打开档案能看到原件表述；筛选/展示要的档位由 `cet_level()` 归一。
    第二个返回值用于**不留静默降级**：模型给了却没过校验时要告诉 HR，
    而不是悄悄换成规则值（本项目的反幻觉纪律）。
    """
    lv = str(level or "").strip()
    ev = str(evidence or "").strip()
    gave = bool(lv)
    if lv in CET_RANK and ev and not _CET_NOT_ENGLISH_RE.search(ev) and cet_level(ev) == lv:
        # 证据校验两档：先认**逐字相同**，再认**排版差异**（空格/全角/换行不同，
        # 与 `verify_profile_against_text` 用 `_norm_for_search` 同款口径）。
        # 只做逐字会让模型因一个空格就被判"编造"→ 频繁退回规则值，
        # 等于把模型优先改回正则优先，所以这里必须有第二档。
        src = str(text or "")
        if ev in src or _norm_for_search(ev) in _norm_for_search(src):
            return ev, False
    return _find_cet(text), gave


_PHONE_LABEL = r"(?:手机(?:号码)?|电话|联系方式|Tel|TEL|Phone|Mobile)"
_PHONE_LABEL_RE = re.compile(_PHONE_LABEL, re.I)
_EMAIL_LABEL_RE = re.compile(r"(?:邮箱|电子邮箱|e-?mail|邮件)", re.I)
# 推荐人/导师/单位等第三方联系方式：不能当求职者本人的电话/邮箱，
# 否则可能把错误号码写进身份键，甚至把两个人并进同一份档案。
_CONTACT_THIRD_PARTY_RE = re.compile(
    r"(?:推荐人|证明人|紧急联系人|导师|指导教师|辅导员|家长|父母|"
    r"招聘联系人|招聘电话|招聘邮箱|人事电话|人事邮箱|HR电话|HR邮箱|"
    r"单位电话|公司电话|学校电话|学院电话|办公电话|咨询电话|教务处|研究生院)", re.I)
# 允许 138****1234（求职者常自行脱敏）、138 1234 5678、138-1234-5678、(029)8888xxxx
_PHONE_TOKEN = r"1[3-9](?:[\d*\-‑\s]{6,14})\d"
_LANDLINE_TOKEN = r"0\d{2,3}[\-\s]?\d{7,8}"


def _contact_chunks(text: str) -> list[str]:
    """把原文切成不含第三方标签的联系方式候选片段。"""
    out: list[str] = []
    for line in str(text or "").splitlines():
        for part in re.split(r"[;；|｜\t]+", line):
            part = part.strip()
            if part and not _CONTACT_THIRD_PARTY_RE.search(part):
                out.append(part)
    return out


def _find_contact(text: str) -> dict:
    """抽取联系方式。

    要点：简历上的手机号经常是**求职者自己脱敏过的**（如 `138****1234`），
    严格按 11 位纯数字匹配会漏掉，进而导致身份键退化到邮箱、联系方式为空。
    因此先在有"电话/手机"标签的行里取号，再去掉分隔符校验位数。
    跳过「推荐人/导师/单位电话」这类第三方联系方式行，避免抽错号码。
    """
    chunks = _contact_chunks(text)
    phone = None
    for ch in chunks:
        labeled = re.search(_PHONE_LABEL_RE.pattern + r"[:：]?\s*(" + _PHONE_TOKEN + r")",
                            ch, re.I)
        if labeled:
            phone = re.sub(r"[\s\-‑]+", "", labeled.group(1))
            break
    if not phone:
        for ch in chunks:
            m = re.search(_PHONE_TOKEN, ch)
            if m:
                phone = re.sub(r"[\s\-‑]+", "", m.group(0))
                break
    if not phone:
        for ch in chunks:
            m = re.search(_LANDLINE_TOKEN, ch)
            if m:
                phone = m.group(0).strip()
                break
    email = None
    for ch in chunks:
        m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", ch)
        if m:
            email = m.group(0)
            break
    return {
        "phone": phone,
        "email": email,
    }


def _jd_terms(jd: dict) -> list[str]:
    """岗位 JD 里写明的技能词（必需 + 加分）。

    为什么要让 JD 的词表参与技能识别：本体（`config/ontology.json`）是按材料领域
    建的，遇到软件岗位的 `Java`、`Spring Boot` 根本认不出来——简历抽取结果里
    只有 `SQL`，于是"软件岗候选人"对软件岗 JD 命中 0 项、被当成不适合（实测踩到）。
    把 JD 里的词也当作待识别词表，等于**让每把尺子自带词表**：
    以后招财务、法务、IT 运维，只要在 JD 里写清楚技能，命中判定就成立，
    不需要每次都去扩本体。命中同样要过"原文必须有证据"这一关（反幻觉口径不变）。
    """
    must = ((jd or {}).get("must") or {}).get("skills_required") or []
    pref = ((jd or {}).get("preferred") or {}).get("skills") or []
    out: list[str] = []
    for s in list(must) + list(pref):
        t = str(s or "").strip()
        if t and t not in out:
            out.append(t)
    return out


def extract_heuristic(text: str, jd: dict) -> dict:
    """纯规则通道：不需要任何模型，字段 + 本体词表扫描 + **岗位 JD 词表**。

    只在模型未启用 / 调用失败时兜底使用；联培纠偏等规则判断只在规则通道做，
    有模型时这些判断交给模型（见提示词要求），不再用规则改写模型输出。
    """
    # `normalize_skills` 末尾会自动补上本体词表在原文中的扫描结果，
    # 因此这里只需把 JD 词表喂进去，两份词表的结果最终合并去重（按 canonical）。
    detail = nz.normalize_skills(_jd_terms(jd), text, source="jd")
    fields = {
        "name": _find_name(text),
        "education": _find_education(text),
        "years": _find_years(text),
        "school": _find_school(text),
        # v1.29：第一学历（本科）院校。与 school 是两件事，抽不到留空（筛选落「未识别」）
        "first_degree_school": _find_first_degree_school(text),
        # v1.29.2：完整学历院校经历（规则通道兜底，模型不可用时至少给得出）
        "education_history": _edu_history_heuristic(text),
        # 规则通道不强行解析工作经历（单位/职位写法太杂，容易误判）；
        # 模型不可用时留空，时间线检查会明确标“缺工作经历时间”。
        "work_history": [],
        "major": _find_major(text),
        "current_org": _find_org(text),
        "certificates": _find_certs(text),
        "contact": _find_contact(text),
        "gender": _find_gender(text),
        # v1.27.1：四六级原文表述。**规则通道 = 兜底**（模型可用时以模型判定为准，
        # 见 `_cet_from_llm`）；HR 拿它做硬筛选，不能只靠 certificates。
        "cet": _find_cet(text),
    }
    _prefer_degree_granting_school(fields, text)
    return _assemble(text, fields, detail, mode="heuristic")


_LLM_SYSTEM = (
    "你是简历结构化抽取器。只依据给定简历原文抽取字段，**严禁编造**。\n"
    "严格输出 JSON，不要解释、不要代码块标记。字段：\n"
    "name, education(大专/本科/硕士/博士), years(整数), school, major, current_org,\n"
    # v1.29：第一学历（本科）院校。必须与 school 分开给 —— 简历里学校常不止一所，
    # 而「本科985/211」这个筛选要的是**本科那所**，不是最高学历那所。
    "first_degree_school(第一学历/本科就读的院校；简历没写本科是哪所就**不要输出**),\n"
    "first_degree_evidence(first_degree_school 对应的**原文原样片段**，逐字照抄),\n"
    # v1.29.2（业务方要求）：学历院校经历要**完整**，不能只给最高那一所 ——
    # HR 看学校水平是从本科一路看到博士的，中间的研究生段丢了就没法判断。
    "education_history(数组，**教育经历里写了几段就给几段**，按时间先后；每项 {degree:大专/本科/硕士/博士, school:院校全名, major:专业, start:开始时间, end:结束时间}；start/end 统一写成 YYYY.MM，在读的结束时间写\"至今\"；简历原文没写起止时间就留空字符串，**不要按学制或推测补时间**；只写了一段就给一项，简历没写学历经历则输出空数组),\n"
    "work_history(数组，**只列正式工作/实习经历**，按时间先后；每项 {org:单位全名, title:岗位/职位, kind:正式/实习/兼职/不明, start:开始时间, end:结束时间}；kind 必须结合简历上下文判断：暑期实习生、实习工程师等=实习，兼职=兼职，在职岗位=正式，看不出来=不明；start/end 统一写成 YYYY.MM，在职的结束时间写\"至今\"；简历原文没写起止时间就留空字符串，**不要推测**；没有工作经历则输出空数组),\n"
    "联合培养/合作办学/联合招生：education_history 每项的 school 必须填**学位授予/学籍所在单位**；联合培养单位放到 joint_school（可选）。"
    "同一学历同时出现「XX大学（联合培养硕士）」和「YY大学（硕士）」时，school 必须填 YY大学这种学位授予单位，"
    "绝不能因为 XX大学名气大/排名高就把它当 school。school 字段也遵守同一规则。\n"
    "skills(数组，每项 {name:技能名, evidence:该技能在原文中出现的**原样片段**}),\n"
    "certificates(字符串数组),\n"
    # v1.27：**四六级由模型判定**（用户 2026-10-15 要求：不要正则匹配）。
    # 语义理解是模型的强项：「通过全国英语等级考试（PETS）五级」「英语六级 520 分」
    # 「CET6 已过」「英语专业八级」「考研英语一 78」这类写法规则穷举不完。
    # 但它是**硬筛选条件**（HR 会拿它筛人），所以模型给的值必须**过原文校验**
    # （`verify_profile_against_text` 的同款纪律：证据不在原文里就退回规则值）。
    # 模型要给两样东西：档位（归一后的）＋ 原文片段（可追溯、可被校验）。
    "cet_level(英语等级档位，从下面这些里**选一个**：\"六级\" / \"四级\" / "
    "\"专业八级\" / \"专业四级\" / \"考研英语\" / \"无\"；"
    "写\"无\"只用于简历**明确说没通过/未取得**的情况；"
    "简历里压根没提英语等级就**不要输出这个字段**),\n"
    "cet_evidence(cet_level 对应的**原文原样片段**，逐字照抄，不得改写拼接),\n"
    "honors(数组，每项 {category:奖学金/荣誉/论文/专利, name:简短名称, "
    "evidence:该条在原文中出现的**原样片段**}),\n"
    "contact{phone,email}（只填**求职者本人**的手机和邮箱，不要填推荐人/导师/紧急联系人/单位电话邮箱；原文没有就留空或不输出）,\n"
    "contact_evidence(对象 {phone, email}：分别是包含该联系方式的**原文原样片段**，逐字照抄，必须同时包含号码/邮箱与「手机/电话/邮箱」等上下文；没有或不是本人联系方式就不要输出),\n"
    "confidence(0-1，抽取可信度)。\n"
    "field_evidence(对象)：基本信息每个字段对应的**原文原样片段**，"
    "键为 name/education/school/major/years/current_org/first_degree_school，"
    "例如 {\"school\":\"西安电子科技大学\",\"major\":\"计算机科学与技术\"}；"
    "原文里没有的字段不要给证据，也不要给值。\n"
    "院校/专业原样抽取：school、first_degree_school 与 education_history 每项的 school "
    "必须照抄原文的**完整校名**，保留分校/校区后缀（如「中国石油大学（华东）」「哈尔滨工业大学(深圳)」"
    "「东北大学秦皇岛分校」「大连理工大学盘锦校区」），独立学院也照全称（如「太原理工大学现代科技学院」），"
    "不得简写成母体校名或去掉括号；"
    "院系名（如经济管理学院、材料学院）不能当作 school，也不能当作 major；"
    "major 照原文写完整专业名，不要把学院名、学历、班级、英语等级写进 major；"
    "原文只写「北京」而没写校区时不要自己补成别的校区。\n"
    "纪律：\n"
    "1) 只抽与岗位相关的技术/工艺/表征/软件/管理技能，通用软技能不要；\n"
    "2) evidence 必须是原文中逐字存在的片段，不得改写、不得拼接；\n"
    "3) 原文未提及的信息一律留空或不输出，不要猜测；\n"
    "   3.1) honors 要抽全：奖学金/奖项（含国家、校级、专项）、荣誉称号、论文（含发表/收录/篇数/期刊）、专利（含专利号、实用新型、软著），以及连续多年获奖、团体奖这类表述；\n"
    "   3.2) cet_level 只认**英语等级**：一个人同时写了四级和六级，给**更高的那档**（六级）；"
    "「雅思 6.5 / 托福 90 / PETS 五级 / 商务英语」**不属于**上面的档位，不要往里套——"
    "那就输出这个字段会害 HR 筛错人。\n"
    "4) 禁止抽取民族、婚姻、生育、宗教、健康、身份证号、住址、政治面貌、身高体重、照片等敏感信息。"
)



def _norm_for_search(v: str) -> str:
    """比对用的规范化：去掉所有空白与常见分隔符，手机号/邮箱的排版差异不该算"找不到"。"""
    return re.sub(r"[\s\-()（）·,，.。:：]", "", str(v or "")).lower()


def _contact_line_ok(kind: str, val: str, text: str) -> bool:
    """模型没给联系方式证据片段时的上下文校验：值须出现在非第三方联系方式的片段里。"""
    nval = _norm_for_search(val)
    if not nval:
        return False
    for chunk in _contact_chunks(text):
        if nval not in _norm_for_search(chunk):
            continue
        if kind == "email" or _PHONE_LABEL_RE.search(chunk) or _EMAIL_LABEL_RE.search(chunk):
            return True
    return False


def verify_profile_against_text(fields: dict, field_evidence: dict,
                                text: str,
                                contact_evidence: dict | None = None) -> tuple[dict, list[str]]:
    """**逐个字段验证据**：值必须能在原文里找到，否则丢掉并记录未通过字段。
    v5.1.1 起模型可用时不再用规则值覆盖；未通过的字段留空并由上层如实标注。

    为什么必须有这一步：模型抽的是"看起来对"的值，一旦它把
    `13800001111` 写成 `138-0000-1111` 还好（规范化后能对上），
    但把年份写成 2015（原文 2015.09）也对不上——
    没有校验就等于允许模型悄悄改写事实，档案里出现的东西原文没有，
    HR 无从发现（这正是本项目反幻觉原则要防的）。

    返回 `(通过校验的字段, 未通过的字段名列表)`。
    """
    t_raw = str(text or "")
    t_norm = _norm_for_search(t_raw)
    ok: dict = {}
    bad: list[str] = []
    # v1.29：`first_degree_school` 同样要过"值必须在原文里"这道关 ——
    # 它和 school 一样是可直接改变筛选结果的事实，不能凭模型一句话就写进库。
    for k in ("name", "education", "school", "major", "current_org", "first_degree_school"):
        v = fields.get(k)
        if v in (None, "", "—"):
            continue
        if k == "name" and not _valid_person_name(v):
            bad.append(k)
            continue
        if k in ("school", "first_degree_school") and not _valid_school_name(v):
            bad.append(k)
            continue
        ev = str((field_evidence or {}).get(k) or "")
        # 证据片段本身必须在原文里（证明模型不是凭空写的），且值也要在原文里。
        # 学历是归一后的标准词，原文可能写的是同义写法（研究生/学士/专科），
        # 所以按同义表检查，不能只匹配标准词。
        ev_ok = bool(ev) and _norm_for_search(ev) in t_norm
        if k == "education":
            val_ok = any(_norm_for_search(x) in t_norm
                         for x in _DEGREE_EVIDENCE_FORMS.get(v, (v,)))
        else:
            val_ok = _norm_for_search(v) in t_norm
        if ev_ok and val_ok:
            # 只做证据校验与合法性校验，不改写模型给出的校名：
            # 有模型时校名以模型抽取为准，规则补全只在模型不可用的规则通道做。
            ok[k] = v
        else:
            bad.append(k)
    # 年限：只要求是原文里出现过的整数（"3 年经验"里的 3）
    yrs = fields.get("years")
    if isinstance(yrs, int) and yrs > 0:
        ok["years"] = yrs
    elif yrs is not None:
        bad.append("years")
    # 联系方式：必须与原文里的号码/地址逐位一致（去掉分隔符后比对）
    ct = fields.get("contact")
    if ct and not isinstance(ct, dict):
        bad.append("contact")
        ct = {}
    elif not isinstance(ct, dict):
        ct = {}
    c_ev = contact_evidence if isinstance(contact_evidence, dict) else {}
    _ev_all = field_evidence if isinstance(field_evidence, dict) else {}
    for kind in ("phone", "email"):
        val = str(ct.get(kind) or "").strip()
        if not val:
            continue
        nval = _norm_for_search(val)
        if not nval or nval not in t_norm:
            bad.append(kind)
            continue
        ev = str(c_ev.get(kind) or _ev_all.get(kind) or "").strip()
        if ev:
            nev = _norm_for_search(ev)
            # 证据片段必须逐字在原文里且包含该联系方式；出现推荐人/导师/单位等
            # 第三方标签时一律不采信，避免把别人的号码写进身份键。
            if (nval in nev and nev in t_norm
                    and not _CONTACT_THIRD_PARTY_RE.search(ev)):
                ok.setdefault("contact", {})[kind] = val
            else:
                bad.append(kind)
        elif _contact_line_ok(kind, val, t_raw):
            ok.setdefault("contact", {})[kind] = val
        else:
            bad.append(kind)
    return ok, bad



def verify_honors_against_text(items, text: str) -> list[dict]:
    """**逐条验原文**：证据片段必须逐字出现在简历里，否则丢掉。

    和 `verify_profile_against_text` 同一个道理：模型说"他获过国家奖学金"很容易，
    但简历里根本没写就是**编的**，档案里出现 HR 无从核对的东西比没有更糟。
    顺带做规范化比对（去掉空白/标点差异），避免因为排版空格被判假。
    """
    t_norm = _norm_for_search(text or "")
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for it in items or []:
        if not isinstance(it, dict):
            continue
        cat = (it.get("category") or "").strip()
        name = (it.get("name") or "").strip()
        ev = (it.get("evidence") or "").strip()
        if cat not in ("奖学金", "荣誉", "论文", "专利") or not name or not ev:
            continue
        if _norm_for_search(ev) not in t_norm:
            continue                     # 证据不在原文里 → 丢弃（不猜、不放行）
        key = (cat, _norm_for_search(ev)[:40])
        if key in seen:
            continue
        seen.add(key)
        out.append({"kind": cat, "name": name, "evidence": ev,
                    "from": "模型（已核对原文）"})
    return out


def merge_honors(llm_items, rule_items) -> list[dict]:
    """合并模型抽取与规则抽取：模型优先（同一条不重复），规则兜底。

    为什么两路都要：模型抽得全但可能漏掉格式很规整的（规则擅长）；
    规则稳但认不出自由表述。两路合并后覆盖面最大，且都有原文兜底。
    """
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for src in (llm_items or [], rule_items or []):
        for it in src or []:
            ev = (it.get("evidence") or "").strip()
            key = (it.get("kind") or "", _norm_for_search(ev)[:40])
            if not ev or key in seen:
                continue
            seen.add(key)
            out.append(it)
    # 排序：奖学金 → 荣誉 → 论文 → 专利，同类保持原顺序（原文出现顺序）
    order = {"奖学金": 0, "荣誉": 1, "论文": 2, "专利": 3}
    out.sort(key=lambda x: order.get(x.get("kind"), 9))
    return out


def _llm_usable(conf: dict | None) -> bool:
    """模型配置是否真的可用：已启用，且至少给了接口地址或 Key。

    本地推理服务（Ollama / vLLM）通常不需要 API Key，只看 `api_key` 会把
    「已启用且有地址」的模型静默判成不可用、整份简历退回规则通道。
    """
    if not isinstance(conf, dict) or conf.get("enabled") is False:
        return False
    return bool(str(conf.get("base_url") or "").strip()
                or str(conf.get("api_key") or "").strip())


def extract_llm(text: str, jd: dict, model: str, base_url: str, api_key: str) -> dict:
    # v5.1.1（业务方）：原文尽量整份交给模型，不再只给前 8000 字——
    # 院校/教育经历常在简历中后段，截断会导致模型看不到真实学校。
    # 仍保留 30000 字上限兜底，避免异常超长扫描件把请求撑爆；正常简历远小于此。
    _text = (text or "")[:30000]
    _started = time.time()
    _host = ""
    try:
        _host = urllib.parse.urlparse(str(base_url or "")).netloc
    except Exception:                                         # noqa: BLE001
        pass
    _LOG.info("模型抽取开始", extra=log_fields(
        model=model, host=_host, text_chars=len(_text),
        jd_role=(jd or {}).get("role") or ""))
    payload = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": _LLM_SYSTEM},
            {"role": "user", "content": f"【岗位】{jd.get('role', '')}\n【简历原文】\n{_text}"},
        ],
    }
    # v1.23.2：**必须走同一套 provider 适配**。
    # 原来这里是独立拼 payload，没经过 llm._apply_provider_quirks，
    # 于是 qwen3 缺 enable_thinking=false → 400 → 被 except 静默降级到规则通道：
    # 界面上看起来"分析过了"，实际模型一次都没调成功。
    try:
        from ..agent.llm import _apply_provider_quirks
        payload = _apply_provider_quirks(payload, {"model": model})
    except Exception:                                         # noqa: BLE001
        if str(model).startswith("qwen3"):
            payload["enable_thinking"] = False
    _headers = {"Content-Type": "application/json"}
    if str(api_key or "").strip():
        # 本地 Ollama / vLLM 可无 Key；空 Bearer 有的网关会直接 401。
        _headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=_headers,
        method="POST",
    )
    with net.urlopen(req, timeout=90) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    content = body["choices"][0]["message"]["content"].strip()
    content = re.sub(r"^```(?:json)?|```$", "", content).strip()
    out = json.loads(content)
    _LOG.info("模型抽取成功", extra=log_fields(
        model=model, host=_host, text_chars=len(_text),
        elapsed_ms=int((time.time() - _started) * 1000)))
    return out


def _assemble(text: str, fields: dict, detail: list[dict], mode: str) -> dict:
    # v1.24.1：**姓名不能是邮箱账号的本地部分**。放在这里是因为两条抽取通道
    # （规则 / 模型）都会经过它，一处拦截就够——放在通道里各写一遍必然漏。
    if _name_is_email_local(fields.get("name"), fields.get("contact")):
        fields = dict(fields)
        fields["name"] = None
        fields["name_rejected"] = "邮箱地址的本地部分不是姓名"
    # v1.24.5：**校招口径的工作年限一律归 0**。
    # 为什么必须放在这里：之前只加在**模型分支**里，规则通道（模型不可用时走的
    # 那条）仍按 `_find_years` 推断——实测演示数据 10 人全是 `years_exp=1`。
    # 两条通道都经过 `_assemble`，放这里才是一处生效。
    # 判档不看年限（tier.py 不引用 years_exp），所以归 0 不影响档位。
    if fields.get("years") is not None:
        fields = dict(fields)
        fields["years"] = 0
        fields["years_note"] = "校招口径：不推断工作年限，统一按应届（0 年）处理"
    verified = [d for d in detail if d.get("verified")]
    unverified = [d for d in detail if not d.get("verified")]
    found = sum(1 for k in ("name", "education", "years") if fields.get(k))
    if verified:
        found += 1
    return {
        **fields,
        "skills": [d["canonical"] for d in verified],
        "skill_detail": detail,
        "unverified_skills": [d["canonical"] for d in unverified],
        "extract_mode": mode,
        "confidence": round(found / 4, 2),
    }



# ============================================================================
# 荣誉 / 论文 / 专利（v1.17）
# ============================================================================
# 只认**原文里逐字出现**的说法：正则的好处之一就是天然满足"每个结论都能指回原文"。

_HONOR_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("奖学金", (
        "国家奖学金", "政府奖学金", "校一等奖学金", "校二等奖学金", "校三等奖学金",
        "一等奖学金", "二等奖学金", "三等奖学金", "特等奖学金", "学业奖学金",
        "优秀学生奖学金", "助学奖学金", "格林奖学金", "国家励志奖学金", "单项奖学金",
    )),
    ("荣誉", (
        "优秀毕业生", "优秀学生干部", "三好学生", "优秀学生", "优秀团员", "优秀共产党员",
        "先进个人", "优秀员工", "优秀论文奖", "优秀导师", "优秀课程", "标兵",
        "优秀青年", "杰出青年", "先进个人称号",
    )),
    ("论文", (
        "期刊论文", "学术论文", "会议论文", "SCI", "EI", "CSSCI", "核心期刊",
        "发表论文", "论文发表", "CNKI", "万方", " ResearchGate",
    )),
    ("专利", (
        "发明专利", "实用新型", "外观设计", "专利号", "专利申请", "软件著作权", "软著",
    )),
)

# 「获/授予/荣获」前缀：用来确认上下文是"拿到了"而不是"申请了"
_AWARD_VERB = ("获", "授予", "荣获", "获得", "被评为", "当选")

# 专利号：ZL + 年份 + 序号（CN/US 等可带）
_PATENT_NO = re.compile(r"(?:ZL|CN|US)\s?\d{6,}[A-Z0-9.\-]{0,12}", re.I)
# 篇数：发表论文 3 篇 / 论文 2 篇
_PAPER_COUNT = re.compile(r"(?:发表)?(?:论文|文章)\s*\d{1,2}\s*篇")


def _looks_like_paper_context(line: str) -> bool:
    return any(k in line for k in ("论文", "期刊", "会议", "发表", "SCI", "EI", "CNKI"))


def extract_honors(text: str) -> list[dict]:
    """抽取奖学金 / 荣誉 / 论文 / 专利。每条带原文片段（evidence）。

    规则：
    - 命中关键词**且**所在行有"获/授予/授予"等动词，或该行就是一行荣誉/论文罗列；
    - 专利另外接受"专利号 ZL2024…"这种强特征（不要求动词）；
    - 同一条同一行只出一次，跨行去重；
    - **不推断**：原文没写就一条都没有（缺=未识别，不是"没有"）。
    """
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for raw in (text or "").split("\n"):
        line = raw.strip().strip("·•|\t ")
        if not line or len(line) > 200:
            continue
        has_verb = any(v in line for v in _AWARD_VERB)
        # ① 专利（强特征优先：专利号不需要动词）
        for _m in _PATENT_NO.finditer(line):
            _no = _m.group(0)
            key = ("专利", _no)
            if key not in seen:
                seen.add(key)
                out.append({"kind": "专利", "name": _no, "evidence": line})
        if "专利" in line:
            key = ("专利", line[:40])
            if key not in seen and (has_verb or "申请" in line or "授权" in line):
                seen.add(key)
                out.append({"kind": "专利", "name": line[:60], "evidence": line})
        # ② 奖学金 / 荣誉
        for kind, kws in _HONOR_RULES[:2]:
            for kw in kws:
                if kw in line and (has_verb or len(line) <= 24):
                    key = (kind, kw)
                    if key not in seen:
                        seen.add(key)
                        out.append({"kind": kind, "name": kw, "evidence": line})
                    break
        # ③ 论文
        m = _PAPER_COUNT.search(line)
        if m or any(k in line for k in ("SCI", "EI", "期刊论文", "会议论文", "学术论文",
                                        "核心期刊", "CNKI", "发表论文")):
            if has_verb or _looks_like_paper_context(line):
                name = (m.group(0) if m else "") or "、".join(
                    k for k in ("SCI", "EI", "核心期刊", "期刊论文", "会议论文") if k in line) or "论文"
                key = ("论文", name)
                if key not in seen:
                    seen.add(key)
                    out.append({"kind": "论文", "name": name, "evidence": line})
    return out


def extract(text: str, jd: dict, use_llm: bool = False, llm_conf: dict | None = None,
            filename: str | None = None) -> dict:
    """统一入口。**绝不抛错**——任何失败都退化为规则通道，简历不会因抽取失败而丢失。

    `filename`：来源文件名。姓名在图片/页眉里的 PDF 解析不出正文姓名，
    此时按文件名兜底（大多数简历文件以姓名开头），并在 `name_source` 里如实标注。
    """
    safe_text, sensitive_found = sanitize.scrub(text)
    # 规则联系方式只作兜底：有模型时以模型抽取且通过原文校验的值为准
    # （模型漏抽、抽错或调用失败时再用这里的规则结果）。
    _rule_contact = _find_contact(text)

    if use_llm and _llm_usable(llm_conf):
        _t0 = time.time()
        _model = llm_conf.get("model") or "deepseek-chat"
        _base = str(llm_conf.get("base_url") or "https://api.deepseek.com/v1")
        _LOG.info("抽取通道选择", extra=log_fields(
            mode="llm", model=_model, text_chars=len(safe_text),
            filename=filename or ""))
        try:
            _ck = (hashlib.sha1(safe_text.encode("utf-8")).hexdigest(),
                   str(_model), str(_base), str((jd or {}).get("role") or ""),
                   _LLM_PROMPT_VERSION)
            with _LLM_CACHE_LOCK:
                _cached = _LLM_CACHE.get(_ck)
            if _cached is not None:
                raw = copy.deepcopy(_cached)
                _LOG.info("模型抽取命中缓存", extra=log_fields(
                    model=_model, elapsed_ms=int((time.time() - _t0) * 1000)))
            else:
                raw = extract_llm(safe_text, jd, model=_model,
                                  base_url=_base,
                                  api_key=str(llm_conf.get("api_key") or ""))
                with _LLM_CACHE_LOCK:
                    if len(_LLM_CACHE) >= _LLM_CACHE_MAX:
                        _LLM_CACHE.pop(next(iter(_LLM_CACHE)), None)
                    _LLM_CACHE[_ck] = copy.deepcopy(raw)
            clean, removed = sanitize.strip_forbidden(raw)
            # v1.27.1：四六级**由模型判定**（带原文证据自证），规则只兜底。
            # 必须在 `_llm_fields` 之前算 —— 下面两处都要用同一个值，
            # 各算一遍必然分叉（本项目在别处已经为这个栽过）。
            cet_val, cet_rejected = _cet_from_llm(
                clean.get("cet_level"), clean.get("cet_evidence"), text)

            raw_skills: list[str] = []
            claims: dict[str, str] = {}
            for item in (clean.get("skills") or []):
                if isinstance(item, dict):
                    nm = str(item.get("name") or "").strip()
                    if nm:
                        raw_skills.append(nm)
                        if item.get("evidence"):
                            claims[nm] = str(item["evidence"])
                elif isinstance(item, str):
                    raw_skills.append(item)

            detail = nz.normalize_skills(raw_skills, safe_text, llm_evidence=claims)
            # v1.13.7：基本信息先过**证据校验**再采信——模型说姓名/学校/专业，
            # 前提是它们真的写在简历里（原文没有的一律丢掉，退回规则值）。
            _llm_fields = {
                "name": clean.get("name"),
                "education": normalize_degree(clean.get("education")),
                "years": int(clean["years"]) if str(clean.get("years", "")).strip().isdigit() else None,
                "school": clean.get("school"),
                # v1.29：第一学历院校。与 school 分开抽、分开验 —— 简历里常有两所学校，
                # 合在一起就会把"本科双非、硕士985"的人算成"本科985"。
                "first_degree_school": clean.get("first_degree_school"),
                # v1.29.2：完整学历院校经历。**逐段校验校名在原文里**（与
                # 其它基本信息同一道关）——编一个原文没有的院校比少抽一段严重。
                "education_history": _edu_history_from_llm(clean.get("education_history"), text),
                # v6.3.8：工作经历起止时间（只用于时间线检查，不参与评分）
                "work_history": _work_history_from_llm(clean.get("work_history"), text),
                "major": clean.get("major"),
                "current_org": clean.get("current_org"),
                "certificates": [c for c in (clean.get("certificates") or []) if isinstance(c, str)],
                # 联系方式以模型抽取为准（下面过原文校验）；模型缺失/未通过时
                # 由本地规则结果兜底（见 verify 之后）。
                "contact": (clean.get("contact")
                            if isinstance(clean.get("contact"), dict) else {}),
                # 性别**只取本地规则的结果，原文取（不是 safe_text）**：
                # 模型即便返回了 gender 也已在 strip_forbidden 里被丢掉，这里再明确覆盖一次，
                # 保证"性别永远不会来自模型"这条约束不依赖上游是否记得过滤。
                "gender": _find_gender(text),
                # v1.27.1：四六级取**模型判定 + 原文证据自证**的结果（见 `_cet_from_llm`）。
                "cet": cet_val,
            }
            # 第一学历的证据单独给（模型按 first_degree_evidence 返回），
            # 合并进 field_evidence 才能走同一套"证据必须逐字在原文里"的校验。
            _ev = dict(clean.get("field_evidence") or {})
            if clean.get("first_degree_evidence"):
                _ev.setdefault("first_degree_school", str(clean["first_degree_evidence"]))
            _ce = clean.get("contact_evidence")
            fields, _unverified = verify_profile_against_text(
                _llm_fields, _ev, text,
                contact_evidence=_ce if isinstance(_ce, dict) else None)
            # 联系方式：模型值通过原文校验就优先用模型；模型没给 / 校验没过
            # 才逐项退回本地规则结果（不因模型漏抽把电话邮箱整项丢掉）。
            _llm_contact = (fields.get("contact")
                            if isinstance(fields.get("contact"), dict) else {})
            fields["contact"] = {
                "phone": _llm_contact.get("phone") or _rule_contact.get("phone"),
                "email": _llm_contact.get("email") or _rule_contact.get("email"),
            }
            # 联合培养/校区等校名判断由模型完成（提示词已明确要求），
            # 这里不再用规则改写模型给出的 school。
            # v5.1.1（业务方）：**模型可用时不再做规则抽取/兜底**。
            # 原文已经完整交给模型，院校/专业/学历等一律以模型结果为准；
            # 规则只在模型不可用时（下面的 except/无 key 分支）才启用。
            # 保留的只有：证据校验（反幻觉）、性别合规（不来自模型）、
            # 四六级证据自证、年限合理性质检 —— 这些是校验，不是另一套抽取。
            fields["education_history"] = _llm_fields.get("education_history") or []
            fields["work_history"] = _llm_fields.get("work_history") or []
            fields["certificates"] = _llm_fields.get("certificates") or []
            fields["gender"] = _find_gender(text)
            fields["cet"] = cet_val
            if cet_rejected:
                _unverified = list(_unverified or []) + ["cet"]
            fields["years"], _ys = _sanity_years(text, fields.get("years"))

            out = _assemble(safe_text, fields, detail, mode="llm")
            # 年限被质检拦下时如实标注（不静默改数字）
            if _ys:
                out["years_rejected"] = _ys
            # 校验没过的字段如实告诉 HR：模型给了但原文里找不到，已丢弃（联系方式走规则兜底）
            if _unverified:
                out["unverified_fields"] = _unverified
            try:
                model_conf = float(clean.get("confidence") or 0)
            except (TypeError, ValueError):
                model_conf = 0.0
            out["confidence"] = round(max(out["confidence"], min(1.0, model_conf)), 2)
            out["sensitive_found"] = sensitive_found
            out["sensitive_fields_removed"] = removed
            # v1.18：荣誉/论文/专利——**模型抽的逐条验过原文**才带出来，
            # 验不过的直接丢（不让模型编的荣誉进档案）。v5.1.1：模型可用时
            # 不再用规则抽取补，规则只在模型不可用的分支里启用。
            out["honors"] = verify_honors_against_text(clean.get("honors"), safe_text)
            _fix_name_from_filename(out, filename)
            return out
        except (urllib.error.URLError, http.client.HTTPException,
                TimeoutError, ConnectionError, OSError,
                KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
            # 静默回退是**反模式**：抽取降级了没人知道，档案里就少了字段也没人查。
            # 回退本身仍然安全（规则通道永远可用），但必须留痕（v1.13.7）。
            # v6.6.20：模型读响应超时（socket.timeout / "The read operation timed out"）
            # 不是 urllib.error.URLError，原来会直接冒到入库层，导致**一封简历失败拖停整批**。
            # 模型超时同样应降级到规则抽取，把这一封处理完，不能阻塞后面的邮件。
            _LOG.warning("模型抽取失败，回退规则通道", extra=log_fields(
                model=_model, error=f"{type(exc).__name__}: {exc}",
                elapsed_ms=int((time.time() - _t0) * 1000)))
            print(f"[extract] 模型抽取不可用，已回退规则通道：{type(exc).__name__}: {exc}",
                  file=sys.stderr)

    try:
        out = extract_heuristic(safe_text, jd)
    except Exception:
        out = _assemble(safe_text, {
            "name": None, "education": None, "years": None, "school": None, "major": None,
            "current_org": None, "certificates": [], "contact": {},
            "first_degree_school": None,
            "gender": _find_gender(text),
            "cet": _find_cet(text),
        }, [], mode="failed")
    out["sensitive_found"] = sensitive_found
    out["sensitive_fields_removed"] = []
    _fix_name_from_filename(out, filename)
    _LOG.info("抽取完成", extra=log_fields(
        mode=out.get("extract_mode"), confidence=out.get("confidence"),
        education=out.get("education"), has_school=bool(out.get("school")),
        has_major=bool(out.get("major")), skills=len(out.get("skills") or [])))
    return out
