"""智能体工具集：模型通过 function calling 调用这些工具去"做事"。

工具是"智能体"与"工作流 + 规则"的分水岭——模型自己决定调哪个、传什么参数、调几次。

按**风险等级**分四类，权限策略各不相同：

===============  ====================================================================  ==========================
类别              工具                                                                   策略
===============  ====================================================================  ==========================
读                检索/取档/统计/技能召回/语义召回/相似人才/管道/收信/审计/提案列表         默认开放
算                匹配分析/多人对比/面试提纲/档位解释                                     默认开放（不改数据）
写（提案）        改阶段/改档/加标签/合并档案/写备注                                       **只产出待确认提案**，HR 点确认才落库
外发（禁用）      发邮件/导出到外部                                                        **不提供**，越界调用直接拒绝
===============  ====================================================================  ==========================

设计要点：写类工具**不返回"已完成"，只返回"已提交待确认"**。
模型因此不可能在 HR 不知情的情况下改动人才库——这是"建议与决定分离"在工具层的落实。
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, timedelta

from .. import auth, db, stages as stages_mod, tiers as tiers_mod, univ
from .. import export as export_mod
from .. import recruit as recruit_mod
from .. import search as search_mod
from ..pipeline import normalize as nz
from ..pipeline import sanitize
from ..pipeline.analyze import analyze_fit, draft_interview
from ..pipeline.tier import grade, major_match
from . import llm

#: 域级写工具：把同类写操作收敛成一个 action 入口；底层旧工具名仍保留，
#: execute() 会把 action 原样转给旧工具，因此提案/校验/审计逻辑完全复用。
MANAGE_ACTIONS: dict[str, dict[str, str]] = {
    "manage_candidate": {
        "set_stage": "set_stage", "set_tier": "set_tier",
        "add_tag": "add_tag", "add_note": "add_note",
        "update_candidate_fields": "update_candidate_fields",
        "reanalyze_candidate": "reanalyze_candidate",
        "reanalyze_batch": "reanalyze_batch",
        "merge_candidates": "merge_candidates",
        "split_candidate": "split_candidate", "mark_review": "mark_review",
        "set_archive": "set_archive", "archive_batch": "archive_batch",
        "archive_by_year": "archive_by_year", "assign_job": "assign_job",
        "unassign_job": "unassign_job",
        "suggest_job": "suggest_job",
        "bulk_initial_pass": "bulk_initial_pass",
        "bulk_assign_job": "bulk_assign_job",
        "set_sign_status": "set_sign_status",
        "set_outcome": "set_stage",
        "set_interview_outcome": "set_stage",
        "set_interview_info": "set_interview_info",
        "route_pending": "route_pending", "manage_avatar": "manage_avatar",
    },
    "manage_job": {
        "create_job": "create_job", "update_job_jd": "update_job_jd",
        "regrade_job": "regrade_job", "set_job_active": "set_job_active",
        "update_job_info": "update_job_info",
    },
    "manage_interview": {
        "set_interview_info": "set_interview_info",
        "update_interview_dict": "update_interview_dict",
    },
    "manage_mail": {
        "manage_mail_template": "manage_mail_template",
        "save_mail_config": "save_mail_config",
        "save_mailbox_config": "save_mailbox_config",
    },
    "manage_plan": {
        "manage_recruit_plan": "manage_recruit_plan",
        "import_recruit_plan_excel": "import_recruit_plan_excel",
    },
    "manage_system": {
        "manage_user": "manage_user", "manage_department": "manage_department",
        "import_domain_pack": "import_domain_pack",
        "save_settings": "save_settings", "save_model_config": "save_model_config",
        "rebuild_brief": "rebuild_brief",
        "clear_chat_history": "clear_chat_history",
        "restore_chat_history": "restore_chat_history",
        "truncate_chat": "truncate_chat",
        "remove_source_files": "remove_source_files",
        "restore_source_files": "restore_source_files",
    },
}
MANAGE_TOOL_NAMES = set(MANAGE_ACTIONS)
#: 旧写工具名 → 域级入口（SOP/旧提示词仍写旧名字时自动映射）
MANAGE_BY_OLD = {old: manage for manage, acts in MANAGE_ACTIONS.items()
                 for old in acts.values()}

WRITE_TOOLS = {"set_stage", "set_tier", "add_tag", "merge_candidates", "add_note",
               # v1.16 补齐：这些动作以前只有界面能点，agent 调不到
               "assign_job", "unassign_job", "suggest_job", "mark_review",
               "set_archive", "archive_batch", "split_candidate",
               "create_job", "update_job_jd", "regrade_job",
               # v1.25 补齐：配置类写操作（授权码等敏感项）一律走提案+审计
               "save_mail_config", "save_mailbox_config", "update_interview_dict", "save_settings",
               "save_model_config", "update_candidate_fields", "reanalyze_candidate",
               "reanalyze_batch", "route_pending", "archive_by_year",
               "bulk_initial_pass", "bulk_assign_job", "set_sign_status",
               "restore_source_files", "remove_source_files", "rebuild_brief",
               "clear_chat_history",
               # v5.1：系统管理类写操作（此前只有界面能操作）
               "set_interview_info", "manage_mail_template", "set_job_active",
               "manage_department", "manage_user", "manage_recruit_plan",
               "import_domain_pack",
               # v5.1.1：头像 / 岗位信息 / 对话历史 / 招聘计划 Excel
               "manage_avatar", "update_job_info", "restore_chat_history",
               "truncate_chat", "manage_conversation", "import_recruit_plan_excel",
               "save_embedding_config", "rebuild_search_index",
               "manage_school_subject", "manage_dead_letter",
               # 域级 action 入口（底层旧工具仍可用）
               "manage_candidate", "manage_job", "manage_interview",
               "manage_mail", "manage_plan", "manage_system"}
# ingest_resumes / export_resumes **不在** WRITE_TOOLS：它们是直接执行的
# （取数据、给下载指引），标成"写·需确认"会让界面与实际行为不一致。
# run_proactive_scan 也**不在** WRITE_TOOLS：它只建提案、不改业务数据，
# 标 write=True 却直接执行会让界面/审计口径与实际行为分叉。

# 明确拒绝的工具名（不提供实现，但出现在提示里会被拦下并告知用户）
DISABLED_TOOLS = {"send_email", "send_message", "export_external", "delete_candidate",
                  "delete_resume", "reject_candidate", "notify_candidate"}

READ_TOOLS = {"search_candidates", "get_candidate", "get_candidates", "pool_stats", "search_by_skills",
              "semantic_search", "similar_candidates", "pipeline_overview",
              "mailbox_status", "list_inbox_mails", "list_audit", "list_import_history", "list_proposals",
              "explain_grade", "import_diagnostics", "daily_brief",
              "assistant_capabilities", "job_detail",
              "list_jobs",
              "get_candidate_projects",
              "interview_calendar",
              # v1.25：邮件模板与配置（读只回掩码，绝不回明文密钥）
              "list_mail_templates", "get_mail_template", "get_mail_config",
              "test_mail_config", "list_dead_letters",
              # v1.25：字典 / 来源 / 回收站 / 运行记录
              "get_interview_dict", "list_source_files", "list_removed_files",
              "list_agent_runs", "test_model", "get_embedding_config",
              # v2.0.7：学校查询（本地）与对外搜索（护栏 + 需配置）
              "school_info", "web_search", "get_school_subjects",
              # v4.0.16：招聘进度（只读，不含电话）
              "recruit_overview", "recruit_export",
              "recruit_progress", "recruit_gaps", "recruit_roster",
              "recruit_signed_list", "recruit_health", "recruit_years",
              # v4.3.0：生成名单下载链接（按阶段/面试日期）
              "export_roster",
              # v4.4.0：面试日程 Excel / .ics
              "export_interview_schedule", "export_interview_ics",
              "export_resume_bundle",
              # v5.1.1：来源邮件 / 附件原文（此前只给摘要）
              "get_source_mail", "get_document_text",
              "get_feedback_report", "export_feedback", "list_conversations",
              # v5.1：系统管理类只读
              "list_users", "list_departments", "list_recruit_plans", "list_domain_packs"}
COMPUTE_TOOLS = {"analyze_fit", "compare_candidates", "compare_channel",
                 "draft_interview_questions", "draft_email", "preview_mail"}

#: v1.29：从配置取，不再手抄（原来这里和 agent/proactive.py 各一份，容易只改一边）
STAGES = stages_mod.all_stages()

_EDU_ORDER = {"大专": 1, "专科": 1, "本科": 2, "学士": 2, "研究生": 3, "硕士": 3, "博士": 4}


@dataclass
class ToolCtx:
    db_path: str
    jd: dict = field(default_factory=dict)
    tiers: dict = field(default_factory=dict)
    job_id: int | None = None
    session_id: str = ""
    operator: str = "HR"
    role: str = "recruiter"
    cfg: dict = field(default_factory=dict)
    #: 本轮路由命中的工具组（只用于观测与界面展示，不参与权限判断）
    route: list[str] = field(default_factory=list)
    #: 本轮命中的业务 SOP（skill）id / 展示名；未命中为空
    skill: str = ""
    skill_name: str = ""
    #: 本轮上下文用量估算（窗口/已用/各项 token），供右栏展示
    context: dict = field(default_factory=dict)
    #: 本轮运行指标（工具调用/错误、上下文治理、分轮 token），由 loop 填充
    metrics: dict = field(default_factory=dict)
    #: 提问时预写的 agent_runs 行 id；收尾时回填答案，断线也能在历史里看到
    run_id: int | None = None
    #: 当前长任务（导入/收取）的最新进度快照，供右侧轨迹与刷新后页面还原
    progress: dict = field(default_factory=dict)
    #: 用户停止生成的回调（无参返回 bool）；loop 每次运行前注入，工具入口检查
    cancel_check: object = None


#: SQL 能力只允许这些只读视图；与 db.py 的 CREATE VIEW 保持同源。
SQL_VIEWS = ("v_candidates", "v_applications", "v_documents", "v_emails",
             "v_jobs", "v_funnel", "v_duplicate_candidates")
SQL_VIEW_DESC = {
    "v_candidates": "候选人全字段（备注等）。phone_enc/email_enc/phone_bidx/email_bidx/identity_key 在 SQL 中恒为 NULL，不能用来判空；是否填了电话/邮箱看 has_phone / has_email（1=有，0=未填）",
    "v_applications": "投递全字段（a.* + candidate_name/job_title/job_dept）",
    "v_documents": "附件与简历原文全字段（含 raw_text/file_path）",
    "v_emails": "邮件台账全字段（含 body_text/body_html）",
    "v_jobs": "岗位全字段（含 jd_json）",
    "v_funnel": "阶段漏斗：stage,applications,candidates",
    "v_duplicate_candidates": "同名疑似重复：name,n,candidate_ids",
}
_SQL_FORBIDDEN = re.compile(
    r"\b(?:insert|update|delete|replace|drop|alter|create|attach|detach|pragma|"
    r"vacuum|reindex|analyze|load_extension|readfile|writefile|explain)\b", re.I)

#: SQLite 层白名单：视图 + 视图底层用到的业务表。比正则解析更可靠——
#: `select * from v_candidates, users` 这类逗号连接、CTE、子查询都绕不过它。
_SQL_ALLOWED_TABLES = set(SQL_VIEWS) | {
    "candidates", "applications", "documents", "email_messages", "jobs",
}


_SQL_MASKED_CAND_COLS = frozenset({
    "phone_enc", "email_enc", "phone_bidx", "email_bidx", "identity_key",
})
_SQL_ALLOWED_ACTIONS = frozenset({
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
})


def _sql_read_authorizer(action, arg1, arg2, dbname, trigger):
    """只读 SQL 的第二道闸：白名单动作 + 白名单表 + 敏感加密/身份列自动置空。"""
    if action not in _SQL_ALLOWED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_READ:
        name = str(arg1 or "").lower()
        if name not in _SQL_ALLOWED_TABLES:
            return sqlite3.SQLITE_DENY
        if name in ("candidates", "v_candidates") and str(arg2 or "").lower() in _SQL_MASKED_CAND_COLS:
            return sqlite3.SQLITE_IGNORE
    return sqlite3.SQLITE_OK


def _safe_sql(sql: str) -> str:
    """只读 SQL 的最低成本护栏。

    不追求完备的 SQL 解析：拒绝明显的写/管理语句、只允许查白名单视图、
    只读连接 + query_only + 5 秒超时 才是真正的安全边界；这里挡的是误用。
    """
    raw = str(sql or "").strip()
    if not raw:
        raise ValueError("SQL 为空")
    clean = re.sub(r"/\*.*?\*/", " ", raw, flags=re.S)
    clean = re.sub(r"--[^\n]*", " ", clean).strip()
    clean = clean.rstrip(";").strip()
    if not clean:
        raise ValueError("SQL 为空")
    if ";" in clean:
        raise ValueError("只允许单条 SQL；不要用分号拼接多条语句")
    if not re.match(r"(?is)^(select|with)\b", clean):
        raise ValueError("只允许 SELECT / WITH 查询")
    if _SQL_FORBIDDEN.search(clean) or re.search(r"(?i)sqlite_", clean):
        raise ValueError("SQL 含被禁止的关键字（写操作/PRAGMA/系统表）")
    ctes = set(m.lower() for m in re.findall(
        r"(?is)(?:\bwith|,)\s*([a-z_][\w]*)\s+as\s*\(", clean))
    tables = set(m.lower() for m in re.findall(
        r"(?is)\b(?:from|join)\s+([a-z_][\w]*)", clean))
    bad = sorted(t for t in tables if t not in SQL_VIEWS and t not in ctes)
    if bad:
        raise ValueError("只能查询这些只读视图：" + "、".join(SQL_VIEWS)
                         + "；不允许：" + "、".join(bad))
    return clean


def _spec(name: str, desc: str, props: dict | None = None, required: list[str] | None = None) -> dict:
    params: dict = {"type": "object", "properties": props or {}}
    if required:
        params["required"] = required
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": params}}


TOOL_SPECS = [
    # ------------------------------ 读 ------------------------------
    _spec("search_candidates",
          "统一的候选人检索入口。`mode` 决定检索方式："
          "keyword=按条件/关键词/技能（默认）；semantic=按自然语言描述找相似经历；"
          "skills=按技能本体精确召回；similar=找和某人相似的人。"
          "返回真实库内数据，找不到就返回空，不要编造。"
          "**院校/专业请优先用 school / major 显式参数**（支持西电/北邮等简称）；"
          "`keyword` 是全字段包含匹配，会把备注/邮件正文里提到校名的人也带出来。"
          "**问『某岗位有哪些候选人』用 job 参数**：它按**归岗关系**筛（只返回已归到该岗位下的人），"
          "不是技能匹配——不要用 skill/keyword 拼一个『岗位人选』出来。",
          {"mode": {"type": "string",
                    "description": "keyword（默认）/ semantic / skills / similar"},
           "query": {"type": "string",
                     "description": "mode=semantic 时的自然语言描述，如「做过某类工艺的人」"},
           "skills": {"type": "array", "items": {"type": "string"},
                      "description": "mode=skills 时的技能名列表"},
           "similar_to": {"type": "string",
                          "description": "mode=similar 时的候选人 id 或姓名"},
           "top_k": {"type": "integer", "description": "semantic/skills/similar 返回条数，默认 10"},
           "tier": {"type": "string", "description": tiers_mod.enum_str("/") + "/REVIEW/UNCONFIRMED/ALL"},
           "job": {"type": "string",
                   "description": "岗位名称（如『科学研究』）或『未归岗』。按**归岗关系**筛选："
                                  "只返回归到该岗位下的人；『未归岗』返回尚未归岗的人。"
                                  "岗位名以 list_jobs 的返回为准。"},
           "mail_subject": {"type": "string",
                            "description": "来源邮件标题包含的关键词（如『已录用』『面试邀请』）。"
                                           "用于查『邮件标题里有某字样的人』。"},
           "mail_from": {"type": "string",
                         "description": "来源邮件发件人包含的地址/关键词"},
           "mail_body": {"type": "string",
                         "description": "来源邮件正文包含的关键词（新收邮件已入库；老邮件可能没有正文）"},
           "certificate": {"type": "string",
                           "description": "证书关键词（如 中级职称 / PMP / 注册安全工程师）"},
           "keyword": {"type": "string",
                       "description": "姓名、院校、专业、备注、岗位或来源邮件标题/发件人关键词"},
           "min_years": {"type": "integer", "description": "最低工作年限"},
           "education": {"type": "string", "description": "学历（v2.0.2 起为**精确匹配**，不是「及以上」；多个用逗号分隔）：大专/本科/硕士/博士。不传=不限"},
           "univ": {"type": "string",
                    "description": "院校层次：985 或 211。用户说『985/211 的人』时**必须用这个参数**，"
                                   "不要用 keyword 去猜校名（名单外会漏）。选 211 时 985 也算。"},
           "skill": {"type": "string", "description": "单个技能关键词（keyword 模式的快捷写法）"},
           "stage": {"type": "string", "description": "投递阶段，取值：" + "/".join(STAGES)},
           "gender": {"type": "string",
                      "description": "性别：男 / 女 / 未标注（部分工种有性别要求时用这个参数，不要用 keyword 去猜）"},
           "school": {"type": "string",
                      "description": "就读院校（显式字段筛选，支持简称：西电/北邮/华科等；"
                                     "多个用逗号分隔=并集）。不要用 keyword 代替，"
                                     "keyword 会把备注/邮件里提到校名的人也带出来。"},
           "major": {"type": "string",
                     "description": "专业（显式字段筛选；多个用逗号分隔=并集）"},
           "strong": {"type": "string",
                      "description": "特定强势院校（具体校名，逗号分隔=并集），如『西安电子科技大学,北京邮电大学』"},
           "cet": {"type": "string",
                   "description": "英语四六级：CET-4/CET-6/未提供，多个用逗号分隔"},
           "overseas": {"type": "string",
                        "description": "海外院校：1=名单内 / 0=名单外 / 未识别"},
           "bachelor": {"type": "string",
                        "description": "第一学历层次：985/211/特殊/未识别"},
           "date_from": {"type": "string", "description": "投递开始日期 YYYY-MM-DD（支持今天/本周等相对说法）"},
           "date_to": {"type": "string", "description": "投递结束日期 YYYY-MM-DD（含当天）"},
           "interview_date": {"type": "string", "description": "面试日期 YYYY-MM-DD"},
           "interview_unit": {"type": "string", "description": "面试单位（逗号分隔=并集）"},
           "outcome": {"type": "string",
                       "description": "面试结论：拟录用/不录用/已签约/拒签，逗号分隔=并集"},
           "pool_status": {"type": "string", "description": "人才库状态（如 在库/已归档，按库内枚举）"},
           "needs_review": {"type": "boolean", "description": "只看信息缺失/待人工判读的人"},
           "archived": {"type": "string",
                        "description": "归档范围：false=只看在库（默认）/ true=只看已归档 / all=两者都看"},
           "limit": {"type": "integer", "description": "最多返回条数，默认 20"}}),
    _spec("get_candidate",
          "取某候选人的完整档案：基本信息、联系方式、来源邮件、全部投递/面试/签约记录、"
          "技能（含原文证据）、标签、备注；简历原文先给 2000 字摘录，"
          "完整原文/附件正文请继续用 get_document_text。",
          {"candidate_id": {"type": "string",
                            "description": "候选人 id 或**姓名**（两种都行，系统自动解析）"}},
           ["candidate_id"]),
    _spec("get_candidates",
          "**批量**读取多个候选人的档案摘要（基本信息、投递、技能、标签）。"
          "需要一次看 2 人以上时优先用这个，不要连续多次调用 get_candidate。"
          "返回 count 与 items；个别人找不到会放在 errors 里，不影响其他人。",
          {"candidate_ids": {"type": "array", "items": {"type": "string"},
                             "description": "候选人 id 或姓名列表，最多 20 个"}},
           ["candidate_ids"]),
    _spec("get_candidate_projects",
          "读取某候选人的项目经历提炼结果（只读缓存）。没有缓存时返回 pending，"
          "不要去猜项目内容；需要生成时由 HR 在档案页触发。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"}},
          ["candidate_id"]),
    _spec("list_applications",
          "列出投递明细：一次看清某人投了哪些岗位、每次投递时间/阶段/档位。"
          "multi_only=true 只返回同一人有 2 条及以上投递的分组（回答“谁一人多投”用这个）。",
          {"candidate_id": {"type": "integer"},
           "candidate": {"type": "string", "description": "姓名或 id（二选一）"},
           "job": {"type": "string", "description": "岗位名；留空=全部"},
           "stage": {"type": "string", "description": "阶段；留空=全部"},
           "date_from": {"type": "string", "description": "投递开始 YYYY-MM-DD"},
           "date_to": {"type": "string", "description": "投递结束 YYYY-MM-DD（含当天）"},
           "multi_only": {"type": "boolean", "description": "只看一人多投"},
           "limit": {"type": "integer", "description": "最多返回条数，默认 100"}},
          []),
    _spec("sql_schema",
          "返回只读查询视图的字段说明（v_candidates / v_applications / v_documents / "
          "v_emails / v_jobs / v_funnel / v_duplicate_candidates）。写 SQL 前先调这个。",
          {}, []),
    _spec("sql_query",
          "对只读业务视图执行**单条 SELECT**，用于没有现成工具覆盖的任意组合统计。"
          "**写 SQL 前必须先调用 sql_schema 看真实列名，不要猜。**"
          "v_candidates 的主键是 `id`（不是 candidate_id）；岗位/阶段在 "
          "v_applications；简历原文在 v_documents。**v_candidates 的 phone_enc/email_enc/"
          "phone_bidx/email_bidx/identity_key 在 SQL 里恒为 NULL，不能拿来判断「有没有填」**；"
          "要查缺电话/缺邮箱请用生成列 has_phone=0 / has_email=0（1=有，0=未填）。"
          "按简历正文、技能、专业筛人时"
          "优先用 search_candidates（keyword / skills 模式），不要用 SQL 拼。"
          "不能查 users/sessions/settings 等账号密钥表；禁止写操作、PRAGMA、ATTACH、"
          "多语句。返回 columns/rows，自动限行与超时。",
          {"sql": {"type": "string", "description": "单条 SELECT/WITH 查询"},
           "limit": {"type": "integer", "description": "最多返回行数，默认 100，最多 200"}},
          ["sql"]),
    _spec("remember_preference",
          "记住一条**跨会话**的长期偏好/约定（如常用筛选口径、默认岗位/单位、"
          "导出格式、邮件语气、输出习惯）。当 HR 明确表达“记住/以后都/默认/习惯这样做”"
          "等长期偏好时调用；只沉淀偏好，不会也不能直接修改候选人档案或放宽权限。",
          {"text": {"type": "string", "description": "要记住的一句话"}},
          ["text"]),
    _spec("scan_duplicate_candidates",
          "扫描全库疑似重复档案：按姓名/手机号/邮箱分组，返回组内候选人及证据。"
          "**不自动合并**；需要合并时用 merge_candidates 生成待确认提案。",
          {"by": {"type": "string", "description": "name/phone/email/all，默认 all"},
           "include_archived": {"type": "boolean", "description": "是否包含已归档档案"},
           "limit": {"type": "integer", "description": "最多返回多少组，默认 50"}},
          []),
    _spec("recruit_analytics",
          "招聘数据分析：阶段漏斗、相邻阶段转化率、平均招聘周期、渠道转化。"
          "可按岗位/投递时间筛选。按**当前阶段快照**统计，不是历史流水。",
          {"job": {"type": "string", "description": "岗位名；留空=全部"},
           "date_from": {"type": "string", "description": "投递开始 YYYY-MM-DD"},
           "date_to": {"type": "string", "description": "投递结束 YYYY-MM-DD（含当天）"}},
          []),
    _spec("get_source_mail",
          "读取候选人的来源邮件：主题、发件人、收信时间、正文。"
          "candidate_id 或 message_id 二选一；正文默认取前 8000 字，full=true 取完整。"
          "老邮件可能只有标题/发件人（升级前未存正文），会如实返回空正文。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"},
           "message_id": {"type": "string", "description": "邮件 Message-ID"},
           "max_chars": {"type": "integer", "description": "正文截断长度，默认 8000"},
           "full": {"type": "boolean", "description": "true=不截断正文"}}),
    _spec("get_document_text",
          "读取简历/附件原文。document_id 或 candidate_id 二选一；"
          "不给 document_id 时列出该候选人的全部附件，并返回简历原文。"
          "非简历附件（证书/作品集/成绩单）如果没有缓存文本，会现场解析原件。"
          "max_chars 默认 12000；full=true 返回完整原文并忽略 max_chars。"
          "同一份原文请只读一次（不要改 max_chars 反复重读同一人）；"
          "比较多人时先用摘要/技能筛到最相关的人（用户明确指定人数时按用户要求，"
          "未指定时默认 3-5 人），再用 candidate_ids 批量读取（每次最多 5 人，"
          "超过 5 人分多次批量读取），不要逐人调用。",
          {"document_id": {"type": "integer", "description": "附件 id"},
           "candidate_id": {"type": "string", "description": "候选人 id 或姓名（单人）"},
           "candidate_ids": {"type": "array", "items": {"type": "string"},
                             "description": "批量读取多人简历原文（每次最多 5 人；人数更多请分多次批量读取）"},
           "max_chars": {"type": "integer", "description": "截断长度，默认 12000（full=true 时忽略）"},
           "full": {"type": "boolean", "description": "true=返回完整原文（每份只读一次，不要重复调用）"}}),
    _spec("pool_stats",
          "人才库总览：人数、投递数、各档位分布、各阶段分布、待确认/信息缺失数量。"
          "要看某一维度的完整分布（做图表/汇报）时传 group_by，"
          "返回 distribution.items（label/count/pct），数字可直接用于 Mermaid 图表。",
          {"group_by": {"type": "string",
                        "description": "可选：education（学历）/ school（学校）/ major（专业）/ "
                                       "job（岗位）/ stage（阶段）/ tier（档位）/ gender（性别）"}}),
    _spec("search_by_skills",
          "按技能精确召回候选人。技能会先归一到本体（如 XRD = X射线衍射）。"
          "这是回答『做过 X 的人有哪些』的首选工具，结果可解释、每条都带原文证据。",
          {"skills": {"type": "array", "items": {"type": "string"}, "description": "技能名列表"},
           "mode": {"type": "string", "description": "all=全部具备（默认）/ any=具备其一"},
           "tier": {"type": "string", "description": "限定档位，可空"}}, ["skills"]),
    _spec("semantic_search",
          "语义检索：用于说不清关键词的需求（如『有某类研发背景的博士』）。"
          "不如技能召回精确，适合探索性查找。",
          {"query": {"type": "string"}, "top_k": {"type": "integer", "description": "默认 5"}},
          ["query"]),
    _spec("similar_candidates",
          "找出与某候选人最相似的其他人才（向量相似），用于岗位适配替换、人才盘点。",
          {"candidate_id": {"type": "integer"}, "top_k": {"type": "integer", "description": "默认 5"}},
          ["candidate_id"]),
    _spec("job_detail",
          "查看**单个岗位**的完整信息：部门、在招状态、学历/年限门槛、必需/加分技能、"
          "完整 JD（职责/要求原文）、已收投递数、各阶段人数、最近投递的候选人。"
          "回答『这个岗位要求是什么』『某岗位进展怎么样』时用这个；"
          "只问岗位列表用 list_jobs。",
          {"job": {"type": "string",
                   "description": "岗位 id 或岗位名（可模糊，必须唯一匹配）"}},
          ["job"]),
    _spec("list_jobs",
          "列出岗位：名称、部门、状态（在招/停用）、必需技能、加分技能、学历与年限门槛、已收投递数。"
          "回答『现在招哪些岗位』『发布了几个岗位』『某岗位要求是什么』一律用这个工具，"
          "不要凭印象说岗位名称或数量。",
          {"include_inactive": {"type": "boolean",
                                "description": "是否包含已停用岗位，默认 false（只看在招）"}}),
    _spec("pipeline_overview",
          "招聘管道总览：各阶段人数、停留超过 15 天的积压、来源渠道分布。"),
    _spec("mailbox_status",
          "查看招聘邮箱抓取状态：模式、收信总数、待处理数、最近收到的邮件、抓取配置。"),
    _spec("list_inbox_mails",
          "查看邮件 Agent 的收件箱分类与高优来信（面试改期、Offer 接受/拒绝、候选人咨询、补充材料、简历投递等）。"
          "回答『最近收到了哪些重要邮件 / 有没有候选人改期或回复 Offer』用这个。",
          {"intent": {"type": "string",
                      "description": "可选过滤：important（全部高优来信）/ reschedule / offer_accept / offer_decline / inquiry / supplement / application / all"},
           "limit": {"type": "integer", "description": "返回条数，默认 15，最多 40"}}),
    _spec("list_audit",
          "查询操作审计日志（谁在何时改了什么）。可指定 entity（candidate/application/proposal）与 id。",
          {"entity": {"type": "string"}, "entity_id": {"type": "string"},
           "limit": {"type": "integer", "description": "默认 20"}}),
    _spec("list_import_history",
          "查询简历导入历史与重复检测记录：哪些简历入了库、哪些因 SHA256 重复被跳过、"
          "哪些作为同一岗位的新版本归档。回答『刚才那批谁被判重复/为什么没入库』用这个，"
          "不要凭导入提示回忆。",
          {"days": {"type": "integer", "description": "回看天数，默认 30"},
           "action": {"type": "string",
                      "description": "可选：duplicate_skipped / ingest / new_version / "
                                     "new_version_archived / oversize_skipped"},
           "limit": {"type": "integer", "description": "默认 100"}}),
    _spec("list_proposals",
          "列出待 HR 确认的写入提案（改档/改阶段/加标签/合并）。"),
    _spec("explain_grade",
          "解释某候选人当前档位是怎么算出来的：四项分值拆解、命中技能及其原文证据、缺失项、风险提示。"
          "纯规则计算，不调用模型，结论稳定可复现。",
          {"candidate_id": {"type": "string",
                            "description": "候选人 id 或**姓名**（两种都行，系统自动解析）"}},
           ["candidate_id"]),

    # ------------------------------ 邮件模板与配置（v1.25） ------------------------------
    # 为什么必须单独有这一组：截图里 HR 问「你能看到我系统配置里面的模版吗」，
    # 助手答「我无法直接查看或读取您系统后台配置的内置模版」——
    # **它说的是实话**，因为 draft_email 的参数里根本没有模板。
    # 这不是模型能力问题，是我们没把能力交给它。
    _spec("list_mail_templates",
          "列出系统里配置的**邮件模板**：模板名、适用场景、主题、正文、启用状态。"
          "HR 问『有哪些模板』『有哪些邮件模板』『面试邀请模板长什么样』"
          "或要求**按模板**写邮件时，先调这个工具拿到真实模板，"
          "不要凭印象编模板名。",
          {"enabled_only": {"type": "boolean",
                            "description": "只看启用的，默认 false（全部）"}}),
    _spec("get_mail_template",
          "按模板名或 id 取一个模板的**完整正文**（含 {变量} 占位符）。"
          "用于「把面试邀请模板给我看看」「照 XX 模板改一份」这类要求；"
          "只要名单不要正文用 list_mail_templates 就够。",
          {"template": {"type": "string",
                        "description": "模板名（可模糊，如『面试邀请』）或模板 id"}},
          ["template"]),
    _spec("preview_mail",
          "把某个模板**套在某位候选人身上**渲染出来（变量替换后的真实效果），"
          "返回主题与正文。用于『用面试邀请模板给陈志远生成一封』这类要求，"
          "得到的就是可以直接发给 HR 看的成品草稿（仍然不会自动发送）。"
          "额外参数（面试时间/地点等）可以一起传。",
          {"template": {"type": "string", "description": "模板名或 id"},
           "candidate_id": {"type": "string", "description": "候选人 id 或姓名"},
           "extra_vars": {"type": "object",
                          "description": "要填的运行时变量，如 {\"面试时间\":\"2026-10-20 14:00\"}"}},
          ["template", "candidate_id"]),
    _spec("get_mail_config",
          "查看发信配置（发信账号、SMTP 服务器、端口、加密方式、抓信模式）。"
          "**授权码/密码一律只返回掩码**，不返回明文。"
          "用于回答『发信账号配好了吗』『用的是哪个邮箱』。"),
    _spec("save_mail_config",
          "修改发信配置（发信账号 / SMTP 服务器 / 端口 / 加密方式 / 授权码）。"
          "【需 HR 确认】只生成待确认提案，不会直接改库。"
          "⚠️ 授权码属于密钥，**只在 HR 明确给出时**才传，不要自行猜测或留空覆盖。",
          {"user": {"type": "string", "description": "发信邮箱账号"},
           "host": {"type": "string", "description": "SMTP 服务器，如 smtp.163.com"},
           "port": {"type": "integer", "description": "端口，如 465 / 587"},
           "ssl": {"type": "boolean", "description": "true=SSL(465)，false=STARTTLS(587)"},
           "password": {"type": "string", "description": "授权码/密码（可空=不改）"}}),
    _spec("test_mail_config",
          "测试当前发信配置（只读，不发送邮件）：连接 SMTP 并登录，返回是否可用和原因。"
          "HR 问『发信配置能用吗』『为什么发信失败』时用。"),
    _spec("save_mailbox_config",
          "【需 HR 确认】保存收信配置（IMAP / EML 目录 / 不收信）。"
          "mode=imap/eml/off；password 只在 HR 明确给出时传，存储不回显。只生成待确认提案。",
          {"mode": {"type": "string", "description": "imap / eml / off"},
           "imap_host": {"type": "string"}, "imap_port": {"type": "integer"},
           "imap_ssl": {"type": "boolean"}, "imap_user": {"type": "string"},
           "imap_folder": {"type": "string"},
           "eml_dir": {"type": "string"},
           "folder_dir": {"type": "string"},
           "password": {"type": "string", "description": "授权码（可空=不改）"}},
          []),
    _spec("manage_dead_letter",
          "【需 HR 确认】处理发信死信：action=retry 把死信放回待处理（下次收取重试）；"
          "action=skip 标记跳过并把游标推过该封。需 message_id（或 uid）。只生成待确认提案。",
          {"action": {"type": "string", "description": "retry / skip"},
           "message_id": {"type": "string"}, "uid": {"type": "string"}},
          ["action"]),
    _spec("list_dead_letters",
          "列出发信失败的死信（只读）：主题、收件时间、失败次数、错误。"
          "用于回答『有没有发信失败』。",
          {"limit": {"type": "integer", "description": "最多返回条数，默认 50"}},
          []),

    # ------------------------------ 算 ------------------------------
    _spec("analyze_fit",
          "用模型对某候选人做岗位匹配分析，输出亮点/风险/一句话结论/建议档位。"
          "**分析多人时，在一条回复里一次性发出多个 analyze_fit 调用**（系统并行执行），"
          "不要一人一轮逐个调用。",
          {"candidate_id": {"type": "integer"}, "job_id": {"type": "integer", "description": "岗位 id，可空"}},
          ["candidate_id"]),
    _spec("compare_candidates",
          "在给定候选人之间做横向对比（学历/年限/技能命中/评分），输出差异表。纯规则计算。",
          {"candidate_ids": {"type": "array", "items": {"type": "string"},
                             "description": "候选人 id 或姓名"}}, ["candidate_ids"]),
    _spec("draft_email",
          "为某候选人**起草**一封邮件（面试邀请 / 跟进 / 婉拒 / offer 沟通 / 其他）。"
          "只起草、不发送——发送必须由 HR 在邮件编辑器里确认后亲自点。"
          "返回主题、正文与收件人，可直接在对话里改或交给编辑器。"
          "**HR 只要提到「用模板 / 套模板 / 按我的模板」，就必须传 template（模板名或 id），"
          "用 list_mail_templates 查到名字后再传——此时忽略 tone/purpose 的自由撰写路径。**"
          "不传 template 才由模型自由撰写（仅用于 HR 没要求模板、且系统模板里也没有合适模板时）。",
          {"candidate_id": {"type": "integer"},
           "purpose": {"type": "string",
                       "description": "面试邀请 / 跟进 / 婉拒 / offer沟通 / 其他（默认按用途猜）；传了 template 时本字段被忽略"},
           "tone": {"type": "string", "description": "语气：客气简洁 / 正式 / 轻松，可空；传了 template 时本字段被忽略"},
           "template": {"type": "string",
                        "description": "【关键】模板名（可模糊）或 id。HR 要求用模板时必须传；传了就按该模板渲染，tone/purpose 不再生效"},
           "interview_time": {"type": "string", "description": "面试时间，可空"},
           "interview_place": {"type": "string", "description": "面试地点/会议链接，可空"},
           "extra": {"type": "string", "description": "要特别说明的事项，可空"}},
          ["candidate_id"]),
    _spec("draft_interview_questions",
          "为某候选人生成定制面试提纲（含考察意图），围绕其技能缺口与项目经历。",
          {"candidate_id": {"type": "integer"},
           "focus": {"type": "string", "description": "HR 特别关注的点，可空"}}, ["candidate_id"]),

    # ------------------------------ 写（提案） ------------------------------
    _spec("ingest_resumes",
          "**真正执行**简历收取/导入（邮箱或本地文件夹），会读文件、解析、入库。"
          "HR 说『导入邮箱最新简历』『收一下简历』『把文件夹里的简历导进来』"
          "『抓取新邮件』时，**直接调用这个工具**，不要用 list_source_files 代替，"
          "也不要回答『系统不支持对话触发』——这个工具就是用来做这件事的。"
          "返回新增/同人新版本/重复跳过/超大/失败的分项计数和新候选人姓名；"
          "结果为 0 时会自动附带诊断。",
          {"source": {"type": "string",
                      "description": "auto（默认，按邮箱配置自动选）/ mailbox（收邮箱）/ folder（本地目录）"},
           "folder": {"type": "string",
                      "description": "source=folder 时的目录路径，可空（用系统配置的导入文件夹）"},
           "limit": {"type": "integer",
                     "description": "邮箱最多处理多少封；0=全部（默认 0，与界面「收邮件」一致）"},
           "diagnose_if_empty": {"type": "boolean",
                                 "description": "默认 true：没有新简历时自动诊断原因"}}),
    _spec("import_diagnostics",
          "诊断『为什么没有导入/收到简历』：邮箱模式、账号与密钥是否就绪、"
          "来源目录是否有待导入文件、是否有超大文件、最近导入是否全部被判重复、"
          "最近收信错误。只读，不触发收取。"
          "HR 问『怎么没收到简历』『导入没反应』，或 ingest_resumes 返回 0 时用这个。",
          {"days": {"type": "integer", "description": "回看导入历史的天数，默认 14"},
           "folder": {"type": "string", "description": "要检查的来源目录，可空=用配置"}}),
    _spec("daily_brief",
          "读取今天的待办摘要与优先级（待确认档位、停滞投递、缺字段、待归岗、"
          "A 档未确认），带具体姓名。用于回答『今天先做什么』『今日待办』『每日摘要』。"
          "只读；不调用模型，结果稳定。",
          {"stuck_days": {"type": "integer", "description": "停留多少天算停滞，默认 7"}}),
    _spec("assistant_capabilities",
          "返回智能助手**当前真实可用**的能力清单、例句和明确限制。"
          "HR 问『你能做什么』『你会什么』『有什么功能』时先调这个，"
          "不要凭印象列能力或编造限制。"),
    _spec("assign_job",
          "把某人的投递归到指定岗位（未归岗=归岗，已归岗=改岗位），并按该岗位 JD 重算建议档位。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"},
           "job": {"type": "string", "description": "岗位 id 或岗位名（模糊匹配也可以）"},
           "application_id": {"type": "integer", "description": "有多条投递时指定哪条，可空"}},
          ["candidate_id", "job"]),
    _spec("unassign_job",
          "【需 HR 确认】取消归岗：把投递恢复为「未归岗」。只清岗位与岗位相关建议，"
          "**不删档案、不改阶段、不覆盖 HR 已定档**。可传 application_ids（最准确），"
          "或 candidate_ids + 可选 job 过滤；一个人有多条投递且无法唯一确定时会拒绝并要求指明。",
          {"application_ids": {"type": "array", "items": {"type": "integer"},
                               "description": "要取消归岗的投递编号（推荐）"},
           "candidate_ids": {"type": "array", "items": {"type": "string"},
                             "description": "候选人 id 或姓名列表"},
           "job": {"type": "string", "description": "只取消归到这个岗位的投递（可选）"}},
          []),
    _spec("suggest_job",
          "让模型判断这条待指定投递最像哪个在招岗位（只判断、只落库建议，不归岗）。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"}},
          ["candidate_id"]),
    _spec("mark_review",
          "标记「HR 已核对过这个人的信息」（复核）。**不改档位**，与档位判断分开记。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"},
           "undo": {"type": "boolean", "description": "true=撤销复核"}},
          ["candidate_id"]),
    _spec("set_archive",
          "归档 / 取消归档某个候选人（归档不是删除：档案、附件、审计全保留，随时可恢复）。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"},
           "archived": {"type": "boolean", "description": "true=归档，false=取消归档"}},
          ["candidate_id", "archived"]),
    _spec("archive_batch",
          "批量归档/取消归档。**先用 search_candidates 看清楚要处理谁**，再调用。",
          {"candidate_ids": {"type": "array", "items": {"type": "string"},
                             "description": "候选人 id 或姓名"},
           "archived": {"type": "boolean", "description": "true=归档，false=取消归档"}},
          ["candidate_ids", "archived"]),
    _spec("split_candidate",
          "撤销合并：把被并入另一档的人恢复成独立档案，投递与附件搬回本档。",
          {"candidate_id": {"type": "string", "description": "被合并的那个候选人 id 或姓名"}},
          ["candidate_id"]),
    _spec("create_job",
          "新建岗位（名字 + 可选 JD）。",
          {"title": {"type": "string"},
           "must_skills": {"type": "array", "items": {"type": "string"},
                           "description": "必需技能"},
           "education_min": {"type": "string", "description": "学历门槛：中专/大专/本科/硕士/博士"},
           "years_min": {"type": "integer", "description": "年限门槛，可空"},
           "note": {"type": "string", "description": "职责/备注，可空"}},
          ["title"]),
    _spec("update_job_jd",
          "改某个岗位的 JD（必需技能/学历门槛/年限门槛）。**只影响之后新入库或重算的投递**。",
          {"job_id": {"type": "integer"},
           "must_skills": {"type": "array", "items": {"type": "string"}},
           "education_min": {"type": "string"},
           "years_min": {"type": "integer"},
           "note": {"type": "string"}},
          ["job_id"]),
    _spec("regrade_job",
          "按岗位当前 JD 重算该岗位下所有投递的建议档位。**默认只预演**（不写库）；"
          "apply=true 也只是生成待确认提案，HR 点头后才落库。",
          {"job_id": {"type": "integer"},
           "apply": {"type": "boolean", "description": "true=确认写入；默认只预演"}},
          ["job_id"]),
    _spec("export_resumes",
          "导出简历原件（打包 zip）或导出人才清单 CSV，返回下载方式。",
          {"candidate_ids": {"type": "array", "items": {"type": "string"},
                             "description": "候选人 id 或姓名；为空则导出全部在库的人"},
           "what": {"type": "string", "description": "resumes=简历原件包（默认）/ csv=人才清单"}},
          []),
    _spec("export_resume_bundle",
          "按档位(tier)/岗位/阶段/投递时间段/关键词/指定候选人 id 打包**简历原件 zip**，返回下载链接。"
          "用户一次要多个人的简历时用 candidate_ids 打成一个包，**不要逐个返回单人的下载链接**。"
          "用户说“导出名单并下载简历附件”时，名单用 export_roster，附件用这个。",
          {"tier": {"type": "string", "description": "档位筛选：A / B / C / D；留空=全部"},
           "job": {"type": "string", "description": "岗位名；留空=全部岗位"},
           "stage": {"type": "string", "description": "阶段；留空=全部"},
           "candidate_ids": {"type": "array", "items": {"type": "string"},
                              "description": "候选人 id 或姓名；给定时只打包这些人"},
           "education": {"type": "string", "description": "学历精确匹配"},
           "univ": {"type": "string", "description": "985 或 211"},
           "gender": {"type": "string", "description": "性别：男 / 女 / 未标注"},
           "keyword": {"type": "string", "description": "姓名/院校/专业关键词"},
           "school": {"type": "string", "description": "就读院校（显式字段，支持简称，逗号分隔=并集）"},
           "major": {"type": "string", "description": "专业（显式字段，逗号分隔=并集）"},
           "strong": {"type": "string", "description": "特定强势院校（具体校名，逗号分隔=并集）"},
           "cet": {"type": "string", "description": "英语四六级：CET-4/CET-6/未提供"},
           "overseas": {"type": "string", "description": "海外院校：1/0/未识别"},
           "bachelor": {"type": "string", "description": "第一学历：985/211/特殊/未识别"},
           "interview_unit": {"type": "string", "description": "面试单位（逗号分隔=并集）"},
           "outcome": {"type": "string", "description": "面试结论（拟录用/不录用/已签约/拒签）"},
           "date_from": {"type": "string", "description": "投递开始日期 YYYY-MM-DD"},
           "date_to": {"type": "string", "description": "投递结束日期 YYYY-MM-DD（含当天）"}},
          []),
    _spec("export_roster",
          "生成候选人名单的下载链接（xlsx）。可按档位(tier)/岗位/阶段/学历/院校/投递时间段/关键词或指定 candidate_ids 筛选；"
          "导出「待面试」时可再按面试日期筛选。返回 count 与 download_url，"
          "回答时请把下载链接原样写成 Markdown 链接，不要编造文件。",
          {"tier": {"type": "string",
                    "description": "档位筛选：A / B / C / D（例如只导出 A 档名单时传 A）；留空=全部档位"},
           "candidate_ids": {"type": "array",
                             "items": {"type": "string"},
                             "description": "可选：只导出指定候选人（传 candidate_id 或姓名列表）"},
           "stage": {"type": "string",
                     "description": "留空=全部；可选：" + "/".join(STAGES)},
           "job": {"type": "string",
                   "description": "岗位名（如「数字化工程师」）；按归岗关系筛选，留空=全部岗位"},
           "education": {"type": "string",
                         "description": "学历精确匹配：大专/本科/硕士/博士，多个用逗号分隔"},
           "univ": {"type": "string", "description": "院校层次：985 或 211"},
           "gender": {"type": "string",
                      "description": "性别：男 / 女 / 未标注；按性别筛选时直接用这个参数，"
                                     "不要拿关键词去匹配姓名或岗位"},
           "keyword": {"type": "string", "description": "姓名/院校/专业关键词"},
           "school": {"type": "string",
                      "description": "就读院校（显式字段筛选，支持简称，逗号分隔=并集）"},
           "major": {"type": "string",
                     "description": "专业（显式字段筛选，逗号分隔=并集）"},
           "strong": {"type": "string",
                      "description": "特定强势院校（具体校名，逗号分隔=并集）"},
           "cet": {"type": "string",
                   "description": "英语四六级：CET-4/CET-6/未提供"},
           "overseas": {"type": "string", "description": "海外院校：1/0/未识别"},
           "bachelor": {"type": "string", "description": "第一学历：985/211/特殊/未识别"},
           "interview_unit": {"type": "string", "description": "面试单位（逗号分隔=并集）"},
           "outcome": {"type": "string",
                       "description": "面试结论：拟录用/不录用/已签约/拒签，逗号分隔=并集"},
           "date_from": {"type": "string", "description": "投递开始日期 YYYY-MM-DD"},
           "date_to": {"type": "string", "description": "投递结束日期 YYYY-MM-DD（含当天）"},
           "interview_date": {"type": "string",
                              "description": "仅 stage=待面试 时有效，YYYY-MM-DD；留空=全部待面试"},
           "scope": {"type": "string", "description": "文件名里的范围说明，可省略"}},
          []),
    _spec("interview_calendar",
          "按日期范围读取面试日程（只读）：姓名、时间、单位、方式、岗位、阶段。"
          "用于回答『今天/这周/下周有哪些面试』。默认从今天起 14 天。",
          {"date_from": {"type": "string", "description": "开始日期 YYYY-MM-DD/今天/明天/本周一"},
           "date_to": {"type": "string", "description": "结束日期 YYYY-MM-DD/本周日"}},
          []),
    _spec("export_interview_schedule",
          "生成面试日程 Excel（xlsx）下载链接：日期/时段/单位/姓名/岗位/学历/学校/方式/阶段/电话。"
          "可按日期范围、岗位、面试单位筛选。只读。HR 要面试安排表、打印或发群时用这个。",
          {"date_from": {"type": "string", "description": "面试开始日期 YYYY-MM-DD"},
           "date_to": {"type": "string", "description": "面试结束日期 YYYY-MM-DD（含当天）"},
           "stage": {"type": "string", "description": "默认 待面试；一般不用改"},
           "job": {"type": "string", "description": "可选：岗位名"},
           "interview_unit": {"type": "string", "description": "可选：面试单位（如「工艺研究所」）"}},
          []),
    _spec("export_interview_ics",
          "生成面试日程的 .ics 日历文件下载链接（可加日期范围），"
          "可导入 Outlook / 企业日历。只读，不含电话。",
          {"date_from": {"type": "string", "description": "面试开始日期 YYYY-MM-DD"},
           "date_to": {"type": "string", "description": "面试结束日期 YYYY-MM-DD（含当天）"},
           "stage": {"type": "string", "description": "默认 待面试；一般不用改"}},
          []),
    _spec("bulk_initial_pass",
          "【需 HR 确认】批量把候选人推进到「初筛通过」，有建议岗位的会先采纳建议。只生成待确认提案。",
          {"candidate_ids": {"type": "array", "items": {"type": "string"},
                             "description": "候选人 id 或姓名列表（数字 id 也可）"}},
          ["candidate_ids"]),
    _spec("bulk_assign_job",
          "【需 HR 确认】批量把候选人归到同一个岗位，并按该岗位 JD 重算建议档。只生成待确认提案。",
          {"candidate_ids": {"type": "array", "items": {"type": "string"},
                             "description": "候选人 id 或姓名列表（数字 id 也可）"},
           "job": {"type": "string", "description": "岗位 id 或岗位名（唯一匹配才执行）"}},
          ["candidate_ids", "job"]),
    _spec("set_sign_status",
          "【需 HR 确认】登记/修改签约情况（未签约/已签约/拒签/毁约），可同时填录用单位、"
          "签约日期、入职最后期限。只生成待确认提案。",
          {"application_id": {"type": "integer", "description": "投递编号（可选）"},
           "candidate_id": {"type": "string", "description": "候选人 id 或姓名；不传 application_id 时取最新投递"},
           "status": {"type": "string", "description": "未签约/已签约/拒签/毁约"},
           "hire_unit": {"type": "string", "description": "录用单位"},
           "signed_at": {"type": "string", "description": "签约日期 YYYY-MM-DD"},
           "onboard_deadline": {"type": "string", "description": "入职最后期限 YYYY-MM-DD"}},
          ["status"]),
    # ------------------------------ 面试字典 / 来源 / 回收站（v1.25） ------------------------------
    _spec("get_interview_dict",
          "读面试字典：面试单位、会议室、时段、联系人（含电话/部门）。"
          "写邮件时要填「面试地点/单位/时段/联系人」就从这里取，**不要自己编会议室名**。"),
    _spec("update_interview_dict",
          "【需 HR 确认】维护面试字典（加/删单位、会议室、时段、联系人）。"
          "只生成待确认提案。**改动会影响之后所有写邮件时的可选项**，"
          "所以 HR 说改哪个就改哪个，不要顺带\"整理\"别的条目。",
          {"kind": {"type": "string",
                    "description": "units / rooms / slots / contacts 之一"},
           "action": {"type": "string", "description": "add 或 remove"},
           "value": {"type": "string",
                     "description": "name / rooms/slots 的字面值；contacts 建议传 {name,phone,dept}"}},
          ["kind", "action", "value"]),
    _spec("list_source_files",
          "列出「待导入简历」目录里的文件（文件名、大小、是否已入库、是否超大被跳过）。"
          "用于回答『还有哪些简历没导』『收件夹里现在有什么』。"),
    _spec("list_removed_files",
          "列出回收站（被移入回收目录的简历）。系统**不做物理删除**，"
          "「删除」只是挪进回收站，随时可恢复。"),
    _spec("remove_source_files",
          "【需 HR 确认】把来源文件移入**回收站**（不是删除，可恢复）。只生成待确认提案。",
          {"names": {"type": "array", "items": {"type": "string"},
                     "description": "文件名列表，先用 list_source_files 看清楚再传"}},
          ["names"]),
    _spec("restore_source_files",
          "【需 HR 确认】把回收站里的简历恢复到来源目录。只生成待确认提案。"
          "同名冲突时系统会拒绝而**不会覆盖**。",
          {"names": {"type": "array", "items": {"type": "string"},
                     "description": "文件名列表，先用 list_removed_files 看清楚再传"}},
          ["names"]),

    # ------------------------------ 字段更正 / 重算 / 批处理（v1.25） ------------------------------
    _spec("update_candidate_fields",
          "【需 HR 确认】更正候选人字段：姓名 / 学历 / 学校 / 专业 / 电话 / 邮箱 / 备注 / "
          "性别 / 毕业时间 / 当前单位 / 第一学历院校 / 四六级 / 在读状态 / 教育经历。"
          "只生成待确认提案；HR 确认后落库并记录改前改后（电话/邮箱加密存储）。"
          "备注是 HR 的自由工作记录（沟通印象、内推关系、谈薪情况……），≤500 字，空串表示清空。"
          "**技能与年限不在此处改**——那必须来自简历原文与证据核对。"
          "HR 说『把陈志远的电话改成 138…』『这个人学校识别错了』『给沈亦舟加备注：周四电话沟通』时用这个。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"},
           "name": {"type": "string"}, "education": {"type": "string",
                     "description": "大专/本科/硕士/博士，留空表示未识别"},
           "school": {"type": "string"}, "major": {"type": "string"},
           "phone": {"type": "string"}, "email": {"type": "string"},
           "note": {"type": "string",
                    "description": "人工备注（≤500 字）：沟通印象/内推关系/谈薪情况等；空串表示清空"},
           "gender": {"type": "string", "description": "男 / 女；空串表示未识别"},
           "grad_date": {"type": "string", "description": "毕业时间，YYYY-MM 或 YYYY-MM-DD"},
           "current_org": {"type": "string", "description": "当前/最近工作单位"},
           "first_degree_school": {"type": "string", "description": "第一学历院校"},
           "cet": {"type": "string", "description": "四六级原文，如 CET-6 / 六级"},
           "in_school": {"type": "boolean", "description": "是否在读"},
           "edu_history": {"type": "array", "items": {"type": "object"},
                           "description": "教育经历列表：[{school, degree, major, start, end}]"}},
          ["candidate_id"]),
    _spec("reanalyze_candidate",
          "【需 HR 确认】对某位候选人**完整重跑分析**（重新解析原件 → 重抽字段 → 重建技能 "
          "→ 重新归岗 → 重判建议档）。只生成待确认提案。"
          "不动三样：HR 定的档、阶段、已归岗岗位；人工更正过的字段也保留。"
          "每人约 6-15 秒，可以随时关页面。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"}},
          ["candidate_id"]),
    _spec("reanalyze_batch",
          "【需 HR 确认】批量重跑分析。只生成待确认提案。"
          "不传 candidate_ids 则处理所有「走规则通道」的档案（历史上模型不可用时入库的）。",
          {"candidate_ids": {"type": "array", "items": {"type": "string"},
                             "description": "候选人 id 或姓名；为空=所有规则通道档案"},
           "limit": {"type": "integer", "description": "最多处理几人，默认 50"}}),
    _spec("route_pending",
          "【需 HR 确认】为「待指定岗位」的投递重新建议岗位并按最适岗位重算建议档。"
          "只生成待确认提案。新建/改了岗位 JD 或批量导入没写岗位名的简历之后用。",
          {"apply": {"type": "boolean", "description": "true=落库，默认 true"}}),
    _spec("archive_by_year",
          "【需 HR 确认】把「某年及以前」的投递整批归档。只生成待确认提案。"
          "适合『新一年开始，把旧简历收起来』——人数太多不可能一个个勾。",
          {"before_year": {"type": "integer", "description": "归档该年及以前的投递"}},
          ["before_year"]),

    # ------------------------------ 系统配置 / 待办 / 对话（v1.25） ------------------------------
    _spec("get_settings",
          "读系统设置与策略：访问策略、性别筛选开关、导入来源配置、数据存放路径等。"
          "**密钥类一律只回掩码**。用于回答『这个开关打开了吗』『数据存在哪』。"),
    _spec("save_settings",
          "【需 HR 确认】修改系统设置。只生成待确认提案。"
          "只改 HR 明确说的那一项，不要顺带调整别的开关。",
          {"settings": {"type": "object",
                        "description": "要改的键值对，如 {\"gender_filter_enabled\": true}"}},
          ["settings"]),
    _spec("get_model_config",
          "读模型配置：模型地址、模型名、是否启用、最大工具轮数。"
          "**API Key 只回报是否已设置，不回明文**。"),
    _spec("save_model_config",
          "【需 HR 确认】修改模型配置（地址 / 模型名 / API Key）。只生成待确认提案。"
          "⚠️ API Key 只在 HR 明确给出时才传；HR 没提就**不要动它**。",
          {"base_url": {"type": "string"}, "model": {"type": "string"},
           "api_key": {"type": "string", "description": "可空=不改动"}}),
    _spec("test_model",
          "测试对话模型连通性（只读，不生成内容）：返回是否可达、模型名和错误原因。"),
    _spec("get_embedding_config",
          "读取向量模型配置与索引覆盖情况（只读）；不返回 API Key。"),
    _spec("save_embedding_config",
          "【需 HR 确认】修改向量模型配置（enabled / base_url / model）。"
          "只生成待确认提案；API Key 与对话模型共用，不在这里传。",
          {"enabled": {"type": "boolean"}, "base_url": {"type": "string"},
           "model": {"type": "string"}},
          []),
    _spec("rebuild_search_index",
          "【需 HR 确认】重建候选人语义索引（force=true 全量重算，较慢）。"
          "只生成待确认提案，确认后才执行。",
          {"force": {"type": "boolean"}},
          []),
    _spec("recruit_export",
          "生成招聘进度 Excel 下载链接：view=progress(官方版) / flat(平铺明细) / roster(面试总名单)。"
          "可按届别/单位/学历筛选。只读，不含电话。",
          {"view": {"type": "string", "description": "progress / flat / roster"},
           "year": {"type": "string"}, "unit": {"type": "string"},
           "education": {"type": "string"}},
          []),
    _spec("rebuild_brief",
          "【需 HR 确认】重算「今日待办」摘要。只生成待确认提案。"
          "use_llm=true 会调用模型（较慢，但结论更贴业务）。"),
    _spec("run_proactive_scan",
          "立即跑一次系统巡检：找出长期停滞的投递等，产出**待确认提案**。"
          "巡检本身只建提案、不改任何数据，所以**直接执行**、不需要再确认。"
          "同一件事 7 天内不重复提。"),
    _spec("list_agent_runs",
          "查看智能助手自己的历史运行记录（问过什么、调了哪些工具、耗时与 token 消耗）。"
          "用于回答『你刚才做了什么』『这个月花了多少 token』。"),
    _spec("clear_chat_history",
          "【需 HR 确认】清空智能助手的对话历史（运行记录）。只生成待确认提案。"
          "⚠️ 这只是清对话，**不会动任何候选人数据**。"),

    _spec("set_stage",
          # 阶段枚举由配置拼——写死的话改流程后模型还在推「初面」这种不存在的阶段
          "【需 HR 确认】把某条投递推进到新阶段（" + "/".join(STAGES) + "）。"
          "**结论标签**（已面试→不录用；已发放offer→已签约/拒签）用 `outcome` 传，"
          "其余阶段不要传。"
          "本工具只生成待确认提案，不会直接改库。"
          "目标可以给 **application_id（投递编号）**，"
          "也可以只给 **candidate_id（姓名或编号）** —— 后者会自动找他的投递，"
          "**只有一条时才用**，多条会要求你指明，不会替你挑。"
          "HR 说『把 #N 推进到 X』时，先试投递编号，不行再试人名，不要一上来就反问。",
          {"application_id": {"type": "integer", "description": "投递编号（二选一）"},
           "candidate_id": {"type": "string",
                            "description": "候选人 id 或姓名（二选一）"},
           "stage": {"type": "string", "description": "目标阶段，取值见本工具说明"},
           # v1.29：结论标签。只在「离开的阶段」允许它时才认（见 stages.outcome_allowed_from）：
           # 已面试→不录用；已发放offer→已签约/拒签。不给就是"不改结论"。
           "outcome": {"type": "string",
                       "description": "结论标签（仅部分阶段可用）：不录用 / 已签约 / 拒签"},
           "reason": {"type": "string", "description": "变更理由"}},
          ["stage"]),
    _spec("set_tier",
          "【需 HR 确认】调整某条投递的档位。本工具只生成待确认提案，不会直接改库。"
          f"注意：学历低于岗位门槛的投递，系统已直接判 {tiers_mod.hard_shortfall_tier()}，"
          "不要为它提出上调档位的提案——学历是硬门槛，模型判断不能越过。",
          {"application_id": {"type": "integer", "description": "投递编号（可选）"},
           "candidate_id": {"type": "string", "description": "候选人 id 或姓名；不传 application_id 时取最新投递"},
           "tier": {"type": "string", "description": tiers_mod.enum_str("/")},
           "note": {"type": "string"}}, ["tier"]),
    _spec("add_tag",
          "【需 HR 确认】为候选人添加能力/类型标签。只生成待确认提案。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"},
           "tag": {"type": "string"},
           "category": {"type": "string", "description": "能力/类型/来源，默认能力"},
           "evidence": {"type": "string", "description": "依据（原文片段）"}}, ["candidate_id", "tag"]),
    _spec("merge_candidates",
          "【需 HR 确认】把疑似重复的两份档案合并（软合并，可撤销）。只生成待确认提案。"
          "系统不会自动合并——误合并的破坏性远大于重复入库。",
          {"source_id": {"type": "integer", "description": "被并入的一方"},
           "target_id": {"type": "integer", "description": "保留的主档"},
           "reason": {"type": "string"}}, ["source_id", "target_id"]),
    _spec("add_note",
          "【需 HR 确认】给某条投递给 HR 备注。只生成待确认提案。",
          {"application_id": {"type": "integer", "description": "投递编号（可选）"},
           "candidate_id": {"type": "string", "description": "候选人 id 或姓名；不传 application_id 时取最新投递"},
           "note": {"type": "string"}}, ["note"]),
    # ---- v2.0.7：学校查询与对外搜索 ----
    _spec("school_info",
          "查一所学校的层次与排名：985/211/强势标签、**软科综合排名名次**、校实力 A/B/C/D 档、是否海外。"
          "用户问某校「什么水平 / 什么档次 / 排第几 / 是不是 985」时**必须用这个工具**，"
          "不要凭记忆回答。名单外的学校返回『无排名数据』——这不是学校差，是没数据，照实说。"
          "⚠️ 本工具只有**综合排名**，没有教育部学科评估等级（A+/A-那种），"
          "被问到学科评估要如实说查不到，不要编。",
          {"school": {"type": "string", "description": "学校全称或常用简称（如 西安电子科技大学 / 西电）"}},
          ["school"]),
    _spec("get_school_subjects",
          "读取院校学科强项缓存：权威名单规模 + 人工/模型补全的「学校×学科」条目。"
          "回答『某校哪些学科强』先查这里，查不到再如实说没有数据。",
          {"school": {"type": "string", "description": "可选；只筛某所学校"}},
          []),
    _spec("manage_school_subject",
          "【需 HR 确认】维护院校学科强项的人工判断：action=set 新增/覆盖"
          "（school/discipline/grade A+~C-/reason）；action=delete 删除一条（key）或全部。只生成待确认提案。",
          {"action": {"type": "string", "description": "set / delete"},
           "school": {"type": "string"}, "discipline": {"type": "string"},
           "grade": {"type": "string"}, "reason": {"type": "string"},
           "key": {"type": "string"}},
          ["action"]),
    _spec("web_search",
          "查**库外的公开信息**（学校排名、学科实力、行业政策等），结果带来源链接。"
          "⚠️ **只允许查学校/专业/行业**：查询里**不得出现任何候选人姓名、电话、邮箱**，"
          "否则会被系统直接拒绝。要了解某人的院校背景，请先用 school_info 查学校本身。"
          "⚠️ 回答时必须**附来源链接**；没有搜索结果就不要编。"
          "未配置搜索服务时本工具会返回『未配置』，此时请如实告诉 HR，不要自己编答案。",
          {"query": {"type": "string",
                     "description": "公开信息类查询，如「西安电子科技大学 计算机 学科评估」。"
                                    "禁止包含人名/联系方式"}},
          ["query"]),
    # ---- v4.0.16：招聘进度（只读，与页面/导出同一口径） ----
    _spec("recruit_overview",
          "**招聘进度统一入口**。`view` 决定看什么："
          "progress=总进度/完成率/缺口摘要（默认）；gaps=缺口清单；"
          "roster=面试总名单；signed=已签约名单；health=数据体检；years=届别列表。"
          "用户问招聘进度、缺口、签约名单、面试名单、数据质量时优先用这个，"
          "不要连续调多个 recruit_* 工具。只读，不含电话。",
          {"view": {"type": "string",
                    "description": "progress / gaps / roster / signed / health / years"},
           "year": {"type": "string", "description": "届别名称，如 2027届；不传=当前届"},
           "unit": {"type": "string", "description": "单位名；不传=全部"},
           "education": {"type": "string", "description": "博士/硕士/本科/大专；不传=全部"},
           "outcome": {"type": "string",
                       "description": "roster 用：拟录用/不录用/已签约/拒签/毁约/未签约/未判；不传=全部"},
           "limit": {"type": "integer", "description": "返回条数上限，默认 20~50"}}),
    _spec("recruit_progress",
          "查某届招聘进度：应招总数、已签人数、签约缺口、完成率、按学历汇总、"
          "缺口最大的单位×学历。用户问「2027届招了多少 / 还差多少人 / 完成率多少」时用。"
          "不传届别 = 当前届。只读，不含任何联系方式。",
          {"year": {"type": "string", "description": "届别名称，如 2027届；不传=当前届"},
           "unit": {"type": "string", "description": "单位名；不传=全部"},
           "education": {"type": "string", "description": "博士/硕士/本科/大专；不传=全部"}}),
    _spec("recruit_gaps",
          "查某届签约缺口 > 0 的单位×学历，按缺口从大到小。"
          "用户问「哪个单位还缺人 / 缺口最大」时用。只读。",
          {"year": {"type": "string", "description": "届别名称；不传=当前届"},
           "unit": {"type": "string", "description": "单位名；不传=全部"},
           "education": {"type": "string", "description": "博士/硕士/本科/大专；不传=全部"},
           "limit": {"type": "integer", "description": "最多返回条数，默认 20"}}),
    _spec("recruit_roster",
          "查某届面试总名单摘要：姓名、学校、学历、面试日期、单位、是否录用、录用函、"
          "签约情况。**不含电话**。用户问「这届都面了谁 / 谁还没签」时用。",
          {"year": {"type": "string", "description": "届别名称；不传=当前届"},
           "unit": {"type": "string", "description": "单位名；不传=全部"},
           "education": {"type": "string", "description": "博士/硕士/本科/大专；不传=全部"},
           "outcome": {"type": "string",
                       "description": "拟录用 / 不录用 / 已签约 / 拒签 / 毁约 / 未签约 / 未判；不传=全部"},
           "limit": {"type": "integer", "description": "最多返回条数，默认 30"}}),
    _spec("recruit_signed_list",
          "查某届**已签约人员名单**：姓名、单位、学历、签约时间。"
          "用户问「某单位签了谁 / 这届签约名单」时用；不含电话。",
          {"year": {"type": "string", "description": "届别名称；不传=当前届"},
           "unit": {"type": "string", "description": "单位名；不传=全部"},
           "education": {"type": "string", "description": "博士/硕士/本科/大专；不传=全部"},
           "limit": {"type": "integer", "description": "最多返回条数，默认 50"}}),
    _spec("recruit_health",
          "查某届招聘进度的数据质量问题：缺签约时间、缺录用单位、期外签约、"
          "签约冲突、单位不在计划等。用户问「进度数据有没有问题 / 谁还没归属」时用。",
          {"year": {"type": "string", "description": "届别名称；不传=当前届"},
           "limit": {"type": "integer", "description": "每类最多返回条数，默认 20"}}),
    _spec("recruit_years",
          "列出系统里已有的招聘届别及起止日期。用户问「有哪些届 / 现在统计的是哪一届」时用。",
          {}),
    # ---- v5.1：系统管理类读写（此前只有界面能操作） ----
    _spec("list_users",
          "列出系统账号：用户名、显示名、角色、启用状态。仅管理员可用；不返回密码。",
          {"include_inactive": {"type": "boolean",
                                "description": "是否包含已停用账号，默认 true"}}),
    _spec("list_departments",
          "列出部门及每个部门下的岗位数（含停用部门）。",
          {}),
    _spec("list_recruit_plans",
          "查看某届招聘计划的「单位 × 学历」名额。year 传届别名称（如 2027届），"
          "不传=当前届；同时返回已有届别列表。只读。",
          {"year": {"type": "string", "description": "届别名称，如 2027届；不传=当前届"}}),
    _spec("list_domain_packs",
          "列出系统可导入的领域包（技能本体包）及所在目录。只读。",
          {}),
    _spec("set_interview_info",
          "【需 HR 确认】登记/修改面试与录用信息：面试日期、时段、单位、方式、地点、"
          "面试结论、录用单位、签约时间、入职最后期限/情况、录用函发送时间；"
          "也可用于面试改期。application_id 或 candidate_id 二选一。"
          "只生成待确认提案，HR 确认后才落库。",
          {"application_id": {"type": "integer", "description": "投递编号（二选一）"},
           "candidate_id": {"type": "string", "description": "候选人 id 或姓名（二选一）"},
           "interview_date": {"type": "string", "description": "面试日期 YYYY-MM-DD"},
           "interview_slot": {"type": "string", "description": "面试时段，如 09:30-10:30"},
           "interview_unit": {"type": "string", "description": "面试单位"},
           "interview_mode": {"type": "string", "description": "现场 / 线上"},
           "interview_place": {"type": "string", "description": "会议室或线上会议链接"},
           "outcome": {"type": "string", "description": "面试结论：拟录用 / 不录用"},
           "hire_unit": {"type": "string", "description": "录用单位"},
           "signed_at": {"type": "string", "description": "签约时间 YYYY-MM-DD"},
           "onboard_deadline": {"type": "string", "description": "入职最后期限 YYYY-MM-DD"},
           "onboard_status": {"type": "string", "description": "未入职 / 已入职 / 放弃"},
           "offer_sent_at": {"type": "string", "description": "录用函发送时间 YYYY-MM-DD HH:MM"},
           "reason": {"type": "string", "description": "变更理由"}}),
    _spec("manage_mail_template",
          "【需 HR 确认】新建、修改或删除邮件模板。action=save 需 name/scene/subject/body"
          "（id 为空=新建，传 id=修改；kind 可选 interview_invite/offer/other）；"
          "action=delete 需 id 或 name。只生成待确认提案。",
          {"action": {"type": "string", "description": "save / delete"},
           "id": {"type": "integer", "description": "模板 id（修改/删除时可用）"},
           "name": {"type": "string", "description": "模板名"},
           "scene": {"type": "string", "description": "适用场景，默认 其他通知"},
           "subject": {"type": "string", "description": "邮件主题"},
           "body": {"type": "string", "description": "邮件正文（支持 {变量} 占位符）"},
           "kind": {"type": "string",
                    "description": "用途：interview_invite / offer / other"}},
          ["action"]),
    _spec("set_job_active",
          "【需 HR 确认】启用或停用岗位（不物理删除，历史投递仍可查看）。"
          "job_id 或 title 二选一。只生成待确认提案。",
          {"job_id": {"type": "integer", "description": "岗位 id（二选一）"},
           "title": {"type": "string", "description": "岗位名称（二选一，允许模糊匹配）"},
           "active": {"type": "boolean", "description": "true=启用，false=停用"}},
          ["active"]),
    _spec("manage_department",
          "【需 HR 确认】新建/更新/停用/启用部门。action=create/update 用 name+description；"
          "action=active 用 department_id 或 name + active；action=delete 对部门做停用"
          "（系统不支持物理删除，历史岗位/投递保留）。只生成待确认提案。",
          {"action": {"type": "string", "description": "create / update / active / delete"},
           "department_id": {"type": "integer", "description": "部门 id（active 时可用）"},
           "name": {"type": "string", "description": "部门名称"},
           "description": {"type": "string", "description": "部门说明"},
           "active": {"type": "boolean", "description": "true=启用，false=停用"}},
          ["action"]),
    _spec("manage_user",
          "【需 HR 确认】管理系统账号（仅管理员）：action=create/update/password/delete。"
          "create 需 username/password/role；update 可改 display_name/role/active；"
          "password 重置密码；delete 停用账号（软删，保留审计）。只生成待确认提案。",
          {"action": {"type": "string", "description": "create / update / password / delete"},
           "username": {"type": "string", "description": "账号名"},
           "password": {"type": "string", "description": "密码（create/password 时必填）"},
           "role": {"type": "string", "description": "角色：hr / admin / viewer"},
           "display_name": {"type": "string", "description": "显示名"},
           "active": {"type": "boolean", "description": "启用/停用（update 时可用）"}},
          ["action", "username"]),
    _spec("manage_recruit_plan",
          "【需 HR 确认】维护招聘计划：action=create_year 新建届别（label/period_start/"
          "period_end）；action=update_year 修改届别（year_id + 要改的字段）；"
          "action=add_unit 新增单位计划（year_id/unit_name/edu_levels/"
          "plan_approved 等）；action=update_rows 批量改计划数（year_id/rows）；"
          "action=delete_unit 删除单位（year_id/unit_name）。只生成待确认提案。",
          {"action": {"type": "string",
                      "description": "create_year / update_year / add_unit / update_rows / delete_unit"},
           "year_id": {"type": "integer", "description": "届别 id"},
           "label": {"type": "string", "description": "届别名称，如 2027届"},
           "period_start": {"type": "string", "description": "开始日期 YYYY-MM-DD"},
           "period_end": {"type": "string", "description": "结束日期 YYYY-MM-DD"},
           "org_label": {"type": "string", "description": "组织名称，默认 院本部"},
           "note": {"type": "string", "description": "备注"},
           "unit_name": {"type": "string", "description": "单位名称"},
           "edu_levels": {"type": "array", "items": {"type": "string"},
                          "description": "学历列表，默认全部（博士/硕士/本科/大专）"},
           "plan_approved": {"type": "integer", "description": "计划人数"},
           "plan_extra": {"type": "integer", "description": "增补人数"},
           "plan_carryover": {"type": "integer", "description": "结转人数"},
           "plan_cancel": {"type": "integer", "description": "取消人数"},
           "rows": {"type": "array", "items": {"type": "object"},
                    "description": "update_rows 用：[{id, plan_approved, plan_extra, ...}]"}},
          ["action"]),
    _spec("import_domain_pack",
          "【需 HR 确认】导入领域包（技能本体与分类）。pack 为领域包路径或包名。"
          "只生成待确认提案；确认后才会刷新技能分类。",
          {"pack": {"type": "string", "description": "领域包路径/名称"}},
          ["pack"]),
    _spec("compare_channel",
          "对比某候选人的两条通道：库内生效结论（规则/上次模型分析）vs 现在重跑一次模型分析。"
          "只读、不落库、不改档位；模型不可用时如实返回原因。",
          {"candidate_id": {"type": "string", "description": "候选人 id 或姓名"}},
          ["candidate_id"]),
    _spec("get_feedback_report",
          "查看「系统建议 vs HR 定档」的口径偏差报告（只读）。days 默认 90。",
          {"days": {"type": "integer", "description": "统计最近多少天，默认 90"}}),
    _spec("export_feedback",
          "导出「系统建议 vs HR 定档」偏差明细 CSV（只读）。返回 CSV 文本与下载地址。",
          {"days": {"type": "integer", "description": "统计最近多少天，默认 90"},
           "max_chars": {"type": "integer", "description": "返回 CSV 的最大字符数，默认 20000"}}),
    _spec("manage_avatar",
          "【需 HR 确认，action=status 除外】候选人头像管理："
          "action=status（只读看补扫进度）/backfill_start/backfill_stop/"
          "delete（去掉头像）/refresh（重新抽取）/upload（需 image_base64）。"
          "candidate_id 对 delete/refresh/upload 必填。",
          {"action": {"type": "string",
                      "description": "status / backfill_start / backfill_stop / delete / refresh / upload"},
           "candidate_id": {"type": "string", "description": "候选人 id 或姓名"},
           "image_base64": {"type": "string",
                            "description": "upload 时的 JPEG/PNG base64（不要带 data: 前缀）"}},
          ["action"]),
    _spec("update_job_info",
          "【需 HR 确认】修改岗位名称 / 招聘数量 / 所属部门（不物理删除）。"
          "job_id 或 title 二选一；至少提供一个要改的字段。只生成待确认提案。",
          {"job_id": {"type": "integer", "description": "岗位 id（二选一）"},
           "title": {"type": "string", "description": "当前岗位名（二选一）"},
           "new_title": {"type": "string", "description": "新岗位名"},
           "headcount": {"type": "integer", "description": "招聘数量；0 表示清空"},
           "department_id": {"type": "integer", "description": "所属部门 id；0 表示清空"}},
          []),
    _spec("list_conversations",
          "列出智能助手历史会话：会话 id、标题、更新时间、消息数。",
          {"limit": {"type": "integer", "description": "默认 50"}}),
    _spec("manage_conversation",
          "【需 HR 确认】管理智能助手历史会话：action=rename 改标题（conversation_id/title）；"
          "action=delete 软删除会话（运行记录保留给成本与审计）。只生成待确认提案。",
          {"action": {"type": "string", "description": "rename / delete"},
           "conversation_id": {"type": "string", "description": "会话 id"},
           "title": {"type": "string", "description": "新标题，rename 时必填"}},
          []),
    _spec("restore_chat_history",
          "【需 HR 确认】恢复被清空的对话展示（保留期内有效）。只生成待确认提案。",
          {}),
    _spec("truncate_chat",
          "【需 HR 确认】从某条运行记录起隐藏该会话的后续分支（编辑重发用）。"
          "conversation_id 与 before_run_id 必填。只生成待确认提案。",
          {"conversation_id": {"type": "string", "description": "会话 id"},
           "before_run_id": {"type": "integer", "description": "从这条 run id 起隐藏"}},
          ["conversation_id", "before_run_id"]),
    _spec("import_recruit_plan_excel",
          "【需 HR 确认】从本机 .xlsx 文件路径导入招聘计划。"
          "year_id 可空（首次导入用 label 新建届别）；mode=merge/overwrite。"
          "只生成待确认提案，HR 确认后才写库。",
          {"file_path": {"type": "string", "description": "本机 .xlsx 绝对路径"},
           "year_id": {"type": "integer", "description": "届别 id，可空"},
           "label": {"type": "string", "description": "届别名称（首次导入时用）"},
           "period_start": {"type": "string", "description": "起 YYYY-MM-DD"},
           "period_end": {"type": "string", "description": "止 YYYY-MM-DD"},
           "mode": {"type": "string", "description": "merge / overwrite，默认 merge"}},
          ["file_path"]),
    # ---- v5.1.3：域级写入口（底层旧工具名保留兼容，模型只需看到这 6 个） ----
    _spec("manage_candidate",
          "【需 HR 确认】候选人域写操作统一入口。action 取：set_stage / set_tier / "
          "add_tag / add_note / update_candidate_fields / reanalyze_candidate / "
          "reanalyze_batch / merge_candidates / split_candidate / mark_review / "
          "set_archive / archive_batch / archive_by_year / assign_job / unassign_job / suggest_job / "
          "bulk_initial_pass / bulk_assign_job / set_sign_status / route_pending / "
          "manage_avatar。payload 沿用对应旧工具参数（candidate_id/application_id/"
          "stage/tier/ids 等）；批量 action 用 candidate_ids 或 ids，**id 与姓名都接受**。"
          "只生成待确认提案。",
          {"action": {"type": "string", "description": "见工具说明"},
           "payload": {"type": "object", "description": "对应 action 的参数对象"}},
          ["action"]),
    _spec("manage_job",
          "【需 HR 确认】岗位域写操作统一入口。action 取：create_job / update_job_jd / "
          "regrade_job / set_job_active / update_job_info。payload 沿用对应旧工具参数。"
          "只生成待确认提案。",
          {"action": {"type": "string", "description": "见工具说明"},
           "payload": {"type": "object", "description": "对应 action 的参数对象"}},
          ["action"]),
    _spec("manage_interview",
          "【需 HR 确认】面试域写操作统一入口。action 取：set_interview_info / "
          "update_interview_dict。payload 沿用对应旧工具参数。只生成待确认提案。",
          {"action": {"type": "string", "description": "见工具说明"},
           "payload": {"type": "object", "description": "对应 action 的参数对象"}},
          ["action"]),
    _spec("manage_mail",
          "【需 HR 确认】邮件域写操作统一入口。action 取：manage_mail_template / "
          "save_mail_config / save_mailbox_config。payload 沿用对应旧工具参数。只生成待确认提案；"
          "发送邮件仍由 HR 在邮件编辑器确认。",
          {"action": {"type": "string", "description": "见工具说明"},
           "payload": {"type": "object", "description": "对应 action 的参数对象"}},
          ["action"]),
    _spec("manage_plan",
          "【需 HR 确认】招聘计划域写操作统一入口。action 取：manage_recruit_plan / "
          "import_recruit_plan_excel。payload 沿用对应旧工具参数。只生成待确认提案。",
          {"action": {"type": "string", "description": "见工具说明"},
           "payload": {"type": "object", "description": "对应 action 的参数对象"}},
          ["action"]),
    _spec("manage_system",
          "【需 HR 确认】系统管理域写操作统一入口（仅管理员/HR）：action 取："
          "manage_user / manage_department / import_domain_pack / save_settings / "
          "save_model_config / rebuild_brief / clear_chat_history / restore_chat_history / "
          "truncate_chat / remove_source_files / restore_source_files。"
          "payload 沿用对应旧工具参数。只生成待确认提案。",
          {"action": {"type": "string", "description": "见工具说明"},
           "payload": {"type": "object", "description": "对应 action 的参数对象"}},
          ["action"]),
]


# ============================================================
# 辅助
# ============================================================

def _brief_edu(c: dict) -> list[dict]:
    """候选人搜索摘要里的教育经历（本科/硕士/博士逐段）——只留关键字段。

    实测事故：吴辰辰（本科 中国石油大学（华东）材料成型及控制工程，硕士
    中国科学技术大学 软件工程）在搜索结果里只显示最高学历 major=软件工程，
    模型据此认为他没有材料背景。搜索摘要必须把每一段学历都给模型看。
    """
    raw = c.get("edu_history")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError):
            raw = []
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for h in raw:
        if not isinstance(h, dict):
            continue
        deg = str(h.get("degree") or "").strip()
        sch = str(h.get("school") or "").strip()
        maj = str(h.get("major") or "").strip()
        if not (deg or sch or maj):
            continue
        key = (deg, sch, maj)
        if key in seen:
            continue
        seen.add(key)
        out.append({"degree": deg, "school": sch, "major": maj,
                    "start": str(h.get("start") or "").strip(),
                    "end": str(h.get("end") or "").strip()})
        if len(out) >= 6:
            break
    return out


def _brief(c: dict) -> dict:
    return {
        "candidate_id": c["id"], "name": c.get("name"),
        "education": c.get("edu_level"), "years": c.get("years_exp"),
        "school": c.get("school"), "major": c.get("major"),
        "first_degree_school": c.get("first_degree_school") or "",
        "edu_history": _brief_edu(c),
        # 院校层次要如实带给助手，否则它没法回答"这些人是 985 吗"
        "univ_tier": c.get("uni_tier"),
        "tier_suggested": c.get("tier_suggested"), "tier_final": c.get("tier_final"),
        "tier": c.get("tier_effective"), "score": c.get("score"),
        "stage": c.get("stage"), "confirmed": (c.get("app_status") or "") == "已确认",
        # v1.29.8（业务方 2026-10-16 截图）：把**归岗岗位**带进每条结果里。
        # 之前不带 → 模型把"技能匹配的人"当成"某岗位的人"（有人明明归岗到
        # 工艺技术，却被列进科学研究名单，还编了"缓存问题"来解释）。数据打底，
        # 模型就不用猜"这个人属于哪个岗位"。
        "job_title": c.get("job_title") or "",
        "archived": bool(c.get("archived_at")),
        "need_review": bool(c.get("needs_review")),
        "hit": c.get("hits") or [], "miss": c.get("miss") or [],
        "skills": (c.get("skills") or [])[:10],
    }


def _submission_summary(rows: list[dict]) -> dict:
    """重复投递汇总：几次投递、几份不同原件、几次是同一份。"""
    times = sorted(str(s.get("submitted_at") or "") for s in rows
                   if s.get("submitted_at"))
    docs = {s.get("document_id") or s.get("file_hash") or s.get("file_name")
            for s in rows if (s.get("document_id") or s.get("file_hash")
                              or s.get("file_name"))}
    dup = sum(1 for s in rows if s.get("duplicate"))
    return {"times": len(rows), "distinct_documents": len(docs),
            "duplicate_times": dup,
            "first_at": times[0] if times else "",
            "last_at": times[-1] if times else "",
            "all_times": times}


def _detail_brief(cid: int, d: dict) -> dict:
    """单个候选人档案 → 工具返回的固定形状（get_candidate / get_candidates 共用）。

    v5.1.1：补上来源邮件、联系方式、备注、四六级/教育经历等字段。之前只给
    「基本字段 + 技能」，HR 问「邮件标题里有没有已录用」「这个人的邮箱/备注」
    时助手看不到，只能回答查不到 —— 而数据其实就在库里。
    """
    from ..crypto import decrypt

    source_mail = d.get("source_mail")
    if source_mail:
        _bt = source_mail.get("body_text") or ""
        _bh = source_mail.get("body_html") or ""
        _subject = source_mail.get("subject") or ""
        _from = source_mail.get("from_addr") or ""
        source_mail = {
            **source_mail,
            "body_text": _bt[:6000],
            "body_html": _bh[:2000],
            "subject": _subject,
            "from_addr": _from,
            "body_truncated": len(_bt) > 6000,
        }
    _raw = sanitize.scrub(d.get("raw_text") or "")[0]
    _phone = decrypt(d.get("phone_enc")) or ""
    _email = decrypt(d.get("email_enc")) or ""
    return {
        "candidate_id": cid,
        "name": d.get("name"),
        "education": d.get("edu_level"), "years": d.get("years_exp"),
        "school": d.get("school"), "major": d.get("major"),
        "current_org": d.get("current_org"),
        "gender": d.get("gender"), "cet": d.get("cet"),
        "cet_level": d.get("cet_level"), "grad_date": d.get("grad_date"),
        "in_school": d.get("in_school"),
        "first_degree_school": d.get("first_degree_school"),
        "edu_history": d.get("edu_history"),
        "uni_tier": d.get("uni_tier"), "bachelor_tier": d.get("bachelor_tier"),
        "overseas": d.get("overseas"),
        "phone": _phone,
        "email": _email,
        "note": d.get("note"),
        "app_note": d.get("app_note"),
        "certificates": d.get("certificates") or [],
        "pool_status": d.get("pool_status"), "pii_level": d.get("pii_level"),
        "archived_at": d.get("archived_at"),
        "tier_suggested": d.get("tier_suggested"), "tier_final": d.get("tier_final"),
        "score": d.get("score"), "stage": d.get("stage"),
        "status": d.get("status"), "application_id": d.get("application_id"),
        "interview_unit": d.get("interview_unit"),
        "interview_date": d.get("interview_date"),
        "interview_slot": d.get("interview_slot"),
        "interview_mode": d.get("interview_mode"),
        "interview_place": d.get("interview_place"),
        "outcome": d.get("outcome"),
        "offer_sent_at": d.get("offer_sent_at"),
        "signed_at": d.get("signed_at"),
        "onboard_deadline": d.get("onboard_deadline"),
        "onboard_status": d.get("onboard_status"),
        "hire_unit": d.get("hire_unit"), "sign_status": d.get("sign_status"),
        "source_mail": source_mail,
        "reasons": d.get("reasons"), "risks": d.get("risks"),
        "hit": d.get("hits"), "miss": d.get("miss"),
        "needs_review": d.get("needs_review"),
        "missing_fields": d.get("missing_fields"),
        "applications": [{"application_id": a["id"], "job": a.get("job_title"),
                          "channel": a.get("channel"), "applied_at": a.get("applied_at"),
                          "tier": a.get("tier_final") or a.get("tier_suggested"),
                          "stage": a.get("stage"), "status": a.get("status"),
                          "outcome": a.get("outcome"), "sign_status": a.get("sign_status"),
                          "interview_date": a.get("interview_date"),
                          "interview_unit": a.get("interview_unit"),
                          "score": a.get("score")} for a in d.get("applications", [])],
        # 2026-11-25：把“同一份简历投了几次”的时间线交给助手。
        # 档案详情里一直有 submissions，但工具层没带，导致 HR 问
        # “这个人投了几次、每次是否同一份”时助手只能看到 applications（按岗位），
        # 看不到重复投递。这里与界面同一口径，并给出汇总。
        "submissions": [{"submission_id": s.get("id"),
                         "application_id": s.get("application_id"),
                         "document_id": s.get("document_id"),
                         "file": s.get("file_name"),
                         "channel": s.get("channel"),
                         "submitted_at": s.get("submitted_at"),
                         "duplicate": bool(s.get("duplicate")),
                         "note": s.get("note")} for s in d.get("submissions", [])],
        "submission_summary": _submission_summary(d.get("submissions") or []),
        "skills": [{"name": s["name"], "category": s.get("category"),
                    "level": s.get("level"), "verified": s.get("verified"),
                    "evidence": s.get("evidence")} for s in d.get("skills", [])],
        "tags": [t["name"] for t in d.get("tags", [])],
        "documents": [{"file": x.get("file_name"),
                       "engine": x.get("parse_engine"),
                       "parse_ok": x.get("parse_ok"),
                       "source_message_id": x.get("source_message_id"),
                       "kind": x.get("kind")} for x in d.get("documents", [])],
        "raw_text_excerpt": _raw[:2000],
        "raw_text_length": len(_raw),
    }


def _ok(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


def _err(msg: str, hint: str | None = None, **extra) -> str:
    """错误响应。`hint` 是"下一步该怎么办"——与 `msg`（哪里不对）分开，
    界面与模型都能直接把它当成可执行动作，而不是让人在一段话里自己找。
    """
    out = {"error": msg}
    if hint:
        out["hint"] = hint
    if extra:
        out.update(extra)
    return json.dumps(out, ensure_ascii=False)


def _propose(conn, ctx: ToolCtx, tool: str, args: dict, summary: str, risk: str = "中") -> str:
    # 同一个写操作在重复生成/多轮追问时不能堆出多条一模一样的待确认提案。
    _fp = hashlib.sha1(
        (str(tool) + "|" + json.dumps(args, sort_keys=True, ensure_ascii=False,
                                      default=str)).encode("utf-8")).hexdigest()[:20]
    pid = db.create_proposal(conn, ctx.session_id, tool, args, summary, risk,
                             dedup_key=f"agent:{_fp}")
    return _ok({
        "status": "pending_confirmation",
        "proposal_id": pid,
        "summary": summary,
        "note": "已提交待 HR 确认。在你（模型）这一侧，此操作**尚未生效**；"
                "不要向用户声称已完成修改，应说明『已提交待确认』。",
    })


def _skill_rows(conn, cid: int) -> list[dict]:
    return db.candidate_skill_rows(conn, cid, verified_only=False)


# ============================================================
# 执行
# ============================================================


def _resolve_cid(conn, value, what: str = "候选人") -> tuple[int | None, dict | None]:
    """把候选人姓名（字符串）或数字 id 解析成候选人 id。**不支持时返回 (None, 错误信息)**。

    为什么要有（v1.13.9）：HR 说「给张三发邮件」，模型为了调工具只能先猜一个
    数字 id——实测它猜了 12345，整条链路断在"未找到候选人 #12345"。
    人是用名字指人的，工具不该强迫模型先知道数据库主键。
    精确匹配优先；命中多个时把名单返回，让模型追问而不是继续猜。
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, {"error": f"没提供{what}（给 id 或姓名都可以）"}
    if isinstance(value, int):
        return int(value), None
    v = str(value).strip()
    if re.fullmatch(r"\d+", v):
        return int(v), None
    rows = conn.execute(
        "SELECT id, name FROM candidates WHERE merged_into IS NULL AND name = ? "
        "ORDER BY id LIMIT 2", (v,)).fetchall()
    if len(rows) == 1:
        return int(rows[0]["id"]), None
    if len(rows) > 1:
        return None, {"error": f"有 {len(rows)} 位候选人叫「{v}」",
                      "hint": "请确认是哪一位后带 id 调用",
                      "candidates": [{"id": r["id"], "name": r["name"]} for r in rows]}
    rows = conn.execute(
        "SELECT id, name FROM candidates WHERE merged_into IS NULL AND name LIKE ? "
        "ORDER BY id LIMIT 6", (f"%{v}%",)).fetchall()
    if len(rows) == 1:
        return int(rows[0]["id"]), None
    if len(rows) > 1:
        return None, {"error": f"有 {len(rows)} 位候选人名字里含「{v}」",
                      "hint": "请先 search_candidates 或让用户确认是哪一位",
                      "candidates": [{"id": r["id"], "name": r["name"]} for r in rows]}
    return None, {"error": f"库里没有叫「{v}」的候选人",
                  "hint": "先用 search_candidates 按姓名/技能搜一下；确实没有就让用户先导入简历"}


def _resolve_candidate_list(conn, args: dict,
                            keys=("candidate_ids", "ids", "candidates", "names")):
    """解析批量工具里的候选人列表：id、数字字符串、姓名都可以。

    2026-11-16 实测：模型通过 manage_candidate 调 bulk_initial_pass 时
    传的是 `ids` 或姓名字符串，旧 handler 只做 `int(x)`，于是全部被跳过，
    报「请提供至少一位候选人」。这里统一解析并返回逐项错误。
    """
    raw = None
    for k in keys:
        v = args.get(k)
        if v not in (None, "", [], ()):
            raw = v
            break
    if raw is None:
        return [], []
    if isinstance(raw, (int, str)):
        if isinstance(raw, str):
            raw = [x.strip() for x in re.split(r"[,，、;；\s]+", raw) if x.strip()]
        else:
            raw = [raw]
    if not isinstance(raw, (list, tuple)):
        return [], [{"input": str(raw), "error": "候选人列表格式不对"}]
    ids: list[int] = []
    errors: list[dict] = []
    for x in raw:
        cid, err = _resolve_cid(conn, x)
        if err:
            errors.append({"input": str(x), **(err or {})})
        elif cid and cid not in ids:
            ids.append(cid)
    return ids, errors


def _resolve_application(conn, args: dict):
    """把 application_id 或 candidate_id/姓名 解析成一条投递记录。

    只给候选人时取**最新一条投递**（与界面“最新投递”同一口径）；
    没有投递时明确报错，不替 HR 新建。
    """
    aid = args.get("application_id")
    if aid not in (None, ""):
        try:
            app = db.get_application(conn, int(aid))
        except (TypeError, ValueError):
            return None, {"error": "application_id 必须是投递编号"}
        if not app:
            return None, {"error": f"未找到投递 #{aid}"}
        return app, None
    key = args.get("candidate_id") if args.get("candidate_id") is not None else args.get("candidate")
    if key not in (None, ""):
        cid, err = _resolve_cid(conn, key)
        if err:
            return None, err
        app = db.latest_application(conn, cid)
        if not app:
            return None, {"error": f"候选人 #{cid} 还没有投递记录",
                          "hint": "先入库简历/建投递，或改用 application_id"}
        return app, None
    return None, {"error": "请提供 application_id，或 candidate_id/姓名",
                  "hint": "例如 {\"candidate_id\": \"白梦田\", \"tier\": \"B\"}"}


def _candidate_list_error(errors: list[dict]) -> str:
    first = errors[:5]
    return _err(
        f"有 {len(errors)} 位候选人未能解析："
        + "；".join(f"{e.get('input')}（{e.get('error')}）" for e in first),
        hint="候选人可以用 id 或姓名；重名时请带上 id 重试。")


def _resolve_job_id(conn, key: str) -> tuple[int | None, str | None]:
    """把岗位名解析成 job_id（v1.29.8，给 search_candidates 的 job 参数用）。

    **只认唯一命中**——猜错岗位会把"岗位归属"答成另一个岗位，比说
    "没找到这个岗位"严重得多（有人被技能匹配塞进别的岗位名单，就是这类错）。
    顺序：全称精确（允许带/不带「岗位/职位」后缀）→ 唯一包含匹配；
    多命中或零命中都返回错误，并把当前岗位名列表一并给出（免得模型自己编名字）。
    """
    key = re.sub(r"(岗位|职位)$", "", (key or "").strip()).strip()
    if not key:
        return None, None
    if key in ("未归岗", "__unassigned__"):
        return -1, None
    jobs = db.list_jobs(conn, include_inactive=True)
    hits = [j for j in jobs if (j.get("title") or "").strip() == key]
    if not hits:
        hits = [j for j in jobs
                if key in (j.get("title") or "") or (j.get("title") or "") in key]
    if len(hits) == 1:
        return int(hits[0]["id"]), None
    if len(hits) > 1:
        act = [j for j in hits if j.get("active", 1)]
        if len(act) == 1:
            return int(act[0]["id"]), None
        names = "、".join((j.get("title") or "") for j in hits)
        return None, f"岗位名「{key}」对上了多个岗位（{names}），请用完整岗位名再试"
    titles = "、".join((j.get("title") or "") for j in jobs if j.get("active", 1))
    return None, f"没有名为「{key}」的岗位。当前岗位：" + (titles or "（暂无在招岗位）")


def _resolve_recruit_year(conn, label: str | None) -> tuple[int | None, dict | None]:
    """届别名 → year_id；不传就取当前届。找不到时把可选届别列出来。"""
    key = str(label or "").strip()
    if key:
        y = db.get_recruit_year(conn, label=key)
        if not y:
            labels = "、".join(x.get("label") or "" for x in db.list_recruit_years(conn))
            return None, {"error": f"未找到届别「{key}」",
                          "hint": "可用届别：" + (labels or "（还没有，请先在招聘进度页创建/导入）")}
        return int(y["id"]), None
    y = db.get_default_recruit_year(conn)
    if not y:
        return None, {"error": "还没有招聘届别",
                      "hint": "请先在「招聘进度」页创建/导入届别"}
    return int(y["id"]), None


def _find_template(conn, key: str) -> dict | None:
    """按 id 或模板名找模板。名字支持**模糊匹配**（HR 会说「面试邀请」，
    库里可能叫「初面邀约-标准版」），但只在唯一命中时才认——

    为什么要求唯一：选错模板会让 HR 看到一封**内容完全不对的**草稿，
    而他还以为这就是他要的。宁可回一句"有这几个，你要哪个"。
    """
    key = (key or "").strip()
    if not key:
        return None
    if key.isdigit():
        return db.get_mail_template(conn, int(key))
    all_t = db.list_mail_templates(conn)
    exact = [t for t in all_t if (t.get("name") or "").strip() == key]
    if len(exact) == 1:
        return exact[0]
    part = [t for t in all_t
            if key in (t.get("name") or "") or key in (t.get("scene") or "")]
    if len(part) == 1:
        return part[0]
    return None


#: 模板正文里的 `{变量}` 占位符。与 mail_template._VAR_RE 同口径，
#: 单独写一份是为了不把私有正则带出来（那边没导出）。
_TPL_VAR_RE = re.compile(r"\{([^{}\n]{1,15})\}")


def _read_mail_cfg(ctx) -> dict:
    """读发信配置。tools 层不 import server（循环依赖），自己按仓库根读 config。"""
    import json as _json
    import os as _os
    from ..paths import CONFIG_DIR

    for rel in ("config/mail.json", "config/mailbox.json"):
        p = _os.path.join(CONFIG_DIR, _os.path.basename(rel))
        if _os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as fh:
                    return _json.load(fh) or {}
            except Exception:
                continue
    return {}


def _repo_config_path(*rel: str) -> str:
    """定位仓库根的 config/ 下某个文件。

    tools 层**不 import server**（server → tools → server 会循环依赖），
    所以自己按 __file__ 推路径 —— 与 server 的 BASE 算法同源
    （app/agent/tools.py 上溯三层 = 仓库根）。
    """
    import os as _os
    from ..paths import CONFIG_DIR

    return _os.path.join(CONFIG_DIR, *rel)


def _read_json_or(path: str, default):
    import json as _json
    try:
        with open(path, encoding="utf-8") as fh:
            return _json.load(fh)
    except (OSError, ValueError):
        return default


def _read_interview_dict() -> dict:
    """读面试字典（config/interview.json）。读不到就回内置兜底。"""
    d = _read_json_or(_repo_config_path("interview.json"), None)
    if not isinstance(d, dict):
        d = {}
    fallback = {
        "modes": ["现场面试", "线上面试"],
        "slots": ["09:00-10:00", "10:00-11:00", "14:00-15:00", "15:00-16:00"],
        "rooms": ["创新大楼1519会议室"],
        "units": ["人事处", "财务处", "数字化中心"],
        "contacts": [{"dept": "人力资源部", "name": "张老师", "phone": "029-8888XXXX"}],
    }
    for k, v in fallback.items():
        if not d.get(k):
            d[k] = v
    return d


def _data_dir() -> str:
    """数据目录。优先认 TP_DATA_DIR / TP_HOME（与 paths.py 同口径）。"""
    import os as _os
    env = _os.environ.get("TP_DATA_DIR")
    if env:
        return env
    home = _os.environ.get("TP_HOME")
    if home:
        return _os.path.join(home, "data")
    base = _os.path.dirname(_os.path.dirname(_os.path.dirname(
        _os.path.abspath(__file__))))
    return _os.path.join(base, "data")


def _source_files_snapshot(conn, ctx, folder: str | None = None) -> dict:
    """来源目录里的文件清单（待导入的简历）。

    与界面 `/api/sources` 同口径：只列支持的扩展名，标出超大被跳过的。
    `folder` 显式传入时用它（导入诊断/指定目录），否则用系统配置的导入文件夹。
    """
    import os as _os
    try:
        from ..pipeline import parse as _parse
        supported = tuple(_parse.SUPPORTED)
    except Exception:
        supported = (".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg", ".txt")
    cfg = _read_json_or(_repo_config_path("mailbox.json"), {}) or {}
    folder = folder or cfg.get("folder_dir") or _os.path.join(_data_dir(), "resumes")
    # 与 sync_mailbox / 界面同一条路径解析：`data/...` 走 DATA_DIR，
    # `config/...` 走 CONFIG_DIR。以前直接 abspath 会按进程 CWD 解析，
    # 打包后可能指向 _internal/data 而不是用户数据目录。
    try:
        from .. import mailbox as _mb
        folder = _mb.resolve_dir(folder)
    except Exception:
        pass
    abs_folder = _os.path.abspath(_os.path.expanduser(folder))
    files: list[dict] = []
    if _os.path.isdir(abs_folder):
        limit_mb = int(cfg.get("max_attachment_mb", 20) or 20)
        for nm in sorted(_os.listdir(abs_folder)):
            full = _os.path.join(abs_folder, nm)
            if not _os.path.isfile(full) or nm.startswith("."):
                continue
            if not nm.lower().endswith(supported):
                continue
            st = _os.stat(full)
            files.append({"name": nm, "size": st.st_size,
                          "oversize": st.st_size > limit_mb * 1024 * 1024})
    return {"folder": abs_folder, "count": len(files), "files": files,
            "max_attachment_mb": int(cfg.get("max_attachment_mb", 20) or 20),
            "note": ("这些是**还没导入**的简历；导入用 ingest_resumes(source='folder')。"
                     if files else "来源目录里没有待导入的简历文件。")}


def _import_diagnostics(conn, ctx, args: dict | None = None) -> dict:
    """导入体检：把“为什么没收到简历”拆成可核对的项，而不是让模型猜。

    只读：不连 IMAP、不触发收取。检查邮箱配置/密钥是否就绪、来源目录有什么、
    最近导入是不是全被判重复、最近收信有没有报错。
    """
    import os as _os
    from .. import mailbox as mb

    args = args or {}
    days = max(1, min(int(args.get("days") or 14), 365))
    cfg = mb.load_config()
    mode = str(cfg.get("mode") or "off").strip().lower()
    ic = cfg.get("imap") or {}
    folder = str(args.get("folder") or "").strip()
    if folder:
        try:
            from .. import ingest as _ing
            folder = _ing.resolve_source_dir(folder, cfg)
        except Exception:
            pass
    snap = _source_files_snapshot(conn, ctx, folder)
    pending_files = list(snap.get("files") or [])
    oversize = [f for f in pending_files if f.get("oversize")]

    # 密钥只判断“有没有”，绝不返回内容。
    secret_ok = False
    env_key = str(ic.get("password_env") or "TP_IMAP_PASSWORD")
    if _os.environ.get(env_key):
        secret_ok = True
    else:
        pf = str(ic.get("password_file") or "").strip()
        if pf:
            try:
                secret_ok = bool(_os.path.exists(mb.resolve_dir(pf)))
            except Exception:
                secret_ok = False
        if not secret_ok:
            try:
                secret_ok = bool(mb.read_secret())
            except Exception:
                secret_ok = False

    emails = db.list_emails(conn, limit=12)
    s = db.pool_stats(conn)
    errs = [m for m in emails if str(m.get("error") or "").strip()]
    last_mail = emails[0] if emails else {}
    last_err = errs[0] if errs else {}
    eml_dir = str(cfg.get("eml_dir") or "")
    eml_full = ""
    if mode == "eml" and eml_dir:
        try:
            eml_full = mb.resolve_dir(eml_dir)
        except Exception:
            eml_full = eml_dir

    # 导入历史含文件名/候选人名：与 list_import_history 同一道权限。
    hist_rows: list[dict] = []
    hist_note = ""
    if str(ctx.role or "") == "admin" or (ctx.cfg or {}).get("local"):
        try:
            hist_rows = db.list_import_history(conn, days=days, limit=100)
        except Exception as exc:                            # noqa: BLE001
            hist_note = f"读取导入历史失败：{type(exc).__name__}: {exc}"
    else:
        hist_note = "当前角色不是系统管理员，未展开导入历史明细（不影响邮箱/目录诊断）。"
    hist_counts: dict[str, int] = {}
    for r in hist_rows:
        lbl = str(r.get("action_label") or r.get("action") or "其他")
        hist_counts[lbl] = hist_counts.get(lbl, 0) + 1
    only_dup = bool(hist_rows) and all(
        str(r.get("action") or "") == "duplicate_skipped" for r in hist_rows)

    checks: list[dict] = []

    def add_check(key: str, ok: bool, detail: str, fix: str = "") -> None:
        checks.append({"key": key, "ok": bool(ok), "detail": detail, "fix": fix})

    add_check(
        "mailbox_mode", mode != "off",
        {"imap": "IMAP 只读增量抓取", "eml": "本地 .eml 演练目录",
         "off": "邮箱抓取已关闭"}.get(mode, f"未知模式：{mode}"),
        "在「邮箱配置」把抓取模式设为 imap，或改用 source=folder 导入文件夹")
    if mode == "imap":
        add_check("imap_account", bool(ic.get("host") and ic.get("user")),
                  f"服务器 {ic.get('host') or '未配置'} / 账号 {ic.get('user') or '未配置'}",
                  "在「邮箱配置」填写 IMAP 服务器和完整邮箱账号")
        add_check("imap_secret", secret_ok,
                  "IMAP 授权码已配置" if secret_ok else "未找到 IMAP 授权码",
                  "在「邮箱配置」重新填写授权码（只写不读，界面不会显示明文）")
    elif mode == "eml":
        add_check("eml_dir", bool(eml_full and _os.path.isdir(eml_full)),
                  f"演练目录：{eml_full or '未配置'}",
                  "把 .eml 文件放进该目录，或把抓取模式改为 imap")

    add_check("source_folder", bool(_os.path.isdir(str(snap.get("folder") or ""))),
              f"导入文件夹：{snap.get('folder')}",
              "目录会在导入时自动创建；请确认路径正确")
    # 邮箱模式下本地文件夹不是“待导入来源”，空目录不是异常；
    # 只有显式检查文件夹（或当前就是文件夹模式）时才把空/超大当成问题。
    _folder_relevant = bool(args.get("folder")) or mode not in ("imap", "eml")
    if _folder_relevant:
        add_check("pending_files", bool(pending_files),
                  (f"待导入 {len(pending_files)} 份（其中超大 {len(oversize)} 份）"
                   if pending_files else "导入文件夹里没有可导入的简历"),
                  "把 PDF/Word/图片放进该目录，或直接说『收邮箱最新简历』")
        if oversize:
            add_check("oversize_files", False,
                      "、".join(f"{f.get('name')}" for f in oversize[:5])
                      + ("…" if len(oversize) > 5 else "")
                      + f"，超过 {snap.get('max_attachment_mb')} MB 会被跳过",
                      "压缩文件或调大「单附件上限」，再重新导入")
    else:
        add_check("pending_files", True,
                  f"当前是邮箱模式，以邮箱为准；本地文件夹另有 {len(pending_files)} 份（不影响收信）")
    if errs:
        add_check("recent_mail_error", False,
                  f"最近有 {len(errs)} 封邮件报错；最新：{last_err.get('subject') or '（无主题）'}"
                  f" — {last_err.get('error')}",
                  "在「邮件」页查看该邮件错误；连续失败的会转死信，可手动重试")
    else:
        add_check("recent_mail_error", True, "最近没有收信错误")

    if only_dup:
        verdict = (f"最近的导入记录全部是「重复跳过」（{len(hist_rows)} 条）："
                   "这些简历之前已经入过库，系统按 SHA256 去重，不会重复建档。")
        next_actions = ["确认是不是同一批简历重复投递；同一个人重复投递会在档案的投递记录里累加次数。"]
    elif args.get("folder"):
        # 显式检查文件夹时，以文件夹为准，不被邮箱模式遮住。
        if not _os.path.isdir(str(snap.get("folder") or "")):
            verdict = f"导入文件夹不存在：{snap.get('folder')}"
            next_actions = ["确认路径，或让我用默认导入文件夹。"]
        elif oversize:
            verdict = f"导入文件夹里有 {len(oversize)} 份文件超过体积上限，会被跳过。"
            next_actions = ["压缩或调大单附件上限后再导入。"]
        elif pending_files:
            verdict = f"导入文件夹里有 {len(pending_files)} 份待导入简历，直接执行导入即可。"
            next_actions = ["说『把文件夹里的简历导进来』，我会立即执行。"]
        else:
            verdict = f"导入文件夹是空的：{snap.get('folder')}"
            next_actions = ["把 PDF/Word/图片放进该目录后再导入，或说『收邮箱最新简历』。"]
    elif mode == "off":
        verdict = "邮箱抓取当前是关闭状态，所以不会收到新简历。"
        next_actions = ["在「邮箱配置」开启 imap 抓取；或让我从本地文件夹导入（source=folder）。"]
    elif mode == "imap" and not (ic.get("host") and ic.get("user")):
        verdict = "邮箱抓取模式是 imap，但服务器或账号没有配置完整。"
        next_actions = ["先在「邮箱配置」补全 IMAP 服务器与账号，再让我收简历。"]
    elif mode == "imap" and not secret_ok:
        verdict = "邮箱账号已配置，但缺少 IMAP 授权码，无法登录收信。"
        next_actions = ["在「邮箱配置」重新填写授权码（保存后不会回显明文），再让我收简历。"]
    elif mode == "eml" and not (eml_full and _os.path.isdir(eml_full)):
        verdict = "演练邮件目录不存在或没有配置。"
        next_actions = ["把 .eml 放进演练目录，或改用 imap / 本地文件夹导入。"]
    elif mode == "imap" and last_err:
        verdict = f"邮箱配置看起来正常，但最近一封邮件处理失败：{last_err.get('error')}"
        next_actions = ["先在「邮件」页处理这封报错邮件，再重新收取。"]
    else:
        last_at = str(last_mail.get("received_at") or "")
        verdict = ("邮箱配置正常，最近没有新邮件需要收取。"
                   + (f"最近一次收信：{last_at}。" if last_at else ""))
        next_actions = ["有新邮件时再说『收邮箱最新简历』即可；也可以先看『今天先做什么』。"]

    return {
        "verdict": verdict,
        "checks": checks,
        "mailbox": {
            "mode": mode,
            "mode_note": {"imap": "IMAP 只读增量抓取", "eml": "本地 .eml 演练目录",
                          "off": "抓取已关闭"}.get(mode, mode),
            "imap_host": ic.get("host") or "",
            "imap_user": ic.get("user") or "",
            "imap_folder": ic.get("folder") or "INBOX",
            "imap_readonly": bool(ic.get("readonly", True)),
            "imap_secret_present": secret_ok,
            "eml_dir": eml_full,
            "emails_total": s.get("emails"),
            "emails_pending": s.get("emails_pending"),
            "last_received_at": last_mail.get("received_at") or "",
            "last_subject": last_mail.get("subject") or "",
            "last_error": ({"subject": last_err.get("subject") or "",
                            "error": last_err.get("error") or "",
                            "received_at": last_err.get("received_at") or ""}
                           if last_err else None),
        },
        "folder": {
            "path": snap.get("folder"),
            "exists": bool(_os.path.isdir(str(snap.get("folder") or ""))),
            "pending_count": len(pending_files),
            "oversize_count": len(oversize),
            "max_attachment_mb": snap.get("max_attachment_mb"),
            "files": [{"name": f.get("name"), "size": f.get("size"),
                       "oversize": bool(f.get("oversize"))}
                      for f in pending_files[:20]],
        },
        "history": {
            "days": days,
            "counts": hist_counts,
            "latest": [{"ts": r.get("ts"), "action": r.get("action"),
                        "action_label": r.get("action_label"),
                        "candidate_name": r.get("candidate_name") or "",
                        "readable": r.get("readable") or ""}
                       for r in hist_rows[:10]],
            "note": hist_note,
        },
        "next_actions": next_actions,
    }


def _ingest_payload(src: str, rep: dict, folder: str = "",
                    diagnosis: dict | None = None) -> dict:
    """把 ingest 的原始报表压成模型能直接复述的固定结构。

    27B 不需要看 200 条明细；它需要 `summary` + 分项 counts + 新增姓名。
    完整 details 仍在审计/运行记录里，这里只保留前 20 条关键项。
    """
    details = [d for d in (rep.get("details") or []) if isinstance(d, dict)]

    def _item(d: dict) -> dict:
        return {"file": d.get("file") or "",
                "name": d.get("name") or "",
                "candidate_id": d.get("candidate_id"),
                "status": d.get("status") or "",
                "notes": [str(x) for x in (d.get("notes") or [])[:2]]}

    new = [_item(d) for d in details
           if str(d.get("status") or "") in ("added", "merged_version")]
    skipped = [_item(d) for d in details
               if str(d.get("status") or "") in ("skipped_dup", "skipped_oversize")]
    failures = [_item(d) for d in details
                if str(d.get("status") or "") == "failed" or d.get("parse_failed")]

    if src == "mailbox":
        counts = {k: int(rep.get(k) or 0) for k in (
            "mails", "added", "merged_versions", "skipped_dup", "failed",
            "no_attachment", "parse_failed", "other_saved", "other_failed",
            "attachments_skipped", "unassigned", "dead_lettered",
            "from_mail_body")}
        if rep.get("error"):
            summary = f"邮箱收取失败：{rep.get('error')}"
        elif counts["mails"] == 0:
            summary = "这次没有拉到新邮件（已扫描到邮箱最新位置）。"
        else:
            summary = (f"邮箱收取完成：新邮件 {counts['mails']} 封，"
                       f"新增候选人 {counts['added']} 人，"
                       f"同人新版本 {counts['merged_versions']} 份，"
                       f"重复跳过 {counts['skipped_dup']} 份，"
                       f"失败 {counts['failed']} 份。")
            _tail = []
            if counts["no_attachment"]:
                _tail.append(f"无简历附件 {counts['no_attachment']} 封")
            if counts.get("from_mail_body"):
                _tail.append(f"其中 {counts['from_mail_body']} 封已按正文建档")
            if counts["attachments_skipped"]:
                _tail.append(f"其他附件未收 {counts['attachments_skipped']} 个")
            if _tail:
                summary += "（" + "；".join(_tail) + "）"
    else:
        counts = {k: int(rep.get(k) or 0) for k in (
            "scanned", "added", "merged_versions", "skipped_dup",
            "skipped_oversize", "failed", "parse_failed", "routed")}
        if counts["scanned"] == 0:
            summary = f"导入文件夹里没有可导入的简历（目录：{folder or '未配置'}）。"
        else:
            summary = (f"文件夹导入完成：扫描 {counts['scanned']} 份，"
                       f"新增候选人 {counts['added']} 人，"
                       f"同人新版本 {counts['merged_versions']} 份，"
                       f"重复跳过 {counts['skipped_dup']} 份，"
                       f"超大跳过 {counts['skipped_oversize']} 份，"
                       f"失败 {counts['failed']} 份。")

    empty = (counts.get("mails", counts.get("scanned", 0)) == 0)
    payload: dict = {
        "ok": not bool(rep.get("error")),
        "source": src,
        "summary": summary,
        "counts": counts,
        "new_candidates": new[:20],
        "skipped": skipped[:20],
        "failures": failures[:20],
        "truncated": (len(new) > 20 or len(skipped) > 20 or len(failures) > 20),
        "next_actions": (
            ["新人默认在「待指定」：可以说『把刚收的人归到 XX 岗』，"
             "我会生成待确认提案；也可以先看『今天先做什么』。"]
            if counts.get("added") or counts.get("merged_versions")
            else ["需要的话我可以用 import_diagnostics 继续查原因。"]),
    }
    if rep.get("error"):
        payload["error"] = str(rep.get("error"))
    if rep.get("empty_hint"):
        payload["empty_hint"] = rep.get("empty_hint")
    if diagnosis and (empty or rep.get("error")):
        payload["diagnosis"] = {
            "verdict": diagnosis.get("verdict"),
            "checks": [c for c in (diagnosis.get("checks") or []) if not c.get("ok")],
            "next_actions": diagnosis.get("next_actions") or [],
        }
        if diagnosis.get("next_actions"):
            payload["next_actions"] = diagnosis["next_actions"]
    return payload


def _capabilities_payload() -> dict:
    """能力清单：这是助手回答“你能做什么”的**唯一权威来源**。

    只写真实存在的工具能力；限制也写清楚，避免 27B 凭印象扩大/缩小能力边界。
    """
    groups = [
        {"group": "找人选人", "items": [
            {"name": "多维筛选", "example": "筛 985 硕士、材料专业、3 年以上、CET-6 的人"},
            {"name": "院校/专业筛选", "example": "西电通信工程的人有哪些"},
            {"name": "语义/技能检索", "example": "找做过钙钛矿表征的人"},
            {"name": "岗位适配分析", "example": "分析陈志远和工艺技术岗的匹配度"},
            {"name": "多人对比", "example": "把这 5 个人横向对比一下"},
            {"name": "档位解释", "example": "他为什么是 B 档"},
        ]},
        {"group": "招聘流程", "items": [
            {"name": "招聘进度/缺口", "example": "2027 届还差多少人"},
            {"name": "阶段推进/批量初筛", "example": "把这批人推进到初筛通过"},
            {"name": "归岗/建议岗位", "example": "把刚收的人归到工艺技术岗"},
            {"name": "签约登记", "example": "登记张三已签约"},
            {"name": "面试安排", "example": "给李四安排 11 月 28 日下午面试"},
        ]},
        {"group": "简历导入", "items": [
            {"name": "收邮箱简历", "example": "导入邮箱最新简历"},
            {"name": "导入本地文件夹", "example": "把导入文件夹里的简历导进来"},
            {"name": "导入诊断", "example": "为什么没收到新简历"},
            {"name": "导入历史/重复检测", "example": "刚才那批谁被判重复了"},
        ]},
        {"group": "邮件与名单", "items": [
            {"name": "按模板起草邮件", "example": "用面试邀请模板给王五写一封"},
            {"name": "导出名单", "example": "导出待面试名单"},
            {"name": "打包简历原件", "example": "把这 10 个人的简历打个包"},
            {"name": "面试日程 Excel", "example": "导出下周的面试日程"},
        ]},
        {"group": "数据与系统", "items": [
            {"name": "今日待办", "example": "今天先做什么"},
            {"name": "数据体检", "example": "哪些人缺联系方式"},
            {"name": "重复档案扫描", "example": "库里有哪些疑似重复的人"},
            {"name": "提案/审计", "example": "有哪些待确认提案"},
            {"name": "岗位/部门/招聘计划", "example": "现在在招哪些岗位"},
        ]},
    ]
    limits = [
        "不能代替 HR 直接发邮件：只能起草，发送必须由 HR 在邮件编辑器里确认。",
        "不能物理删除候选人/简历：只能归档或移入回收站，随时可恢复。",
        "聊天里上传的附件不会自动进人才库：需要 HR 点附件上的「入库」按钮批准。",
        "写操作（改档/改阶段/加标签/合并/登记）只生成待确认提案，HR 确认后才生效。",
        "不能替 HR 做录用/淘汰决定，只给建议和依据。",
    ]
    return {"groups": groups, "limits": limits,
            "how_to_use": "直接用自然语言说你要做什么；涉及写操作时我会先给待确认提案。"}


def _removed_month_dir():
    import os as _os
    from datetime import datetime as _dt
    return _os.path.join(_data_dir(), "removed", _dt.now().strftime("%Y-%m"))


def _removed_files_snapshot() -> dict:
    """回收站清单。系统不做物理删除，「删除」只是挪进这里。"""
    import os as _os
    from datetime import datetime as _dt
    root = _os.path.join(_data_dir(), "removed")
    items: list[dict] = []
    if _os.path.isdir(root):
        for month in sorted(_os.listdir(root), reverse=True):
            mdir = _os.path.join(root, month)
            if not _os.path.isdir(mdir) or month.startswith("."):
                continue
            for nm in sorted(_os.listdir(mdir)):
                full = _os.path.join(mdir, nm)
                if not _os.path.isfile(full) or nm.startswith("."):
                    continue
                st = _os.stat(full)
                items.append({"name": nm, "size": st.st_size, "month": month,
                              "removed_at": _dt.fromtimestamp(
                                  st.st_mtime).strftime("%Y-%m-%d %H:%M")})
    return {"count": len(items), "items": items,
            "note": ("这些文件没有丢，只是被移出了来源目录，可以恢复。"
                     if items else "回收站是空的。"),
            "keep_note": "回收**不会覆盖同名文件**——冲突时会跳过并告诉你。"}


def _read_settings_safe() -> dict:
    """读系统设置与策略。**密钥类一律脱敏。**"""
    import os as _os
    out: dict = {}
    pol = _read_json_or(_repo_config_path("policy.json"), {})
    if isinstance(pol, dict):
        out["policy"] = pol
    tiers = _read_json_or(_repo_config_path("tiers.json"), {})
    if isinstance(tiers, dict):
        out["tiers"] = tiers
    mb = _read_json_or(_repo_config_path("mailbox.json"), {})
    if isinstance(mb, dict):
        out["mailbox"] = {k: v for k, v in mb.items()
                          if k.lower() not in ("password", "pass", "secret",
                                               "auth_code", "imap_secret")}
        out["mailbox"]["password_set"] = bool(
            mb.get("password") or mb.get("pass") or mb.get("imap_secret"))
    out["data_dir"] = _data_dir()
    out["paths"] = {"db": _os.path.join(_data_dir(), "workbench.db"),
                    "resumes": _os.path.join(_data_dir(), "resumes"),
                    "archive": _os.path.join(_data_dir(), "archive"),
                    "removed": _os.path.join(_data_dir(), "removed")}
    out["secret_note"] = "密钥只回报是否已设置，不返回明文。"
    return out


def _read_model_cfg_safe() -> dict:
    """读模型配置。**API Key 只回报是否已设置。**"""
    c = _read_json_or(_repo_config_path("model.json"), {}) or {}
    safe = {k: v for k, v in c.items()
            if k.lower() not in ("api_key", "apikey", "key", "token")}
    has_key = bool(c.get("api_key") or c.get("apikey"))
    safe["api_key_set"] = has_key
    return {"config": safe, "base_url": c.get("base_url"), "model": c.get("model"),
            "enabled": c.get("enabled", True),
            "max_tool_rounds": c.get("max_tool_rounds"),
            "api_key_set": has_key,
            "api_key": ("（已设置）" if has_key else "（未设置）"),
            "note": "API Key 不返回明文；要改请用 save_model_config（需 HR 确认）。"}


def _jd_tiers() -> tuple[dict, dict]:
    """取当前生效的 JD 与档位配置（与接口层同一套口径）。

    **不 import server**（会造成循环依赖：server → tools → server），
    所以自己读 config 下的两个文件；路径统一走 `paths.CONFIG_DIR`。
    """
    return (_read_json_or(_repo_config_path("jd.json"), {}),
            _read_json_or(_repo_config_path("tiers.json"), {}))


def _jd_from_args(args: dict) -> dict:
    """把工具参数拼成一份 JD（只填传了的字段，不猜）。"""
    must = {}
    sk = args.get("must_skills")
    if isinstance(sk, list) and sk:
        must["skills_required"] = [str(x).strip() for x in sk if str(x).strip()]
    edu = (args.get("education_min") or "").strip()
    if edu:
        must["education_min"] = edu
    try:
        yrs = int(args.get("years_min") or 0)
    except (TypeError, ValueError):
        yrs = 0
    if yrs:
        must["years_min"] = yrs
    jd = {"role": (args.get("title") or "").strip(), "must": must, "preferred": {"skills": []}}
    note = (args.get("note") or "").strip()
    if note:
        jd["note"] = note
    return jd


def _merge_jd_args(jd: dict, args: dict) -> None:
    """把参数里**传了**的字段并进已有 JD（没传的保持原样，不清空）。"""
    sk = args.get("must_skills")
    if isinstance(sk, list):
        jd.setdefault("must", {})["skills_required"] = [str(x).strip() for x in sk if str(x).strip()]
    edu = (args.get("education_min") or "").strip()
    if edu:
        jd.setdefault("must", {})["education_min"] = edu
    if args.get("years_min") is not None:
        try:
            jd.setdefault("must", {})["years_min"] = int(args["years_min"] or 0)
        except (TypeError, ValueError):
            pass
    note = (args.get("note") or "").strip()
    if note:
        jd["note"] = note


_DIST_LABELS = {
    "education": "学历", "school": "学校", "major": "专业",
    "job": "岗位", "stage": "阶段", "tier": "档位", "gender": "性别",
}
_DIST_ALIASES = {v: k for k, v in _DIST_LABELS.items()}

_DATE_REL = {
    "今天": 0, "今日": 0, "明天": 1, "明日": 1, "后天": 2, "大后天": 3,
    "昨天": -1, "昨日": -1, "前天": -2,
}


def _resolve_date_arg(value) -> str:
    """把“今天/明天/后天/11月6日/2024-11-06”统一成 YYYY-MM-DD。

    模型可能把相对日期原样传给导出工具；工具层再兜一次，避免
    “明天”和数据库里的 `YYYY-MM-DD` 做字符串比较永远为空。
    """
    s = str(value or "").strip()
    if not s:
        return ""
    if s in _DATE_REL:
        return (date.today() + timedelta(days=_DATE_REL[s])).isoformat()
    for _k, _d in _DATE_REL.items():
        if s.startswith(_k):
            return (date.today() + timedelta(days=_d)).isoformat()
    m = re.match(r"^(本周|这周|下周)([一二三四五六日天])$", s)
    if m:
        _idx = "一二三四五六日".find(m.group(2).replace("天", "日"))
        _today = date.today()
        _monday = _today - timedelta(days=_today.weekday())
        if m.group(1) == "下周":
            _monday += timedelta(days=7)
        return (_monday + timedelta(days=_idx)).isoformat()
    if s in ("下周", "下星期"):
        _today = date.today()
        return (_today - timedelta(days=_today.weekday()) + timedelta(days=7)).isoformat()
    if s in ("月底", "月末"):
        _today = date.today()
        _nxt = ( _today.replace(day=28) + timedelta(days=4)).replace(day=1)
        return (_nxt - timedelta(days=1)).isoformat()
    if s in ("月初",):
        return date.today().replace(day=1).isoformat()
    m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.match(r"^(\d{1,2})\s*[月/-]\s*(\d{1,2})\s*日?$", s)
    if m:
        return f"{date.today().year:04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return s[:10]


def _school_terms(value) -> str:
    """把检索里的校名参数归一：简称展开为全称，保留逗号分隔的并集语义。"""
    raw = str(value or "").strip()
    if not raw:
        return ""
    terms = [x.strip() for x in re.split(r"[,，、;；]+", raw) if x.strip()]
    return ",".join(univ.canonical_school(x) for x in terms if x)


def _search_extra_filters(args: dict) -> dict:
    """`search_candidates` 的扩展筛选 → `db.list_candidates` 的 kwargs。

    **全部下沉到 db 层**（与界面、导出共用同一口径）。只在这里做日期归一
    和院校简称展开；不做任何“猜条件”。
    """
    out: dict = {}
    school = _school_terms(args.get("school"))
    if school:
        out["school"] = school
    major = str(args.get("major") or "").strip()
    if major:
        out["major"] = major
    strong = _school_terms(args.get("strong"))
    if strong:
        out["strong"] = strong
    for k in ("cet", "overseas", "bachelor", "interview_unit", "outcome",
              "pool_status"):
        v = str(args.get(k) or "").strip()
        if v:
            out[k] = v
    df = _resolve_date_arg(args.get("date_from"))
    dt = _resolve_date_arg(args.get("date_to"))
    if df:
        out["date_from"] = df
    if dt:
        out["date_to"] = dt
    idt = _resolve_date_arg(args.get("interview_date"))
    if idt:
        out["interview_date"] = idt
    if args.get("needs_review") is not None:
        out["needs_review"] = bool(args.get("needs_review"))
    # 归档三态：默认只看在库（与人才库/界面一致）；all 才包含已归档。
    _arch = str(args.get("archived") or "").strip().lower()
    if _arch in ("true", "1", "yes", "已归档"):
        out["archived"] = True
    elif _arch in ("all", "全部", "含归档"):
        out["archived"] = None
    else:
        out["archived"] = False
    return out


def _candidate_distribution(conn, field: str) -> dict | None:
    """按单一维度统计未归档候选人分布（v4.3.3）。

    为什么单独做：`pool_stats` 只给档位/阶段总数；HR 要"学历分布画饼图"时，
    模型只能拉全量候选人再自己数，既慢又容易数错。这里用 SQL 聚合一次算好，
    模型拿到的 `label/count/pct` 可以直接写进图表，数字可追溯。
    """
    field = str(field or "").strip()
    field = _DIST_ALIASES.get(field, field)
    if field not in _DIST_LABELS:
        return None
    arch = "COALESCE(c.archived_at, '') = ''"
    latest = ("a.id = (SELECT id FROM applications WHERE candidate_id = c.id "
              "ORDER BY COALESCE(applied_at,'') DESC, id DESC LIMIT 1)")
    if field in ("education", "school", "major", "gender"):
        col = {"education": "c.edu_level", "school": "c.school",
               "major": "c.major", "gender": "c.gender"}[field]
        rows = conn.execute(
            f"""SELECT COALESCE(NULLIF(TRIM({col}), ''), '未识别') AS k,
                       COUNT(*) AS n
                FROM candidates c
                WHERE {arch} AND c.merged_into IS NULL
                GROUP BY k""").fetchall()
    elif field == "job":
        rows = conn.execute(
            f"""SELECT COALESCE(NULLIF(TRIM(j.title), ''), '待归岗') AS k,
                       COUNT(*) AS n
                FROM candidates c
                LEFT JOIN applications a ON {latest}
                LEFT JOIN jobs j ON j.id = a.job_id
                WHERE {arch} AND c.merged_into IS NULL
                GROUP BY k""").fetchall()
    elif field == "stage":
        rows = conn.execute(
            f"""SELECT COALESCE(NULLIF(a.stage, ''), '新投递') AS k, COUNT(*) AS n
                FROM candidates c
                LEFT JOIN applications a ON {latest}
                WHERE {arch} AND c.merged_into IS NULL
                GROUP BY k""").fetchall()
    else:  # tier
        rows = conn.execute(
            f"""SELECT COALESCE(NULLIF(COALESCE(a.tier_final, a.tier_suggested), ''),
                               '未定') AS k, COUNT(*) AS n
                FROM candidates c
                LEFT JOIN applications a ON {latest}
                WHERE {arch} AND c.merged_into IS NULL
                GROUP BY k""").fetchall()

    agg: dict[str, int] = {}
    for r in rows:
        k = str(r["k"] or "未识别").strip() or "未识别"
        if field == "stage" and k not in STAGES:
            k = "新投递"          # 与 pool_stats 的阶段环同一口径
        elif field == "education":
            # 专科→大专、研究生→硕士、学士→本科；认不出才归"未识别"。
            # 与招聘进度表的学历口径一致，图表才不会出现"专科/大专"两截。
            k = recruit_mod.normalize_edu(k) or "未识别"
        agg[k] = agg.get(k, 0) + int(r["n"] or 0)
    items = sorted(agg.items(), key=lambda kv: (-kv[1], kv[0]))
    total = sum(n for _, n in items)
    out = [{"label": k, "count": n,
            "pct": round(n * 100.0 / total, 1) if total else 0}
           for k, n in items]
    # 学校这类高基数维度只回前 30 项，其余合并成"其他"，避免把上下文撑爆
    truncated = 0
    if len(out) > 30:
        truncated = sum(x["count"] for x in out[29:])
        out = out[:29]
        out.append({"label": "其他", "count": truncated,
                    "pct": round(truncated * 100.0 / total, 1) if total else 0})
    return {"group_by": field, "label": _DIST_LABELS[field],
            "total": total, "items": out}


#: 导出类工具：它们不改数据，但把候选人数据带出系统，必须单独受 export 权限约束。
_EXPORT_TOOLS = {"export_roster", "export_interview_schedule", "export_interview_ics",
                 "export_resume_bundle", "export_feedback", "export_resumes"}

#: `_resolve_candidate_list` 支持的候选人列表别名。只对真正读取这些键的导出工具放行，
#: 避免未知参数拦截误伤合法调用（也不能无条件放行所有工具都不读的别名）。
_CANDIDATE_LIST_ALIASES = {"candidate_ids", "ids", "candidates", "names"}
_CANDIDATE_ALIAS_TOOLS = {"export_roster", "export_resume_bundle", "export_resumes"}
#: 真正把 `kw` 当 `keyword` 别名读取的导出工具。
_KW_ALIAS_TOOLS = {"export_roster", "export_resume_bundle"}


def _permission_error(name: str, ctx: ToolCtx) -> str | None:
    """工具层的角色闸门。

    网页路由各自有 `require()`，但智能助手是另一个入口：如果只靠路由的
    `chat` 权限，只读账号就能让助手导出名单、导入简历、生成改动提案。
    这里按工具类别再挡一道（本机模式 cfg.local 不做限制）。
    """
    if (ctx.cfg or {}).get("local"):
        return None
    role = str(ctx.role or "")
    if name in _EXPORT_TOOLS:
        need = "export"
    elif name == "ingest_resumes":
        need = "ingest"
    elif name in READ_TOOLS or name in COMPUTE_TOOLS:
        need = "read"
    else:
        need = "propose"
    if auth.can(role, need):
        return None
    return _err(
        f"当前角色（{auth.role_label(role)}）没有「{auth.PERM_LABELS.get(need, need)}」权限，"
        f"不能执行工具 {name}",
        hint="只读账号只能检索与查看；导出、导入或改动请使用 HR 账号。")


def _ctx_cancelled(ctx: ToolCtx) -> bool:
    cb = getattr(ctx, "cancel_check", None)
    if not cb:
        return False
    try:
        return bool(cb())
    except Exception:                                        # noqa: BLE001
        return False


def execute(name: str, args: dict, ctx: ToolCtx, progress=None) -> str:
    """执行工具，返回 JSON 字符串。任何异常都转成可读错误，绝不让循环崩掉。

    `progress` 是可选的长任务进度回调（助手 SSE 用）。只做旁路上报，
    回调抛异常不能影响工具本身。
    """
    args = args or {}
    if _ctx_cancelled(ctx):
        return _err("用户已停止生成，工具未执行")
    if name in DISABLED_TOOLS:
        return _err(
            f"工具 {name} 在本系统中不提供。原因：系统不做对外发送、不做删除、不做淘汰决定。"
            "若确需对外沟通或删除，请由 HR 在系统外人工完成。")
    _perm_err = _permission_error(name, ctx)
    if _perm_err:
        return _perm_err

    # 导出类工具严禁静默忽略未知筛选参数（避免模型传了不支持的条件却被静默导出全库）
    if name in _EXPORT_TOOLS and args:
        _spec_entry = next((s["function"] for s in TOOL_SPECS if s["function"]["name"] == name), None)
        if _spec_entry:
            _allowed = set((_spec_entry.get("parameters") or {}).get("properties", {}).keys())
            if name in _CANDIDATE_ALIAS_TOOLS:
                _allowed |= _CANDIDATE_LIST_ALIASES
            if name in _KW_ALIAS_TOOLS:
                _allowed.add("kw")
            _unknown = [k for k, v in args.items() if k not in _allowed and v not in (None, "", [], {})]
            if _unknown:
                return _err(
                    f"导出工具 {name} 不支持参数：{', '.join(_unknown)}（为防误导出全库已拦截）",
                    hint="支持参数：" + "、".join(sorted(_allowed))
                         + "；若需其他条件，请先用 search_candidates 查出 candidate_ids 再导出",
                )

    # 域级写入口：把 action 还原成旧工具名，直接复用原有 handler 的校验、
    # 摘要、风险与提案逻辑。旧工具名仍在 execute() 里可用（兼容旧提示词/脚本）。
    if name in MANAGE_ACTIONS:
        action = str(args.get("action") or "").strip()
        mapping = MANAGE_ACTIONS[name]
        target = mapping.get(action)
        if not target:
            return _err(f"未知 action：{action or '（空）'}",
                        hint="可用 action：" + "、".join(sorted(mapping)))
        payload = args.get("payload")
        if isinstance(payload, str):
            try:
                _parsed = json.loads(payload)
                if isinstance(_parsed, dict):
                    payload = _parsed
            except Exception:  # noqa: BLE001
                payload = None
        if not isinstance(payload, dict):
            payload = {}
        else:
            payload = dict(payload)
        for k, v in args.items():
            if k not in ("action", "payload") and k not in payload:
                payload[k] = v
        # 统一字段别名容错，减少模型传近义参数名导致整轮写操作失败
        if "candidate_id" not in payload:
            for _ck in ("candidate", "candidate_name", "name"):
                if payload.get(_ck) is not None and target in (
                    "set_stage", "set_tier", "add_tag", "add_note",
                    "update_candidate_fields", "reanalyze_candidate",
                    "assign_job", "unassign_job", "suggest_job",
                    "mark_review", "set_archive", "split_candidate",
                    "set_sign_status", "set_interview_info", "manage_avatar",
                ):
                    payload["candidate_id"] = payload[_ck]
                    break
        if "note" not in payload and target in ("add_note", "set_tier", "update_candidate_fields"):
            for _nk in ("content", "text", "remark", "memo", "comment"):
                if payload.get(_nk):
                    payload["note"] = payload[_nk]
                    break
        if "tag" not in payload and target == "add_tag":
            _tv = payload.get("label") or payload.get("tag_name") or payload.get("tags")
            if isinstance(_tv, list):
                _tv = "、".join(str(x).strip() for x in _tv if str(x).strip())
            if _tv:
                payload["tag"] = str(_tv).strip()
        if "title" not in payload and "job_id" not in payload and target in ("set_job_active", "update_job_info"):
            for _jk in ("job", "job_title", "job_name"):
                if payload.get(_jk):
                    payload["title"] = payload[_jk]
                    break
        return execute(target, payload, ctx, progress=progress)

    conn = db.connect(ctx.db_path)
    try:
        # ---------------- 读 ----------------
        if name == "search_candidates":
            mode = str(args.get("mode") or "keyword").strip().lower()
            if mode in ("semantic", "skills", "similar"):
                top_k = max(1, min(int(args.get("top_k") or args.get("limit") or 10), 50))
                if mode == "semantic":
                    query = str(args.get("query") or args.get("keyword") or "").strip()
                    if not query:
                        return _err("semantic 模式需要 query（自然语言描述）")
                    res = search_mod.semantic(conn, query, top_k=top_k)
                elif mode == "skills":
                    skills = args.get("skills") or []
                    if isinstance(skills, str):
                        skills = [x.strip() for x in re.split(r"[,，、;；]+", skills) if x.strip()]
                    if not skills:
                        return _err("skills 模式需要 skills 列表")
                    res = search_mod.by_skills(
                        conn, skills, mode=args.get("skill_mode") or "all",
                        include_tier=args.get("tier"))
                else:
                    if not args.get("similar_to"):
                        return _err("similar 模式需要 similar_to（候选人 id 或姓名）")
                    _sim_cid, _sim_err = _resolve_cid(conn, args.get("similar_to"))
                    if _sim_err:
                        return _err(_sim_err["error"], _sim_err.get("hint"))
                    res = search_mod.similar_to(conn, _sim_cid, top_k=top_k)

                # 语义/技能/相似结果只带候选人 id；用同一份 list_candidates
                # 回填完整字段，并应用 job/stage/education 等硬筛选。
                _extra = _search_extra_filters(args)
                _archived = _extra.pop("archived", False)
                all_items = {c["id"]: c for c in db.list_candidates(
                    conn, archived=_archived)}
                allowed = None
                if _extra or any(args.get(k) for k in ("job", "education", "stage", "tier",
                                             "univ", "mail_subject", "mail_from",
                                             "mail_body", "certificate", "gender")):
                    _job_id = ctx.job_id
                    if args.get("job"):
                        _job_id, _jerr = _resolve_job_id(conn, args["job"])
                        if _jerr:
                            return _err(_jerr)
                    allowed = {c["id"] for c in db.list_candidates(
                        conn, tier=args.get("tier"), education=args.get("education"),
                        stage=args.get("stage"), univ=args.get("univ"),
                        mail_subject=args.get("mail_subject"),
                        mail_from=args.get("mail_from"),
                        mail_body=args.get("mail_body"),
                        certificate=args.get("certificate"),
                        gender=args.get("gender"),
                        job_id=_job_id, archived=_archived, **_extra)}
                out = []
                for r in (res.get("results") or []):
                    try:
                        rid = int(r.get("candidate_id"))
                    except (TypeError, ValueError):
                        continue
                    c = all_items.get(rid)
                    if not c:
                        continue
                    if allowed is not None and rid not in allowed:
                        continue
                    b = _brief(c)
                    if r.get("score") is not None:
                        b["score"] = r["score"]
                    if r.get("matched_skills"):
                        b["matched_skills"] = r["matched_skills"]
                    out.append(b)
                return _ok({"count": len(out), "mode": mode,
                            "candidates": out[:top_k],
                            "resolved": res.get("resolved"),
                            "unknown_terms": res.get("unknown_terms"),
                            "note": "结果是候选人摘要；需要完整档案再用 get_candidates。"})

            # ---- keyword 模式 ----
            # 技能词先过本体（"XRD" → "X射线衍射"），再带上原词一起匹配：
            # 归一是为了让别名也能召回，保留原词是为了本体没收录的新技能
            # （如刚出现的框架名）仍能按字面命中，不至于"查无此人"。
            _skills_arg = args.get("skills") or []
            if isinstance(_skills_arg, str):
                _skills_arg = [x.strip() for x in re.split(r"[,，、;；]+", _skills_arg) if x.strip()]
            raw_skill = (args.get("skill") or "").strip()
            skill_terms = None
            if _skills_arg:
                skill_terms = sorted(set(nz.resolve_query_terms(list(_skills_arg))) | set(_skills_arg))
            elif raw_skill:
                skill_terms = sorted(set(nz.resolve_query_terms([raw_skill])) | {raw_skill})
            # v1.29.8：「岗位」筛选按**归岗关系**（applications.job_id），
            # 不是技能/关键词字面匹配——HR 说"某岗位的人"指的是归岗，不是"技能像"。
            # 显式传的 job 优先；没传时沿用会话上下文里的岗位（ctx.job_id）。
            job_key = (args.get("job") or "").strip()
            job_id = ctx.job_id
            if job_key:
                job_id, _jerr = _resolve_job_id(conn, job_key)
                if _jerr:
                    return _err(_jerr)
            _extra = _search_extra_filters(args)
            _archived = _extra.pop("archived", False)
            items = db.list_candidates(
                conn, tier=args.get("tier"), keyword=args.get("keyword"),
                skill=skill_terms, min_years=args.get("min_years"),
                education=args.get("education"), stage=args.get("stage"),
                univ=args.get("univ"),
                mail_subject=args.get("mail_subject"),
                mail_from=args.get("mail_from"),
                mail_body=args.get("mail_body"),
                certificate=args.get("certificate"),
                gender=args.get("gender"),
                job_id=job_id,
                # 默认 false=只看在库（与界面同一口径）；显式传 archived=true/all 才查归档
                archived=_archived, **_extra)
            try:
                limit = max(1, min(int(args.get("limit") or 20), 200))
            except (TypeError, ValueError):
                limit = 20
            return _ok({"count": len(items), "returned": min(limit, len(items)),
                        "mode": "keyword",
                        "candidates": [_brief(c) for c in items[:limit]]})

        if name == "get_candidate":
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            d = db.candidate_detail(conn, cid)
            if not d:
                return _err(f"未找到候选人 #{cid}")
            return _ok(_detail_brief(cid, d))

        if name == "get_candidates":
            raw_ids = args.get("candidate_ids") or []
            if isinstance(raw_ids, str):
                raw_ids = [x.strip() for x in re.split(r"[,，、;；\s]+", raw_ids) if x.strip()]
            if not isinstance(raw_ids, list):
                return _err("candidate_ids 必须是 id 或姓名列表")
            items, errors = [], []
            for key in raw_ids[:20]:
                cid, _cerr = _resolve_cid(conn, key)
                if _cerr:
                    errors.append({"input": str(key), "error": _cerr["error"]})
                    continue
                d = db.candidate_detail(conn, cid)
                if not d:
                    errors.append({"input": str(key), "error": f"未找到候选人 #{cid}"})
                    continue
                items.append(_detail_brief(cid, d))
            return _ok({"count": len(items), "items": items,
                        "errors": errors,
                        "note": "多人档案已批量读取；缺失的人放在 errors 里。"})

        if name == "get_candidate_projects":
            cid, cerr = _resolve_cid(conn, args.get("candidate_id"))
            if cerr:
                return _err(cerr["error"], cerr.get("hint"))
            d = db.candidate_detail(conn, cid)
            if not d:
                return _err(f"未找到候选人 #{cid}")
            if d.get("projects_checked"):
                return _ok({"candidate_id": cid, "cached": True,
                            **(d.get("projects") or {"projects": [],
                                                     "direction_summary": ""})})
            return _ok({"candidate_id": cid, "cached": False, "pending": True,
                        "projects": [], "direction_summary": "",
                        "note": "这份档案还没有项目经历提炼缓存；"
                                "请在档案页触发「提炼项目经历」，不要自行编造项目。"})

        if name == "list_applications":
            cid = None
            key = args.get("candidate_id") if args.get("candidate_id") is not None else args.get("candidate")
            if key not in (None, ""):
                cid, _cerr = _resolve_cid(conn, key)
                if _cerr:
                    return _err(_cerr["error"], _cerr.get("hint"))
            jid = None
            job = str(args.get("job") or "").strip()
            if job:
                jid, _jerr = _resolve_job_id(conn, job)
                if _jerr:
                    return _err(_jerr)
            rows = db.list_applications(conn, cid=cid, job_id=jid,
                                        stage=(str(args.get("stage") or "").strip() or None))
            df = _resolve_date_arg(args.get("date_from"))
            dt = _resolve_date_arg(args.get("date_to"))
            def _in_range(r):
                day = str(r.get("applied_at") or "")[:10]
                if df and day and day < df:
                    return False
                if dt and day and day > dt:
                    return False
                return True
            rows = [r for r in rows if _in_range(r)]
            def _app_item(r):
                return {"application_id": r.get("id"), "candidate_id": r.get("candidate_id"),
                        "name": r.get("candidate_name"), "job": r.get("job_title") or "待指定",
                        "applied_at": r.get("applied_at"), "stage": r.get("stage"),
                        "status": r.get("status"), "channel": r.get("channel"),
                        "tier": r.get("tier_final") or r.get("tier_suggested"),
                        "outcome": r.get("outcome"), "sign_status": r.get("sign_status")}
            if bool(args.get("multi_only")):
                grouped = {}
                for r in rows:
                    _cid = int(r.get("candidate_id") or 0)
                    if _cid:
                        grouped.setdefault(_cid, []).append(r)
                groups = [{"candidate_id": _cid,
                           "name": (v[0].get("candidate_name") or ""),
                           "count": len(v),
                           "applications": [_app_item(x) for x in v]}
                          for _cid, v in grouped.items() if len(v) > 1]
                groups.sort(key=lambda g: (-g["count"], g["candidate_id"]))
                limit = max(1, min(200, int(args.get("limit") or 100)))
                return _ok({"count": len(groups), "groups": groups[:limit],
                            "note": "只列出当前未归档候选人的投递；同一人多条投递属于正常业务，"
                                    "不代表重复档案。看某人明细可去掉 multi_only 并传 candidate。"})
            limit = max(1, min(300, int(args.get("limit") or 100)))
            return _ok({"count": len(rows), "items": [_app_item(r) for r in rows[:limit]],
                        "note": "按投递时间倒序；application_id 可用于改阶段等后续操作。"})

        if name == "sql_schema":
            views: dict = {}
            for _v in SQL_VIEWS:
                try:
                    views[_v] = [r[1] for r in conn.execute(f"PRAGMA table_info({_v})")]
                except sqlite3.Error:
                    views[_v] = []
            return _ok({"views": views, "descriptions": SQL_VIEW_DESC,
                        "note": "只读业务视图，业务数据不做字段裁剪；敏感列 phone_enc/email_enc/"
                                "phone_bidx/email_bidx/identity_key 在 SQL 查询里一律返回 NULL"
                                "（不能用来判空）——判断是否缺电话/邮箱请用 v_candidates 的 "
                                "has_phone / has_email（1=有，0=未填）；明文联系方式用 get_candidate 读取。"
                                "账号/会话/密钥表不开放；写操作不能用 SQL，改用对应工具生成待确认提案。"})

        if name == "sql_query":
            raw_sql = str(args.get("sql") or "").strip()
            try:
                sql = _safe_sql(raw_sql)
                limit = max(1, min(200, int(args.get("limit") or 100)))
            except ValueError as exc:
                return _err(str(exc))
            path = str(ctx.db_path or "")
            try:
                _ro = sqlite3.connect("file:" + path.replace("\\", "/") + "?mode=ro",
                                      uri=True, timeout=5)
            except sqlite3.Error as exc:
                return _err(f"只读库连接失败：{exc}")
            try:
                _ro.row_factory = sqlite3.Row
                _ro.execute("PRAGMA query_only = ON")
                # 必须在 PRAGMA 之后设置：authorizer 会连 PRAGMA 一起拒绝。
                _ro.set_authorizer(_sql_read_authorizer)
                _deadline = time.time() + 5
                _ro.set_progress_handler(
                    lambda: 1 if time.time() > _deadline else 0, 10000)
                wrapped = "SELECT * FROM (" + sql + ") LIMIT ?"
                cur = _ro.execute(wrapped, (limit + 1,))
                cols = [d[0] for d in (cur.description or [])]
                fetched = cur.fetchall()
            except sqlite3.OperationalError as exc:
                if "interrupted" in str(exc).lower():
                    return _err("SQL 执行超过 5 秒，已中止；请加筛选条件或减少连接")
                if "no such column" in str(exc).lower():
                    return _err(
                        f"SQL 执行失败：{exc}",
                        hint="列名不对。先调用 sql_schema 看真实列名："
                             "v_candidates 主键是 id；岗位/阶段在 v_applications；"
                             "简历原文在 v_documents。按简历正文/技能筛人请直接用 "
                             "search_candidates 的 keyword 或 skills 模式，不要拼 SQL。")
                return _err(f"SQL 执行失败：{exc}")
            finally:
                _ro.close()
            truncated = len(fetched) > limit
            rows = [{c: r[c] for c in cols} for r in fetched[:limit]]
            try:
                db.add_audit(conn, "sql", "query", "read", "",
                             (sql[:1000] + f" → {len(rows)} 行"), ctx.operator, ctx.role)
            except Exception:                                # noqa: BLE001
                pass
            return _ok({"sql": sql, "columns": cols, "rows": rows,
                        "row_count": len(rows), "truncated": truncated,
                        "note": "只读业务视图的结果；手机/邮箱为密文，明文用 get_candidate。"})

        if name == "remember_preference":
            text = str(args.get("text") or "").strip()[:500]
            if not text:
                return _err("要记住的内容为空")
            items = db.get_user_memory(conn, ctx.operator)
            if text not in items:
                if len(items) >= 20:
                    return _err("长期偏好已满（最多 20 条），请先在设置里清理旧条目")
                items.append(text)
            db.set_user_memory(conn, ctx.operator, items)
            db.add_audit(conn, "settings", f"user_memory:{ctx.operator}", "update",
                         "", f"助手记住长期偏好：{text[:200]}", ctx.operator, ctx.role)
            return _ok({"saved": text, "count": len(items),
                        "note": "已写入跨会话长期偏好；以后每轮作为偏好参考带上。"
                                "它只影响建议与默认习惯，不会直接修改候选人。"})

        if name == "scan_duplicate_candidates":
            by = str(args.get("by") or "all").lower()
            include_archived = bool(args.get("include_archived"))
            limit = max(1, min(200, int(args.get("limit") or 50)))
            arch = "" if include_archived else " AND COALESCE(archived_at, '') = ''"
            groups, seen = [], set()
            def _add(reason, key, raw_ids):
                ids = sorted({int(x) for x in raw_ids})
                if len(ids) < 2 or tuple(ids) in seen:
                    return
                seen.add(tuple(ids))
                ph = ",".join("?" * len(ids))
                rows2 = conn.execute(
                    "SELECT id, name, school, major, edu_level FROM candidates "
                    "WHERE id IN (" + ph + ")", ids).fetchall()
                groups.append({"reason": reason, "key": str(key),
                               "count": len(rows2),
                               "candidates": [{"id": r["id"], "name": r["name"],
                                               "school": r["school"], "major": r["major"],
                                               "education": r["edu_level"]} for r in rows2]})
            if by in ("all", "name"):
                rows = conn.execute(
                    "SELECT TRIM(name) AS n, GROUP_CONCAT(id) AS ids FROM candidates "
                    "WHERE merged_into IS NULL AND TRIM(COALESCE(name,'')) "
                    "NOT IN ('', '未识别', '未知')" + arch +
                    " GROUP BY TRIM(name) HAVING COUNT(*) > 1 "
                    "ORDER BY COUNT(*) DESC LIMIT ?", (limit,)).fetchall()
                for r in rows:
                    _add("姓名相同", r["n"], str(r["ids"]).split(","))
            for col, label, wanted in (("phone_bidx", "手机号相同", "phone"),
                                       ("email_bidx", "邮箱相同", "email")):
                if by not in ("all", wanted):
                    continue
                rows = conn.execute(
                    "SELECT " + col + " AS k, GROUP_CONCAT(id) AS ids FROM candidates "
                    "WHERE merged_into IS NULL AND COALESCE(" + col + ",'') <> ''" +
                    arch + " GROUP BY " + col + " HAVING COUNT(*) > 1 "
                    "ORDER BY COUNT(*) DESC LIMIT ?", (limit,)).fetchall()
                for r in rows:
                    _add(label, "（已脱敏）", str(r["ids"]).split(","))
            groups = groups[:limit]
            return _ok({"count": len(groups), "groups": groups,
                        "note": "只做疑似提示，**没有自动合并**。同名可能是两个人；"
                                "确认是同一人后，用 merge_candidates 提交待确认提案。"})

        if name == "recruit_analytics":
            job = str(args.get("job") or "").strip()
            jid = None
            if job:
                jid, _jerr = _resolve_job_id(conn, job)
                if _jerr:
                    return _err(_jerr)
            df = _resolve_date_arg(args.get("date_from"))
            dt = _resolve_date_arg(args.get("date_to"))
            where, qa = ["1=1"], []
            if jid:
                where.append("a.job_id = ?")
                qa.append(jid)
            if df:
                where.append("substr(a.applied_at,1,10) >= ?")
                qa.append(df)
            if dt:
                where.append("substr(a.applied_at,1,10) <= ?")
                qa.append(dt)
            rows = conn.execute(
                "SELECT a.*, c.archived_at AS cand_archived FROM applications a "
                "LEFT JOIN candidates c ON c.id = a.candidate_id WHERE " + " AND ".join(where),
                qa).fetchall()
            rows = [r for r in rows if not r["cand_archived"]]
            total = len(rows)
            order = stages_mod.all_stages()
            counts = {s: 0 for s in order}
            for r in rows:
                st = stages_mod.normalize_stage(r["stage"])
                if st in counts:
                    counts[st] += 1
            funnel, prev = [], None
            for st in order:
                n = counts.get(st, 0)
                funnel.append({"stage": st, "count": n,
                               "rate_from_prev": (round(n / prev, 3) if prev else None)})
                prev = n if n else None
            days = []
            for r in rows:
                ap, sg = str(r["applied_at"] or "")[:10], str(r["signed_at"] or "")[:10]
                if ap and sg:
                    try:
                        days.append((date.fromisoformat(sg) - date.fromisoformat(ap)).days)
                    except ValueError:
                        pass
            by_ch = {}
            for r in rows:
                ch = str(r["channel"] or "未知")
                d = by_ch.setdefault(ch, {"channel": ch, "applications": 0, "signed": 0})
                d["applications"] += 1
                if r["sign_status"] == "已签约" or r["outcome"] == "已签约":
                    d["signed"] += 1
            chans = sorted(by_ch.values(), key=lambda x: -x["applications"])
            return _ok({"total_applications": total, "funnel": funnel,
                        "avg_days_to_sign": (round(sum(days) / len(days), 1) if days else None),
                        "signed_samples": len(days), "by_channel": chans,
                        "note": "漏斗按**当前阶段快照**统计；平均招聘周期只算已签约且有投递日期的记录。"})

        if name == "get_source_mail":
            mid = str(args.get("message_id") or "").strip()
            if not mid:
                cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
                if _cerr:
                    return _err(_cerr["error"], _cerr.get("hint"))
                docs = db.list_documents(conn, candidate_id=cid)
                mid = next((str(d.get("source_message_id")) for d in docs
                            if d.get("source_message_id")), "")
                if not mid:
                    return _ok({"candidate_id": cid, "note": "这位候选人没有来源邮件（可能是文件夹导入或手工上传）",
                                "body_text": "", "body_html": ""})
            row = conn.execute(
                "SELECT message_id, uid, mailbox, subject, from_addr, received_at, "
                "body_text, body_html FROM email_messages WHERE message_id = ?",
                (mid,)).fetchone()
            if not row:
                return _err(f"没有找到邮件 {mid}")
            text = row["body_text"] or ""
            html = row["body_html"] or ""
            # 升级前的邮件没存正文；点开时按 UID 回 IMAP 只读补取一次
            if not text and not html and row["uid"]:
                try:
                    from .. import mailbox as _mb
                    _cfg = _mb.load_config()
                    if _cfg.get("mode") == "imap":
                        _got = _mb.fetch_imap_body(_cfg, row["uid"], row["mailbox"])
                        # UIDVALIDITY 变化后同一 UID 可能是另一个人的邮件：
                        # 取回邮件的 Message-ID 必须与台账里这条一致才写回。
                        _got_mid = (_got or {}).get("message_id") or ""
                        if _got and _got_mid == mid:
                            text = _got.get("body_text") or ""
                            html = _got.get("body_html") or ""
                            db.update_email(conn, mid, body_text=text, body_html=html)
                except Exception:                              # noqa: BLE001
                    pass
            if not text and html:
                # 只有 HTML 的邮件给模型一份可读纯文本（不改变入库内容）
                text = re.sub(r"<[^>]+>", " ", html)
                text = re.sub(r"\s+", " ", text).strip()
            _subject = row["subject"] or ""
            _from = row["from_addr"] or ""
            full = bool(args.get("full"))
            limit = int(args.get("max_chars") or 8000)
            if limit <= 0:
                limit = 8000
            out_text = text if full else text[:limit]
            return _ok({"message_id": row["message_id"], "subject": _subject,
                        "from": _from, "received_at": row["received_at"] or "",
                        "body_text": out_text, "body_html": html if full else html[:limit],
                        "truncated": (not full and len(text) > limit),
                        "note": ("" if text else
                                 "这封邮件没有入库正文（升级前收的邮件只存了标题/发件人）")})

        if name == "get_document_text":
            import os as _os
            did = args.get("document_id")

            def _doc_text_of(_chosen):
                _text = str(_chosen.get("raw_text") or "")
                _engine = _chosen.get("parse_engine") or "cached"
                _doc_ok = _chosen.get("parse_ok")
                if not _text:
                    _raw_path = _chosen.get("archived_path") or _chosen.get("file_path") or ""
                    if _raw_path:
                        from ..paths import resolve_data_path
                        _full_path = (_raw_path if _os.path.isabs(_raw_path)
                                      else resolve_data_path(_raw_path))
                        if _os.path.isfile(_full_path):
                            from ..pipeline import parse as _parse
                            _text, _engine, _doc_ok = _parse.parse_file_ex(_full_path)
                return str(_text or ""), _engine, _doc_ok

            _full_flag = bool(args.get("full"))
            _limit = int(args.get("max_chars") or 12000)
            if _limit <= 0:
                _limit = 12000
            _batch_refs = args.get("candidate_ids")
            if (did is None and args.get("candidate_id") in (None, "")
                    and _batch_refs):
                if isinstance(_batch_refs, (str, int)):
                    _refs = [x.strip() for x in re.split(
                        r"[,，、\s]+", str(_batch_refs)) if x.strip()]
                elif isinstance(_batch_refs, (list, tuple)):
                    _refs = list(_batch_refs)
                else:
                    return _err("candidate_ids 必须是候选人 id 或姓名数组")
                if len(_refs) > 5:
                    return _err("一次最多批量读取 5 人；请按用户要求的人数分多次批量读取，"
                                "不要漏掉任何人",
                                hint="例如要读 10 人：先 candidate_ids 前 5 人，再读后 5 人")
                _items, _errors = [], []
                for _ref in _refs:
                    _cid, _cerr = _resolve_cid(conn, _ref)
                    if _cerr:
                        _errors.append({"candidate": str(_ref),
                                        "error": _cerr["error"]})
                        continue
                    _docs = db.list_documents(conn, candidate_id=_cid)
                    if not _docs:
                        _errors.append({"candidate": str(_ref), "error": "没有附件"})
                        continue
                    _resume_docs = [d for d in _docs
                                    if (d.get("kind") or "resume") != "other"]
                    _chosen = (_resume_docs or _docs)[0]
                    _text, _engine, _doc_ok = _doc_text_of(_chosen)
                    _out_text = _text if _full_flag else _text[:_limit]
                    _cand = db.get_candidate(conn, _cid) or {}
                    _items.append({
                        "candidate_id": _cid, "name": _cand.get("name") or "",
                        "document_id": _chosen.get("id"),
                        "file": _chosen.get("file_name"),
                        "kind": _chosen.get("kind") or "resume",
                        "parse_engine": _engine, "parse_ok": _doc_ok,
                        "text": _out_text, "chars": len(_text),
                        "truncated": (not _full_flag and len(_text) > _limit),
                    })
                return _ok({"count": len(_items), "items": _items,
                            "errors": _errors,
                            "note": "已批量读取简历原文；不要重复读取同一人。"})
            docs: list[dict] = []
            if did is not None:
                doc = db.get_document(conn, int(did))
                if not doc:
                    return _err(f"未找到附件 #{did}")
                docs = [doc]
            else:
                cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
                if _cerr:
                    return _err(_cerr["error"], _cerr.get("hint"))
                docs = db.list_documents(conn, candidate_id=cid)
                if not docs:
                    return _err(f"候选人 #{cid} 没有附件")
            # 没指定附件时优先读简历，不拿作品集当简历原文
            resume_docs = [d for d in docs if (d.get("kind") or "resume") != "other"]
            chosen = docs[0] if did is not None else ((resume_docs or docs)[0])
            summaries = [{"document_id": d.get("id"),
                          "file": d.get("file_name"),
                          "kind": d.get("kind") or "resume",
                          "parse_engine": d.get("parse_engine"),
                          "parse_ok": d.get("parse_ok"),
                          "size": d.get("size"),
                          "download_url": f"/api/documents/{d.get('id')}/file",
                          "preview_url": f"/api/documents/{d.get('id')}/file?inline=1"}
                         for d in docs]
            text, engine, ok = _doc_text_of(chosen)
            full, limit = _full_flag, _limit
            out_text = text if full else text[:limit]
            _doc_cid = chosen.get("candidate_id")
            _doc_name = ""
            if _doc_cid:
                _doc_cand = db.get_candidate(conn, int(_doc_cid)) or {}
                _doc_name = _doc_cand.get("name") or ""
            return _ok({"candidate_id": _doc_cid, "name": _doc_name,
                        "document_id": chosen.get("id"),
                        "file": chosen.get("file_name"),
                        "kind": chosen.get("kind") or "resume",
                        "parse_engine": engine, "parse_ok": ok,
                        "text": out_text, "truncated": (not full and len(text) > limit),
                        "documents": summaries,
                        "note": ("" if text else
                                 "这份附件没有可读取的文本，原件已归档，可在界面预览")})

        if name == "pool_stats":
            s = db.pool_stats(conn)
            group_by = str(args.get("group_by") or "").strip()
            if group_by:
                dist = _candidate_distribution(conn, group_by)
                if not dist:
                    return _err(f"不支持的统计维度「{group_by}」",
                                hint="可用：" + "/".join(_DIST_LABELS))
                s["distribution"] = dist
            s["agent_cost"] = db.agent_cost_summary(conn)
            return _ok(s)

        if name == "search_by_skills":
            skills = args.get("skills") or []
            if isinstance(skills, str):
                skills = [s.strip() for s in skills.replace("、", ",").split(",") if s.strip()]
            res = search_mod.by_skills(conn, skills, mode=args.get("mode") or "all",
                                       include_tier=args.get("tier"))
            res["results"] = res["results"][:12]
            return _ok(res)

        if name == "semantic_search":
            res = search_mod.semantic(conn, args.get("query", ""),
                                      top_k=int(args.get("top_k") or 5))
            return _ok(res)

        if name == "similar_candidates":
            # v1.24.4 修：三处未定义名（candidate_id / error / hint）——
            # 调用「找相似的人」这个工具必然抛 NameError，工具等于不可用。
            # 与同文件 get_candidate 的写法保持一致。
            _cid_s, _cerr_s = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr_s:
                return _err(_cerr_s["error"], _cerr_s.get("hint"))
            res = search_mod.similar_to(conn, _cid_s,
                                        top_k=int(args.get("top_k") or 5))
            return _ok(res)

        if name == "job_detail":
            jid, jerr = _resolve_job_id(conn, args.get("job") or "")
            if jerr:
                return _err(jerr, hint="岗位名以 list_jobs 的返回为准")
            j = db.get_job(conn, jid)
            if not j:
                return _err(f"未找到岗位 #{jid}")
            jd = j.get("jd_json") or {}
            must = jd.get("must") or {}
            pref = jd.get("preferred") or {}
            apps = db.list_applications(conn, job_id=jid)
            by_stage: dict[str, int] = {s: 0 for s in STAGES}
            for a in apps:
                st = stages_mod.normalize_stage(a.get("stage"))
                if st in by_stage:
                    by_stage[st] += 1
            recent = [{"candidate_id": a.get("candidate_id"),
                       "name": a.get("candidate_name") or "",
                       "stage": a.get("stage"), "tier": a.get("tier_final")
                       or a.get("tier_suggested"),
                       "applied_at": a.get("applied_at")}
                      for a in apps[:10]]
            return _ok({
                "job_id": jid, "title": j.get("title"),
                "department": j.get("department_name") or j.get("dept"),
                "active": bool(j.get("active", 1)), "status": j.get("status"),
                "education_min": must.get("education_min"),
                "years_min": must.get("years_min"),
                "must_skills": list(must.get("skills_required") or []),
                "preferred_skills": list(pref.get("skills") or []),
                "responsibilities": jd.get("responsibilities") or jd.get("duty") or "",
                "requirements": jd.get("requirements") or jd.get("must_text") or "",
                "jd": jd,
                "applications_count": len(apps),
                "by_stage": by_stage,
                "recent_candidates": recent,
                "summary": (f"岗位「{j.get('title')}」：{len(apps)} 条投递"
                            + ("，当前在招" if j.get("active", 1) else "，已停用")),
            })

        if name == "list_jobs":
            inc = bool(args.get("include_inactive"))
            rows = db.list_jobs(conn, include_inactive=True)
            # 在招 = 岗位本身启用 且 所属部门未停用（与归岗用的 routable 口径一致：
            # 部门停用的岗位收不到简历，不该算作"在招"）
            active = [j for j in rows if j.get("active", 1) and j.get("department_active", True)]
            show = rows if inc else active
            items = []
            for j in show:
                jd = j.get("jd_json") or {}
                must = jd.get("must") or {}
                items.append({
                    "job_id": j["id"], "title": j.get("title"),
                    "department": j.get("department_name") or j.get("dept"),
                    "status": j.get("status"),
                    "active": bool(j.get("active", 1)),
                    "must_skills": list(must.get("skills_required") or []),
                    "preferred_skills": list((jd.get("preferred") or {}).get("skills") or []),
                    "education_min": must.get("education_min"),
                    "years_min": must.get("years_min"),
                    "applications_count": j.get("applications_count"),
                })
            return _ok({"open_count": len(active), "total_count": len(rows),
                        "include_inactive": inc, "jobs": items,
                        "note": "open_count 为当前在招岗位数（不含已停用岗位与停用部门下的岗位）"})

        # ---- v4.0.16：招聘进度（只读，和页面/导出同一套计算） ----
        if name == "recruit_export":
            view = str(args.get("view") or "progress").strip().lower()
            if view not in ("progress", "flat", "roster"):
                return _err("view 只能是 progress / flat / roster")
            year, yerr = _resolve_recruit_year(conn, args.get("year"))
            if yerr:
                return _err(yerr["error"], yerr.get("hint"))
            label = (db.get_recruit_year(conn, year) or {}).get("label") or "招聘进度"
            qs = ["year_id=" + str(year), "fmt=" + ("flat" if view == "flat" else "official")]
            if args.get("unit"):
                qs.append("unit=" + urllib.parse.quote(str(args["unit"])))
            if args.get("education"):
                qs.append("edu=" + urllib.parse.quote(str(args["education"])))
            if view == "roster":
                url = "/api/recruit/roster/export?" + "&".join(qs)
                note = "面试总名单 xlsx 下载链接"
            else:
                url = "/api/recruit/export?" + "&".join(qs)
                note = ("平铺明细 xlsx" if view == "flat" else "官方版式 xlsx")
            return _ok({"view": view, "year": label, "download_url": url,
                        "markdown": f"[下载{note}]({url})",
                        "note": "只读导出链接；请把链接原样给 HR。"})

        if name == "recruit_years":
            years = db.list_recruit_years(conn)
            return _ok({"count": len(years), "years": years})
        if name in ("recruit_progress", "recruit_gaps", "recruit_roster",
                    "recruit_signed_list", "recruit_health", "recruit_overview"):
            _op = name
            if name == "recruit_overview":
                _op = str(args.get("view") or "progress").strip().lower()
                if _op == "years":
                    years = db.list_recruit_years(conn)
                    return _ok({"count": len(years), "years": years})
                _view_map = {"progress": "recruit_progress", "gaps": "recruit_gaps",
                             "roster": "recruit_roster", "signed": "recruit_signed_list",
                             "health": "recruit_health"}
                if _op not in _view_map:
                    return _err(f"不支持的 view「{_op}」",
                                hint="可用：progress / gaps / roster / signed / health / years")
                _op = _view_map[_op]
            _yid, _yerr = _resolve_recruit_year(conn, args.get("year"))
            if _yerr:
                return _err(_yerr["error"], _yerr.get("hint"))
            if _op == "recruit_signed_list":
                p = recruit_mod.build_progress(
                    conn, _yid, unit=args.get("unit"), edu=args.get("education"))
                limit = max(1, min(int(args.get("limit") or 50), 200))
                items = []
                for r in p.get("rows") or []:
                    for s in r.get("signees") or []:
                        items.append({
                            "candidate_id": s.get("candidate_id"),
                            "name": s.get("name") or "",
                            "unit": r.get("unit_name") or "",
                            "education": r.get("edu_level") or "",
                            "signed_at": s.get("signed_at") or "",
                        })
                items.sort(key=lambda x: (x.get("signed_at") or "", x.get("name") or ""))
                return _ok({"year": p.get("year"), "count": len(items),
                            "returned": min(limit, len(items)),
                            "items": items[:limit]})
            if _op == "recruit_health":
                p = recruit_mod.build_progress(conn, _yid)
                h = p.get("health") or {}
                limit = max(1, min(int(args.get("limit") or 20), 100))
                compact = {}
                for k, v in h.items():
                    if isinstance(v, dict) and k != "job_headcount":
                        compact[k] = {"count": v.get("count", 0),
                                      "items": (v.get("items") or [])[:limit]}
                return _ok({"year": p.get("year"), "health": compact,
                            "job_headcount": h.get("job_headcount")})
            if _op == "recruit_progress":
                p = recruit_mod.build_progress(
                    conn, _yid, unit=args.get("unit"), edu=args.get("education"))
                gaps = sorted(
                    [r for r in (p.get("rows") or []) if int(r.get("gap") or 0) > 0],
                    key=lambda r: int(r.get("gap") or 0), reverse=True)[:10]
                return _ok({
                    "year": p.get("year"), "totals": p.get("totals"),
                    "by_education": p.get("by_education"),
                    "summary": p.get("summary"),
                    "top_gaps": [{
                        "unit": r["unit_name"], "education": r["edu_level"],
                        "should_hire": r["should_hire"], "signed": r["signed_count"],
                        "gap": r["gap"], "rate": r["rate"]} for r in gaps],
                })
            if _op == "recruit_gaps":
                p = recruit_mod.build_progress(
                    conn, _yid, unit=args.get("unit"), edu=args.get("education"))
                limit = max(1, min(int(args.get("limit") or 20), 100))
                rows = sorted(
                    [r for r in (p.get("rows") or []) if int(r.get("gap") or 0) > 0],
                    key=lambda r: int(r.get("gap") or 0), reverse=True)[:limit]
                return _ok({
                    "year": p.get("year"), "count": len(rows),
                    "items": [{"unit": r["unit_name"], "education": r["edu_level"],
                               "should_hire": r["should_hire"],
                               "signed": r["signed_count"], "gap": r["gap"]}
                              for r in rows],
                })
            limit = max(1, min(int(args.get("limit") or 30), 100))
            ro = recruit_mod.build_roster(
                conn, _yid, unit=args.get("unit"), edu=args.get("education"),
                outcome=args.get("outcome"), include_phone=False)
            items = [{
                "candidate_id": x.get("candidate_id"), "name": x.get("name"),
                "school": x.get("school"), "education": x.get("edu_level"),
                "interview_date": x.get("interview_date"), "unit": x.get("unit"),
                "verdict": x.get("verdict_raw"), "offer_sent": x.get("offer_sent"),
                "sign_status": x.get("sign_status"), "signed_at": x.get("signed_at"),
                "onboard_status": x.get("onboard_status"),
            } for x in (ro.get("items") or [])[:limit]]
            return _ok({"year": ro.get("year"), "count": ro.get("count"),
                        "returned": len(items), "items": items})

        if name == "pipeline_overview":
            p = db.pipeline_stats(conn)
            return _ok({
                "open_total": p["open_total"], "channels": p["channels"],
                "stages": {k: {"count": v["count"], "overdue_15d": v["overdue"]}
                           for k, v in p["stages"].items()},
                "stage_order": STAGES,
            })

        if name == "assistant_capabilities":
            return _ok(_capabilities_payload())

        if name == "import_diagnostics":
            return _ok(_import_diagnostics(conn, ctx, args))

        if name == "daily_brief":
            from . import brief as _brief_mod
            try:
                _stuck = int(args.get("stuck_days") or 7)
            except (TypeError, ValueError):
                _stuck = 7
            return _ok(_brief_mod.build(conn, stuck_days=max(1, min(_stuck, 60)),
                                        use_llm=False))

        if name == "mailbox_status":
            from .. import mailbox as mb

            cfg = mb.load_config()
            conn2 = conn
            mode = cfg.get("mode")
            last = db.list_emails(conn2, limit=5)
            s = db.pool_stats(conn2)
            return _ok({
                "mode": mode,
                "mode_note": {"eml": "读取本地 .eml 邮件目录（离线/演练模式）",
                              "imap": "IMAP 只读增量抓取专用招聘收件箱",
                              "off": "抓取已关闭"}.get(mode, mode),
                "eml_dir": cfg.get("eml_dir"),
                "imap_host": (cfg.get("imap") or {}).get("host") or "未配置",
                "imap_readonly": (cfg.get("imap") or {}).get("readonly", True),
                "emails_total": s["emails"], "emails_pending": s["emails_pending"],
                "recent": [{"subject": m.get("subject"), "from": m.get("from_addr"),
                            "received_at": m.get("received_at"), "attachments": m.get("attachment_count"),
                            "processed": m.get("processed"), "error": m.get("error")}
                           for m in last],
                "dedup_layers": ["message_id（邮件层）", "SHA256 附件（文件层）", "identity_key（内容层）"],
            })

        if name == "list_inbox_mails":
            _intent = str(args.get("intent") or "important").strip().lower()
            _lim = max(1, min(int(args.get("limit") or 15), 40))
            _hi = ("reschedule", "offer_accept", "offer_decline", "inquiry", "supplement")
            where = "1=1"
            params: list = []
            if _intent == "important":
                where = "a.intent IN (" + ",".join("?" * len(_hi)) + ")"
                params.extend(_hi)
            elif _intent and _intent != "all":
                where = "a.intent = ?"
                params.append(_intent)
            try:
                rows = conn.execute(
                    "SELECT a.message_id, a.intent, a.intent_label, a.summary, a.todo_json, "
                    "a.candidate_id, a.candidate_name, a.proposal_id, m.from_addr, m.subject, m.received_at "
                    "FROM mail_agent_analysis a "
                    "JOIN email_messages m ON m.message_id = a.message_id "
                    f"WHERE {where} ORDER BY m.received_at DESC LIMIT ?",
                    (*params, _lim),
                ).fetchall()
            except Exception:  # noqa: BLE001
                rows = []
            items_out = []
            for r in rows:
                try:
                    _td = json.loads(r["todo_json"] or "{}") if r["todo_json"] else {}
                except Exception:  # noqa: BLE001
                    _td = {}
                items_out.append({
                    "message_id": r["message_id"],
                    "intent": r["intent"],
                    "intent_label": r["intent_label"] or "",
                    "summary": r["summary"] or "",
                    "suggested_action": _td.get("action") or "",
                    "candidate_id": r["candidate_id"],
                    "candidate_name": r["candidate_name"] or "",
                    "from": r["from_addr"] or "",
                    "subject": r["subject"] or "",
                    "received_at": r["received_at"] or "",
                    "proposal_id": r["proposal_id"],
                })
            return _ok({"intent": _intent, "count": len(items_out), "items": items_out})

        if name == "list_audit":
            # v4.0.17：审计记录只对系统管理员开放；本机模式视为单管理员。
            if str(ctx.role or "") != "admin" and not (ctx.cfg or {}).get("local"):
                return _err("审计记录仅系统管理员可查看。",
                            "如需核对操作记录，请让管理员在「账号管理」权限下查看。")
            rows = db.list_audit(conn, entity=args.get("entity"),
                                 entity_id=args.get("entity_id"),
                                 limit=int(args.get("limit") or 20))
            return _ok({"count": len(rows), "records": [
                {"entity": r["entity"], "entity_id": r["entity_id"], "action": r["action"],
                 "before": r["before"], "after": r["after"], "operator": r["operator"],
                 "ts": r["ts"]} for r in rows]})

        if name == "list_import_history":
            # 与 list_audit 同一道权限：导入记录含文件名/候选人，只给管理员或本机模式。
            if str(ctx.role or "") != "admin" and not (ctx.cfg or {}).get("local"):
                return _err("导入记录仅系统管理员可查看。",
                            "如需核对重复检测，请让管理员在「账号管理」权限下查看。")
            rows = db.list_import_history(
                conn, days=int(args.get("days") or 30),
                action=args.get("action"), limit=int(args.get("limit") or 100))
            return _ok({
                "count": len(rows),
                "actions": list(db.IMPORT_AUDIT_ACTIONS),
                "records": [{
                    "ts": r.get("ts"), "action": r.get("action"),
                    "action_label": r.get("action_label"),
                    "entity": r.get("entity"), "entity_id": r.get("entity_id"),
                    "candidate_name": r.get("candidate_name") or "",
                    "readable": r.get("readable") or r.get("after") or "",
                } for r in rows],
            })

        if name == "list_proposals":
            rows = db.list_proposals(conn, status=args.get("status") or "待确认")
            return _ok({"count": len(rows), "proposals": [
                {"proposal_id": r["id"], "tool": r["tool"], "summary": r["summary"],
                 "risk": r["risk"], "status": r["status"], "created_at": r["created_at"]}
                for r in rows]})

        if name == "explain_grade":
            cid, cerr = _resolve_cid(conn, args.get("candidate_id"))
            if cerr:
                return _err(cerr["error"], cerr.get("hint"))
            c = db.get_candidate(conn, cid)
            if not c:
                return _err(f"未找到候选人 #{cid}")
            d = db.candidate_detail(conn, cid) or {}
            cand = {
                "skills": db.candidate_skill_names(conn, cid, verified_only=True),
                "unverified_skills": [s["name"] for s in _skill_rows(conn, cid)
                                      if not s.get("verified")],
                "skill_detail": [{"canonical": s["name"], "evidence": s.get("evidence"),
                                  "verified": s.get("verified")} for s in _skill_rows(conn, cid)],
                "education": c.get("edu_level"), "years": c.get("years_exp"),
                "name": c.get("name"),
            }
            # v1.6：按候选人「对应岗位」（已归岗 > 建议岗位）解释，**不再用材料类默认尺子**；
            # 与入库时的评分用的是同一把尺子，所以解释与库里的档位必然对得上。
            jd, job_meta = db.resolve_candidate_job(conn, d)
            if not jd:
                return _err(
                    "该候选人尚无对应岗位（既未归岗、也没有可用的建议岗位），无法解释档位。",
                    hint="请在「人才库」卡片上归岗，或采纳系统给出的建议岗位。"
                         "若系统连建议都没给，通常是模型也判断不出最像哪个在招岗位"
                         "（例如跨行业简历），此时只需人工确认一个岗位即可。")
            # 解释档位时同样区分"已归岗"与"只是建议岗位"：建议岗位的学历门槛
            # 不能用来判 D（v1.8.9），解释里也就不该出现按猜出来的门槛下的结论。
            _has_job = any(x.get("job_id") for x in (d.get("applications") or []))
            g = grade(cand, jd, job_confirmed=_has_job)
            mm = major_match({**cand, "major": d.get("major")}, jd, db.skill_categories(conn))
            # 与库内记录对账（v1.6）：这里是"现在重算"，库里是"上次重算时写下的结论"。
            # 不一致通常是因为技能词表更新过（如本体补充了软件类技能），
            # **如实标出来并给出刷新路径**，比让 HR 在两处看到不同数字却不知为什么好。
            _apps = d.get("applications") or []
            _db_app = next((x for x in _apps if x.get("job_id")), (_apps[0] if _apps else {}))
            consistency = None
            if _db_app.get("tier_suggested") is not None:
                # v1.12：打分已删，只对账档位（学历门槛结论一致即可）
                _same = (_db_app.get("tier_suggested") or "") == (g["tier_suggested"] or "")
                consistency = {
                    "same": _same,
                    "db_tier": _db_app.get("tier_suggested"),
                    "db_hits": _db_app.get("hits") or [],
                    "note": ("库内记录与当前重算一致" if _same else
                             "库内记录与当前重算不一致（技能词表或该岗位 JD 更新过）："
                             "库内是上次重算写下的结论。可在「部门与岗位」页对该岗位点"
                             "「重新分析」刷新库内结论。"),
                }
            # v1.12：**档位答案取库内生效值**——学历门槛由规则定（不达标→hard_shortfall_tier）、
            # 其余档位由模型的自动分析给出。现算只负责"学历门槛结论 + 技能命中 + 专业方向"：
            # 规则已经产不出正常档位，拿现算值当答案会让所有学历达标的人显示成"待分析"。
            _stored = _db_app.get("tier_final") or _db_app.get("tier_suggested")
            _rule = g["tier_suggested"]                     # 现算：None 或 hard_shortfall_tier
            if _stored == tiers_mod.hard_shortfall_tier() or _rule == tiers_mod.hard_shortfall_tier():
                _src = "学历门槛（规则判定，可复现）"
            elif _stored:
                _src = "模型分析（自动分析给出的建议档）"
            else:
                _src = "待分析（模型尚未给出结论）"
            return _ok({
                "candidate_id": cid, "name": c.get("name"),
                "job": job_meta,
                "tier_suggested": _stored, "tier_rule": _rule,
                "tier_source": _src,
                "breakdown": g["breakdown"],
                "reasons": g["reasons"], "risks": g["risks"],
                "hit": [{"skill": h["skill"], "evidence": h["evidence"]} for h in g["hit_detail"]],
                "miss": g["miss"], "preferred_hit": g["preferred_hit"],
                # v1.6：专业大类对照——回答"方向对不对口"，不只回答"缺哪几项技能"
                "major_match": mm,
                "consistency": consistency,
                "needs_review": g["needs_review"],
                "unverified_skills": cand["unverified_skills"],
                "method": ("档位只有 " + "/".join(tiers_mod.all_tiers()) + " 三档："
                           f"学历门槛由规则判（不达标→{tiers_mod.hard_shortfall_tier()}），"
                           "其余档位由模型分析给出；本工具不调模型，"
                           "只做现算的学历门槛与技能/专业方向核对"),
            })

        # ---------------- 邮件模板与配置（v1.25） ----------------
        # 设计取舍：模板是**读**操作，直接返回正文，不做提案。
        # 因为读模板不改变任何状态，走确认反而是骚扰。
        if name == "list_mail_templates":
            from .. import mail_template as _mt
            only = bool(args.get("enabled_only"))
            tpls = db.list_mail_templates(conn, enabled_only=only)
            return _ok({
                "count": len(tpls),
                "items": [{"id": t["id"], "name": t["name"], "scene": t.get("scene") or "",
                           "subject": t.get("subject") or "",
                           "enabled": bool(t.get("enabled")),
                           # 正文给个开头就够指认，要全文用 get_mail_template
                           "body_preview": (t.get("body") or "")[:120]} for t in tpls],
                "available_scenes": _mt.SCENES,
                "scenes_note": "scene 是系统内置场景分类，不是模板名",
                "note": ("要正文用 get_mail_template；要**套在某位候选人身上**生成成品"
                         "用 preview_mail 或 draft_email(template=...)。"
                         if tpls else
                         "系统里还没有任何邮件模板。HR 可在「系统配置 → 模板管理」新建；"
                         "这也是为什么我无法按模板写——目前无模板可用。"),
            })

        if name == "get_mail_template":
            key = str(args.get("template") or "").strip()
            if not key:
                return _err("要指定模板名或 id")
            t = _find_template(conn, key)
            if not t:
                names = [x["name"] for x in db.list_mail_templates(conn)]
                return _err(f"没有找到叫「{key}」的模板",
                            hint=("现有模板：" + "、".join(names)) if names
                            else "系统里目前没有任何邮件模板。")
            return _ok({
                "id": t["id"], "name": t["name"], "scene": t.get("scene") or "",
                "subject": t.get("subject") or "", "body": t.get("body") or "",
                "enabled": bool(t.get("enabled")),
                "placeholders": sorted(set(_TPL_VAR_RE.findall(t.get("body") or ""))),
            })

        if name == "preview_mail":
            from .. import auth as _auth
            from .. import mail_template as _mt
            t = _find_template(conn, str(args.get("template") or "").strip())
            if not t:
                return _err("没有找到该模板，先用 list_mail_templates 看有哪些")
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            d = db.candidate_detail(conn, cid)
            if not d:
                return _err(f"未找到候选人 #{cid}")
            cand = _auth.present_candidate(d)
            _jd, meta = db.resolve_candidate_job(conn, d)
            rt = dict(args.get("extra_vars") or {})
            r = _mt.render(t.get("body") or "",
                           _mt.build_ctx(cand, (meta or {}).get("title") or "",
                                         ctx.operator, rt))
            subj = _mt.render(t.get("subject") or "",
                              _mt.build_ctx(cand, (meta or {}).get("title") or "",
                                            ctx.operator, rt)).get("text", "")
            body = r.get("text") or ""
            return _ok({
                "candidate_id": cid, "name": cand.get("name"),
                "to": (cand.get("email") or "").strip(),
                "template": t["name"],
                "subject": subj, "body": body,
                "body_html": (body if _mt.looks_like_html(body) else _mt.to_html(body)),
                "missing_runtime": r.get("missing") or [],
                "note": "**这是按模板渲染的草稿，没有发送。**要改内容可以直接说，"
                        "或点「在编辑器中修改」。",
            })

        if name == "get_mail_config":
            from .. import mail_send as _ms
            c = _ms.load_cfg() if hasattr(_ms, "load_cfg") else {}
            if not c:
                c = _read_mail_cfg(ctx)
            safe = {k: v for k, v in (c or {}).items()
                    if k.lower() not in ("password", "pass", "secret", "auth_code")}
            has_pw = bool((c or {}).get("password") or (c or {}).get("pass"))
            safe["password_set"] = has_pw
            return _ok({
                "config": safe,
                "password_set": has_pw,
                "note": "授权码/密码**只回报是否已设置，不返回明文**（安全口径）。",
            })

        if name == "test_mail_config":
            from .. import mail_send as _ms
            return _ok(_ms.check_smtp())

        if name == "list_dead_letters":
            limit = max(1, min(int(args.get("limit") or 50), 200))
            items = db.list_dead_letters(conn, limit=limit)
            return _ok({"count": len(items), "items": items[:limit],
                        "note": "死信可在「系统配置 → 邮件与模板」里重试或跳过。"})

        if name == "manage_dead_letter":
            action = str(args.get("action") or "").strip().lower()
            if action not in ("retry", "skip"):
                return _err("action 只能是 retry / skip")
            mid = str(args.get("message_id") or "").strip()
            uid = str(args.get("uid") or "").strip()
            if not mid and not uid:
                return _err("需要 message_id 或 uid")
            return _propose(conn, ctx, "manage_dead_letter",
                            {"action": action, "message_id": mid, "uid": uid},
                            ("重试死信" if action == "retry" else "跳过死信") +
                            ("：" + (mid or uid)[:40]), risk="中")

        if name == "save_mail_config":
            full = _read_mail_cfg(ctx) or {}
            smtp_cur = full.get("smtp") if isinstance(full.get("smtp"), dict) else None
            if smtp_cur is None:
                # 兼容老配置：发信配置曾直接存在 mailbox.json 顶层
                smtp_cur = {k: full.get(k) for k in ("user", "host", "port", "ssl",
                                                      "from_name", "reply_to")
                            if full.get(k) is not None}
            cur = dict(smtp_cur or {})
            new = dict(cur)
            for k in ("user", "host", "port", "ssl"):
                if args.get(k) is not None:
                    new[k] = args[k]
            pw = str(args.get("password") or "")
            changed = [k for k in ("user", "host", "port", "ssl")
                       if str(cur.get(k)) != str(new.get(k))]
            if pw:
                changed.append("password")
            if not changed:
                return _err("没有要修改的配置项")
            shown = {k: ("（已设置，新值不回显）" if k == "password" else new.get(k))
                     for k in changed}
            payload = {"config": {"smtp": new}}
            if pw:
                payload["password"] = pw
            return _propose(conn, ctx, "save_mail_config", payload,
                            "修改发信配置：" + "、".join(
                                f"{k}={v}" for k, v in shown.items()),
                            risk="高")

        if name == "save_mailbox_config":
            mode = str(args.get("mode") or "").strip()
            if mode and mode not in ("imap", "eml", "off"):
                return _err("mode 只能是 imap / eml / off")
            imap = {}
            for k in ("imap_host", "imap_port", "imap_ssl", "imap_user", "imap_folder"):
                if args.get(k) is not None:
                    imap[k] = args[k]
            payload = {"mode": mode or None, "imap": imap or None,
                       "eml_dir": args.get("eml_dir"),
                       "folder_dir": args.get("folder_dir"),
                       "password": args.get("password")}
            if not any(v not in (None, "", {}, []) for v in payload.values()):
                return _err("没有要修改的收信配置项")
            return _propose(conn, ctx, "save_mailbox_config", payload,
                            "修改收信配置" + (f"（{mode}）" if mode else ""),
                            risk="中")

        if name == "get_interview_dict":
            return _ok({"dict": _read_interview_dict(),
                        "note": "写邮件要填的面试地点/单位/时段/联系人都从这里取。"})

        if name == "update_interview_dict":
            kind = str(args.get("kind") or "").strip()
            action = str(args.get("action") or "add").strip()
            value = args.get("value")
            if kind not in ("units", "rooms", "slots", "contacts", "modes"):
                return _err("kind 只能是 units / rooms / slots / contacts / modes")
            if action not in ("add", "remove"):
                return _err("action 只能是 add 或 remove")
            cur = _read_interview_dict()
            before = list(cur.get(kind) or [])
            if action == "add":
                if isinstance(value, str) and value.strip() in \
                        [str(x) if not isinstance(x, dict) else x.get("name") for x in before]:
                    return _err(f"「{value}」已经在{kind}里了，不用重复添加")
            else:
                if isinstance(value, str):
                    hit = [x for x in before
                           if (x if isinstance(x, str) else x.get("name")) == value]
                    if not hit:
                        return _err(f"「{value}」不在{kind}里",
                                    hint="先用 get_interview_dict 看看现有条目")
            after = list(before)
            if action == "add":
                after.append(value)
            else:
                after = [x for x in after
                         if (x if isinstance(x, str) else x.get("name")) != value]
            _CN = {"units": "面试单位", "rooms": "会议室", "slots": "时段",
                   "contacts": "联系人", "modes": "面试方式"}
            verb = "添加" if action == "add" else "删除"
            return _propose(conn, ctx, "update_interview_dict",
                            {"interview_dict": {kind: after}},
                            f"{verb}{_CN[kind]}：{value}"
                            f"（原来 {len(before)} 项 → 改后 {len(after)} 项）",
                            risk="中")

        if name == "list_source_files":
            return _ok(_source_files_snapshot(conn, ctx))

        if name == "list_removed_files":
            return _ok(_removed_files_snapshot())

        if name == "remove_source_files":
            names = [str(x) for x in (args.get("names") or []) if str(x).strip()]
            if not names:
                return _err("没有指定要移入回收站的文件名")
            have = {f["name"] for f in _source_files_snapshot(conn, ctx).get("files", [])}
            unknown = [n for n in names if n not in have]
            if unknown:
                return _err("这些文件不在来源目录里：" + "、".join(unknown[:5]),
                            hint="先用 list_source_files 核对文件名（要写全名含扩展名）")
            return _propose(conn, ctx, "remove_source_files", {"names": names},
                            "把 %d 个来源文件移入回收站（可恢复）：%s"
                            % (len(names), "、".join(names[:5])
                               + ("…" if len(names) > 5 else "")),
                            risk="中")

        if name == "restore_source_files":
            names = [str(x) for x in (args.get("names") or []) if str(x).strip()]
            if not names:
                return _err("没有指定要恢复的文件名")
            have = {f["name"] for f in _removed_files_snapshot().get("items", [])}
            unknown = [n for n in names if n not in have]
            if unknown:
                return _err("这些文件不在回收站里：" + "、".join(unknown[:5]),
                            hint="先用 list_removed_files 核对文件名")
            return _propose(conn, ctx, "restore_source_files", {"names": names},
                            "把 %d 个文件从回收站恢复到来源目录：%s"
                            % (len(names), "、".join(names[:5])
                               + ("…" if len(names) > 5 else "")),
                            risk="中")

        # ---------------- 字段更正 / 重算 / 批处理（v1.25） ----------------
        if name == "update_candidate_fields":
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            d = db.candidate_detail(conn, cid)
            if not d:
                return _err(f"未找到候选人 #{cid}")
            _LABEL = {"name": "姓名", "edu_level": "学历", "school": "学校",
                      "major": "专业", "phone_enc": "电话", "email_enc": "邮箱",
                      "note": "备注", "gender": "性别", "grad_date": "毕业时间",
                      "current_org": "当前单位", "first_degree_school": "第一学历院校",
                      "cet": "四六级", "in_school": "在读状态",
                      "edu_history": "教育经历"}   # v1.25.7：人工备注；v5.1 扩展
            fields: dict = {}
            if args.get("name") is not None:
                nm = str(args.get("name") or "").strip()
                if not re.fullmatch(r"[\u4e00-\u9fa5·A-Za-z\s]{1,30}", nm):
                    return _err("姓名只应为 1-30 个汉字/字母")
                fields["name"] = nm
            if args.get("education") is not None:
                edu = str(args.get("education") or "").strip()
                if edu and edu not in db.EDU_RANK:
                    return _err("学历只能填：大专 / 本科 / 硕士 / 博士（或留空表示未识别）")
                fields["edu_level"] = edu or None
            for k, col in (("school", "school"), ("major", "major")):
                if args.get(k) is not None:
                    fields[col] = str(args.get(k) or "").strip() or None
            if args.get("phone") is not None:
                ph = str(args.get("phone") or "").strip()
                if ph and not re.fullmatch(r"[\d\s\-+()]{7,20}", ph):
                    return _err("电话格式不对（7-20 位数字/符号）")
                fields["phone_enc"] = ph
            if args.get("email") is not None:
                em = str(args.get("email") or "").strip()
                if em and "@" not in em:
                    return _err("邮箱格式不对")
                fields["email_enc"] = em
            if args.get("note") is not None:            # v1.25.7：人工备注（≤500 字，空串=清空）
                nt = str(args.get("note") or "").strip()
                if len(nt) > 500:
                    return _err("备注最多 500 字（当前 %d 字）" % len(nt))
                fields["note"] = nt or None
            if args.get("gender") is not None:
                g = str(args.get("gender") or "").strip()
                if g and g not in ("男", "女"):
                    return _err("性别只能填：男 / 女（或留空表示未识别）")
                fields["gender"] = g or None
            if args.get("grad_date") is not None:
                gd = str(args.get("grad_date") or "").strip()
                if gd and not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", gd):
                    return _err("毕业时间格式应为 YYYY-MM 或 YYYY-MM-DD")
                fields["grad_date"] = gd or None
            if args.get("current_org") is not None:
                fields["current_org"] = str(args.get("current_org") or "").strip() or None
            if args.get("first_degree_school") is not None:
                fields["first_degree_school"] = (
                    str(args.get("first_degree_school") or "").strip() or None)
            if args.get("cet") is not None:
                fields["cet"] = str(args.get("cet") or "").strip() or None
            if args.get("in_school") is not None:
                fields["in_school"] = 1 if args.get("in_school") else 0
            if args.get("edu_history") is not None:
                eh = args.get("edu_history")
                if not isinstance(eh, list):
                    return _err("edu_history 必须是数组")
                if any(not isinstance(x, dict) for x in eh):
                    return _err("edu_history 的每一项必须是对象")
                fields["edu_history"] = json.dumps(eh, ensure_ascii=False) if eh else None
            if not fields:
                return _err("没有要修改的字段")
            from ..crypto import decrypt
            _cur = {"name": d.get("name") or "", "edu_level": d.get("edu_level") or "",
                    "school": d.get("school") or "", "major": d.get("major") or "",
                    "note": d.get("note") or "",
                    "phone_enc": decrypt(d.get("phone_enc")) or "",
                    "email_enc": decrypt(d.get("email_enc")) or "",
                    "gender": d.get("gender") or "", "grad_date": d.get("grad_date") or "",
                    "current_org": d.get("current_org") or "",
                    "first_degree_school": d.get("first_degree_school") or "",
                    "cet": d.get("cet") or "", "in_school": d.get("in_school") or 0,
                    "edu_history": d.get("edu_history") or ""}
            pairs = []
            for k, v in fields.items():
                old = _cur.get(k) or ""
                if str(old) != str(v or ""):
                    # 提案 summary 会原样下发给所有能看提案的角色，也会长期留在
                    # 提案表里；手机/邮箱必须走审计口径打码，不能抄明文。
                    pairs.append(f"{_LABEL[k]}：{db.audit_field_value(k, old)}"
                                 f" → {db.audit_field_value(k, v or '')}")
            if not pairs:
                return _ok({"candidate_id": cid, "changed": [],
                            "note": "字段没有变化。"})
            return _propose(conn, ctx, "update_candidate_fields",
                            {"candidate_id": cid, "fields": fields},
                            f"更正 {d.get('name') or ('#' + str(cid))} 的字段："
                            + "；".join(pairs), risk="中")

        if name == "reanalyze_candidate":
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            d = db.candidate_detail(conn, cid)
            if not d:
                return _err(f"未找到候选人 #{cid}")
            return _propose(conn, ctx, "reanalyze_candidate", {"candidate_id": cid},
                            f"对 {d.get('name') or ('#' + str(cid))} 完整重跑分析"
                            "（重解析→重抽→重建技能→重归岗→重判档；"
                            "HR 定的档与人工更正的字段保持不动）", risk="中")

        if name == "reanalyze_batch":
            ids, _errs = _resolve_candidate_list(conn, args)
            if _errs:
                return _candidate_list_error(_errs)
            limit = int(args.get("limit") or 50)
            if ids:
                desc = f"批量重跑分析 {len(ids)} 位指定候选人"
            else:
                # ⚠️ extract_mode 在 **applications** 表，不在 candidates 表。
                # 第一版写成 `FROM candidates ... extract_mode`，直接
                # OperationalError: no such column —— 而且是**只在真调时才暴露**
                # （静态看代码完全合理）。所以每个新工具都必须真跑一次。
                n_heur = conn.execute(
                    "SELECT count(DISTINCT a.candidate_id) FROM applications a "
                    "JOIN candidates c ON c.id = a.candidate_id "
                    "WHERE c.merged_into IS NULL AND COALESCE(c.archived_at,'') = '' "
                    "AND COALESCE(a.extract_mode,'') NOT IN ('llm','llm+rule')").fetchone()[0]
                desc = (f"批量重跑分析所有「规则通道」档案（当前 {n_heur} 位，"
                        f"本次最多 {limit} 位）")
            return _propose(conn, ctx, "reanalyze_batch",
                            {"candidate_ids": ids, "limit": limit}, desc, risk="中")

        if name == "route_pending":
            return _propose(conn, ctx, "route_pending",
                            {"apply": bool(args.get("apply", True))},
                            "为「待指定岗位」的投递重新建议岗位并重算建议档", risk="中")

        if name == "archive_by_year":
            try:
                y = int(args.get("before_year"))
            except (TypeError, ValueError):
                return _err("before_year 要是年份数字，如 2026")
            n = conn.execute(
                "SELECT count(*) FROM candidates WHERE archived_at IS NULL "
                "AND merged_into IS NULL").fetchone()[0]
            return _propose(conn, ctx, "archive_by_year",
                            {"before_year": y},
                            f"归档 {y} 年及以前的投递（当前在池 {n} 位，"
                            "仅最后一条投递早于该年的会被归档）", risk="高")

        # ---------------- 系统配置 / 待办 / 对话（v1.25） ----------------
        if name == "get_settings":
            return _ok(_read_settings_safe())

        if name == "save_settings":
            st = args.get("settings")
            if not isinstance(st, dict) or not st:
                return _err("settings 要是一个非空对象，如 {\"gender_filter_enabled\": true}")
            bad = [k for k in st if any(s in k.lower()
                                        for s in ("key", "secret", "password", "token"))]
            if bad:
                return _err("这些键属于密钥，不能通过本工具修改：" + "、".join(bad),
                            hint="密钥请在「系统配置」页手工填写")
            cur = _read_settings_safe()
            pairs = [f"{k}：{cur.get(k, '（未设置）')} → {v}" for k, v in st.items()]
            return _propose(conn, ctx, "save_settings", {"settings": st},
                            "修改系统设置：" + "；".join(pairs), risk="中")

        if name == "get_model_config":
            return _ok(_read_model_cfg_safe())

        if name == "test_model":
            return _ok(llm.status())

        if name == "get_embedding_config":
            c = search_mod.load_cfg()
            st = search_mod.status(ctx.db_path, probe=False) or {}
            return _ok({"enabled": bool(c.get("enabled", True)),
                        "base_url": c.get("base_url") or "",
                        "model": c.get("model") or "",
                        "index": st,
                        "note": "只读；API Key 不回显。"})

        if name == "save_embedding_config":
            cur = {k: v for k, v in search_mod.load_cfg().items()
                   if k in ("enabled", "base_url", "model")}
            patch = {}
            pairs = []
            for k in ("enabled", "base_url", "model"):
                if args.get(k) is not None:
                    patch[k] = args[k]
                    pairs.append(f"{k}：{cur.get(k, '（空）')} → {args[k]}")
            if not pairs:
                return _err("没有要修改的向量配置项")
            return _propose(conn, ctx, "save_embedding_config", {"config": patch},
                            "修改向量配置：" + "；".join(pairs), risk="中")

        if name == "rebuild_search_index":
            return _propose(conn, ctx, "rebuild_search_index",
                            {"force": bool(args.get("force"))},
                            ("全量重建候选人语义索引（较慢）" if args.get("force")
                             else "增量重建候选人语义索引"), risk="中")

        if name == "save_model_config":
            cur = _read_model_cfg_safe()
            new = dict(cur.get("config") or {})
            pairs = []
            for k in ("base_url", "model"):
                if args.get(k):
                    pairs.append(f"{k}：{cur.get(k, '（空）')} → {args[k]}")
                    new[k] = args[k]
            if args.get("api_key"):
                pairs.append("api_key：（已设置，新值不回显）")
                new["api_key"] = args["api_key"]
            if not pairs:
                return _err("没有要修改的模型配置项")
            return _propose(conn, ctx, "save_model_config", {"config": new},
                            "修改模型配置：" + "；".join(pairs), risk="高")

        if name == "rebuild_brief":
            use_llm = bool(args.get("use_llm"))
            return _propose(conn, ctx, "rebuild_brief", {"use_llm": use_llm},
                            "重算今日待办摘要" + ("（含模型判断，较慢）" if use_llm else "（规则版）"),
                            risk="低")

        if name == "run_proactive_scan":
            # 巡检只建提案、不改任何业务数据 → **直接执行**，不再套一层确认。
            # 再多一次确认会让 HR 觉得"点两遍才动"，而它本身是只读+提案的。
            from . import proactive as _pa
            r = _pa.scan_and_propose(conn, stuck_days=int(args.get("stuck_days") or 7))
            return _ok({"created_count": r.get("created_count"),
                        "scanned": r.get("scanned"),
                        "skipped": r.get("skipped"),
                        "note": (f"巡检完成，产出 {r.get('created_count')} 条待确认提案，"
                                 "在下面的卡片里逐条确认或拒绝。"
                                 if r.get("created_count") else
                                 "巡检完成，本轮没有需要新建的提案"
                                 "（已提过的在 7 天内不重复提）。")})

        if name == "list_agent_runs":
            # v4.0.17：运行记录按账号隔离，助手只能看自己的
            runs = db.list_agent_runs(conn, limit=int(args.get("limit") or 10),
                                      operator=ctx.operator)
            return _ok({"count": len(runs),
                        "runs": [{"question": r.get("question"),
                                  "rounds": r.get("rounds"),
                                  "tokens": (r.get("tokens_in") or 0) + (r.get("tokens_out") or 0),
                                  "latency_ms": r.get("latency_ms"),
                                  "ts": r.get("ts")} for r in runs]})

        if name == "clear_chat_history":
            return _propose(conn, ctx, "clear_chat_history", {},
                            "清空智能助手的对话历史（不影响任何候选人数据）", risk="低")

        # ---------------- 算 ----------------
        if name == "analyze_fit":
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            d = db.candidate_detail(conn, cid)
            if not d:
                return _err(f"未找到候选人 #{cid}")
            # v1.6：没显式指定岗位时，按候选人「对应岗位」分析（已归岗 > 建议岗位），
            # 不再回落到材料类默认尺子——否则软件岗候选人会被按材料岗评估。
            if args.get("job_id"):
                jid = int(args["job_id"])
                j = db.get_job(conn, jid) or {}
                jd, job_meta = db.job_of(conn, jid), {
                    "job_id": jid, "title": j.get("title"), "dept": j.get("dept"),
                    "source": "explicit", "why": "调用方显式指定了岗位"}
            else:
                jd, job_meta = db.resolve_candidate_job(conn, d)
            if not jd:
                return _err("该候选人尚无对应岗位（既未归岗、也没有可用的建议岗位），"
                            "无法做岗位匹配分析。",
                            hint="请在「人才库」卡片上归岗，或采纳系统给出的建议岗位。")
            r = analyze_fit(d, jd)
            if r is None:
                return _err("模型不可用，未能完成深度分析。可改用 explain_grade（纯规则，随时可用）")
            r["job"] = job_meta
            r["disclaimer"] = "模型建议，仅供参考；最终档位由 HR 确认"
            return _ok(r)

        if name == "draft_email":
            # v1.13.7：起草邮件。**不发送**（send_email 仍在 DISABLED_TOOLS）。
            from .. import auth as _auth            # 延迟导入：取真实邮箱要解密
            from .. import mail_template as _mt
            from ..pipeline.analyze import draft_mail
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            d = db.candidate_detail(conn, cid)
            if not d:
                return _err(f"未找到候选人 #{cid}")
            cand = _auth.present_candidate(d)
            jd, meta = db.resolve_candidate_job(conn, d)
            job_title = (meta or {}).get("title") or ""
            to_addr = (cand.get("email") or "").strip()
            rt = {"面试时间": args.get("interview_time") or "",
                  "面试地点": args.get("interview_place") or "",
                  "联系人": ctx.operator, "补充说明": args.get("extra") or ""}
            # ---- v1.25：指定了模板就**按模板渲染**，不再自由撰写 ----
            # 这是截图 2 的正面修法。过去只能自由撰写，于是 HR 问「能用我的模板吗」
            # 时助手只能答"我读不到模板"——它说的是实话，因为压根没这条路。
            # 现在：传了 template 就走真实模板（变量替换、条件块都走同一套 render），
            # 渲染结果里没填的变量会变成【待填：xxx】，前端能直接指出缺什么。
            tpl = None
            _tkey = str(args.get("template") or "").strip()
            if _tkey:
                tpl = _find_template(conn, _tkey)
                if not tpl:
                    names = [x["name"] for x in db.list_mail_templates(conn)]
                    return _err(
                        f"没有找到叫「{_tkey}」的邮件模板",
                        hint=("现有模板：" + "、".join(names)) if names
                        else "系统里目前一个模板都没有，只能由我自由撰写（不传 template 即可）")

            if tpl is not None:
                # 模板渲染上下文：候选人字段 + 岗位 + 运行时变量（面试时间/地点等）。
                # ⚠️ 必须在渲染**之前**构造——原来这行在自由撰写分支里，
                # 我加模板分支时挪丢了它，于是模板路径直接 NameError: ctxd。
                # 教训：新增分支改动了公共前置变量时，要检查另一条分支是否还在用。
                ctxd = _mt.build_ctx(cand, job_title, ctx.operator, rt)
                _r_sub = _mt.render(tpl.get("subject") or "", ctxd)
                _r_body = _mt.render(tpl.get("body") or "", ctxd)
                subj = (_r_sub.get("text") or "").strip()
                body = (_r_body.get("text") or "").strip()
                _miss = _r_body.get("missing") or []
                body_html = body if _mt.looks_like_html(body) else _mt.to_html(body)
                return _ok({
                    "candidate_id": cid, "name": cand.get("name"),
                    "to": to_addr, "subject": subj, "body": body, "body_html": body_html,
                    "job": job_title,
                    "template": tpl["name"],
                    "missing_runtime": _miss,
                    "note": ("**这是草稿，没有发送。**正文按系统里的模板「%s」渲染，"
                             "变量已替换。" % tpl["name"])
                            + (f" 还缺：{'、'.join(_miss)}（补上后我重渲染一版）。" if _miss else "")
                            + ("" if to_addr else " ⚠️ 库里没有这个人的邮箱，发送前请先补联系方式。"),
                })

            m = draft_mail(cand, job_title, args.get("purpose") or "",
                           args.get("tone") or "", rt)
            if m is None:
                return _err("模型不可用，没能起草这封邮件。"
                            "可以改用「邮件」页里的模板草稿（不依赖模型）。",
                            hint="模板草稿同样能生成可编辑的正文，路径：邮件 → 新建草稿")
            subj = (m.get("subject") or "").strip()
            body = (m.get("body") or "").strip()
            body_html = (body if _mt.looks_like_html(body) else _mt.to_html(body))
            _miss = [k for k, v in rt.items() if not v]
            return _ok({
                "candidate_id": cid, "name": cand.get("name"),
                "to": to_addr, "subject": subj, "body": body, "body_html": body_html,
                "job": job_title,
                "missing_runtime": _miss,
                "note": ("**这是草稿，没有发送。**请在对话里确认内容，或点「在邮件编辑器中打开」"
                         "由你亲自点发送。"
                         + (f" 还缺：{'、'.join(_miss)}（补上后我重写一版）。" if _miss else "")
                         + ("" if to_addr else " ⚠️ 库里没有这个人��邮箱——发送前请先补联系方式。")
                         if to_addr else
                         " ⚠️ **库里没有这个人的邮箱**，没法直接发。"
                         "可以先把简历里的邮箱补进档案，或改成你手动转发。"),
                "disclaimer": "智能体只起草，不发送；对外动作必须由 HR 亲自执行。",
            })

        if name == "compare_candidates":
            ids, _errs = _resolve_candidate_list(conn, args)
            if _errs:
                return _candidate_list_error(_errs)
            ids = ids[:8]
            if not ids:
                return _err("请提供至少一位候选人（candidate_ids/ids，id 或姓名都可以）")
            rows = []
            for cid in ids:
                c = db.get_candidate(conn, cid)
                if not c:
                    continue
                app = db.latest_application(conn, cid)
                rows.append({
                    "candidate_id": cid, "name": c.get("name"),
                    "education": c.get("edu_level"), "years": c.get("years_exp"),
                    "school": c.get("school"), "tier": (app or {}).get("tier_final")
                        or (app or {}).get("tier_suggested"),
                    "score": (app or {}).get("score"),
                    "hit": (app or {}).get("hits") or [], "miss": (app or {}).get("miss") or [],
                    "skills_count": len(db.candidate_skill_names(conn, cid)),
                })
            if not rows:
                return _err("给定的候选人都不存在")
            # 差异点
            dims = ["education", "years", "tier", "score"]
            diff = {d: {str(r["candidate_id"]): r.get(d) for r in rows} for d in dims}
            return _ok({"count": len(rows), "rows": rows, "dimension_map": diff,
                        "method": "纯规则对比"})

        if name == "draft_interview_questions":
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            d = db.candidate_detail(conn, cid)
            if not d:
                return _err(f"未找到候选人 #{cid}")
            # v1.6：面试提纲锚定候选人「对应岗位」，否则会给软件工程师出材料类面试题
            jd, job_meta = db.resolve_candidate_job(conn, d)
            if not jd:
                return _err("该候选人尚无对应岗位，无法生成面试提纲（提纲按岗位 JD 定制，"
                            "没有岗位就只能出通用题）。",
                            hint="请先归岗或采纳建议岗位，再生成提纲。")
            r = draft_interview(d, jd, args.get("focus", ""))
            if r is None:
                return _err("模型不可用，未能生成面试提纲")
            r["job"] = job_meta
            return _ok(r)

        # ---------------- 写（提案）----------------
        if name == "ingest_resumes":
            # 导入是**真的读文件**，不是提案：它本身没有"改档案"的歧义，
            # 且 HR 明确要求 agent 能主动收简历。归档/改档仍然走提案。
            #
            # ⚠️ v1.25 修：原来是 `from . import ingest` —— 在 app/agent/tools.py
            # 里 `.` 指的是 **app.agent**，而 ingest 在 **app** 下，于是
            # ImportError: cannot import name 'ingest' from 'app.agent'。
            # 因为这个导入写在**函数体内**（延迟导入），模块加载不报错，
            # 于是这个工具在清单里"一直都在"、却**从来没被真正调用过一次**。
            # 教训：延迟导入的路径错误不会在启动时暴露 —— 新工具必须真跑一遍。
            from .. import ingest as _ing
            import os as _os
            from .. import mailbox as _mb
            src = str(args.get("source") or "auto").strip().lower()
            if src not in ("auto", "mailbox", "folder"):
                return _err(f"source 只能是 auto / mailbox / folder（收到的是 {src}）")
            _mbcfg = _mb.load_config()
            if src == "auto":
                # 与界面「收邮件」同一口径：配置为 imap/eml 就收邮箱，
                # 关闭或未配置邮箱时回落到配置好的本地文件夹。
                src = "mailbox" if str(_mbcfg.get("mode") or "off") in ("imap", "eml") \
                    else "folder"
            _conn_jd = _jd_tiers()
            folder = ""

            def _on_prog(ev: dict) -> None:
                if progress is not None:
                    try:
                        progress(ev)
                    except Exception:                       # noqa: BLE001
                        pass

            if src == "folder":
                folder = (args.get("folder") or "").strip()
                # 没给路径就用**系统配置里的「导入文件夹」**——
                # 界面上「导入简历」就是这么做的（server 端同口径）。
                # 原来这里直接报错要求 HR 手打路径，而路径本来就配好了、
                # 界面上也有，让 HR 再抄一遍纯属多余。
                if not folder:
                    folder = _mbcfg.get("folder_dir") or _os.path.join(_data_dir(), "resumes")
                else:
                    # 给了路径也要**收口在允许的来源目录内**（与 /api/ingest 同一条规则）：
                    # 这里的 folder 来自模型参数，不校验就是一条任意目录读取路径。
                    try:
                        folder = _ing.resolve_source_dir(folder, _mbcfg)
                    except ValueError as exc:
                        return _err(str(exc))
                if not _os.path.isdir(folder):
                    try:
                        _os.makedirs(folder, exist_ok=True)
                    except OSError as exc:
                        return _err(f"导入目录不存在也建不出来：{folder}（{exc}）")
                rep = _ing.ingest_dir(folder, _conn_jd[0], _conn_jd[1], ctx.db_path,
                                      cfg=_mbcfg, job_id=None, use_llm=False,
                                      on_progress=_on_prog)
            else:
                try:
                    _limit = int(args.get("limit") or 0)
                except (TypeError, ValueError):
                    _limit = 0
                rep = _ing.sync_mailbox(_conn_jd[0], _conn_jd[1], ctx.db_path,
                                        job_id=None, use_llm=False, cfg=_mbcfg,
                                        limit=max(0, _limit),
                                        on_progress=_on_prog)
                ic = _mbcfg.get("imap") or {}
                folder = (f"邮箱 {ic.get('user') or '（未配置账号）'} @ "
                          f"{ic.get('host') or '（未配置服务器）'} / "
                          f"{ic.get('folder') or 'INBOX'}"
                          if str(_mbcfg.get("mode")) == "imap"
                          else f"演练目录 {_mbcfg.get('eml_dir') or ''}")
            diag = None
            _empty = (src == "mailbox" and int(rep.get("mails") or 0) == 0) or \
                     (src == "folder" and int(rep.get("scanned") or 0) == 0)
            if args.get("diagnose_if_empty", True) and (_empty or rep.get("error")):
                try:
                    diag = _import_diagnostics(
                        conn, ctx, {"folder": folder if src == "folder" else ""})
                except Exception:                            # noqa: BLE001
                    diag = None
            return _ok(_ingest_payload(src, rep, folder=folder, diagnosis=diag))

        if name == "assign_job":
            cid, cerr = _resolve_cid(conn, args.get("candidate_id"))
            if cerr:
                return _err(cerr["error"], cerr.get("hint"))
            jobs = db.list_jobs(conn, include_inactive=False)
            # v6.6.11：模型常把岗位写成 job_id / job_title；只认 `job` 时会被判
            # 「没有匹配『』的在招岗位」，随后模型就退回"我将提交提案"的空转。
            kw = str(args.get("job") or args.get("job_id")
                     or args.get("job_title") or "").strip()
            j = next((x for x in jobs if str(x["id"]) == kw), None)
            if not j:
                cands = [x for x in jobs if kw and (kw in (x.get("title") or "")
                                                     or kw in (x.get("department_name") or ""))]
                if len(cands) == 1:
                    j = cands[0]
                elif len(cands) > 1:
                    return _err(f"有 {len(cands)} 个岗位匹配「{kw}」",
                                hint="请给岗位 id 或更完整的岗位名：" +
                                     "、".join(f"#{x['id']} {x.get('title')}"
                                              for x in cands[:6]))
                else:
                    return _err(f"没有匹配「{kw}」的在招岗位",
                                hint="先用 list_jobs 看有哪些岗位，或 create_job 新建")
            d = db.candidate_detail(conn, cid) or {}
            apps = d.get("applications") or []
            if args.get("application_id"):
                aid = int(args["application_id"])
            else:
                _a0 = next((a for a in apps if a.get("job_id") is None),
                           apps[0] if apps else None)
                if not _a0:
                    return _err("这个人还没有投递记录，无法归岗")
                aid = _a0["id"]
            cur_job = next((a.get("job_title") or "待指定"
                            for a in apps if a.get("id") == aid), "待指定")
            return _propose(conn, ctx, "assign_job",
                            {"application_id": aid, "job_id": j["id"]},
                            f"把 {(d.get('name') or '#'+str(cid))} 的投递 #{aid} "
                            f"从「{cur_job}」归到「{j.get('title')}」")

        if name == "unassign_job":
            # 先收 application_ids（最准确），再按候选人展开；多条投递无法唯一
            # 确定时拒绝，不替 HR 挑一条。
            app_ids: set[int] = set()
            errors: list[dict] = []
            for raw in (args.get("application_ids") or []):
                try:
                    app_ids.add(int(raw))
                except (TypeError, ValueError):
                    errors.append({"input": raw, "error": "投递编号必须是数字"})
            cids, cerrs = _resolve_candidate_list(conn, args)
            errors.extend(cerrs or [])
            job_id = None
            job_kw = str(args.get("job") or "").strip()
            if job_kw:
                job_id, jerr = _resolve_job_id(conn, job_kw)
                if jerr:
                    return _err(jerr, hint="岗位名以 list_jobs 的返回为准")
            for cid in cids:
                rows = conn.execute(
                    "SELECT id, job_id FROM applications WHERE candidate_id = ? "
                    "AND job_id IS NOT NULL ORDER BY id", (cid,)).fetchall()
                if job_id is not None:
                    rows = [r for r in rows if int(r["job_id"]) == int(job_id)]
                if len(rows) == 1:
                    app_ids.add(int(rows[0]["id"]))
                elif len(rows) > 1:
                    errors.append({"input": cid,
                                   "error": f"该候选人有 {len(rows)} 条已归岗投递，"
                                            "请指定 application_ids 或岗位"})
                else:
                    errors.append({"input": cid, "error": "没有匹配的已归岗投递"})
            # 校验显式 application_ids 确实存在且当前已归岗
            if app_ids:
                q = ",".join("?" * len(app_ids))
                found = {int(r["id"]): r for r in conn.execute(
                    f"SELECT id, job_id FROM applications WHERE id IN ({q})",
                    tuple(app_ids)).fetchall()}
                for aid in list(app_ids):
                    r = found.get(aid)
                    if not r:
                        errors.append({"input": aid, "error": "投递不存在"})
                        app_ids.discard(aid)
                    elif not r["job_id"]:
                        errors.append({"input": aid, "error": "该投递本来就没有归岗"})
                        app_ids.discard(aid)
            if not app_ids:
                return _err("没有可取消归岗的投递",
                            hint="请提供 application_ids，或 candidate_ids + 可选 job；"
                                 "多个投递时需指明是哪一条。",
                            details=errors[:10])
            return _propose(conn, ctx, "unassign_job",
                            {"application_ids": sorted(app_ids)},
                            f"取消归岗：{len(app_ids)} 条投递（恢复未归岗）",
                            risk="中")

        if name == "suggest_job":
            cid, cerr = _resolve_cid(conn, args.get("candidate_id"))
            if cerr:
                return _err(cerr["error"], cerr.get("hint"))
            # 建议岗位会写 suggested_job_id（影响档案页展示），是写操作 → 走提案。
            # 之前这里直接调 suggest_job_for_application 落库、却留在 WRITE_TOOLS 里，
            # 于是 apply_proposal 那条分支永远不触发、写操作绕过了 HR 确认。
            # 改成提案：HR 点头后由 apply_proposal 真正计算并落库。
            return _propose(conn, ctx, "suggest_job", {"candidate_id": cid},
                            f"为 #{cid} 的待指定投递判断一条建议岗位（模型判断，约 6-8 秒）",
                            risk="低")

        if name == "mark_review":
            cid, cerr = _resolve_cid(conn, args.get("candidate_id"))
            if cerr:
                return _err(cerr["error"], cerr.get("hint"))
            d = db.candidate_detail(conn, cid) or {}
            apps = d.get("applications") or []
            if not apps:
                return _err("这个人还没有投递记录")
            aid = apps[0]["id"]
            cur = apps[0].get("status")
            undo = bool(args.get("undo"))
            if (cur == "已确认") == (not undo):
                return _ok({"candidate_id": cid, "unchanged": True,
                            "note": "已经是你要的状态了，无需改动"})
            return _propose(conn, ctx, "mark_review",
                            {"candidate_id": cid, "undo": undo},
                            ("撤销" if undo else "标记") + f" {d.get('name') or '#'+str(cid)} "
                            + ("的复核" if undo else "「信息已核对完毕」"))

        if name == "set_archive":
            cid, cerr = _resolve_cid(conn, args.get("candidate_id"))
            if cerr:
                return _err(cerr["error"], cerr.get("hint"))
            d = db.get_candidate(conn, cid) or {}
            archived = bool(args.get("archived"))
            left = ((d.get("archive") or {}).get("days_left"))
            return _propose(conn, ctx, "set_archive",
                            {"candidate_id": cid, "archived": archived},
                            ("归档" if archived else "取消归档") + f" {d.get('name') or '#'+str(cid)}"
                            + (f"（归档已满 {left} 天，**执行后会被彻底删除**，原件移入回收目录）"
                               if archived and left == 0 else ""))

        if name == "archive_batch":
            ids, _errs = _resolve_candidate_list(conn, args)
            if _errs:
                return _candidate_list_error(_errs)
            ids = ids[:200]
            if not ids:
                return _err("请提供至少一位候选人（candidate_ids/ids，id 或姓名都可以）",
                            hint="先用 search_candidates 找到要处理的人")
            archived = bool(args.get("archived"))
            names = []
            due = 0
            for _i in ids:
                _c = db.get_candidate(conn, _i) or {}
                names.append(_c.get("name") or f"#{_i}")
                if archived and ((_c.get("archive") or {}).get("days_left")) == 0:
                    due += 1
            return _propose(conn, ctx, "archive_batch",
                            {"ids": ids, "archived": archived},
                            f"{'归档' if archived else '取消归档'} {len(ids)} 人："
                            + "、".join(names[:8]) + ("…" if len(names) > 8 else "")
                            + (f"；其中 **{due} 人归档已满 30 天，执行后会被彻底删除**"
                               if due else ""))

        if name == "split_candidate":
            cid, cerr = _resolve_cid(conn, args.get("candidate_id"))
            if cerr:
                return _err(cerr["error"], cerr.get("hint"))
            c = db.get_candidate(conn, cid) or {}
            _cn = c.get("name") or cid
            _into = c.get("merged_into")
            if not _into:
                return _err(f"{_cn} 不是被合并进来的档案，无需拆分")
            return _propose(conn, ctx, "split_candidate", {"candidate_id": cid},
                            f"撤销合并：把 {_cn} 从 #{_into} 拆回独立档（投递与附件会搬回本档）")

        if name == "create_job":
            title = (args.get("title") or "").strip()
            if not title:
                return _err("岗位名不能为空")
            if any((j.get("title") or "") == title for j in db.list_jobs(conn, include_inactive=True)):
                return _err(f"已经有叫「{title}」的岗位了", hint="要改它的 JD 请用 update_job_jd")
            jd = _jd_from_args(args)
            return _propose(conn, ctx, "create_job", {"title": title, "jd": jd},
                            f"新建岗位「{title}」"
                            + (f"，必需技能 {'、'.join(jd['must']['skills_required'])}"
                               if jd["must"].get("skills_required") else "")
                            + (f"，学历门槛 {jd['must']['education_min']}"
                               if jd["must"].get("education_min") else ""),
                            risk="中")

        if name == "update_job_jd":
            jid = int(args["job_id"])
            job = db.get_job(conn, jid)
            if not job:
                return _err(f"未找到岗位 #{jid}", hint="用 list_jobs 看现有岗位")
            jd = dict(job.get("jd_json") or {})
            _merge_jd_args(jd, args)
            return _propose(conn, ctx, "update_job_jd", {"job_id": jid, "jd": jd},
                            f"改岗位「{job.get('title')}」的 JD：必需技能 "
                            f"{'、'.join(jd.get('must', {}).get('skills_required') or []) or '（未改）'}"
                            f"，学历门槛 {jd.get('must', {}).get('education_min') or '（未改）'}"
                            "。已有投递的档位不会自动变，要不要重算请另行确认。",
                            risk="中")

        if name == "regrade_job":
            jid = int(args["job_id"])
            job = db.get_job(conn, jid)
            if not job:
                return _err(f"未找到岗位 #{jid}", hint="用 list_jobs 看现有岗位")
            apply_ = bool(args.get("apply"))
            from .. import regrade as _rg
            if apply_:
                # 落库也必须等 HR 点头：重算会改一批人的系统建议档位。
                return _propose(conn, ctx, "regrade_job",
                                {"job_id": jid, "apply": True},
                                f"按当前 JD 重算岗位「{job.get('title')}」下**所有**投递的"
                                f"建议档位（HR 已确认的档位不会被覆盖）",
                                risk="中")
            rep = _rg.regrade_job(conn, jid, job.get("jd_json") or {},
                                 _jd_tiers()[1], apply=False,
                                 operator=ctx.operator, role=ctx.role)
            return _ok({"job": job.get("title"), "applied": False,
                        "changed": rep.get("changed"), "kept": rep.get("kept"),
                        "items": (rep.get("items") or [])[:20],
                        "note": ("**这是预演，没有改任何档位**。"
                                 "确认这些差异没问题后，再调一次 apply=true 才会生成待确认提案。")})

        if name == "export_resumes":
            what = (args.get("what") or "resumes").strip()
            ids, _errs = _resolve_candidate_list(conn, args)
            if _errs:
                return _candidate_list_error(_errs)
            ids = ids[:500]
            if what == "csv":
                return _ok({"what": "csv", "count": len(ids) or None,
                            "note": "人才清单 CSV 请在人才库页点「导出 CSV」——"
                                    "导出在浏览器本地生成，不需要我代劳"})
            return _ok({"what": "resumes", "candidate_ids": ids,
                        "note": f"简历原件打包 {len(ids) or '全部'} 份，"
                                f"请在「人才库」勾选后点「批量下载选中」"})

        if name == "export_resume_bundle":
            filters: dict = {}
            ids_arg, _errs = _resolve_candidate_list(conn, args)
            if _errs:
                return _candidate_list_error(_errs)
            ids_arg = ids_arg[:500]
            if ids_arg:
                filters["candidate_ids"] = ids_arg
            _rb_tier = str(args.get("tier") or "").strip().upper().replace("档", "").strip()
            if _rb_tier:
                if _rb_tier not in tiers_mod.all_tiers():
                    return _err(f"档位「{_rb_tier}」不存在", hint=f"可用：{tiers_mod.enum_str()}")
                filters["tier"] = _rb_tier
            stage = str(args.get("stage") or "").strip()
            if stage:
                filters["stage"] = stage
            job = str(args.get("job") or "").strip()
            if job:
                _jid, _jerr = _resolve_job_id(conn, job)
                if _jerr:
                    return _err(_jerr)
                filters["job_id"] = _jid
            for _k in ("education", "univ", "keyword", "gender",
                       "school", "major", "strong", "outcome",
                       "interview_unit", "cet", "overseas", "bachelor"):
                _v = str(args.get(_k) or (args.get("kw") if _k == "keyword" else "") or "").strip()
                if _v:
                    filters[_k] = _v
            df = _resolve_date_arg(args.get("date_from"))
            dt = _resolve_date_arg(args.get("date_to"))
            if df:
                filters["date_from"] = df
            if dt:
                filters["date_to"] = dt
            pairs = export_mod.build_resume_bundle(conn, **filters)
            if not pairs:
                return _ok({"count": 0,
                            "note": "该筛选条件下没有可打包的简历原件"
                                    "（可能未上传原件或已归档）。"})
            qs = []
            if _rb_tier:
                qs.append("tier=" + urllib.parse.quote(_rb_tier))
            if filters.get("job_id"):
                qs.append("job_id=" + str(filters["job_id"]))
            if stage:
                qs.append("stage=" + urllib.parse.quote(stage))
            for _k in ("education", "univ", "keyword", "gender",
                       "school", "major", "strong", "outcome",
                       "interview_unit", "cet", "overseas", "bachelor"):
                if filters.get(_k):
                    qs.append(_k + "=" + urllib.parse.quote(str(filters[_k])))
            if df:
                qs.append("date_from=" + urllib.parse.quote(df))
            if dt:
                qs.append("date_to=" + urllib.parse.quote(dt))
            if ids_arg:
                qs.append("candidate_ids=" + ",".join(str(x) for x in ids_arg))
            url = "/api/export/resume-bundle?" + "&".join(qs)
            label = "简历附件" + (f"（{df or '最早'}至{dt or '最新'}）" if df or dt else "")
            return _ok({"count": len(pairs), "scope": label,
                        "download_url": url,
                        "markdown": f"[下载{label}（{len(pairs)} 份）]({url})",
                        "note": "把 download_url / markdown 原样给 HR；"
                                "包内是每人最新一份简历原件，已按岗位-学历-学校-专业-姓名命名。"})

        if name == "export_roster":
            stage = str(args.get("stage") or "").strip()
            if stage and stage not in STAGES:
                return _err(f"阶段「{stage}」不存在", hint="可用：" + "/".join(STAGES))
            _tier_raw = str(args.get("tier") or "").strip().upper().replace("档", "").strip()
            if _tier_raw and _tier_raw not in tiers_mod.all_tiers():
                return _err(f"档位「{_tier_raw}」不存在", hint=f"可用：{tiers_mod.enum_str()}")
            # 防呆：模型有时漏传 tier 却在 scope 里只写「A档名单」，不能把全库 1400 人贴上 A 档标签导出。
            # 只认**完整匹配**的纯正向档位范围；「非A档」「A档以外」「A-D档」「B档以下」等
            # 负向/范围表述绝不能猜成单档，否则会导出相反的结果。
            if not _tier_raw:
                _sc_txt = str(args.get("scope") or "").strip()
                _tm = re.fullmatch(
                    r"(?:只?导(?:出)?|仅导(?:出)?)?\s*([A-Da-d])\s*档"
                    r"\s*(?:候选人|人员)?\s*(?:名单|清单)?",
                    _sc_txt)
                if _tm and _tm.group(1).upper() in tiers_mod.all_tiers():
                    _tier_raw = _tm.group(1).upper()
            _exp_cids, _cid_errs = _resolve_candidate_list(conn, args)
            if _cid_errs:
                return _candidate_list_error(_cid_errs)
            _exp_cids = _exp_cids[:500] or None
            interview_date = _resolve_date_arg(args.get("interview_date"))
            if interview_date and stage != "待面试":
                return _err("interview_date 只在 stage=待面试 时使用",
                            hint="要按面试日期导出，请同时传 stage=待面试")
            job = str(args.get("job") or "").strip()
            job_id = None
            job_title = ""
            if job:
                job_id, jerr = _resolve_job_id(conn, job)
                if jerr:
                    return _err(jerr, hint="岗位名以 list_jobs 的返回为准")
                _j = db.get_job(conn, job_id) if job_id else None
                job_title = (_j or {}).get("title") or job
            kw = str(args.get("keyword") or args.get("kw") or "").strip()
            edu = str(args.get("education") or "").strip()
            univ = str(args.get("univ") or "").strip()
            _school = _school_terms(args.get("school"))
            _major = str(args.get("major") or "").strip()
            _strong = _school_terms(args.get("strong"))
            _cet = str(args.get("cet") or "").strip()
            _overseas = str(args.get("overseas") or "").strip()
            _bachelor = str(args.get("bachelor") or "").strip()
            _interview_unit = str(args.get("interview_unit") or "").strip()
            _outcome = str(args.get("outcome") or "").strip()
            # 性别是普通筛选条件（业务方 2026-11-25）。以前这里没有参数，
            # 助手只能拿"男"去匹配关键词，筛不准还要附一段限制说明——不再这么干。
            gender = str(args.get("gender") or "").strip()
            if gender and gender not in ("男", "女", "未标注"):
                return _err("性别只能填：男 / 女 / 未标注")
            df = _resolve_date_arg(args.get("date_from"))
            dt = _resolve_date_arg(args.get("date_to"))
            filters: dict = {}
            if _tier_raw:
                filters["tier"] = _tier_raw
            if stage:
                filters["stage"] = stage
            if interview_date:
                filters["interview_date"] = interview_date
            if job_id:
                filters["job_id"] = job_id
            if kw:
                filters["keyword"] = kw
            if edu:
                filters["education"] = edu
            if univ:
                filters["univ"] = univ
            if _school:
                filters["school"] = _school
            if _major:
                filters["major"] = _major
            if _strong:
                filters["strong"] = _strong
            if _cet:
                filters["cet"] = _cet
            if _overseas:
                filters["overseas"] = _overseas
            if _bachelor:
                filters["bachelor"] = _bachelor
            if _interview_unit:
                filters["interview_unit"] = _interview_unit
            if _outcome:
                filters["outcome"] = _outcome
            if gender:
                filters["gender"] = gender
            if df:
                filters["date_from"] = df
            if dt:
                filters["date_to"] = dt
            headers, rows, tcols, n = export_mod.build_roster(
                conn, operator=ctx.operator, role=ctx.role,
                include_archived=True, candidate_ids=_exp_cids, **filters)
            parts = []
            if _tier_raw:
                parts.append(f"{_tier_raw}档")
            if stage:
                parts.append(stage)
            if job_title:
                parts.append(job_title)
            if edu:
                parts.append(edu)
            if univ:
                parts.append(univ + "院校")
            if _school:
                parts.append(_school)
            if _major:
                parts.append(_major)
            if _strong:
                parts.append("特定院校")
            if _cet:
                parts.append(_cet)
            if _overseas:
                parts.append("海外" if _overseas == "1" else "非海外")
            if _bachelor:
                parts.append("第一学历" + _bachelor)
            if _interview_unit:
                parts.append(_interview_unit)
            if _outcome:
                parts.append(_outcome)
            if gender:
                parts.append(gender)
            if kw:
                parts.append(kw)
            if df or dt:
                parts.append(f"{df or '最早'}至{dt or '最新'}投递")
            if interview_date:
                parts.append(f"{interview_date}面试")
            label = "、".join(parts) or "全部候选人"
            scope = str(args.get("scope") or "").strip()
            if scope:
                label = scope
            if not n:
                return _ok({"count": 0, "scope": label,
                            "note": "没有符合条件的候选人，未生成文件。"
                                    "请放宽岗位/阶段/日期条件后再试。"})
            qs = []
            if _tier_raw:
                qs.append("tier=" + urllib.parse.quote(_tier_raw))
            if _exp_cids:
                qs.append("candidate_ids=" + ",".join(str(x) for x in _exp_cids))
            if stage:
                qs.append("stage=" + urllib.parse.quote(stage))
            if interview_date:
                qs.append("interview_date=" + urllib.parse.quote(interview_date))
            if job_id:
                qs.append("job_id=" + str(job_id))
            if kw:
                qs.append("kw=" + urllib.parse.quote(kw))
            if edu:
                qs.append("education=" + urllib.parse.quote(edu))
            if univ:
                qs.append("univ=" + urllib.parse.quote(univ))
            for _k, _v in (("school", _school), ("major", _major),
                           ("strong", _strong), ("cet", _cet),
                           ("overseas", _overseas), ("bachelor", _bachelor),
                           ("interview_unit", _interview_unit),
                           ("outcome", _outcome)):
                if _v:
                    qs.append(_k + "=" + urllib.parse.quote(str(_v)))
            if gender:
                qs.append("gender=" + urllib.parse.quote(gender))
            if df:
                qs.append("date_from=" + urllib.parse.quote(df))
            if dt:
                qs.append("date_to=" + urllib.parse.quote(dt))
            qs.append("scope=" + urllib.parse.quote(label + "名单"))
            url = "/api/export/roster?" + "&".join(qs)
            return _ok({"count": n, "scope": label,
                        "download_url": url,
                        "preview": export_mod.preview_payload(
                            headers, rows, total=n, title=label + "名单"),
                        "markdown": f"[下载{label}名单]({url})",
                        "note": ("名单已生成下载链接；请把 download_url / markdown 原样给 HR。"
                                 "登录模式下如链接需要登录，请从人才库「导出名单」按钮下载。")})

        if name == "interview_calendar":
            df = _resolve_date_arg(args.get("date_from")) or date.today().isoformat()
            dt = _resolve_date_arg(args.get("date_to")) or (
                date.today() + timedelta(days=13)).isoformat()
            if dt < df:
                return _err("结束日期不能早于开始日期")
            items = db.list_interview_events(conn, df, dt)
            return _ok({"from": df, "to": dt, "count": len(items),
                        "items": items[:100],
                        "note": "只读日程；改期请用 set_interview_info 生成待确认提案。"})

        if name == "export_interview_schedule":
            stage = str(args.get("stage") or "待面试").strip()
            if stage not in STAGES:
                return _err(f"阶段「{stage}」不存在", hint="可用：" + "/".join(STAGES))
            df = _resolve_date_arg(args.get("date_from"))
            dt = _resolve_date_arg(args.get("date_to"))
            _is_job = str(args.get("job") or "").strip()
            _is_jid = None
            if _is_job:
                _is_jid, _jerr = _resolve_job_id(conn, _is_job)
                if _jerr:
                    return _err(_jerr)
            _is_unit = str(args.get("interview_unit") or "").strip()
            _h, _r, _t, n = export_mod.build_interview_schedule(
                conn, stage=stage, date_from=df, date_to=dt,
                job_id=_is_jid, interview_unit=_is_unit or None,
                operator=ctx.operator, role=ctx.role)
            _lbl_bits = [x for x in (_is_unit, _is_job, (f"{df or '最早'}至{dt or '最新'}" if df or dt else "")) if x]
            label = "面试日程" + (f"（{'·'.join(_lbl_bits)}）" if _lbl_bits else "")
            if not n:
                return _ok({"count": 0, "scope": label,
                            "note": "该条件下没有面试安排，未生成文件。"
                                    "请确认日期/单位/岗位，或先看该阶段的待面试名单。"})
            qs = ["stage=" + urllib.parse.quote(stage)]
            if df:
                qs.append("date_from=" + urllib.parse.quote(df))
            if dt:
                qs.append("date_to=" + urllib.parse.quote(dt))
            if _is_jid:
                qs.append("job_id=" + str(_is_jid))
            if _is_unit:
                qs.append("interview_unit=" + urllib.parse.quote(_is_unit))
            url = "/api/export/interview-schedule?" + "&".join(qs)
            return _ok({"count": n, "scope": label,
                        "download_url": url,
                        "preview": export_mod.preview_payload(
                            _h, _r, total=n, title=label),
                        "markdown": f"[下载{label} Excel]({url})",
                        "note": "把 download_url / markdown 原样给 HR；"
                                "下载后可直接筛选、打印或发群。"})

        if name == "export_interview_ics":
            stage = str(args.get("stage") or "待面试").strip()
            if stage not in STAGES:
                return _err(f"阶段「{stage}」不存在", hint="可用：" + "/".join(STAGES))
            df = _resolve_date_arg(args.get("date_from"))
            dt = _resolve_date_arg(args.get("date_to"))
            qs = ["stage=" + urllib.parse.quote(stage)]
            if df:
                qs.append("date_from=" + urllib.parse.quote(df))
            if dt:
                qs.append("date_to=" + urllib.parse.quote(dt))
            url = "/api/export/interview-ics?" + "&".join(qs)
            label = "面试日程" + (f"（{df or '最早'}至{dt or '最新'}）" if df or dt else "")
            return _ok({"download_url": url,
                        "markdown": f"[下载{label}]({url})",
                        "note": "把 download_url / markdown 原样给 HR；"
                                "下载后用 Outlook/企业日历导入即可。"})

        if name == "bulk_initial_pass":
            ids, _errs = _resolve_candidate_list(conn, args)
            if _errs:
                return _candidate_list_error(_errs)
            if not ids:
                return _err("请提供至少一位候选人（candidate_ids/ids，id 或姓名都可以）",
                            hint='例如 {"candidate_ids": [977, 16]} 或 '
                                 '{"candidate_ids": ["白梦田"]}')
            return _propose(conn, ctx, "bulk_initial_pass",
                            {"candidate_ids": ids},
                            f"批量初筛通过：{len(ids)} 人（有建议岗位的会先采纳）",
                            risk="中")

        if name == "bulk_assign_job":
            ids, _errs = _resolve_candidate_list(conn, args)
            if _errs:
                return _candidate_list_error(_errs)
            if not ids:
                return _err("请提供至少一位候选人（candidate_ids/ids，id 或姓名都可以）",
                            hint='例如 {"candidate_ids": [977, 16]} 或 '
                                 '{"candidate_ids": ["白梦田"]}')
            jobs = db.list_jobs(conn, include_inactive=False)
            # v6.6.11：同 assign_job，兼容 job_id / job_title 写法
            kw = str(args.get("job") or args.get("job_id")
                     or args.get("job_title") or "").strip()
            j = next((x for x in jobs if str(x["id"]) == kw), None)
            if not j:
                cands = [x for x in jobs if kw and (kw in (x.get("title") or "")
                                                     or kw in (x.get("department_name") or ""))]
                if len(cands) == 1:
                    j = cands[0]
                elif len(cands) > 1:
                    return _err(f"有 {len(cands)} 个岗位匹配「{kw}」",
                                hint="请给岗位 id 或更完整的岗位名：" +
                                     "、".join(f"#{x['id']} {x.get('title')}"
                                              for x in cands[:6]))
                else:
                    return _err(f"没有匹配「{kw}」的在招岗位",
                                hint="先用 list_jobs 看有哪些岗位")
            return _propose(conn, ctx, "bulk_assign_job",
                            {"candidate_ids": ids, "job_id": int(j["id"])},
                            f"批量归岗：{len(ids)} 人 → 「{j.get('title')}」",
                            risk="中")

        if name == "set_sign_status":
            app, _aerr = _resolve_application(conn, args)
            if _aerr:
                return _err(_aerr["error"], _aerr.get("hint"))
            aid = int(app["id"])
            status = str(args.get("status") or "").strip()
            if status not in db.SIGN_STATUSES:
                return _err("签约情况只能是：" + "/".join(db.SIGN_STATUSES))
            payload = {"application_id": aid, "status": status}
            for k in ("hire_unit", "signed_at", "onboard_deadline"):
                v = str(args.get(k) or "").strip()
                if v and k in ("signed_at", "onboard_deadline"):
                    v = _resolve_date_arg(v)
                if v:
                    payload[k] = v
            return _propose(conn, ctx, "set_sign_status", payload,
                            f"登记签约情况：投递 #{aid} → {status}", risk="中")

        if name == "set_stage":
            # v1.25：支持用**候选人**指定目标，而不只是投递 id。
            #
            # 为什么必须加：HR 真实说法是「把 #1 推进至初面」——这个 `#1`
            # 可能是投递 id 也可能是候选人 id，模型无法分辨，于是只能反问
            # 「请告诉我是哪条投递」。**HR 已经把编号给出来了，再问一遍
            # 就是把活儿推回去**。现在两种都认：
            #   · 给了 application_id → 直接用（原有行为）
            #   · 只给了 candidate → 找他的投递；**恰好一条**才用，多条则要求
            #     HR 指明是哪条（替他挑一条＝替他做决定，绝对不做）
            aid = args.get("application_id")
            app = None
            if aid is not None:
                try:
                    app = db.get_application(conn, int(aid))
                except (TypeError, ValueError):
                    app = None
                if not app:
                    return _err(f"未找到投递 #{aid}")
            else:
                _cid_ref = (args.get("candidate_id") or args.get("candidate")
                            or args.get("name") or args.get("id"))
                cid, cerr = _resolve_cid(conn, _cid_ref)
                if cerr:
                    return _err(cerr["error"], cerr.get("hint"))
                rows = conn.execute(
                    "SELECT a.id, a.stage, COALESCE(j.title, '未定岗') AS job_title "
                    "FROM applications a LEFT JOIN jobs j ON j.id = a.job_id "
                    "WHERE a.candidate_id=? ORDER BY a.id",
                    (cid,)).fetchall()
                if not rows:
                    return _err("这位候选人还没有投递记录，无法推进阶段")
                if len(rows) > 1:
                    names = "、".join(
                        "#%s（%s·%s）" % (r["id"], r["job_title"] or "未定岗", r["stage"] or "未设置")
                        for r in rows
                    )
                    return _err(
                        f"这位候选人有 {len(rows)} 条投递（{names}），需要指明哪一条",
                        hint="请告诉我要推进的是哪条投递（例如「推进投递 #%s」）"
                             % rows[0]["id"])
                app = db.get_application(conn, rows[0]["id"])
                aid = app["id"]
            # 常见自然语言结论别名归一（只归一明确同义词，绝不猜测业务决定）
            _oc_raw = (args.get("outcome") or args.get("interview_outcome") or "").strip()
            _oc_alias = {
                "通过": "拟录用", "面试通过": "拟录用", "录用": "拟录用", "建议录用": "拟录用",
                "不通过": "不录用", "未通过": "不录用", "淘汰": "不录用", "拒绝": "不录用", "面试未通过": "不录用",
                "签约": "已签约", "拒绝offer": "拒签", "放弃offer": "拒签",
            }
            outcome = _oc_alias.get(_oc_raw.lower(), _oc_raw) or None
            stage = (args.get("stage") or "").strip()
            if not stage and outcome:
                stage = (app.get("stage") or "").strip()
            if stage not in STAGES:
                return _err(f"阶段取值非法：{stage}；只能是 {'/'.join(STAGES)}")
            # v1.29：结论标签。**在这一层就校验**（与 db.set_application_stage 同一口径）——
            # 让模型在"提案阶段"就知道打错了，而不是等 HR 点了确认才 500。
            # 同一阶段只改面试结论时，提案目标也要显示为「已面试」，确认后同口径落库。
            stage = stages_mod.auto_advance_stage(app.get("stage"), stage, outcome)
            if outcome and not stages_mod.outcome_allowed_from(app.get("stage"), stage, outcome):
                _ok_oc = stages_mod.outcomes_of(app.get("stage"))
                return _err(
                    f"「{app.get('stage')} → {stage}」这一步不能打结论「{outcome}」"
                    + (f"；可选 {'/'.join(_ok_oc)}" if _ok_oc else "；这一步没有结论标签"))
            cand = db.get_candidate(conn, app["candidate_id"]) or {}
            # 已在目标阶段**且结论也没变**才不必再提一遍
            # （否则卡片上会出现"初面 → 初面"，但"已发放offer + 已签约"是有效变更）
            if (app.get("stage") or "") == stage and (app.get("outcome") or None) == outcome:
                return _ok({"note": f"{cand.get('name') or '这位候选人'} 已经在「{stage}」阶段"
                                    + (f"（{outcome}）" if outcome else "")
                                    + "，不需要再推进。", "no_change": True})
            _args = {"application_id": int(aid), "stage": stage}
            if outcome:
                _args["outcome"] = outcome
            return _propose(conn, ctx, "set_stage", _args,
                            f"把 {cand.get('name') or '#' + str(app['candidate_id'])} 的投递 "
                            f"#{aid} 从「{app.get('stage')}」推进到「{stage}」"
                            + (f"，结论「{outcome}」" if outcome else "")
                            + (f"（理由：{args['reason']}）" if args.get("reason") else ""))

        if name == "set_tier":
            app, _aerr = _resolve_application(conn, args)
            if _aerr:
                return _err(_aerr["error"], _aerr.get("hint"))
            aid = int(app["id"])
            tier = (args.get("tier") or "").strip().upper()
            if tier not in tiers_mod.all_tiers():
                return _err(f"档位只能是 {tiers_mod.enum_str()}")
            cand = db.get_candidate(conn, app["candidate_id"]) or {}
            cur = app.get("tier_final") or app.get("tier_suggested")
            return _propose(conn, ctx, "set_tier",
                            {"application_id": aid, "tier": tier, "note": args.get("note") or ""},
                            f"把 {cand.get('name') or '#' + str(app['candidate_id'])} 的投递 "
                            f"#{aid} 档位从「{cur}」改为「{tier}」")

        if name == "add_tag":
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id") or args.get("candidate"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            c = db.get_candidate(conn, cid)
            if not c:
                return _err(f"未找到候选人 #{cid}")
            return _propose(conn, ctx, "add_tag",
                            {"candidate_id": cid, "tag": args["tag"],
                             "category": args.get("category") or "能力",
                             "evidence": args.get("evidence") or ""},
                            f"给 {c.get('name') or '#' + str(cid)} 添加标签「{args['tag']}」",
                            risk="低")

        if name == "merge_candidates":
            src, dst = int(args["source_id"]), int(args["target_id"])
            a, b = db.get_candidate(conn, src), db.get_candidate(conn, dst)
            if not a or not b:
                return _err("候选人不存在，无法生成合并提案")
            return _propose(conn, ctx, "merge_candidates",
                            {"source_id": src, "target_id": dst},
                            f"把「{a.get('name')}」(# {src}) 合并进「{b.get('name')}」(# {dst})"
                            f"（软合并，可撤销）", risk="高")

        if name == "add_note":
            app, _aerr = _resolve_application(conn, args)
            if _aerr:
                return _err(_aerr["error"], _aerr.get("hint"))
            aid = int(app["id"])
            return _propose(conn, ctx, "add_note",
                            {"application_id": aid, "note": args["note"]},
                            f"给投递 #{aid} 写入备注：{str(args['note'])[:60]}", risk="低")

        # ---- v5.1：系统管理类只读 ----
        if name == "list_users":
            if not auth.can(ctx.role, "manage_users"):
                return _err("当前角色无权查看账号列表")
            rows = db.list_users(conn)
            if args.get("include_inactive") is False:
                rows = [u for u in rows if u.get("active")]
            return _ok({"count": len(rows), "users": rows})

        if name == "list_departments":
            rows = db.list_departments(conn)
            return _ok({"count": len(rows), "departments": rows})

        if name == "list_recruit_plans":
            years = db.list_recruit_years(conn)
            label = str(args.get("year") or "").strip()
            year = None
            if label:
                year = next((y for y in years if str(y.get("label") or "") == label), None)
                if not year:
                    return _err(f"没有找到届别「{label}」",
                                hint="可用届别：" + "、".join(
                                    str(y.get("label") or "") for y in years))
            else:
                year = db.get_default_recruit_year(conn)
            if not year:
                return _ok({"years": years, "plans": [], "note": "系统里还没有招聘届别"})
            plans = db.list_recruit_plans(conn, int(year["id"]))
            return _ok({"year": year, "years": years, "count": len(plans),
                        "plans": plans})

        if name == "list_domain_packs":
            from ..pipeline import domains as _domains
            packs = _domains.list_packs()
            return _ok({"count": len(packs), "dir": _domains.pack_dir(),
                        "packs": packs})

        # ---- v5.1：系统管理类写操作（提案 + HR 确认） ----
        if name == "set_interview_info":
            aid = args.get("application_id")
            app = None
            if aid is not None:
                try:
                    app = db.get_application(conn, int(aid))
                except (TypeError, ValueError):
                    app = None
                if not app:
                    return _err(f"未找到投递 #{aid}")
            else:
                cid, cerr = _resolve_cid(conn, args.get("candidate_id"))
                if cerr:
                    return _err(cerr["error"], cerr.get("hint"))
                rows = conn.execute(
                    "SELECT id FROM applications WHERE candidate_id=? ORDER BY id",
                    (cid,)).fetchall()
                if not rows:
                    return _err("这位候选人还没有投递记录")
                if len(rows) > 1:
                    names = "、".join("#%s" % r["id"] for r in rows)
                    return _err(f"这位候选人有 {len(rows)} 条投递（{names}），需要指明哪一条",
                                hint="请告诉我要修改哪条投递，例如「投递 #%s」" % rows[0]["id"])
                app = db.get_application(conn, rows[0]["id"])
                aid = app["id"]
            fields: dict = {}
            for key in ("interview_date", "interview_unit", "interview_slot",
                        "interview_mode", "interview_place", "hire_unit", "signed_at",
                        "onboard_deadline", "onboard_status", "offer_sent_at"):
                if key in args and args.get(key) is not None:
                    val = str(args.get(key) or "").strip()
                    fields[key] = val or None
            for key in ("interview_date", "signed_at", "onboard_deadline"):
                v = fields.get(key)
                if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                    return _err(f"{key} 格式应为 YYYY-MM-DD")
            if fields.get("offer_sent_at"):
                v = fields["offer_sent_at"]
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?", v):
                    return _err("offer_sent_at 格式应为 YYYY-MM-DD 或 YYYY-MM-DD HH:MM")
                fields["offer_sent_at"] = v.replace("T", " ")
            if fields.get("onboard_status") and fields["onboard_status"] not in (
                    "未入职", "已入职", "放弃"):
                return _err("onboard_status 只能是：未入职 / 已入职 / 放弃")
            outcome = str(args.get("outcome") or "").strip() or None
            if outcome:
                _cur = str(app.get("stage") or "").strip()
                _target = stages_mod.auto_advance_stage(_cur, _cur, outcome)
                if not stages_mod.outcome_allowed_from(_cur, _target, outcome):
                    _ok_oc = stages_mod.outcomes_of(_cur) or stages_mod.all_outcomes()
                    return _err(f"当前阶段「{_cur or '未设置'}」不能打结论「{outcome}」"
                                + (f"；可选 {'/'.join(_ok_oc)}" if _ok_oc else ""))
                fields["outcome"] = outcome
            if not fields:
                return _err("没有要修改的面试/录用字段")
            cand = db.get_candidate(conn, app["candidate_id"]) or {}
            _labels = {"interview_date": "面试日期", "interview_slot": "面试时段",
                       "interview_unit": "面试单位", "interview_mode": "面试方式",
                       "interview_place": "面试地点", "outcome": "面试结论",
                       "hire_unit": "录用单位", "signed_at": "签约时间",
                       "onboard_deadline": "入职期限", "onboard_status": "入职情况",
                       "offer_sent_at": "录用函发送时间"}
            _pairs = "；".join(f"{_labels.get(k, k)}={v or '（空）'}"
                               for k, v in fields.items())
            return _propose(conn, ctx, "set_interview_info",
                            {"application_id": int(aid), **fields},
                            f"登记/修改 {cand.get('name') or ('#' + str(app['candidate_id']))} "
                            f"投递 #{aid} 的面试/录用信息：{_pairs}",
                            risk="中")

        if name == "manage_mail_template":
            action = str(args.get("action") or "").strip().lower()
            if action == "save":
                nm = str(args.get("name") or "").strip()
                body = str(args.get("body") or "")
                if not nm:
                    return _err("模板名不能为空")
                if not body.strip():
                    return _err("模板正文不能为空")
                tid = args.get("id")
                if tid:
                    t = db.get_mail_template(conn, int(tid))
                    if not t:
                        return _err(f"模板 #{tid} 不存在")
                else:
                    same = [t for t in db.list_mail_templates(conn) if t.get("name") == nm]
                    if same:
                        return _err(f"已有同名模板「{nm}」",
                                    hint=f"要修改请带 id={same[0]['id']}；要新建请换个名字")
                kind = str(args.get("kind") or "").strip() or None
                if kind and kind not in ("interview_invite", "offer", "other"):
                    return _err("kind 只能是 interview_invite / offer / other")
                payload = {"action": "save", "id": int(tid) if tid else None,
                           "name": nm, "scene": str(args.get("scene") or "其他通知").strip(),
                           "subject": str(args.get("subject") or ""),
                           "body": body, "kind": kind}
                return _propose(conn, ctx, "manage_mail_template", payload,
                                f"{'修改' if tid else '新建'}邮件模板「{nm}」", risk="中")
            if action == "delete":
                tid = args.get("id")
                t = None
                if tid:
                    t = db.get_mail_template(conn, int(tid))
                else:
                    nm = str(args.get("name") or "").strip()
                    t = next((x for x in db.list_mail_templates(conn)
                              if x.get("name") == nm), None)
                if not t:
                    return _err("没有找到要删除的模板")
                return _propose(conn, ctx, "manage_mail_template",
                                {"action": "delete", "id": int(t["id"])},
                                f"删除邮件模板「{t.get('name') or t['id']}」", risk="中")
            return _err("action 只能是 save / delete")

        if name == "set_job_active":
            active = args.get("active")
            if not isinstance(active, bool):
                return _err("active 必须是 true 或 false")
            jid = args.get("job_id")
            job = None
            if jid is not None:
                job = db.get_job(conn, int(jid))
            else:
                title = str(args.get("title") or "").strip()
                if not title:
                    return _err("请提供 job_id 或 title")
                hits = [j for j in db.list_jobs(conn, include_inactive=True)
                        if title in str(j.get("title") or "")]
                if len(hits) != 1:
                    return _err(f"按「{title}」匹配到 {len(hits)} 个岗位",
                                hint="请用更完整的岗位名，或先用 list_jobs 查 id")
                job = hits[0]
            if not job:
                return _err("岗位不存在")
            return _propose(conn, ctx, "set_job_active",
                            {"job_id": int(job["id"]), "active": active},
                            f"{'启用' if active else '停用'}岗位「{job.get('title')}」",
                            risk="中")

        if name == "manage_department":
            action = str(args.get("action") or "").strip().lower()
            if action in ("create", "update"):
                nm = str(args.get("name") or "").strip()
                if not nm:
                    return _err("部门名称不能为空")
                did = args.get("department_id")
                if did:
                    if not db.get_department(conn, int(did)):
                        return _err(f"部门 #{did} 不存在")
                elif action == "update":
                    return _err("修改部门需要 department_id")
                payload = {"action": action,
                           "department_id": int(did) if did else None,
                           "name": nm,
                           "description": str(args.get("description") or "")}
                return _propose(conn, ctx, "manage_department", payload,
                                f"{'新建' if action == 'create' else '修改'}部门「{nm}」",
                                risk="低")
            if action == "active":
                active = args.get("active")
                if not isinstance(active, bool):
                    return _err("active 必须是 true 或 false")
                did = args.get("department_id")
                d = None
                if did:
                    d = db.get_department(conn, int(did))
                else:
                    nm = str(args.get("name") or "").strip()
                    hits = [x for x in db.list_departments(conn)
                            if x.get("name") == nm]
                    if len(hits) == 1:
                        d = hits[0]
                if not d:
                    return _err("没有找到要操作的部门")
                return _propose(conn, ctx, "manage_department",
                                {"action": "active", "department_id": int(d["id"]),
                                 "active": active},
                                f"{'启用' if active else '停用'}部门「{d.get('name')}」",
                                risk="低")
            if action == "delete":
                did = args.get("department_id")
                d = db.get_department(conn, int(did)) if did else None
                if not d:
                    nm = str(args.get("name") or "").strip()
                    hits = [x for x in db.list_departments(conn) if x.get("name") == nm]
                    d = hits[0] if len(hits) == 1 else None
                if not d:
                    return _err("没有找到要删除的部门")
                return _propose(conn, ctx, "manage_department",
                                {"action": "delete", "department_id": int(d["id"])},
                                f"删除部门「{d.get('name')}」（系统不支持物理删除，将停用并保留历史）",
                                risk="高")
            return _err("action 只能是 create / update / active / delete")

        if name == "manage_user":
            if not auth.can(ctx.role, "manage_users"):
                return _err("当前角色无权管理账号")
            action = str(args.get("action") or "").strip().lower()
            username = str(args.get("username") or "").strip()
            if not username or len(username) > 40:
                return _err("账号名必须 1-40 个字符")
            role = str(args.get("role") or "").strip() or None
            if role and role not in auth.ROLES:
                return _err("角色只能是 hr / admin / viewer")
            if action == "create":
                pwd = str(args.get("password") or "")
                if len(pwd) < 8:
                    return _err("密码至少 8 位")
                if not role:
                    return _err("新建账号需要指定角色")
            elif action == "password":
                pwd = str(args.get("password") or "")
                if len(pwd) < 8:
                    return _err("密码至少 8 位")
            elif action == "update":
                if not any(k in args for k in ("role", "display_name", "active")):
                    return _err("update 至少要改 display_name / role / active 之一")
            elif action != "delete":
                return _err("action 只能是 create / update / password / delete")
            payload = {"action": action, "username": username}
            for key in ("password", "role", "display_name", "active"):
                if key in args and args.get(key) is not None:
                    payload[key] = args[key]
            return _propose(conn, ctx, "manage_user", payload,
                            f"账号管理：{action}「{username}」", risk="高")

        if name == "manage_recruit_plan":
            action = str(args.get("action") or "").strip().lower()
            if action == "create_year":
                label = str(args.get("label") or "").strip()
                if not label:
                    return _err("届别名称不能为空")
                for key in ("period_start", "period_end"):
                    v = str(args.get(key) or "").strip()
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                        return _err(f"{key} 格式应为 YYYY-MM-DD")
                payload = {"action": action, "label": label,
                           "period_start": args["period_start"],
                           "period_end": args["period_end"]}
                return _propose(conn, ctx, "manage_recruit_plan", payload,
                                f"新建招聘届别「{label}」", risk="中")
            if action == "update_year":
                try:
                    _yid = int(args.get("year_id") or 0)
                except (TypeError, ValueError):
                    _yid = 0
                if not _yid or not db.get_recruit_year(conn, year_id=_yid):
                    return _err("届别不存在，需要有效的 year_id")
                _fields = {k: args[k] for k in
                           ("label", "period_start", "period_end", "org_label", "note")
                           if k in args and args[k] is not None}
                if not _fields:
                    return _err("没有要修改的届别字段")
                for key in ("period_start", "period_end"):
                    if key in _fields and not re.fullmatch(
                            r"\d{4}-\d{2}-\d{2}", str(_fields[key])):
                        return _err(f"{key} 格式应为 YYYY-MM-DD")
                return _propose(conn, ctx, "manage_recruit_plan",
                                {"action": "update_year", "year_id": _yid, **_fields},
                                f"修改招聘届别 #{_yid}", risk="中")
            try:
                year_id = int(args.get("year_id") or 0)
            except (TypeError, ValueError):
                year_id = 0
            if not year_id:
                return _err("需要 year_id（可先用 list_recruit_plans 查）")
            if action == "add_unit":
                unit = str(args.get("unit_name") or "").strip()
                if not unit:
                    return _err("单位名称不能为空")
                levels = args.get("edu_levels") or list(recruit_mod.EDU_LEVELS)
                levels = [x for x in levels if x in recruit_mod.EDU_LEVELS]
                if not levels:
                    return _err("学历必须包含至少一档")
                payload = {"action": action, "year_id": year_id, "unit_name": unit,
                           "edu_levels": levels,
                           "plan_approved": int(args.get("plan_approved") or 0),
                           "plan_extra": int(args.get("plan_extra") or 0),
                           "plan_carryover": int(args.get("plan_carryover") or 0),
                           "plan_cancel": int(args.get("plan_cancel") or 0)}
                return _propose(conn, ctx, "manage_recruit_plan", payload,
                                f"新增单位计划「{unit}」（{year_id}）", risk="中")
            if action == "update_rows":
                rows = args.get("rows") or []
                if not isinstance(rows, list) or not rows:
                    return _err("rows 不能为空")
                errors = recruit_mod.validate_plan_rows(rows)
                if errors:
                    return _err("；".join(errors))
                return _propose(conn, ctx, "manage_recruit_plan",
                                {"action": action, "year_id": year_id, "rows": rows},
                                f"批量修改招聘计划：{len(rows)} 行", risk="中")
            if action == "delete_unit":
                unit = str(args.get("unit_name") or "").strip()
                if not unit:
                    return _err("单位名称不能为空")
                return _propose(conn, ctx, "manage_recruit_plan",
                                {"action": action, "year_id": year_id, "unit_name": unit},
                                f"删除单位计划「{unit}」（{year_id}）", risk="高")
            return _err("action 只能是 create_year / add_unit / update_rows / delete_unit")

        if name == "import_domain_pack":
            pack = str(args.get("pack") or "").strip()
            if not pack:
                return _err("pack 不能为空")
            from ..pipeline import domains as _domains
            try:
                preview = _domains.preview_import(pack)
            except (ValueError, FileNotFoundError) as exc:
                return _err(str(exc))
            return _propose(conn, ctx, "import_domain_pack", {"pack": pack},
                            f"导入领域包「{pack}」："
                            + str((preview or {}).get("summary") or "确认后刷新技能本体"),
                            risk="高")

        # ---- v5.1.1：偏差报告 / 双通道对比 / 头像 / 岗位信息 / 对话历史 / 计划导入 ----
        if name == "compare_channel":
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            d = db.candidate_detail(conn, cid)
            if not d:
                return _err(f"未找到候选人 #{cid}")
            jd, job_meta = db.resolve_candidate_job(conn, d)
            apps = d.get("applications") or []
            cur = apps[0] if apps else {}
            rule = {"tier": cur.get("tier_final") or cur.get("tier_suggested"),
                    "tier_final": cur.get("tier_final"), "score": cur.get("score"),
                    "reasons": cur.get("reasons") or [], "risks": cur.get("risks") or [],
                    "hits": cur.get("hit") or [], "miss": cur.get("miss") or [],
                    "job": (job_meta or {}).get("title") or ""}
            from . import llm as _llm
            st = _llm.status()
            if not jd:
                return _ok({"candidate_id": cid, "rule": rule, "model": None,
                            "reason_unavailable": "该候选人还没有可用岗位（未归岗且无建议岗位）"})
            if not st.get("reachable") or not st.get("model_installed"):
                return _ok({"candidate_id": cid, "rule": rule, "model": None,
                            "reason_unavailable": "模型当前不可用，无法跑模型通道"})
            cand = dict(d)
            for k in ("score", "tier_suggested", "hits", "miss", "applied_at"):
                if cur.get(k) is not None:
                    cand[k] = cur.get(k)
            model = analyze_fit(cand, jd)
            return _ok({"candidate_id": cid, "job": job_meta, "rule": rule,
                        "model": model,
                        "note": "规则=库内生效结论；模型=现跑一次，仅参考，不改任何数据。"})

        if name == "get_feedback_report":
            from .. import feedback as _fb
            return _ok({"ok": True, **_fb.decision_report(
                conn, days=int(args.get("days") or 90))})

        if name == "export_feedback":
            from .. import feedback as _fb
            days = int(args.get("days") or 90)
            csv_text = _fb.export_csv(conn, days=days)
            db.add_audit(conn, "feedback", "report", "export", "",
                         f"{ctx.operator} 通过助手导出偏差明细 CSV（最近 {days} 天）",
                         ctx.operator, ctx.role)
            limit = int(args.get("max_chars") or 20000)
            return _ok({"csv": csv_text[:max(1, limit)],
                        "truncated": len(csv_text) > limit,
                        "download_url": f"/api/feedback/export?days={days}"})

        if name == "manage_avatar":
            from .. import avatar as _avatar
            action = str(args.get("action") or "").strip().lower()
            if action == "status":
                return _ok(_avatar.backfill_status())
            if action in ("backfill_start", "backfill_stop"):
                return _propose(conn, ctx, "manage_avatar", {"action": action},
                                "启动历史头像补扫" if action.endswith("start")
                                else "请求停止历史头像补扫", risk="低")
            if action not in ("delete", "refresh", "upload"):
                return _err("action 只能是 status / backfill_start / backfill_stop / delete / refresh / upload")
            cid, _cerr = _resolve_cid(conn, args.get("candidate_id"))
            if _cerr:
                return _err(_cerr["error"], _cerr.get("hint"))
            cand = db.get_candidate(conn, cid) or {}
            payload = {"action": action, "candidate_id": cid}
            if action == "upload":
                b64 = str(args.get("image_base64") or "").strip()
                if not b64:
                    return _err("upload 需要 image_base64")
                payload["image_base64"] = b64
            label = {"delete": "去掉", "refresh": "重新抽取", "upload": "上传"}[action]
            return _propose(conn, ctx, "manage_avatar", payload,
                            f"{label}「{cand.get('name') or ('#' + str(cid))}」的头像",
                            risk="低")

        if name == "update_job_info":
            jid = args.get("job_id")
            job = db.get_job(conn, int(jid)) if jid else None
            if not job:
                title = str(args.get("title") or "").strip()
                hits = [j for j in db.list_jobs(conn, include_inactive=True)
                        if title and title in str(j.get("title") or "")]
                job = hits[0] if len(hits) == 1 else None
            if not job:
                return _err("没有找到唯一岗位，请用 job_id 或更完整的岗位名")
            fields = {}
            if args.get("new_title") is not None:
                nt = str(args.get("new_title") or "").strip()
                if not nt:
                    return _err("新岗位名不能为空")
                fields["title"] = nt
            if args.get("headcount") is not None:
                hc = int(args.get("headcount") or 0)
                if hc < 0:
                    return _err("招聘数量不能为负数")
                fields["headcount"] = hc if hc else None
            if args.get("department_id") is not None:
                did = int(args.get("department_id") or 0)
                if did and not db.get_department(conn, did):
                    return _err(f"部门 #{did} 不存在")
                fields["department_id"] = did or None
            if not fields:
                return _err("没有要修改的岗位字段")
            return _propose(conn, ctx, "update_job_info",
                            {"job_id": int(job["id"]), **fields},
                            f"修改岗位「{job.get('title')}」：" +
                            "；".join(f"{k}={v}" for k, v in fields.items()), risk="中")

        if name == "list_conversations":
            rows = db.list_conversations(conn, ctx.operator,
                                         limit=int(args.get("limit") or 50))
            return _ok({"count": len(rows), "conversations": rows})

        if name == "manage_conversation":
            action = str(args.get("action") or "").strip().lower()
            cid = str(args.get("conversation_id") or "").strip()
            if action not in ("rename", "delete"):
                return _err("action 只能是 rename / delete")
            if not cid or not db.get_conversation(conn, cid, ctx.operator):
                return _err("没有找到该会话")
            if action == "rename":
                title = str(args.get("title") or "").strip()
                if not title:
                    return _err("rename 需要 title")
                return _propose(conn, ctx, "manage_conversation",
                                {"action": "rename", "conversation_id": cid,
                                 "title": title},
                                f"会话重命名：{title[:30]}", risk="低")
            return _propose(conn, ctx, "manage_conversation",
                            {"action": "delete", "conversation_id": cid},
                            "删除一条智能助手历史会话（运行记录保留）", risk="低")

        if name == "restore_chat_history":
            return _propose(conn, ctx, "restore_chat_history", {},
                            "恢复被清空的智能助手对话展示", risk="低")

        if name == "truncate_chat":
            cid = str(args.get("conversation_id") or "").strip()
            try:
                rid = int(args.get("before_run_id"))
            except (TypeError, ValueError):
                return _err("before_run_id 必须是数字")
            if not cid:
                return _err("conversation_id 不能为空")
            if not db.get_conversation(conn, cid, ctx.operator):
                return _err(f"没有找到会话 {cid}")
            return _propose(conn, ctx, "truncate_chat",
                            {"conversation_id": cid, "before_run_id": rid},
                            f"隐藏会话 {cid} 从运行 #{rid} 起的后续分支", risk="中")

        if name == "import_recruit_plan_excel":
            fp = str(args.get("file_path") or "").strip()
            if not fp or not fp.lower().endswith(".xlsx"):
                return _err("file_path 必须是以 .xlsx 结尾的本机路径")
            import os as _os
            if not _os.path.isfile(fp):
                return _err(f"文件不存在：{fp}")
            if _os.path.getsize(fp) > 10 * 1024 * 1024:
                return _err("文件超过 10 MB，请确认是不是招聘进度表")
            try:
                with open(fp, "rb") as fh:
                    parsed = recruit_mod.parse_plan_xlsx(fh.read())
            except Exception as exc:                      # noqa: BLE001
                return _err(f"Excel 解析失败：{type(exc).__name__}: {exc}")
            if not parsed.get("rows"):
                return _err("没有解析到计划行：" + "；".join((parsed.get("errors") or [])[:5]))
            payload = {"file_path": fp, "year_id": args.get("year_id"),
                       "label": args.get("label"), "period_start": args.get("period_start"),
                       "period_end": args.get("period_end"),
                       "mode": args.get("mode") or "merge"}
            return _propose(conn, ctx, "import_recruit_plan_excel", payload,
                            f"导入招聘计划 Excel：{len(parsed['rows'])} 行"
                            f"（{_os.path.basename(fp)}）", risk="中")

        # ---- v2.0.7：查学校（本地数据，零外发） ----
        if name == "school_info":
            from .. import univ as _univ

            school = str(args.get("school") or "").strip()
            if not school:
                return _err("school 不能为空")
            band = _univ.school_band(school)
            return _ok({
                "school": school,
                # 985 / 211 / 强势 / None —— 身份标签
                "tier": _univ.uni_tier(school),
                # 软科**综合**排名名次与实力档（A/B/C/D）。None = 名单里没有这所学校。
                "rank": band[1] if band else None,
                "band": band[0] if band else None,
                "rank_source": "2025 软科中国大学排名（主榜）",
                "overseas": _univ.is_overseas(school),
                # 明确告诉模型"没有学科评估数据"，否则它会拿综合排名去冒充 A+/A-
                "has_discipline_eval": False,
                "discipline_note": "本系统只有综合排名，没有教育部学科评估等级（A+/A-/B+），"
                                   "被问到学科评估请如实说查不到。",
                "note": ("" if band else "无排名数据只表示名单里没有这所学校，**不代表学校差**。"),
            })

        if name == "get_school_subjects":
            from .. import school_subjects as _ss

            rows = _ss.list_cache()
            school = str(args.get("school") or "").strip()
            if school:
                rows = [r for r in rows if school in str(r.get("school") or "")]
            return _ok({"authoritative_count": len(_ss.authoritative()),
                        "count": len(rows), "items": rows[:100],
                        "note": "这是人工/模型补全缓存；权威名单明细在配置文件中。"})

        if name == "manage_school_subject":
            from .. import school_subjects as _ss

            action = str(args.get("action") or "").strip().lower()
            if action == "set":
                school = str(args.get("school") or "").strip()
                discipline = str(args.get("discipline") or "").strip()
                grade = str(args.get("grade") or "").strip().upper()
                reason = str(args.get("reason") or "").strip()
                if not school or not discipline or not grade:
                    return _err("set 需要 school / discipline / grade")
                if grade not in ("A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-"):
                    return _err("grade 只能是 A+/A/A-/B+/B/B-/C+/C/C-")
                return _propose(conn, ctx, "manage_school_subject",
                                {"action": "set", "school": school,
                                 "discipline": discipline, "grade": grade,
                                 "reason": reason},
                                f"院校学科判断：{school} / {discipline} → {grade}",
                                risk="低")
            if action == "delete":
                key = str(args.get("key") or "").strip()
                return _propose(conn, ctx, "manage_school_subject",
                                {"action": "delete", "key": key},
                                ("删除一条院校学科判断" if key else "清空院校学科补全缓存"),
                                risk="中")
            return _err("action 只能是 set / delete")

        # ---- v2.0.7：对外搜索（**护栏在代码里**，见 app/websearch.py） ----
        if name == "web_search":
            from .. import websearch as _ws

            query = str(args.get("query") or "").strip()
            # 两关：① 必须查学校/专业/行业 ② 不能带候选人姓名/电话/邮箱/身份证
            # 不满足就直接拒，并把原因如实返回 —— 静默失败会让模型自己编答案。
            deny = _ws.guard(conn, query)
            if deny:
                return _err(deny)
            res = _ws.search(query, limit=5)
            if not res.get("ok"):
                return _err(res.get("reason") or "搜索失败")
            return _ok(res)

        return _err(f"未知工具 {name}。可用工具：{', '.join(sorted(READ_TOOLS | COMPUTE_TOOLS | WRITE_TOOLS))}")
    except KeyError as exc:
        return _err(f"工具 {name} 缺少必需参数：{exc}")
    except Exception as exc:
        return _err(f"工具 {name} 执行失败：{type(exc).__name__}: {exc}")
    finally:
        conn.close()


def catalog() -> dict:
    """给界面用的工具清单。"""
    return {
        "read": sorted(READ_TOOLS),
        "compute": sorted(COMPUTE_TOOLS),
        "write_requires_confirmation": sorted(WRITE_TOOLS),
        "disabled": sorted(DISABLED_TOOLS),
        "total": len(TOOL_SPECS),
    }
