"""数据层：企业人才库（Talent Pool）模型。

实体关系（核心是"一档多投"）::

    Candidate (人, 一档)  1 ── N  Application (投递)  N ── 1  Job (岗位)
    Candidate             1 ── N  Document    (附件原件, 只增不改)
    Candidate             N ── N  Skill       (经 candidate_skills, 带原文证据)
    Candidate             N ── N  Tag
    Application                ──  AuditLog / Proposal
    AgentRun                   ── 智能体可观测

三条硬约束（贯穿全库）：
1. **不丢**：`documents` 原件区只增不改；解析失败也留档，投递记录照建。
2. **建议与决定分离**：`applications.tier_suggested`（系统）与 `tier_final`（HR 确认）分列。
3. **反幻觉**：`candidate_skills.verified` 标识该技能是否有原文片段支撑；无片段者不计入命中。

v0.1（扁平的 candidates + audit）会在 `connect()` 时自动迁移为新模型，历史数据不丢。
"""
from __future__ import annotations

import functools
import json
import os
import re
import sqlite3
import sys
import threading
import unicodedata
from datetime import datetime, timedelta

from . import univ as univ_mod  # noqa: PLC0415 — 院校层次识别（985/211/强势 标签）
# 2026-11-23：院校的学科强项（如西电的通信/电子）。档案页只读权威名单，不调用模型。
from . import school_subjects as subject_mod
# v1.29：阶段与结论标签的唯一真源。顶层导入（`stages` 只依赖 paths，不反向依赖 db，无环）——
# 阶段取值要在建表默认值、迁移、归档判定、统计口径里用到，延迟导入会变成"有时可用有时不可用"。
from . import stages as stages_mod
from . import tiers as tiers_mod
from . import timeline as timeline_mod
# v1.27：英语四六级归一。**顶层导入**（不延迟导入）——
# `pipeline.extract` 只依赖 `net`/`normalize`，不反向依赖 db，不构成环；
# 而延迟导入会让 `cet_level` 的口径在"有时可用有时不可用"之间摇摆。
from .pipeline import extract as extract_mod

#: 结构版本。每次新增表/列/索引时 +1，并写入 settings.schema_version。
#: 这不是完整迁移框架，但至少能让排障时回答"这个库是哪一版结构"。
SCHEMA_VERSION = 1

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- ---------- 人（一档） ----------
CREATE TABLE IF NOT EXISTS candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    identity_key TEXT UNIQUE,
    name TEXT,
    gender TEXT,
    birth_year INTEGER,
    phone_enc TEXT,             -- AES-GCM 密文
    email_enc TEXT,
    phone_bidx TEXT,            -- 盲索引，用于身份比对
    email_bidx TEXT,
    has_phone INTEGER GENERATED ALWAYS AS (CASE WHEN COALESCE(phone_enc,'')='' THEN 0 ELSE 1 END) VIRTUAL,
    has_email INTEGER GENERATED ALWAYS AS (CASE WHEN COALESCE(email_enc,'')='' THEN 0 ELSE 1 END) VIRTUAL,
    edu_level TEXT,
    school TEXT,
    major TEXT,
    years_exp INTEGER,
    current_org TEXT,
    source_first TEXT,
    first_seen_at TEXT,
    last_active_at TEXT,
    pool_status TEXT DEFAULT '在池',   -- 在池/已联系/面试中/已入职/已归档
    pii_level TEXT DEFAULT '普通',     -- 普通/敏感/涉密
    blind INTEGER DEFAULT 0,
    merged_into INTEGER,               -- 软合并指向主档
    archived_at TEXT,                  -- 软归档时间戳（v1.4）：NULL=在库，非空=已归档
    note TEXT,                         -- 人工备注（v1.25.7）：HR 工作记录，不参与档位判定
    projects_json TEXT,                -- AI 提炼的项目经历（缓存；NULL=尚未提炼）
    work_history_json TEXT,            -- 工作经历起止时间（v6.3.8；用于在读期间工作检查）
    created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_cand_bidx   ON candidates(phone_bidx, email_bidx);
CREATE INDEX IF NOT EXISTS idx_cand_merged ON candidates(merged_into);
-- v3.0.3：列表与归档页都在筛 archived_at，但这一列**没有索引**。
-- EXPLAIN 实测：`WHERE archived_at IS NOT NULL`（归档页）是纯全表扫描（SCAN c）；
-- `IS NULL`（人才库列表）则去借 idx_cand_merged —— 能用，但那是巧合，
-- 一旦 merged_into 的选择性变化就会退化。两处都该有自己的索引。
CREATE INDEX IF NOT EXISTS idx_cand_archived ON candidates(archived_at);
-- 人才库默认排序：最近一次收到简历的导入时间（last_active_at）。
CREATE INDEX IF NOT EXISTS idx_cand_last_active ON candidates(last_active_at DESC);

-- ---------- 投递（N 次） ----------
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL,
    job_id INTEGER,
    suggested_job_id INTEGER,             -- v1.5「待指定」时的建议岗位（只建议不归岗）
    suggested_job_reason TEXT,            -- v1.13.2 该建议的模型判断理由（落库后列表直接读）
    merged_from_candidate INTEGER,        -- v1.13.6 合并来源（撤销合并时据此搬回）
    channel TEXT DEFAULT '文件夹',        -- 邮箱/内推/招聘会/官网/文件夹
    applied_at TEXT,
    resume_doc_id INTEGER,
    score REAL,
    tier_suggested TEXT,
    tier_final TEXT,
    -- ⚠️ 取值域以 config/stages.json 为准（唯一真源，见 app/stages.py）；这里只是注释。
    -- v1.29.2：新投递/初筛通过/待面试/已面试/已发放offer/已结束
    -- （旧的 已联系/初面/复面/待offer/已入职 已废弃）
    stage TEXT DEFAULT '新投递',
    status TEXT DEFAULT '待确认',         -- 待确认/已确认
    note TEXT DEFAULT '',
    needs_review INTEGER DEFAULT 0,
    reasons TEXT, risks TEXT, hits TEXT, miss TEXT, preferred_hit TEXT, breakdown TEXT,
    extract_mode TEXT,
    confidence REAL,
    -- v6.6.11：大模型分析状态。**「待分析」只认这两个字段，不再看档位是否为空** ——
    -- 归岗/改岗位会清空 tier_suggested（要按新岗位重判），若仍用"档位为空"当待分析，
    -- 一个早就被模型分析过的人只是换了岗位就会被打回「待分析」，看起来像从没分析过。
    -- insight_at：最近一次**模型分析成功**的时刻（规则降级不写）；insight_state：
    -- queued/running（后台重算中，界面显示「分析中」）/failed（本次重算失败，可重试）。
    insight_at TEXT,
    insight_state TEXT,
    created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_app_cand ON applications(candidate_id);
CREATE INDEX IF NOT EXISTS idx_app_job  ON applications(job_id, id);
CREATE INDEX IF NOT EXISTS idx_app_stage ON applications(stage);
-- v3.0.3：`_LATEST_APP_JOIN` 的子查询是
--   SELECT id FROM applications WHERE candidate_id=? ORDER BY COALESCE(applied_at,'') DESC, id DESC LIMIT 1
-- 只有 (candidate_id) 单列索引时，取完还要为每个人建一次临时 B 树排序
-- （EXPLAIN 实测 "USE TEMP B-TREE FOR ORDER BY"）。加上 applied_at 让它
-- 直接按索引顺序取第一条：743 人时省的是毫秒，人一多就是线性放大。
CREATE INDEX IF NOT EXISTS idx_app_cand_applied ON applications(candidate_id, applied_at DESC, id DESC);
-- v3.0.3：真正和查询**逐字对齐**的表达式索引。
-- 项目里有 5 处用同一个"取某人最新一条投递"的子查询：
--   ORDER BY COALESCE(applied_at, '') DESC, id DESC LIMIT 1
-- 注意排序键是 `COALESCE(applied_at,'')` 而**不是** `applied_at`：
-- 上一条索引按裸列排序，SQLite 对不上这个表达式，仍会建临时 B 树。
-- 必须把 COALESCE 原样写进索引，索引才可能被当作"已排好序"直接取 LIMIT 1。
CREATE INDEX IF NOT EXISTS idx_app_latest
    ON applications(candidate_id, COALESCE(applied_at, '') DESC, id DESC);

-- ---------- 只读查询视图（智能助手 SQL 专用） ----------
-- 业务方 2026-11-16：业务数据不做字段裁剪——候选人、投递、简历原文、邮件正文都可查。
-- 仍不暴露 users / sessions / settings 等账号、会话、密钥类表（防止令牌/散列被查出来）。
-- 手机/邮箱在库里是 AES-GCM 密文；SQL 查询里敏感密文列一律被置为 NULL（不可判空），
-- 是否填过电话/邮箱看 has_phone / has_email 生成列（1=有，0=未填），明文用 get_candidate 读取。
DROP VIEW IF EXISTS v_candidates;
CREATE VIEW v_candidates AS SELECT * FROM candidates;

DROP VIEW IF EXISTS v_applications;
CREATE VIEW v_applications AS
SELECT a.*, c.name AS candidate_name, j.title AS job_title, j.dept AS job_dept
FROM applications a
LEFT JOIN candidates c ON c.id = a.candidate_id
LEFT JOIN jobs j ON j.id = a.job_id;

DROP VIEW IF EXISTS v_documents;
CREATE VIEW v_documents AS SELECT * FROM documents;

DROP VIEW IF EXISTS v_emails;
CREATE VIEW v_emails AS SELECT * FROM email_messages;

DROP VIEW IF EXISTS v_jobs;
CREATE VIEW v_jobs AS SELECT * FROM jobs;

DROP VIEW IF EXISTS v_funnel;
CREATE VIEW v_funnel AS
SELECT stage, COUNT(*) AS applications, COUNT(DISTINCT candidate_id) AS candidates
FROM applications
GROUP BY stage;

DROP VIEW IF EXISTS v_duplicate_candidates;
CREATE VIEW v_duplicate_candidates AS
SELECT TRIM(name) AS name, COUNT(*) AS n, GROUP_CONCAT(id) AS candidate_ids
FROM candidates
WHERE TRIM(COALESCE(name, '')) NOT IN ('', '未识别', '未知')
GROUP BY TRIM(name)
HAVING COUNT(*) > 1;

-- ---------- 在职人员档案（历史表，保留数据） ----------
-- 在职人员模块已移除：招聘流程不再自动生成 employees 记录。
-- 表结构保留，只用于兼容旧数据与备份，不再有前端/接口入口。
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_no TEXT UNIQUE,
    candidate_id INTEGER,
    application_id INTEGER UNIQUE,
    name TEXT,
    former_name TEXT,
    avatar_path TEXT,
    gender TEXT,
    birth_date TEXT,
    ethnicity TEXT,
    political_status TEXT,
    marital_status TEXT,
    native_place TEXT,
    phone_enc TEXT,
    email_enc TEXT,
    id_card_enc TEXT,
    id_card_bidx TEXT,
    address TEXT,
    household_address TEXT,
    health_status TEXT,
    emergency_contact TEXT,
    emergency_relation TEXT,
    emergency_phone_enc TEXT,
    edu_level TEXT,
    school TEXT,
    major TEXT,
    graduation_date TEXT,
    work_start_date TEXT,
    professional_title TEXT,
    foreign_language TEXT,
    computer_skill TEXT,
    personnel_file_location TEXT,
    self_evaluation TEXT,
    unit TEXT,
    department TEXT,
    position TEXT,
    job_level TEXT,
    direct_manager TEXT,
    work_location TEXT,
    employment_type TEXT,
    employment_status TEXT DEFAULT '试用期',
    onboard_date TEXT,
    probation_end_date TEXT,
    regular_date TEXT,
    leave_date TEXT,
    contract_no TEXT,
    contract_start TEXT,
    contract_end TEXT,
    education_json TEXT,
    work_history_json TEXT,
    family_json TEXT,
    certificates_json TEXT,
    source TEXT,
    note TEXT,
    extra_json TEXT,
    created_at TEXT, updated_at TEXT,
    created_by TEXT, updated_by TEXT,
    archived_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_emp_status ON employees(employment_status, id);
CREATE INDEX IF NOT EXISTS idx_emp_unit ON employees(unit, department, id);
CREATE INDEX IF NOT EXISTS idx_emp_onboard ON employees(onboard_date);
CREATE INDEX IF NOT EXISTS idx_emp_app ON employees(application_id);
CREATE INDEX IF NOT EXISTS idx_emp_bidx ON employees(id_card_bidx);

CREATE TABLE IF NOT EXISTS employee_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    doc_type TEXT DEFAULT 'other',
    file_hash TEXT,
    file_name TEXT,
    file_path TEXT,
    mime TEXT,
    size INTEGER,
    ocr_status TEXT DEFAULT '待识别',
    ocr_engine TEXT,
    ocr_text TEXT,
    ocr_json TEXT,
    extracted_json TEXT,
    review_status TEXT DEFAULT '待复核',
    created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_empdoc_emp ON employee_documents(employee_id, id);
CREATE INDEX IF NOT EXISTS idx_empdoc_hash ON employee_documents(file_hash);

-- ---------- 附件（原件与解析分离） ----------
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_hash TEXT UNIQUE,                -- SHA256：幂等去重的唯一依据
    candidate_id INTEGER,
    application_id INTEGER,
    file_name TEXT, file_path TEXT, archived_path TEXT,
    mime TEXT, size INTEGER,
    received_at TEXT,
    source_message_id TEXT,
    raw_text TEXT, text_len INTEGER,
    parse_engine TEXT, parse_ok INTEGER DEFAULT 1,
    kind TEXT DEFAULT 'resume',            -- resume / other；老库由 _ensure_columns 补
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_doc_cand ON documents(candidate_id);
-- 档案页/重新分析都要按"简历附件、最新在前"取，避免全表排序。
CREATE INDEX IF NOT EXISTS idx_doc_cand_kind_id
    ON documents(candidate_id, kind, id DESC);
CREATE INDEX IF NOT EXISTS idx_doc_msg  ON documents(source_message_id);

-- ---------- 投递事件（含重复投递） ----------
-- 同一份简历（file_hash 相同）重复投递时，documents 只保留一份原件，
-- 但每次投递的时间/渠道要能展示给 HR。这里逐次记录，不参与去重。
CREATE TABLE IF NOT EXISTS submission_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER,
    application_id INTEGER,
    document_id INTEGER,
    file_hash TEXT,
    file_name TEXT,
    channel TEXT,
    submitted_at TEXT,
    source_message_id TEXT,
    duplicate INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_submission_cand
    ON submission_events(candidate_id, submitted_at DESC, id DESC);

-- ---------- 技能本体 ----------
CREATE TABLE IF NOT EXISTS skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_name TEXT UNIQUE,
    aliases TEXT,                          -- JSON 数组
    category TEXT,                         -- 材料/工艺/表征/软件/管理/其他
    parent_id INTEGER,
    -- v3.0.2：单调递增的修订号。别名是**追加**（UPDATE），行数与 MAX(id) 都不变，
    -- 光靠 (COUNT(*), MAX(id)) 判断索引失效会漏掉它 —— 加了别名却搜不到。
    -- 这一列专门给 `_skill_alias_index` 当版本戳，由触发器维护。
    rev INTEGER NOT NULL DEFAULT 1
);
-- 别名索引的版本戳：任何对 `aliases` 的 UPDATE 都让计数器 +1。
-- 为什么必须写到库里（而不是进程内变量）：写入可能来自另一个连接/线程，
-- 进程内计数器看不到别人的改动，照样会读到陈旧索引。
CREATE TABLE IF NOT EXISTS meta_counters (
    k TEXT PRIMARY KEY,
    v INTEGER NOT NULL DEFAULT 0
);
CREATE TRIGGER IF NOT EXISTS trg_skills_alias_rev
AFTER UPDATE OF aliases ON skills
FOR EACH ROW
BEGIN
    UPDATE meta_counters SET v = v + 1 WHERE k = 'skills_alias_rev';
END;
CREATE TABLE IF NOT EXISTS candidate_skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL,
    skill_id INTEGER NOT NULL,
    level TEXT,                            -- 了解/熟练/精通
    evidence TEXT,                         -- 原文片段（反幻觉：无片段不计命中）
    verified INTEGER DEFAULT 1,
    from_doc_id INTEGER,
    source TEXT DEFAULT 'rule',            -- rule/llm/hr
    created_at TEXT,
    UNIQUE(candidate_id, skill_id)
);
CREATE INDEX IF NOT EXISTS idx_cs_skill ON candidate_skills(skill_id);
CREATE INDEX IF NOT EXISTS idx_cs_cand  ON candidate_skills(candidate_id);

-- ---------- 标签 ----------
CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE,
    category TEXT DEFAULT '能力'            -- 来源/状态/类型/能力
);
CREATE TABLE IF NOT EXISTS candidate_tags (
    candidate_id INTEGER NOT NULL,
    tag_id INTEGER NOT NULL,
    evidence TEXT, source TEXT DEFAULT 'rule', created_at TEXT,
    PRIMARY KEY (candidate_id, tag_id)
);

-- ---------- 系统自动分析结果（v1.8：入库即分析） ----------
-- 为什么单独存表而不是塞进 applications：
--   1) 分析是**派生数据**，可随时重算；混进业务表会让"重算"变成"改库"；
--   2) 一条投递可能被重分析多次，只保留最新一条（UNIQUE + 覆盖），历史留在 agent_runs；
--   3) 分析失败或未出结果时，业务表完全不受影响——这是"不阻断主流程"的落点。
CREATE TABLE IF NOT EXISTS candidate_insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL,
    application_id INTEGER NOT NULL,
    summary TEXT,                       -- 一句话画像
    reasons TEXT,                       -- 匹配理由（JSON 数组）
    risks TEXT,                         -- 风险点（JSON 数组）
    evidence TEXT,                      -- 原文证据（JSON 数组，反幻觉要求）
    source TEXT DEFAULT 'auto_ingest',  -- auto_ingest / manual / rule_fallback
    model TEXT,                         -- 实际使用的模型名；规则降级时为空
    created_at TEXT,
    UNIQUE (candidate_id, application_id)
);

-- ---------- 每日待办摘要（v1.8） ----------
-- 一天一条（brief_date 唯一），幂等重算覆盖；payload 里存统计 + agent 的优先级判断。
CREATE TABLE IF NOT EXISTS daily_briefs (
    brief_date TEXT PRIMARY KEY,        -- YYYY-MM-DD
    payload TEXT,                       -- JSON：计数、优先事项、生成方式
    created_at TEXT
);

-- ---------- 邮件模板（v1.8.3） ----------
-- 模板是**人写的**，系统只做变量替换；发送一律要 HR 确认（不做自动发送）。
CREATE TABLE IF NOT EXISTS mail_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE,                  -- 模板名，如「初面邀约」
    scene TEXT DEFAULT '其他通知',      -- 场景标签
    subject TEXT,                      -- 主题模板（支持 {变量}）
    body TEXT,                         -- 正文模板
    enabled INTEGER DEFAULT 1,
    created_at TEXT, updated_at TEXT
);

-- ---------- 部门 ----------
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE,
    description TEXT DEFAULT '',
    active INTEGER DEFAULT 1,             -- 停用而非删除
    created_at TEXT, updated_at TEXT
);

-- ---------- 岗位 ----------
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT, dept TEXT,
    dept_id INTEGER,                      -- FK -> departments.id（旧数据可空）
    jd_json TEXT,
    owner TEXT, status TEXT DEFAULT '开放',
    active INTEGER DEFAULT 1,             -- 停用而非删除
    opened_at TEXT, closed_at TEXT,
    created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_active ON jobs(active, id);

-- ---------- 收信台账 ----------
CREATE TABLE IF NOT EXISTS email_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT UNIQUE,
    uid TEXT, mailbox TEXT,
    -- 该 UID 所属的 IMAP UIDVALIDITY 命名空间；死信/重试/跳过游标时
    -- 必须核对，防止邮箱重建后旧 UID 把新游标推到未来、跳过未收邮件。
    uidvalidity TEXT,
    from_addr TEXT, subject TEXT,
    -- v5.1.1：邮件正文入库（只读存档；用于「正文里提到某关键词」检索）
    body_text TEXT,
    body_html TEXT,
    received_at TEXT,
    has_attachment INTEGER DEFAULT 0,
    attachment_count INTEGER DEFAULT 0,
    processed INTEGER DEFAULT 0,
    added INTEGER DEFAULT 0, skipped INTEGER DEFAULT 0, failed INTEGER DEFAULT 0,
    -- 同一封邮件连续入库失败的重试次数；达到上限转入死信，避免一封坏邮件
    -- 永久堵住它后面的所有邮件。dead_letter=1 时 processed 仍为 0，可手动重试。
    retry_count INTEGER DEFAULT 0,
    dead_letter INTEGER DEFAULT 0,
    dead_at TEXT,
    error TEXT,
    fetched_at TEXT, processed_at TEXT
);
-- 每封成功入库都会按 (mailbox, uid) 清死信记录；没有索引时全表扫描，
-- 邮件台账随运行增长后批量导入会退化成 O(N²)。
CREATE INDEX IF NOT EXISTS idx_email_mailbox_uid ON email_messages(mailbox, uid);
CREATE INDEX IF NOT EXISTS idx_email_dead ON email_messages(dead_letter, mailbox, dead_at);

-- ---------- 审计 ----------
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity TEXT, entity_id TEXT,
    action TEXT, before TEXT, after TEXT,
    operator TEXT, role TEXT, ip TEXT, ts TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_ent ON audit_log(entity, entity_id, id);

-- ---------- 已发送邮件留档（v6.6.29） ----------
-- 审计日志只记主题；这里保存正文与附件副本，HR 才能回看当时到底发了什么。
CREATE TABLE IF NOT EXISTS mail_sends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER,
    application_id INTEGER,
    to_addr TEXT,
    subject TEXT,
    body_text TEXT,
    body_html TEXT,
    template_name TEXT,
    attachments_json TEXT,
    ok INTEGER DEFAULT 0,
    error TEXT,
    operator TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_mail_sends_cand ON mail_sends(candidate_id, id);

-- ---------- 智能体运行 ----------
CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT, question TEXT, answer TEXT,
    -- v4.3.3：模型思考过程（reasoning_content），只供界面回放
    thinking TEXT,
    -- v4.4.0：本轮上下文用量估算（JSON），历史回放时右栏还能显示
    context_json TEXT,
    model TEXT, tool_calls TEXT, rounds INTEGER,
    tokens_in INTEGER DEFAULT 0, tokens_out INTEGER DEFAULT 0,
    -- 缓存命中 token（OpenAI prompt_tokens_details.cached_tokens /
    -- DeepSeek prompt_cache_hit_tokens 等）；0 表示未命中
    cache_hit_tokens INTEGER DEFAULT 0,
    -- 服务商是否上报过缓存字段；0=没报（不能显示 0%），1=报了（0 也是真实 0%）
    cache_reported INTEGER DEFAULT 0,
    -- v5.1.4：上下文治理与运行质量指标（每轮问答一行）。
    -- tool_ratio / tool_error_rate 存 0~1 的小数，界面再换算百分比。
    tool_tokens INTEGER DEFAULT 0,
    tool_ratio REAL DEFAULT 0,
    tool_calls_count INTEGER DEFAULT 0,
    tool_errors INTEGER DEFAULT 0,
    tool_error_rate REAL DEFAULT 0,
    context_budget INTEGER DEFAULT 0,
    context_trimmed INTEGER DEFAULT 0,
    alert_level TEXT DEFAULT '',
    -- alerts_json: [{code,level,message,value,threshold}, ...]
    -- metrics_json: 预算/分轮 token/工具占比/缓存/治理统计
    alerts_json TEXT,
    metrics_json TEXT,
    latency_ms INTEGER, status TEXT, mode TEXT,
    operator TEXT, ts TEXT,
    -- v5：编辑/重发时旧分支只软隐藏（不删除），审计与成本记录仍保留。
    hidden_at TEXT
);
-- ---------- 智能体对话（v4.0.17） ----------
-- 一条会话 = 页面左侧的一个“对话”。`agent_runs.session_id` 继续存会话 id，
-- 不另存一份消息；这张表只解决“会话叫什么、属于谁、什么时候活跃、是否删除”。
-- 为什么要单独建表：`agent_runs` 没有稳定的会话主键，历史版本每条消息一个
-- 随机 session_id，无法按“一次连续对话”列出/命名/删除；而且会话标题需要
-- 独立于消息保存（用户可能改名）。
CREATE TABLE IF NOT EXISTS agent_conversations (
    id TEXT PRIMARY KEY,
    operator TEXT NOT NULL DEFAULT 'HR',
    title TEXT DEFAULT '',
    created_at TEXT, updated_at TEXT,
    archived_at TEXT,
    -- v4.3.3：会话记忆（最近若干轮的问/答/工具，JSON 数组）。
    -- 只用于把"被 8 条窗口截掉的旧上下文"带回给模型，不参与任何判据。
    memory_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_conv_operator
    ON agent_conversations(operator, updated_at DESC);

-- ---------- 写入提案（模型不得直接改库） ----------
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    tool TEXT, args TEXT,
    summary TEXT, risk TEXT DEFAULT '中',
    status TEXT DEFAULT '待确认',           -- 待确认/已执行/已拒绝
    decided_by TEXT, decided_at TEXT, result TEXT,
    created_at TEXT
);

-- ---------- 账号与会话（RBAC） ----------
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE, display_name TEXT,
    role TEXT DEFAULT 'viewer',             -- viewer/recruiter/admin
    password_hash TEXT, salt TEXT,
    active INTEGER DEFAULT 1, created_at TEXT,
    password_changed_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, username TEXT, role TEXT,
    created_at TEXT, expires_at TEXT
);

-- ---------- 向量索引 ----------
CREATE TABLE IF NOT EXISTS embeddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_type TEXT, owner_id INTEGER,
    model TEXT, dim INTEGER, vector BLOB, text_hash TEXT,
    created_at TEXT,
    UNIQUE(owner_type, owner_id, model)
);

-- ---------- 设置 ----------
CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT);

-- ---------- 后台任务（2026-11-13） ----------
-- 导入/收取/分析/发信的进度原来只在进程内存里，刷新页面还能靠内存查，
-- 但**服务重启后任务就彻底消失**。这里落一份快照：启动、进度更新、结束都写，
-- 页面刷新或服务重启后至少能看到"上次跑到哪、为什么中断"，而不是一片空白。
CREATE TABLE IF NOT EXISTS background_tasks (
    task_id TEXT PRIMARY KEY,
    kind TEXT DEFAULT 'general',
    title TEXT DEFAULT '',
    total INTEGER DEFAULT 0,
    done INTEGER DEFAULT 0,
    failed INTEGER DEFAULT 0,
    status TEXT DEFAULT 'running',
    message TEXT DEFAULT '',
    meta_json TEXT,
    data_json TEXT,
    started_at REAL,
    updated_at TEXT,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_bg_tasks_status
    ON background_tasks(status, started_at DESC);

-- ---------- 邮件发送幂等键 ----------
-- 原来幂等表只在 server 进程内存里：服务重启/多 worker/多实例后，
-- 同一 client_request_id 会再次投递 SMTP。邮件不可撤回，必须跨进程持久化。
CREATE TABLE IF NOT EXISTS mail_requests (
    client_request_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    -- queued=已登记未发信；sending=SMTP 进行中；sent=已成功；
    -- failed=确定未发出；unknown=发送中断，无法确认是否已发出（不得自动重发）。
    status TEXT DEFAULT 'queued',
    result_json TEXT,
    error TEXT,
    created_at TEXT,
    updated_at TEXT
);

-- ---------- 招聘届别与年度计划（v4.0.16） ----------
-- 届别是统计边界：招生/校招按“届”走，而不是自然年。
-- 起止日期用于判定“签约时间是否属于本届”，所以必须显式存、且不允许重叠。
CREATE TABLE IF NOT EXISTS recruit_years (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT UNIQUE NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    org_label TEXT DEFAULT '院本部',
    note TEXT DEFAULT '',
    created_at TEXT, updated_at TEXT
);
-- 年度计划按“届别 × 单位 × 学历”唯一。
-- `unit_key` 是归一化后的单位键（去空白/全角半角统一），`unit_name` 保留展示名：
-- 直接用展示名做唯一键的话，“钛所 ”和“钛所”会各建一行，统计就分叉了。
-- `sort_order` 保住 Excel 里的单位顺序，导出不被 id 顺序打乱。
CREATE TABLE IF NOT EXISTS recruit_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year_id INTEGER NOT NULL,
    unit_name TEXT NOT NULL,
    unit_key TEXT NOT NULL,
    sort_order INTEGER DEFAULT 0,
    edu_level TEXT NOT NULL,
    plan_approved INTEGER DEFAULT 0,
    plan_extra INTEGER DEFAULT 0,
    plan_carryover INTEGER DEFAULT 0,
    plan_cancel INTEGER DEFAULT 0,
    note TEXT DEFAULT '',
    created_at TEXT, updated_at TEXT,
    UNIQUE(year_id, unit_key, edu_level)
);
CREATE INDEX IF NOT EXISTS idx_recruit_plans_year ON recruit_plans(year_id);

-- ---------- Agent 建议反馈（Phase 2） ----------
CREATE TABLE IF NOT EXISTS agent_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operator TEXT DEFAULT 'HR',
    rating INTEGER DEFAULT 0,
    action TEXT DEFAULT '',
    candidate_id INTEGER DEFAULT 0,
    session_id TEXT DEFAULT '',
    snippet TEXT DEFAULT '',
    note TEXT DEFAULT '',
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_feedback_time ON agent_feedback(created_at DESC);
-- ---------- 邮件 Agent 分类与待办缓存 ----------
CREATE TABLE IF NOT EXISTS mail_agent_analysis (
    message_id TEXT PRIMARY KEY,
    intent TEXT DEFAULT 'notification',
    intent_label TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    todo_json TEXT DEFAULT '{}',
    source TEXT DEFAULT 'rule',
    candidate_id INTEGER DEFAULT 0,
    candidate_name TEXT DEFAULT '',
    proposal_id INTEGER DEFAULT 0,
    created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_mail_agent_updated ON mail_agent_analysis(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_doc_hash           ON documents(file_hash);
CREATE INDEX IF NOT EXISTS idx_cand_email_bi      ON candidates(email_bidx);
CREATE INDEX IF NOT EXISTS idx_runs_sess          ON agent_runs(session_id, id);
CREATE INDEX IF NOT EXISTS idx_runs_op_ts         ON agent_runs(operator, ts);
CREATE INDEX IF NOT EXISTS idx_prop_status        ON proposals(status, id);
CREATE INDEX IF NOT EXISTS idx_sess_user          ON sessions(username);
CREATE INDEX IF NOT EXISTS idx_sess_exp           ON sessions(expires_at);
"""

# JSON 字段：读出时自动反序列化
_JSON_FIELDS = (
    "reasons", "risks", "hits", "miss", "preferred_hit",
    "breakdown", "aliases", "tool_calls", "args",
    "alerts_json", "metrics_json",
    "extra_json", "ocr_json", "extracted_json",
)


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


# ============================================================
# 连接与迁移
# ============================================================

def _cols(conn: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    except sqlite3.DatabaseError:
        return set()


def _migrate_v01(conn: sqlite3.Connection) -> dict | None:
    """把 v0.1 的扁平 candidates 迁移为 Candidate + Application + Document。

    判定条件：存在 candidates 表但缺少 identity_key 列。
    返回迁移统计；无需迁移时返回 None。
    """
    cols = _cols(conn, "candidates")
    old_cols = _cols(conn, "candidates_v01")
    try:
        _st_row = conn.execute(
            "SELECT value FROM _migration_state WHERE key='v01'").fetchone()
        state = str(_st_row[0]) if _st_row else ""
    except sqlite3.Error:
        state = ""
    if state == "done":
        return None
    resuming = state == "started"
    if resuming:
        # 上次迁移在 RENAME 之后、写完之前中断：从 candidates_v01 继续补齐，
        # 不再因为 candidates 已有 identity_key 而判成“无需迁移”把数据丢在旧表。
        if not old_cols:
            if cols and "identity_key" not in cols:
                resuming = False          # 标记写下后还没来得及 RENAME
            else:
                return None
        elif cols and "identity_key" not in cols:
            return None
        else:
            conn.executescript(SCHEMA)
    if not resuming:
        if not cols or "identity_key" in cols:
            return None
        conn.execute(
            "CREATE TABLE IF NOT EXISTS _migration_state "
            "(key TEXT PRIMARY KEY, value TEXT)")
        conn.execute(
            "INSERT OR REPLACE INTO _migration_state(key,value) VALUES ('v01','started')")
        conn.commit()
        conn.execute("ALTER TABLE candidates RENAME TO candidates_v01")
        if _cols(conn, "audit"):
            conn.execute("ALTER TABLE audit RENAME TO audit_v01")
        conn.executescript(SCHEMA)

    stat = {"candidates": 0, "applications": 0, "documents": 0, "audit": 0}

    from .identity import build_identity_key, normalize_phone  # 延迟导入，避免循环依赖
    from .crypto import blind_index, encrypt

    rows = conn.execute("SELECT * FROM candidates_v01").fetchall()
    id_map: dict[int, int] = {}
    for r in rows:
        d = dict(r)
        contact = d.get("contact")
        try:
            contact = json.loads(contact) if contact else {}
        except (ValueError, TypeError):
            contact = {}
        if not isinstance(contact, dict):
            contact = {}
        phone = contact.get("phone")
        email = contact.get("email")
        key = build_identity_key(d.get("name"), phone, email,
                                 d.get("school"), None)
        pidx = blind_index(phone) if normalize_phone(phone) else None
        eidx = blind_index(email)
        cur = conn.execute(
            """INSERT OR IGNORE INTO candidates
               (identity_key, name, gender, phone_enc, email_enc, phone_bidx, email_bidx,
                edu_level, school, major, years_exp, current_org, source_first,
                first_seen_at, last_active_at, pool_status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'在池',?,?)""",
            (key, d.get("name"), d.get("gender"), encrypt(phone), encrypt(email),
             pidx, eidx, d.get("education"), d.get("school"), d.get("major"),
             d.get("years"), d.get("current_org"), d.get("source", "folder"),
             d.get("created_at"), d.get("updated_at"),
             d.get("created_at"), d.get("updated_at")),
        )
        # 用 rowcount 判断是否真的插入；INSERT OR IGNORE 被忽略时 lastrowid
        # 可能是上一条的旧值，旧写法 `if not cid` 会把不同人映射到同一档。
        if (cur.rowcount or 0) > 0:
            cid = cur.lastrowid
        else:
            found = conn.execute("SELECT id FROM candidates WHERE identity_key = ?", (key,)).fetchone()
            cid = found["id"] if found else None
        if cid:
            id_map[d["id"]] = cid
            stat["candidates"] += 1
            if resuming:
                _prev = conn.execute(
                    "SELECT 1 FROM applications WHERE candidate_id = ? "
                    "AND COALESCE(applied_at,'') = ? AND COALESCE(channel,'') = ? LIMIT 1",
                    (cid, d.get("created_at"), d.get("source", "文件夹"))).fetchone()
                if _prev:
                    # 中断重试时这条投递已迁移过，跳过避免重复投递。
                    continue

        doc_id = None
        if d.get("file_hash"):
            dc = conn.execute(
                """INSERT OR IGNORE INTO documents
                   (file_hash, candidate_id, file_name, file_path, raw_text, text_len,
                    parse_engine, parse_ok, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (d["file_hash"], cid, d.get("file_name"), d.get("file_path"),
                 d.get("raw_text", ""), len(d.get("raw_text") or ""),
                 d.get("extract_mode"), 0 if d.get("extract_mode") == "parse_failed" else 1,
                 d.get("created_at")),
            )
            if (dc.rowcount or 0) > 0:
                doc_id = dc.lastrowid or None
            else:
                _fd = conn.execute(
                    "SELECT id FROM documents WHERE file_hash = ?",
                    (d["file_hash"],)).fetchone()
                doc_id = _fd["id"] if _fd else None
            stat["documents"] += 1

        conn.execute(
            """INSERT INTO applications
               (candidate_id, channel, applied_at, resume_doc_id, score, tier_suggested,
                tier_final, stage, status, note, needs_review, reasons, risks, hits, miss,
                extract_mode, confidence, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?, ?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cid, d.get("source", "文件夹"), d.get("created_at"), doc_id, d.get("score"),
             d.get("tier_suggested"), d.get("tier_final"),
             # 第 8 位是 stage：读配置里的初始档（**不写字面量**——
             # 阶段名改过一次（v1.29.2 新投递→新投递），字面量就会跟着过期）
             d.get("stage") or stages_mod.DEFAULT_STAGE,
             d.get("status") or "待确认",
             d.get("note", ""), d.get("needs_review", 0), d.get("reasons"), d.get("risks"),
             d.get("hits"), d.get("miss"), d.get("extract_mode"), d.get("confidence"),
             d.get("created_at"), d.get("updated_at")),
        )
        stat["applications"] += 1

    if _cols(conn, "audit_v01"):
        for r in conn.execute("SELECT * FROM audit_v01").fetchall():
            d = dict(r)
            new_cid = id_map.get(d.get("candidate_id"))
            conn.execute(
                """INSERT INTO audit_log (entity, entity_id, action, before, after, operator, role, ts)
                   VALUES ('application', ?, ?, ?, ?, ?, 'HR', ?)""",
                (str(new_cid) if new_cid else str(d.get("candidate_id")), d.get("action"),
                 d.get("before", ""), d.get("after", ""), d.get("operator"), d.get("ts")),
            )
            stat["audit"] += 1
    conn.commit()
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS _migration_state "
            "(key TEXT PRIMARY KEY, value TEXT)")
        conn.execute(
            "INSERT OR REPLACE INTO _migration_state(key,value) VALUES ('v01','done')")
        conn.commit()
    except sqlite3.Error:
        pass
    return stat


#: 已完成建表/迁移/补列的库（进程内缓存，key 为绝对路径）。
#: 自检会在同一进程里开另一个库，所以不能只看"有没有初始化过"。
_INITIALIZED: set[str] = set()
_INIT_LOCK = threading.Lock()
#: 每个库最近一次迁移的返回值（按路径），让新连接也能读到
_MIGRATION_BY_PATH: dict[str, dict] = {}


class _PooledConnection(sqlite3.Connection):
    """按线程复用的 SQLite 连接：`close()` 回池而不是真正关闭。

    原来每个请求 `db.connect()` 都新建连接（PRAGMA + 迁移检查约 2ms，
    一个请求里常开 2-4 条）。连接按线程缓存：FastAPI 的同步路由在线程池里跑，
    同一线程的下一个请求直接复用，不再重复开销。

    安全性：归还前强制 `rollback()`，避免把上一个请求未提交的事务/游标
    带给下一个请求；`close()` 被调用两次或线程池已满时才真正关闭。
    """

    _pool_key: tuple | None = None

    def close(self) -> None:                             # noqa: D401
        pool = getattr(_db_pool_local, "by_key", None)
        key = getattr(self, "_pool_key", None)
        # 幂等保护：已在当前线程池里等待复用的连接再被 close() 时直接忽略，
        # 绝不能走下方 super().close() 把池里的活连接关掉导致下个请求崩溃。
        if pool is not None and key is not None and pool.get(key) is self:
            return
        try:
            if self.in_transaction:
                self.rollback()
        except Exception:                                # noqa: BLE001
            pass
        if getattr(self, "_pool_owner", None) != threading.get_ident():
            key = None                      # 跨线程归还：不池化，直接关掉
        if pool is not None and key is not None and key not in pool and len(pool) < 8:
            self.row_factory = sqlite3.Row
            pool[key] = self
            return
        try:
            super().close()
        except Exception:                                # noqa: BLE001
            pass


_db_pool_local = threading.local()


def close_pool(db_path: str | None = None) -> None:
    """真正关闭当前线程连接池中的 SQLite 句柄（供测试清理或备份/替换库文件使用）。"""
    pool = getattr(_db_pool_local, "by_key", None)
    if not pool:
        return
    target = os.path.abspath(db_path) if db_path else None
    for key in list(pool.keys()):
        if target is not None and key[0] != target:
            continue
        conn = pool.pop(key, None)
        if conn is not None:
            try:
                sqlite3.Connection.close(conn)
            except Exception:                            # noqa: BLE001
                pass


def connect(db_path: str, *, check_same_thread: bool = True) -> sqlite3.Connection:
    """打开连接：自动建表、自动迁移 v0.1 数据、自动补列。

    `check_same_thread` 默认 True（sqlite3 原生行为：连接只在创建它的线程里用）。
    **本项目现状（v1.24.8）：分析路径已全部改为串行，每条处理用自己的连接，
    所以调用方不需要传 False。** 参数留着是为了将来若改多进程/线程池时不必改签名。

    **建表/迁移/补列只在进程内第一次打开某个库时做**（v1.13.6）。
    原来每次连接都重跑全套（实测每次 45ms），而列表页对每个候选人开一次连接
    → 10 人 0.5 秒、100 人 4.8 秒。这是"打开人才库要等一下"的根因。

    为什么进程内缓存是安全的：这些操作**幂等**（IF NOT EXISTS / 缺列才 ALTER）；
    进程重启会再跑一遍，新版本加的列与表照常生效；首次并发用锁串行化，
    避免两个线程同时 ALTER 撞车。确需运行期强制重跑时调 `_init_schema(conn)`。
    """
    directory = os.path.dirname(os.path.abspath(db_path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    # 按线程复用连接（见 `_PooledConnection`）。`:memory:` 不池化——
    # 复用同一条内存库连接会让"新连接应该是空库"的语义失真。
    pool_key = None
    conn = None
    if db_path and db_path != ":memory:":
        pool_key = (os.path.abspath(db_path), bool(check_same_thread))
        pool = getattr(_db_pool_local, "by_key", None)
        if pool is None:
            pool = {}
            _db_pool_local.by_key = pool
        conn = pool.pop(pool_key, None)
    if conn is None:
        conn = sqlite3.connect(db_path, check_same_thread=check_same_thread,
                               factory=_PooledConnection)
    conn._pool_key = pool_key
    conn._pool_owner = threading.get_ident()
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # 并发写保护：默认 busy_timeout=0 时，后台巡检正在写与 HR 正在点会直接
    # 抛 database is locked；5 秒等待对本地单文件库足够。
    conn.execute("PRAGMA busy_timeout = 5000")
    # WAL 下 synchronous=NORMAL 已能保证进程崩溃不丢已提交事务，
    # 又比 FULL 少一次 fsync；批量导入/OCR 时差距明显。
    conn.execute("PRAGMA synchronous = NORMAL")
    key = os.path.abspath(db_path)
    if key not in _INITIALIZED:
        with _INIT_LOCK:
            if key not in _INITIALIZED:
                migration = _init_schema(conn)
                if migration:
                    _MIGRATION_BY_PATH[key] = migration
                _INITIALIZED.add(key)
    if key in _MIGRATION_BY_PATH:
        _MIGRATIONS[id(conn)] = _MIGRATION_BY_PATH[key]
    return conn


def schema_info(conn: sqlite3.Connection) -> dict:
    """返回库结构版本与 SQLite 版本，用于启动日志/排障。"""
    try:
        row = conn.execute("SELECT v FROM settings WHERE k='schema_version'").fetchone()
        stored = int(row["v"]) if row and str(row["v"]).isdigit() else None
    except sqlite3.Error:
        stored = None
    return {"schema_version": stored, "current_schema": SCHEMA_VERSION,
            "sqlite": sqlite3.sqlite_version}


def task_upsert(db_path: str, rec: dict) -> None:
    """把后台任务快照写入 `background_tasks`（幂等 upsert）。

    任何失败都只吞掉：任务进度是**辅助可观测信息**，不能因为写日志失败
    把正在跑的收取/分析任务打断。调用方通常会节流，不会每条进度都写。
    """
    if not db_path or not rec.get("task_id"):
        return
    status = str(rec.get("status") or "running")
    finished = rec.get("finished_at") or (now() if status in ("done", "error") else None)
    meta = rec.get("meta") or {}
    data = rec.get("data") or {}
    try:
        conn = connect(db_path)
        try:
            conn.execute(
                """INSERT INTO background_tasks
                   (task_id, kind, title, total, done, failed, status, message,
                    meta_json, data_json, started_at, updated_at, finished_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(task_id) DO UPDATE SET
                     kind=excluded.kind, title=excluded.title,
                     total=excluded.total, done=excluded.done,
                     failed=excluded.failed, status=excluded.status,
                     message=excluded.message, meta_json=excluded.meta_json,
                     data_json=excluded.data_json, started_at=excluded.started_at,
                     updated_at=excluded.updated_at, finished_at=excluded.finished_at""",
                (rec["task_id"], rec.get("kind") or "general", rec.get("title") or "",
                 int(rec.get("total") or 0), int(rec.get("done") or 0),
                 int(rec.get("failed") or 0), status, rec.get("message") or "",
                 json.dumps(meta, ensure_ascii=False),
                 json.dumps(data, ensure_ascii=False),
                 rec.get("started_at"), now(), finished))
            conn.commit()
        finally:
            conn.close()
    except Exception:                                      # noqa: BLE001
        pass


def _task_decode(row: sqlite3.Row) -> dict:
    out = dict(row)
    for k in ("meta", "data"):
        raw = out.pop(k + "_json", None)
        try:
            out[k] = json.loads(raw) if raw else {}
        except (TypeError, ValueError):
            out[k] = {}
    # 兼容进度 API：把 data 里的 report/result 提升到顶层
    for k, v in (out.get("data") or {}).items():
        out.setdefault(k, v)
    return out


def task_get(db_path: str, task_id: str) -> dict | None:
    if not db_path or not task_id:
        return None
    try:
        conn = connect(db_path)
        try:
            row = conn.execute("SELECT * FROM background_tasks WHERE task_id = ?",
                               (task_id,)).fetchone()
            return _task_decode(row) if row else None
        finally:
            conn.close()
    except Exception:                                      # noqa: BLE001
        return None


def task_list(db_path: str, *, kind: str | None = None,
              include_done: bool = False, limit: int = 50) -> list[dict]:
    if not db_path:
        return []
    sql = "SELECT * FROM background_tasks"
    where, args = [], []
    if kind:
        where.append("kind = ?")
        args.append(kind)
    if not include_done:
        where.append("status = 'running'")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY started_at DESC LIMIT ?"
    args.append(int(limit or 50))
    try:
        conn = connect(db_path)
        try:
            return [_task_decode(r) for r in conn.execute(sql, args).fetchall()]
        finally:
            conn.close()
    except Exception:                                      # noqa: BLE001
        return []


def task_mark_interrupted(db_path: str, message: str = "服务重启，任务已中断",
                          stale_seconds: int = 600) -> int:
    """启动时把**确实已经没人更新**的 running 任务标成中断。

    不能无条件把所有 running 都标 error：两个实例共用一个库、或旧进程还没退干净时，
    启动中的新实例会把另一个实例正在跑的任务误伤成「中断」。
    任务执行期间至少每秒会刷新一次 updated_at（进度落库），
    因此只处理超过 `stale_seconds`（默认 10 分钟）没有任何更新的任务。
    """
    if not db_path:
        return 0
    try:
        cutoff = (datetime.now() - timedelta(seconds=max(0, int(stale_seconds)))
                  ).strftime("%Y-%m-%d %H:%M:%S")
        conn = connect(db_path)
        try:
            cur = conn.execute(
                "UPDATE background_tasks SET status='error', message=?, "
                "finished_at=?, updated_at=? "
                "WHERE status='running' AND COALESCE(updated_at, '') <= ?",
                (message, now(), now(), cutoff))
            conn.commit()
            return cur.rowcount or 0
        finally:
            conn.close()
    except Exception:                                      # noqa: BLE001
        return 0


def task_cleanup(db_path: str, days: int = 30) -> int:
    """清理保留期外的后台任务快照（以及配套的邮件幂等键）。

    任务表里存着导入明细（文件名、候选人、路径），长期不清理会变成一份
    绕开候选人 purge 的 PII 残留；同时 report 体积也会让库持续膨胀。
    """
    if not db_path:
        return 0
    try:
        cutoff = (datetime.now() - timedelta(days=max(1, int(days)))
                  ).strftime("%Y-%m-%d %H:%M:%S")
        conn = connect(db_path)
        try:
            cur = conn.execute(
                "DELETE FROM background_tasks "
                "WHERE status IN ('done', 'error') "
                "AND COALESCE(finished_at, updated_at, '') <= ?", (cutoff,))
            n = cur.rowcount or 0
            # 幂等键与任务同寿命：任务记录清掉后，旧键继续留着会让前端
            # 得到一个「已发送」但其实没有任务可查的回应。
            conn.execute("DELETE FROM mail_requests WHERE COALESCE(created_at, '') <= ?",
                         (cutoff,))
            conn.commit()
            return n
        finally:
            conn.close()
    except Exception:                                      # noqa: BLE001
        return 0


def _mail_request_row(conn: sqlite3.Connection, req_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM mail_requests WHERE client_request_id = ?",
        (req_id,)).fetchone()
    return dict(row) if row else None


def mail_request_begin(db_path: str, req_id: str, task_id: str,
                       status: str = "queued") -> dict:
    """原子登记/读取发信请求。返回当前状态，调用方据此决定是否真的发信。

    `status` 传 `queued`（异步任务即将创建）或 `sending`（同步接口马上发）。
    只有 `queued` 状态允许被新的异步请求接管：旧进程可能在
    「登记成功、后台任务还没建出来」的瞬间崩掉，此时 SMTP 一定还没开始，
    接管是安全的；`sending` 绝不能接管，否则可能重复发信。

    返回 `{"created": bool, "status": str, "task_id": str,
            "result": dict|None, "error": str, "takeover": bool}`。
    """
    req_id = str(req_id or "").strip()
    if not req_id:
        return {"created": True, "status": status, "task_id": task_id,
                "result": None, "error": "", "takeover": False}
    conn = connect(db_path)
    try:
        begin_immediate(conn)
        row = _mail_request_row(conn, req_id)
        if not row:
            conn.execute(
                "INSERT INTO mail_requests "
                "(client_request_id, task_id, status, created_at, updated_at) "
                "VALUES (?,?,?,?,?)",
                (req_id, task_id, status, now(), now()))
            conn.commit()
            return {"created": True, "status": status, "task_id": task_id,
                    "result": None, "error": "", "takeover": False}
        st = str(row.get("status") or "").strip() or "unknown"
        if status == "queued" and st == "queued":
            cur = conn.execute(
                "UPDATE mail_requests SET task_id = ?, status = 'queued', "
                "updated_at = ? WHERE client_request_id = ? AND status = 'queued'",
                (task_id, now(), req_id))
            if (cur.rowcount or 0) == 1:
                conn.commit()
                return {"created": True, "status": "queued", "task_id": task_id,
                        "result": None, "error": "", "takeover": True}
        conn.rollback()
        result = None
        if row.get("result_json"):
            try:
                result = json.loads(row["result_json"])
            except (ValueError, TypeError):
                result = None
        return {"created": False, "status": st,
                "task_id": str(row.get("task_id") or ""),
                "result": result, "error": str(row.get("error") or ""),
                "takeover": False}
    except Exception:
        try:
            conn.rollback()
        except Exception:                                    # noqa: BLE001
            pass
        raise
    finally:
        conn.close()


def mail_request_get(db_path: str, req_id: str) -> dict | None:
    """读一条发信请求（只读，不会触发接管）。"""
    req_id = str(req_id or "").strip()
    if not req_id:
        return None
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM mail_requests WHERE client_request_id = ?",
            (req_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def reconcile_mail_tasks(db_path: str) -> int:
    """启动时把 `mail_requests` 的最终状态对账到 `background_tasks` 快照。

    崩溃可能发生在「SMTP 已成功、mail_requests 已写 sent」与「任务快照写 done」
    之间；启动时 `task_mark_interrupted` 会把任务标成 error，前端就会误报
    “发送失败”。这里按幂等表纠正：sent → task done + result；
    unknown/failed → task error + 明确的 result.status。
    """
    conn = connect(db_path)
    try:
        rows = conn.execute("SELECT * FROM mail_requests").fetchall()
    finally:
        conn.close()
    fixed = 0
    for row in rows:
        d = dict(row)
        tid = str(d.get("task_id") or "")
        st = str(d.get("status") or "")
        if not tid or st not in ("sent", "unknown", "failed"):
            continue
        t = task_get(db_path, tid)
        if not t:
            continue
        result = None
        if d.get("result_json"):
            try:
                result = json.loads(d["result_json"])
            except (TypeError, ValueError):
                result = None
        data = dict(t.get("data") or {})
        changed = False
        if st == "sent" and result is not None:
            if t.get("status") != "done":
                t["status"] = "done"
                t["message"] = "邮件已发送"
                t["done"] = 1
                changed = True
            if data.get("result") != result:
                data["result"] = result
                changed = True
        elif st in ("unknown", "failed") and t.get("status") == "error":
            want = {"ok": False, "status": st,
                    "error": d.get("error") or ("发送结果未知" if st == "unknown"
                                                else "发送失败")}
            if data.get("result") != want:
                data["result"] = want
                changed = True
        if not changed:
            continue
        task_upsert(db_path, {
            "task_id": tid, "kind": t.get("kind") or "mail",
            "title": t.get("title") or "发送邮件",
            "total": t.get("total") or 1, "done": t.get("done") or 0,
            "failed": t.get("failed") or 0,
            "status": t.get("status") or "error",
            "message": t.get("message") or "",
            "meta": t.get("meta") or {}, "data": data,
            "started_at": t.get("started_at"),
        })
        fixed += 1
    return fixed


def mail_request_mark_sending(db_path: str, req_id: str, task_id: str) -> bool:
    """把请求从 queued 推到 sending。返回 False 表示已被别的任务接管/已结束。"""
    req_id = str(req_id or "").strip()
    if not req_id:
        return True
    conn = connect(db_path)
    try:
        cur = conn.execute(
            "UPDATE mail_requests SET status = 'sending', updated_at = ? "
            "WHERE client_request_id = ? AND task_id = ? "
            "AND status IN ('queued', 'sending')",
            (now(), req_id, task_id))
        conn.commit()
        return (cur.rowcount or 0) == 1
    finally:
        conn.close()


def mail_request_finish(db_path: str, req_id: str, task_id: str,
                        status: str, *, result: dict | None = None,
                        error: str = "") -> bool:
    """落最终状态。只允许当前 task 写，避免旧任务覆盖新任务。"""
    req_id = str(req_id or "").strip()
    if not req_id:
        return True
    conn = connect(db_path)
    try:
        payload = json.dumps(result, ensure_ascii=False) if result is not None else None
        cur = conn.execute(
            "UPDATE mail_requests SET status = ?, result_json = ?, error = ?, "
            "updated_at = ? WHERE client_request_id = ? AND task_id = ?",
            (status, payload, error or "", now(), req_id, task_id))
        conn.commit()
        return (cur.rowcount or 0) == 1
    finally:
        conn.close()


def mail_requests_mark_stale(db_path: str) -> int:
    """服务启动时收口上次进程遗留的请求。

    `queued` 一定还没开始 SMTP → 记为 failed（可以重新发起）；
    `sending`/旧版空状态 → unknown（可能已经发出，绝不能自动重发）。
    """
    conn = connect(db_path)
    try:
        cur1 = conn.execute(
            "UPDATE mail_requests SET status = 'failed', "
            "error = COALESCE(NULLIF(error,''), '服务重启，邮件未发出'), updated_at = ? "
            "WHERE status = 'queued'", (now(),))
        cur2 = conn.execute(
            "UPDATE mail_requests SET status = 'unknown', "
            "error = COALESCE(NULLIF(error,''), '服务重启，发送结果未知'), updated_at = ? "
            "WHERE status IN ('sending', 'claimed') OR status IS NULL OR status = ''",
            (now(),))
        conn.commit()
        return (cur1.rowcount or 0) + (cur2.rowcount or 0)
    finally:
        conn.close()


def _rename_legacy_stage(conn: sqlite3.Connection) -> int:
    """v4.0.9：阶段「全部简历」改名为「新投递」，把**存量投递**一并改过来。

    不改的话，老库里几百条投递的 stage 还是旧名字，而新的阶段清单里没有它
    → 它们会落进"认不出的历史值"，界面按阶段筛「新投递」时一条都筛不到。
    幂等：没有旧值就是 0 行。
    """
    try:
        cur = conn.execute(
            "UPDATE applications SET stage = ? WHERE TRIM(stage) = ?",
            ("新投递", "全部简历"))
        n = cur.rowcount or 0
    except sqlite3.OperationalError:
        return 0
    if n:
        print(f"[migrate] 阶段改名：{n} 条投递 全部简历 → 新投递")
    return n


def _init_schema(conn: sqlite3.Connection) -> dict | None:
    """建表 + 迁移 + 补列（每个库在每个进程里执行一次）。

    补列必须早于 executescript：SCHEMA 里的 `CREATE INDEX ... ON jobs(active, id)`
    依赖新增列，而 CREATE TABLE IF NOT EXISTS 不会给老表加列。
    executescript 之后要**再补一次**：全新库第一遍跑补列时表还不存在
    （`ALTER TABLE` 会因"表不存在"跳过），建表之后这一遍才真正补得上。
    **新列仍必须同时写进 SCHEMA** —— 这里只是兜底，不是"可以不写建表语句"的许可
    （教训见缺陷 #39）。
    """
    migration = _migrate_v01(conn)
    _ensure_columns(conn)
    _ensure_schema_columns(conn)      # v2.2.4：按 SCHEMA 补齐缺的列
    _exec_schema(conn)
    _ensure_columns(conn)
    _ensure_extra_indexes(conn)       # v4.0.16：索引依赖 _ADD 补出来的列
    _rename_legacy_stage(conn)        # v4.0.9：全部简历 → 新投递
    # v6.6.11：清掉**陈旧**的 queued/running（进程异常退出遗留），否则界面会
    # 永远停在「分析中」。只清 30 分钟以前的：CLI/备份工具也会打开同一个库，
    # 它们启动时若把服务进程**正在跑**的分析状态清掉，界面就会显示错误状态。
    try:
        conn.execute(
            "UPDATE applications SET insight_state = NULL "
            "WHERE insight_state IN ('queued', 'running') "
            "AND (updated_at IS NULL OR updated_at < "
            "     datetime('now', 'localtime', '-30 minutes'))")
    except sqlite3.Error:
        pass
    # v6.6.13：录用函只保留日期（历史 datetime 值截断到天）。
    try:
        conn.execute(
            "UPDATE applications SET offer_sent_at = substr(offer_sent_at, 1, 10) "
            "WHERE offer_sent_at IS NOT NULL AND length(offer_sent_at) > 10")
    except sqlite3.Error:
        pass
    # v6.6.11：老库回填。新列刚加上时所有历史投递的 insight_at 都是空，
    # 但 `candidate_insights` 里其实早就有模型分析记录（model 非空）——
    # 不回填的话，升级后第一次取消归岗/改岗位，这些"明明分析过"的人
    # 又会被显示成「待分析」。只回填空值，不覆盖已有时间。
    try:
        conn.execute(
            """UPDATE applications SET insight_at = (
                   SELECT i.created_at FROM candidate_insights i
                    WHERE i.application_id = applications.id
                      AND COALESCE(i.model, '') != ''
                    ORDER BY i.id DESC LIMIT 1)
               WHERE insight_at IS NULL
                 AND EXISTS (SELECT 1 FROM candidate_insights i
                              WHERE i.application_id = applications.id
                                AND COALESCE(i.model, '') != '')""")
    except sqlite3.Error:
        pass
    # 记录结构版本（不是完整迁移框架，但排障时能知道库是哪一版）。
    conn.execute(
        "INSERT INTO settings(k, v) VALUES('schema_version', ?) "
        "ON CONFLICT(k) DO UPDATE SET v=excluded.v",
        (str(SCHEMA_VERSION),))
    conn.commit()
    return migration


def _split_schema(sql: str) -> list[str]:
    """把 SCHEMA 切成单条语句，**但不切断 CREATE TRIGGER 的 BEGIN…END 体**。

    为什么不能用 `SCHEMA.split(";")`（v3.0.2 修）：触发器的函数体里本来就有 `;`
        CREATE TRIGGER ... FOR EACH ROW
        BEGIN
            UPDATE meta_counters SET v = v + 1 WHERE k = '...';   ← 这个分号
        END;
    粗暴按 `;` 切会把 `BEGIN … UPDATE …` 和 `END` 拆成两条，
    执行时抛 `cannot commit - no transaction is active`（实测），**启动直接失败**。
    """
    out: list[str] = []
    buf: list[str] = []
    in_trigger = False
    for line in sql.splitlines():
        buf.append(line)
        head = " ".join(buf).strip().upper()
        if not in_trigger and head.startswith("CREATE TRIGGER"):
            in_trigger = True
        if in_trigger:
            # 触发器以单独一行 END; 收尾
            if line.strip().upper().startswith("END"):
                out.append("\n".join(buf).strip())
                buf = []
                in_trigger = False
            continue
        if line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip()
            if stmt and stmt != ";":
                out.append(stmt)
            buf = []
    tail = "\n".join(buf).strip()
    if tail:
        out.append(tail)
    return out


def _exec_schema(conn: sqlite3.Connection) -> None:
    """执行 SCHEMA，但**建索引/触发器失败不许炸**。

    为什么：SCHEMA 末尾的 `CREATE INDEX ... ON 表(列)` 在旧库缺列时会失败。
    索引只是查询加速，缺列时跳过它就行 —— 但原来 `executescript` 一失败
    整个程序就起不来（"no such column: candidate_id"，启动直接中止）。
    建表失败仍然要炸：那是真出错了。
    """
    for st in _split_schema(SCHEMA):
        try:
            conn.execute(st)
        except sqlite3.Error as exc:
            up = st.upper()
            if up.startswith("CREATE INDEX"):
                continue                  # 索引建不出来：跳过，不影响启动
            if up.startswith("CREATE TRIGGER"):
                continue                  # v3.0.2：触发器建不出来也不该拦住启动
            raise
    # v3.0.2：给别名修订计数器补初值。**必须用 INSERT OR IGNORE**（幂等）——
    # 这条记录被触发器引用，缺了它 `_skill_alias_index` 会拿不到版本戳。
    try:
        conn.execute(
            "INSERT OR IGNORE INTO meta_counters (k, v) VALUES ('skills_alias_rev', 0)")
    except sqlite3.Error:
        pass


#: SCHEMA 里每张表应有的列：{表名: [(列名, 可用于 ALTER ADD COLUMN 的定义)]}。
#: 解析一次缓存起来。
_SCHEMA_COLUMNS: dict | None = None

_CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)\s*\((.*?)\n\);",
    re.IGNORECASE | re.DOTALL,
)


def _schema_columns() -> dict:
    """从 SCHEMA 解析出"每张表应该有哪些列"。

    为什么需要：SCHEMA 末尾是一堆 `CREATE INDEX ... ON 表(列)`。
    旧库里那张表要是**缺这一列**（版本更老时还没有），
    建索引就会炸 "no such column"，**整个程序起不来**（实测）。
    先按 SCHEMA 把列补齐，索引才建得出来。
    """
    global _SCHEMA_COLUMNS
    if _SCHEMA_COLUMNS is not None:
        return _SCHEMA_COLUMNS
    out: dict = {}
    for m in _CREATE_TABLE_RE.finditer(SCHEMA):
        table = m.group(1)
        body = m.group(2)
        cols = []
        for raw in body.split("\n"):
            line = raw.strip().rstrip(",")
            if not line:
                continue
            up = line.upper()
            # 表级约束，不是列
            if up.startswith(("PRIMARY KEY", "UNIQUE", "FOREIGN KEY", "CHECK",
                              "CONSTRAINT")):
                continue
            mm = re.match(r"(\w+)\s+(.*)$", line)
            if not mm:
                continue
            name, decl = mm.group(1), mm.group(2).strip()
            # SQLite 不允许 ADD COLUMN 带 PRIMARY KEY / UNIQUE
            if "PRIMARY KEY" in decl.upper() or "UNIQUE" in decl.upper():
                continue
            cols.append((name, decl))
        if cols:
            out[table] = cols
    _SCHEMA_COLUMNS = out
    return out


def _ensure_schema_columns(conn: sqlite3.Connection) -> None:
    """按 SCHEMA 给已存在的表补齐缺失的列。"""
    for table, cols in _schema_columns().items():
        try:
            have = {str(r[1]).lower()
                    for r in conn.execute(f'PRAGMA table_info("{table}")')}
        except sqlite3.Error:
            continue
        if not have:
            continue                      # 表还不存在 → 交给 executescript 建
        for name, decl in cols:
            if name.lower() in have:
                continue
            try:
                conn.execute(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {decl}')
            except sqlite3.Error:
                pass                      # 补不上就算了，索引会跳过它


def _ensure_extra_indexes(conn: sqlite3.Connection) -> None:
    """补建依赖 `_ADD` 新列的索引。

    为什么不能直接写进 SCHEMA：`_exec_schema` 在 `_ensure_columns` **之前**跑，
    而全新库的 `applications` 建表语句里没有 `outcome`/`signed_at`（它们是
    v1.29 的补列），索引会报 `no such column` 并被 `_exec_schema` 跳过 ——
    结果是“全新库永远没有这条索引”。放到补列之后再建，才是真的两条路径都生效。
    """
    for st in (
        "CREATE INDEX IF NOT EXISTS idx_app_signed "
        "ON applications(outcome, signed_at)",
        "CREATE INDEX IF NOT EXISTS idx_prop_dedup "
        "ON proposals(dedup_key, status)",
    ):
        try:
            conn.execute(st)
        except sqlite3.Error:
            pass


def _ensure_columns(conn: sqlite3.Connection) -> None:
    """为已存在的旧表补上后加列（幂等）。

    SQLite 的 `CREATE TABLE IF NOT EXISTS` 不会给已存在的表加列，
    因此新增列必须靠 `ALTER TABLE ... ADD COLUMN` 显式补齐，
    否则升级后的老库会缺列、在运行到查询时才报 `no such column`。
    """
    _ADD = {
        # 首次登录/管理员重置后强制改密（v6.0.0 审查 O11）。
        "users": {
            "must_change_password": "INTEGER DEFAULT 0",
            "password_changed_at": "TEXT",
        },
        # 毒邮件隔离：连续失败达到上限后转死信，游标越过它，但不丢台账。
        "email_messages": {
            "retry_count": "INTEGER DEFAULT 0",
            "dead_letter": "INTEGER DEFAULT 0",
            "dead_at": "TEXT",
            # 白名单外/超限等未收取附件的可追溯清单（JSON）。
            "attachment_skipped_json": "TEXT",
            "uidvalidity": "TEXT",
        },
        # 发信幂等状态机：老库只有 client_request_id/task_id，补状态与结果。
        # ⚠️ status 不加 DEFAULT 'queued'：老行补列后必须是 NULL（未知），
        # 由启动收口标成 unknown；若默认成 queued 会被当成“还没发”，
        # 老版本已经发出去的邮件就可能被重发。
        "mail_requests": {
            "status": "TEXT",
            "result_json": "TEXT",
            "error": "TEXT",
            "updated_at": "TEXT",
        },
        "jobs": {
            "dept_id": "INTEGER",
            "active": "INTEGER DEFAULT 1",
            # v1.29.6（业务方 2026-10-16）：招聘数量（招聘需求，计划招几人）。
            # 纯管理信息，不参与归岗/判档；NULL=未填。
            "headcount": "INTEGER",
        },
        # 候选人软归档（v1.4 试用反馈）：归档后不再出现在人才库与检索，
        # 集中在「归档」页展示，可随时取消——不是删除，历史投递全保留。
        "candidates": {
            "archived_at": "TEXT",
            # v1.11：专业归一（学科目录条目）与其来源（catalog/模型归一）。
            # 规则归不出来时由模型在目录里选一个**真实存在**的条目（major_llm），
            # 打分仍由 tier.grade 的规则完成——模型只做归一，不做决定。
            "major_canonical": "TEXT",
            "major_via": "TEXT",
            # v1.8.5：毕业时间（YYYY-MM 或 YYYY）。校招场景要靠它判"应届/往届未就业"，
            # 光看工作年限不够——去年毕业还没参加工作的人，年限是 0，身份却不是应届。
            "grad_date": "TEXT",
            # v1.29.4（业务方 2026-10-16）：是否仍在读（1/0）。硕士「2024.9-至今」
            # 这类没毕业的学生不能被本科毕业年份判成"往届未就业"；在读按应届处理。
            "in_school": "INTEGER",
            # v1.17：奖学金/荣誉/论文/专利
            "honors_json": "TEXT",
            # v5.1.1：证书（资格类，如中级职称/PMP/注册安全工程师）
            "certificates_json": "TEXT",
            # v4.0.18：AI 提炼的项目经历（不是简历原文，缓存避免每次打开档案都调模型）。
            # NULL = 还没提炼过；"[]"/空对象 = 已提炼但没有项目，界面不显示该区块。
            "projects_json": "TEXT",
            # v1.25.7：人工备注（HR 工作记录：沟通印象/内推关系/谈薪情况……），不参与档位判定
            "note": "TEXT",
            # v2.0.4：从简历原件里抽出来的证件照（相对 BASE 的路径，如 data/avatars/12.jpg）。
            # 三态：NULL=还没试过（首次渲染懒抽一次）｜"-"=试过、没有可用照片（不再重试）｜其他=有图。
            # 抽错是真实风险（logo/架构图/整页缩略图），所以卡片上照片只是叠加层，
            # 抽不到或被删掉都自动回落到"姓首字"；档案页可重新抽取/去掉。
            "avatar_path": "TEXT",
            # v1.27：英语等级。存**原文表述**（如「大学英语六级」「CET-4」）
            # 而不是归一后的档位——归一交给 `pipeline/extract.cet_level()`，
            # 这样将来加「英语专业八级」「雅思」时不用改库、也不用迁移老数据。
            # 空串/None = 简历里没写（界面显示为"—"，筛选时算"未提供"而非"没有证书"）。
            "cet": "TEXT",
            # v1.29：第一学历（本科）院校。**与 `school` 是两件事**：
            # `school` 只存一所学校，也就是最高学历那所；而"本科985/本科211"
            # 要的是**本科就读院校**。拿 school 当第一学历用，会把"本科双非、
            # 硕士985"的人筛进「本科985」名单 —— 而 HR 是拿这个名单做取舍的，
            # 筛错人比筛不到人严重得多。
            # 抽不到就留空 → 筛选里单列「未识别」一档（与"不满足"严格分开，
            # 否则 HR 会把"没识别出来"当成"不是985"）。
            "first_degree_school": "TEXT",
            # v1.29.2：**完整学历院校经历**（业务方要求「本科什么学校、硕士什么学校、
            # 博士什么学校」在分析结果里完整体现）。
            # 存 JSON 数组字符串：[{"degree":"本科","school":"…","major":"…"}, …]。
            # 为什么不用现成的 `school` + `first_degree_school` 两个字段拼：
            # 那是"最高 + 本科"两段，**中间的研究生段（硕士/博士）就丢了**，
            # 而 HR 看一个人的学校水平时恰恰会顺着学历一路看下去。
            # 存 JSON 而不是建子表：一段教育经历只随简历抽取一次、只读不编辑，
            # 建表会带来主键/级联/合并不必要的复杂度；读时 `json.loads` 一次即可。
            "edu_history": "TEXT",
            # v6.3.8：工作经历起止时间（LLM 抽取：org/title/start/end）。
            # 只用于时间线检查（在读期间工作、教育断档期间是否工作），不参与评分。
            "work_history_json": "TEXT",
        },
        # v1.5：待指定投递的「建议岗位」（轮询在招岗位取最适者，只建议不归岗）
        "applications": {
            "suggested_job_id": "INTEGER",
            # v1.13.2：建议岗位的**模型判断理由**。存下来是为了让列表/卡片直接读库展示，
            # 不必每次刷新都重新问模型（实测：一次 6-8 秒且烧 token）。
            "suggested_job_reason": "TEXT",
            # v1.13.6：合并时记下"这条原本属于谁"，否则撤销合并无法把投递搬回去
            "merged_from_candidate": "INTEGER",
            # v1.8：阶段变更时间——停滞提醒（超期未推进）需要一个可比较的时间戳，
            # 靠 audit_log 推导太脆（人工改阶段、批量导入都可能缺审计）
            "stage_changed_at": "TEXT",
            # v1.17：奖学金/荣誉/论文/专利（规则抽取 + 原文片段）
            "honors_json": "TEXT",
            # ---- v1.29：面试与录用流程 ----
            # 结论标签（取值受阶段约束，见 app/stages.py 的 outcomes_of）：
            # `已面试` → 不录用；`已发放offer` → 已签约 / 拒签；其余阶段为空。
            # 注意**没有「拟录用」**：业务方裁定「拟录用 ≡ 待发offer」，
            # 它就是那个阶段本身，不再另打一个标签（否则"阶段+标签"两处都能表达同一件事）。
            "outcome": "TEXT",
            # 面试单位（＝面试部门）。初筛通过阶段由 HR 登记；发面试邀请时自动带出，
            # 发信成功后再以**邮件实际值**为准回写（候选人被告知的是邮件里那个单位）。
            "interview_unit": "TEXT",
            # 面试日期/时段/方式：**发面试邀请邮件成功那一刻**从邮件的运行时变量里捕获，
            # 不是"HR 点了推进按钮那天"。两者能差好几天（提前一周发邀请是常态）。
            # 存两个字段（日期 / 时段原文）而不是一个拼好的串：改时段不必重填日期，
            # 且导出时要显示到分钟，拼串后还得再拆一次。
            "interview_date": "TEXT",
            "interview_slot": "TEXT",
            "interview_mode": "TEXT",
            # v4.5.1：面试地点（会议室 / 线上会议链接）。发面试邀请时从模板变量回写，
            # 也可在档案里手工填写；日程卡片与导出的「面试地点」列直接读这里。
            "interview_place": "TEXT",
            # 进入「已面试」阶段的时刻。**只用于圈定"曾到过已面试"的导出行集**，
            # 不参与展示。为什么不能用 interview_date 代替：面试日期在**邀约时**就有了
            # （待面试阶段），而"到底面了没有"要等面试完成 —— 用日期当标记会把
            # "被邀约但没来"的人算进已面试台账；反过来用进阶段时间当面试日期，
            # HR 看到的就是"我点按钮那天"，不是面试安排。
            "interviewed_at": "TEXT",
            # 录用接收函发出时刻：**发信成功后系统自动写**，绝不手工填。
            "offer_sent_at": "TEXT",
            # 以下三项由人事处人工维护（业务方明确要求「入职最后期限」也手工填）
            "signed_at": "TEXT",
            "onboard_deadline": "TEXT",
            "onboard_status": "TEXT",
            # v4.0.16：录用单位（招聘进度表的归属维度）。
            # 与 interview_unit 分开：面试单位是“谁面的人”，录用单位是“谁签的人”，
            # 校招里两者常常不同（统一面试、分单位录用）。为空 → 进度表进“待归属”，
            # 不按面试单位猜。
            "hire_unit": "TEXT",
            # v4.0.17：签约情况（未签约/已签约/拒签/毁约），与面试结论 outcome 分开。
            # 过去“已签约/拒签”占用 outcome，导致签约后看不到面试结论（拟录用）；
            # 现在 outcome 只放面试结论，签约状态单独一列，招聘进度按这一列同步。
            "sign_status": "TEXT",
            # v6.6.11：大模型分析状态（见 SCHEMA 里的说明）。
            # insight_at 是"到底分析过没有"的唯一凭据：归岗/改岗位/取消归岗都**不清它**，
            # 所以「待分析」只留给真正从没进过大模型的人。
            "insight_at": "TEXT",
            "insight_state": "TEXT",
        },
        # v5.2：在职人员档案的完整入职登记表字段（老库由这里补列）。
        "employees": {
            "former_name": "TEXT", "ethnicity": "TEXT",
            "political_status": "TEXT", "marital_status": "TEXT",
            "native_place": "TEXT", "household_address": "TEXT",
            "health_status": "TEXT", "emergency_relation": "TEXT",
            "professional_title": "TEXT", "foreign_language": "TEXT",
            "computer_skill": "TEXT", "personnel_file_location": "TEXT",
            "self_evaluation": "TEXT", "education_json": "TEXT",
            "work_history_json": "TEXT", "family_json": "TEXT",
            "certificates_json": "TEXT",
            "avatar_path": "TEXT",
        },
        # v1.29：模板用途。**必须显式存**而不是按模板名判断 ——
        # 模板名 HR 随时会改（「初面邀约」改成「面试通知」），按名字匹配的话
        # 改个名"发信自动回写面试信息"就静默失效了。用途是结构化的，改名字不影响。
        # interview_invite=面试邀约（回写面试日期/时段/单位/方式）；offer=录用相关（回写 offer_sent_at）
        "mail_templates": {
            "kind": "TEXT DEFAULT 'other'",
        },
        # v1.13.6：合并来源。documents 也要有——老库不会因为 CREATE TABLE 补列，
        # 没有这一列时拆分只能"如实说明搬不回"，等于白拆。
        "documents": {
            "merged_from_candidate": "INTEGER",
            # 敏感字段清洗结果（v1.23.4）：{"民族": 1, "婚育": 2} —— 送进模型**之前**
            # 被剔除的内容与条数。原来只在内存里算出来就丢了，HR 看不到
            # "到底哪些信息没给模型看"，而这恰恰是隐私红线要能被核查的地方。
            # 注意：这个字典**只能有一份 documents 键**，重复会互相覆盖（踩过）。
            "sensitive_found": "TEXT",
            # v1.27：附件性质 'resume'（简历，参与解析与建档） / 'other'（其他附件，
            # 随简历一起收下但**不进人才库、不参与解析**）。
            # 为什么需要：求职邮件常在简历之外还带作品集、成绩单、证书扫描件、
            # 身份证/学位证照片。过去这些一律走完整入库链路 —— 它们解析不出
            # 姓名电话，会被当成一个"解析失败的新人"塞进人才库（实测：多附件邮件
            # 一次能凭空多出好几个人）。现在只归档、展示在档案里，不建档。
            # 默认 'resume'：老库全是简历，不回填成 other 就等于把老附件全变附件。
            "kind": "TEXT DEFAULT 'resume'",
        },
        # v4.3.3：模型的思考过程（MiMo/DeepSeek 的 reasoning_content）。
        # 单独一列，不塞进 answer：答复会被复制、检索、导出，思维链只是回放材料。
        # 老库由 `_ensure_columns` 自动补列，无需手工迁移。
        "agent_runs": {
            "thinking": "TEXT",
            "context_json": "TEXT",
            "cache_hit_tokens": "INTEGER DEFAULT 0",
            "cache_reported": "INTEGER DEFAULT 0",
            # v5.1.4：上下文治理/运行指标（老库由这里补列）
            "tool_tokens": "INTEGER DEFAULT 0",
            "tool_ratio": "REAL DEFAULT 0",
            "tool_calls_count": "INTEGER DEFAULT 0",
            "tool_errors": "INTEGER DEFAULT 0",
            "tool_error_rate": "REAL DEFAULT 0",
            "context_budget": "INTEGER DEFAULT 0",
            "context_trimmed": "INTEGER DEFAULT 0",
            "alert_level": "TEXT DEFAULT ''",
            "alerts_json": "TEXT",
            "metrics_json": "TEXT",
        },
        "agent_conversations": {
            "memory_json": "TEXT",
        },
        # v1.8 主动提案：区分「HR 问出来的」与「系统自己发现的」。
        # 两者的确认流、留痕、执行路径完全一致，只有来源不同——
        # 界面上要能分开看，否则 HR 无法判断该对哪些多一分警惕。
        "proposals": {
            "source": "TEXT DEFAULT 'hr_asked'",
            "dedup_key": "TEXT",
        },
        # v1.11：模型提炼的「业务方向」（如 材料工艺 / 后端开发），与专业方向互补：
        # 专业=学历背景，业务=实际干过的事。入库自动分析产出，卡片与档案展示。
        "candidate_insights": {
            "business_direction": "TEXT",
        },
    }
    # v1.24.4：`_ADD` 里同一个表出现**两次**会被 Python 静默合并成一个——
    # 后写的键覆盖先写的，于是"我明明加了列、迁移却没生效"。
    # 实测踩过（`documents.sensitive_found` 就是这么丢的，症状是运行时才报
    # `no such column`，而代码看着完全正常）。这里直接在迁移前检查源码文本，
    # 把重复变成**启动期**的明确报错，而不是等某条 SQL 炸掉才发现。
    # 注意必须读**源码**：dict 里已经没有重复键了（重复只存在于源码中）。
    _ADD_SRC = ""
    try:
        import pathlib
        _txt = pathlib.Path(__file__).read_text(encoding="utf-8")
        _i = _txt.index("_ADD = {")
        _ADD_SRC = _txt[_i:_txt.index("\n    }", _i)]
    except Exception:                                        # noqa: BLE001
        _ADD_SRC = ""            # 取不到就跳过检查，不因此拦住启动

    for table, cols in _ADD.items():
        have = _cols(conn, table)
        if not have:
            continue
        for col, ddl in cols.items():
            if col not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

    # v1.24.4：`_ADD` 里同一个表出现**两次**会被 Python 静默合并成一个——
    # 后写的键覆盖先写的，于是"我明明加了列、迁移却没生效"。
    # 实测踩过（documents.sensitive_found 就是这么丢的，症状是运行时报
    # `no such column`，而代码看着完全正常）。这里直接把重复变成启动期断言，
    # 而不是等到某条 SQL 炸掉才发现。
    _seen_tables: set[str] = set()
    for table in re.findall(r'^\s{8}"(\w+)":\s*\{', _ADD_SRC, re.M):
        if table in _seen_tables:
            raise RuntimeError(
                # 措辞里**别写成"模块名 . _ADD"那种点号形式**：自检的静态调用面检查
                # 会把它当成一次属性调用，而 `_ADD` 是本函数内的局部变量、不在
                # `dir(db)` 里，于是年年报一条假警。只写「_ADD」即可。
                f"_ADD 里表 {table!r} 出现了两次：同名键会互相覆盖，"
                f"导致新增的列不迁移。请把同一个表的列合并到同一个键下。")
        _seen_tables.add(table)


# sqlite3.Connection 不允许挂自定义属性，故用模块级字典暂存迁移报告
_MIGRATIONS: dict[int, dict] = {}


def migration_report(conn: sqlite3.Connection) -> dict | None:
    """取出并清除本次连接的迁移报告（用完即抛，避免 id 复用误报）。"""
    return _MIGRATIONS.pop(id(conn), None)


def _json_obj(raw):
    """把 TEXT 列里的 JSON 对象还原成 dict。

    `jobs.jd_json` 落库时是 `json.dumps` 出来的文本，直接用会让调用方
    在 `jd.get(...)` 上炸出 `'str' object has no attribute 'get'`。
    坏数据/非对象一律给空 dict，保证调用方不用判空。
    """
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            v = json.loads(raw)
            return v if isinstance(v, dict) else {}
        except (ValueError, TypeError):
            return {}
    return {}


def _decode(d: dict) -> dict:
    if "jd_json" in d:
        d["jd_json"] = _json_obj(d["jd_json"])
    for k in _JSON_FIELDS:
        if k in d and isinstance(d[k], str):
            try:
                d[k] = json.loads(d[k])
            except (ValueError, TypeError):
                d[k] = ({} if k in ("breakdown", "args", "alerts_json", "metrics_json",
                                    "extra_json", "ocr_json", "extracted_json")
                        else [])
    for k in ("needs_review", "has_attachment", "processed", "active", "blind", "verified", "parse_ok"):
        if k in d and d[k] is not None:
            d[k] = bool(d[k])
    return d


def _row(r: sqlite3.Row | None) -> dict | None:
    return _decode(dict(r)) if r else None


# ============================================================
# 部门
# ============================================================

def upsert_department(conn: sqlite3.Connection, name: str, description: str = "",
                      operator: str = "HR") -> int:
    """新建部门；同名则复用（幂等）。返回部门 id。"""
    name = (name or "").strip()
    if not name:
        raise ValueError("部门名称不能为空")
    stamp = now()
    row = conn.execute("SELECT id FROM departments WHERE name = ?", (name,)).fetchone()
    if row:
        conn.execute("UPDATE departments SET description = ?, active = 1, updated_at = ? WHERE id = ?",
                     (description or "", stamp, row["id"]))
        conn.commit()
        return row["id"]
    cur = conn.execute(
        "INSERT INTO departments (name, description, active, created_at, updated_at) VALUES (?,?,1,?,?)",
        (name, description or "", stamp, stamp),
    )
    conn.commit()
    add_audit(conn, "department", str(cur.lastrowid), "create", "", name, operator, "hr")
    return cur.lastrowid


def get_department(conn: sqlite3.Connection, did: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM departments WHERE id = ?", (did,)).fetchone())


def list_departments(conn: sqlite3.Connection, include_inactive: bool = True) -> list[dict]:
    """部门列表（含该部门下的岗位数）。

    v3.0.3：岗位数改成**一条 GROUP BY**，不再每个部门各查一次 COUNT。
    这个函数在 `/api/meta` 里每个页面加载都会跑一次。
    """
    rows = [_row(r) for r in conn.execute("SELECT * FROM departments ORDER BY id").fetchall()]
    if not rows:
        return []
    counts: dict[int, int] = {}
    try:
        for r in conn.execute(
                "SELECT dept_id, COUNT(*) AS n FROM jobs "
                "WHERE dept_id IS NOT NULL GROUP BY dept_id").fetchall():
            counts[int(r["dept_id"])] = int(r["n"])
    except sqlite3.Error:
        counts = {}
    for d in rows:
        d["jobs_count"] = counts.get(int(d["id"]), 0)
    return rows if include_inactive else [d for d in rows if d.get("active", 1)]


def set_department_active(conn: sqlite3.Connection, did: int, active: bool,
                          operator: str = "HR") -> dict | None:
    """停用/启用部门。停用**不物理删除**（只改 active 标记）。"""
    d = get_department(conn, did)
    if not d:
        return None
    conn.execute("UPDATE departments SET active = ?, updated_at = ? WHERE id = ?",
                 (1 if active else 0, now(), did))
    conn.commit()
    add_audit(conn, "department", str(did), "deactivate" if not active else "activate",
              d.get("name"), d.get("name"), operator, "hr")
    return get_department(conn, did)


# ============================================================
# 岗位
# ============================================================

def upsert_job(conn: sqlite3.Connection, jd: dict, title: str | None = None,
               dept: str | None = None, owner: str = "HR") -> int:
    title = title or jd.get("role") or "未命名岗位"
    dept = dept or jd.get("department") or ""
    row = conn.execute("SELECT id FROM jobs WHERE title = ? AND dept = ?", (title, dept)).fetchone()
    stamp = now()
    if row:
        conn.execute("UPDATE jobs SET jd_json = ?, active = 1, updated_at = ? WHERE id = ?",
                     (json.dumps(jd, ensure_ascii=False), stamp, row["id"]))
        conn.commit()
        return row["id"]
    cur = conn.execute(
        """INSERT INTO jobs (title, dept, jd_json, owner, status, active, opened_at, created_at, updated_at)
           VALUES (?,?,?,?,'开放',1,?,?,?)""",
        (title, dept, json.dumps(jd, ensure_ascii=False), owner, stamp, stamp, stamp),
    )
    conn.commit()
    return cur.lastrowid


def create_job(conn: sqlite3.Connection, title: str, dept_id: int | None = None,
               jd: dict | None = None, owner: str = "HR",
               operator: str = "HR", headcount: int | None = None) -> int:
    """创建岗位。**部门是可选的**：`dept_id=None` 时 `jobs.dept` 留空字符串，
    岗位照常打分、归岗、重算——部门只影响展示，不参与任何判定。
    jd_json 由调用方提供（默认用通用 JD 模板）。"""
    title = (title or "").strip()
    if not title:
        raise ValueError("岗位名称不能为空")
    dept_name = ""
    if dept_id:
        d = get_department(conn, dept_id)
        dept_name = d.get("name") if d else ""
    row = conn.execute("SELECT id FROM jobs WHERE title = ? AND dept = ?",
                       (title, dept_name)).fetchone()
    stamp = now()
    hc = None if not headcount or headcount <= 0 else int(headcount)   # 0/负 = 未填
    if row:
        conn.execute(
            "UPDATE jobs SET dept_id = ?, jd_json = ?, active = 1, status = '开放',"
            " closed_at = NULL, headcount = COALESCE(?, headcount), updated_at = ? WHERE id = ?",
            (dept_id, json.dumps(jd or {}, ensure_ascii=False), hc, stamp, row["id"]))
        conn.commit()
        return row["id"]
    cur = conn.execute(
        """INSERT INTO jobs (title, dept, dept_id, jd_json, owner, status, active,
                             headcount, opened_at, created_at, updated_at)
           VALUES (?,?,?,?,?,'开放',1,?,?,?,?)""",
        (title, dept_name, dept_id, json.dumps(jd or {}, ensure_ascii=False), owner,
         hc, stamp, stamp, stamp),
    )
    conn.commit()
    add_audit(conn, "job", str(cur.lastrowid), "create", "", title, operator, "hr")
    return cur.lastrowid


def _enrich_job(conn: sqlite3.Connection, j: dict, with_counts: bool = True) -> dict:
    """补上部门名/部门是否停用/投递数。

    `get_job` 与 `list_jobs` 必须补同一批字段：曾经只有 `list_jobs` 补，
    导致「新建岗位」接口的响应里没有 department_name，前端拿到就显示空白。
    """
    j["department_name"] = ""
    j["department_active"] = True
    if j.get("dept_id"):
        d = get_department(conn, j["dept_id"])
        if d:
            j["department_name"] = d.get("name") or ""
            j["department_active"] = bool(d.get("active", 1))
        else:
            j["department_name"] = j.get("dept") or ""
    else:
        j["department_name"] = j.get("dept") or ""
    if with_counts:
        # v1.8.9：只数**未归档**的投递。界面上的数字要和"点进去看到的人"对得上，
        # 也和「重新分析」实际处理的范围一致（regrade 同样排除归档）。
        j["applications_count"] = conn.execute(
            """SELECT COUNT(*) AS n FROM applications a
               JOIN candidates c ON c.id = a.candidate_id
               WHERE a.job_id = ? AND COALESCE(c.archived_at, '') = ''""",
            (j["id"],)).fetchone()["n"]
    return j


def get_job(conn: sqlite3.Connection, jid: int) -> dict | None:
    row = _row(conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone())
    return _enrich_job(conn, row) if row else None


def list_jobs(conn: sqlite3.Connection, include_inactive: bool = True) -> list[dict]:
    """岗位列表（含部门名/部门是否停用/未归档投递数）。

    v3.0.3 性能：**批量查，不再逐岗位查**。
    原来每个岗位都要 `_enrich_job` 跑两次查询（取部门 + 数投递），
    是典型 N+1；而这个函数在每次列表请求、`_jd_map`（5 秒缓存到期）、
    `/api/jobs` 三处都会跑。现在一条 LEFT JOIN + 一条聚合就能拿全。
    """
    rows = [_row(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id").fetchall()]
    if not rows:
        return []
    # 部门表一次取全（几十条，可忽略）
    depts = {d["id"]: d for d in (
        _row(r) for r in conn.execute("SELECT * FROM departments").fetchall())}
    # 每个岗位的未归档投递数：一条 GROUP BY，代替 N 条 COUNT(*)
    # v1.8.9 口径不变：只数**未归档**的投递，界面数字与点进去看到的人数一致。
    counts: dict[int, int] = {}
    try:
        for r in conn.execute(
                """SELECT a.job_id AS jid, COUNT(*) AS n FROM applications a
                   JOIN candidates c ON c.id = a.candidate_id
                   WHERE COALESCE(c.archived_at, '') = '' AND a.job_id IS NOT NULL
                   GROUP BY a.job_id""").fetchall():
            counts[int(r["jid"])] = int(r["n"])
    except sqlite3.Error:
        counts = {}
    for j in rows:
        j["department_name"] = ""
        j["department_active"] = True
        if j.get("dept_id"):
            d = depts.get(j["dept_id"])
            if d:
                j["department_name"] = d.get("name") or ""
                j["department_active"] = bool(d.get("active", 1))
            else:
                j["department_name"] = j.get("dept") or ""
        else:
            j["department_name"] = j.get("dept") or ""
        j["applications_count"] = counts.get(int(j["id"]), 0)
    if include_inactive:
        return rows
    # 部门停用 → 其下岗位一并视为不可投递：否则会出现「部门已关，简历还往这个部门的岗位里归」
    return [j for j in rows if j.get("active", 1) and j.get("department_active", True)]


def routable_job_ids(conn: sqlite3.Connection) -> set[int]:
    """当前可接收标题归岗的岗位 id 集合（岗位在招 且 所属部门未停用）。"""
    return {j["id"] for j in list_jobs(conn, include_inactive=False)}


def open_jobs_with_jd(conn: sqlite3.Connection) -> list[dict]:
    """当前在招岗位 + 已解析的 JD（`jd_json` 在数据层已解码为 dict）。

    入库试算（`ingest`）与存量重算（`regrade`）共用同一份口径：
    两处若各写一遍"哪些岗位算在招"，迟早会出现"入库时按 3 个岗位试算、
    重算时按 2 个"这类对不上的情况。
    """
    out = []
    for j in list_jobs(conn, include_inactive=False):
        jd = j.get("jd_json") or {}
        out.append({"id": j["id"], "title": j.get("title") or "",
                    "dept": j.get("department_name") or j.get("dept") or "",
                    "jd": jd if isinstance(jd, dict) else {}})
    return out


def update_job_jd(conn: sqlite3.Connection, jid: int, jd: dict,
                  operator: str = "HR", headcount: int | None = None) -> dict | None:
    """更新岗位 JD 尺子。只影响之后新入库的投递评分，不改动历史档位。

    headcount（招聘数量，v1.29.6）：None = 本次没传，保持原值；0/负 = 清空（NULL）。
    它是岗位的管理信息，和 JD 尺子一起在同一个弹窗里编辑。"""
    j = get_job(conn, jid)
    if not j:
        return None
    sets = ["jd_json = ?", "updated_at = ?"]
    vals: list = [json.dumps(jd or {}, ensure_ascii=False), now()]
    if headcount is not None:
        sets.append("headcount = ?")
        vals.append(headcount if headcount > 0 else None)
    vals.append(jid)
    conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id = ?", vals)
    conn.commit()
    must = (jd or {}).get("must") or {}
    add_audit(conn, "job", str(jid), "update_jd",
              json.dumps((j.get("jd_json") or {}).get("must") or {}, ensure_ascii=False),
              json.dumps(must, ensure_ascii=False), operator, "hr")
    return get_job(conn, jid)


def set_job_active(conn: sqlite3.Connection, jid: int, active: bool,
                   operator: str = "HR") -> dict | None:
    """停用/启用岗位。**停用不物理删除**（有投递的岗位只能停用，不能删）。"""
    j = get_job(conn, jid)
    if not j:
        return None
    conn.execute(
        "UPDATE jobs SET active = ?, status = ?, closed_at = ?, updated_at = ? WHERE id = ?",
        (1 if active else 0, "开放" if active else "停用",
         None if active else now(), now(), jid),
    )
    conn.commit()
    add_audit(conn, "job", str(jid), "deactivate" if not active else "activate",
              j.get("title"), j.get("title"), operator, "hr")
    return get_job(conn, jid)


def job_of(conn: sqlite3.Connection, jid: int | None) -> dict:
    """取岗位的 JD 字典；缺失时返回空壳，保证调用方不用判空。"""
    if not jid:
        return {}
    j = get_job(conn, jid)
    if not j:
        return {}
    return j.get("jd_json") or {}


def _fill_jd_meta(jd: dict, job: dict) -> dict:
    """把岗位行上的名称/部门回填进 JD 字典（v1.6）。

    `jd_json` 是**创建岗位时的快照**，早年创建（或由 CLI/夹具写入）的岗位可能没有
    `department` 字段，于是提示词里渲染成"部门:"——模型看到空值会自己编一个部门名，
    实测把软件岗的面试题写成了"如果加入我们材料工艺所"。这里以岗位行为准补齐。
    """
    out = dict(jd)
    if not out.get("role"):
        out["role"] = job.get("title")
    if not out.get("department"):
        out["department"] = job.get("dept") or ""
    return out


def resolve_candidate_job(conn: sqlite3.Connection, cand: dict) -> tuple[dict, dict]:
    """定位候选人「对应岗位」的 JD 与来源（v1.6）。

    口径与 v1.5 归岗一致，**不再使用 `config/jd.json` 那把默认尺子**：
      1. 名下投递里已归岗（`job_id` 非空）→ 用该岗位，`source=assigned`；
      2. 否则用建议岗位（`suggested_job_id`）→ `source=suggested`；
      3. 都没有 → 返回空 JD 与 `source=none`，**由调用方如实说明"尚未归岗、无对应岗位"**。

    为什么要有这条统一口径：面试题纲、岗位匹配分析、档位解释三条路径过去各自
    直接读 `config/jd.json`（材料类），于是软件岗候选人拿到的是材料类面试题——
    **归岗口径改了、下游三条路径没跟着改**，这是本轮修掉的缺陷 #46。

    多个投递时取最近的（`candidate_detail` 的 `applications` 已按投递时间倒序）。
    """
    apps = cand.get("applications") or []
    for a in apps:
        jid = a.get("job_id")
        if not jid:
            continue
        jd = job_of(conn, jid)
        if jd:
            j = get_job(conn, jid) or {}
            return _fill_jd_meta(jd, j), {"job_id": jid, "title": j.get("title"),
                                          "dept": j.get("dept"),
                                          "source": "assigned",
                                          "why": "该投递已归到该岗位（标题归岗或 HR 采纳后确认）"}
    for a in apps:
        jid = a.get("suggested_job_id")
        if not jid:
            continue
        jd = job_of(conn, jid)
        if jd:
            j = get_job(conn, jid) or {}
            return _fill_jd_meta(jd, j), {"job_id": jid, "title": j.get("title"),
                                          "dept": j.get("dept"),
                                          "source": "suggested",
                                          "why": "该投递尚未归岗，按系统建议岗位（对全部在招岗位逐个试算取最适者）"}
    return {}, {"job_id": None, "title": None, "dept": None, "source": "none",
                "why": "该候选人名下既没有已归岗的投递，也没有可用的建议岗位"}


def skill_categories(conn: sqlite3.Connection) -> dict[str, str]:
    """技能名 → 专业大类（材料/工艺/表征/软件/管理/其他），供「专业大类匹配」使用。

    大类口径来自技能本体 `config/ontology.json`（落库在 `skills.category`）。
    返回整表映射而不是逐次查库：一次调用要对照几十个技能名，逐条 SELECT 不划算。

    **以本体为准、库表为补充**（v1.7 修）：`skills` 表里只有"曾经出现过"的技能，
    导入领域包新增的技能在**第一次被人用到之前**库里并没有行；如果只用库表，
    新领域的技能会全部落"其他"，方向判定又退化了。本体是权威口径，库表只是
    历史遗留（含当年 JD 词表带进来、本体里没有的自定义技能），两者合并、
    本体覆盖库表，才是完整口径。
    """
    from .pipeline import normalize as _nz

    out: dict[str, str] = {}
    for r in conn.execute("SELECT canonical_name, category FROM skills").fetchall():
        d = _row(r)
        if d and d.get("canonical_name"):
            out[str(d["canonical_name"])] = str(d.get("category") or "其他")
    out.update(_nz.ontology_categories())          # 本体覆盖库表
    return out


def sync_skill_categories(conn: sqlite3.Connection, cat_of: dict[str, str]) -> dict:
    """按技能本体刷新 `skills.category`（本体升级后让存量技能跟上）。

    为什么需要：`upsert_skill` 对**已存在**的技能只合并别名、**不更新分类**
    （避免每次入库都改写历史行），所以本体里新增/调整分类后，
    库里老条目的 category 会停在旧值——专业大类匹配就会继续按旧分类算。
    本函数是幂等的：跑几次结果一样。

    `cat_of` 传本体映射（`normalize.ontology_categories()`），**不是**库里的旧分类。
    """
    rows = [_row(r) for r in
            conn.execute("SELECT id, canonical_name, category FROM skills").fetchall()]
    changed = 0
    not_in_ontology: list[str] = []
    for d in rows:
        if not d:
            continue
        name = str(d.get("canonical_name"))
        want = cat_of.get(name)
        if want is None:
            # 本体里没有这条技能（多由岗位 JD 词表带进来），如实列出而不是硬塞一个大类
            not_in_ontology.append(name)
            continue
        if want != (d.get("category") or "其他"):
            conn.execute("UPDATE skills SET category = ? WHERE id = ?", (want, d["id"]))
            changed += 1
    conn.commit()
    return {"total": len(rows), "changed": changed,
            "not_in_ontology": not_in_ontology[:20],
            "not_in_ontology_count": len(not_in_ontology)}


def _job_core_title(title: str) -> str:
    """取岗位标题的「核心词」：去掉括号内容并压缩空白。

    例：『工艺工程师（钛合金 / 难熔合金方向）』→『工艺工程师』；
    『材料研发工程师』→『材料研发工程师』。用于邮件标题的宽松匹配。
    """
    import re as _re
    t = (title or "").strip()
    t = _re.sub(r"[（(【\[][^）)】\]]*[）)】\]]", "", t)
    return _re.sub(r"\s+", "", t)


def match_job_by_subject(conn: sqlite3.Connection, subject: str) -> tuple[int | None, dict]:
    """从邮件标题解析投递岗位，返回 (job_id, jd)。

    规则（由强到弱）：
    1. 活动岗位的**完整标题**出现在主题里 —— 最强命中（如主题写了全称）；
    2. 否则用**核心词**匹配（去掉括号后的标题，如「工艺工程师」）——
       覆盖主题里只写简称/带不同括号说明的常见情况；
    3. 多个命中取更「长」的标题（更具体），避免「工艺」误中「工艺工程师」与「工艺员」。

    主题不带任何岗位名 → 返回 (None, {})，即「所属岗位待指定」。

    只有**在招**岗位参与匹配：岗位被停用、或它所属的部门被停用，都不再归岗
    （否则会出现「部门已经关了，简历还在往这个部门的岗位上挂」）。
    """
    subj = (subject or "").strip()
    jobs = [j for j in list_jobs(conn, include_inactive=False) if (j.get("title") or "").strip()]
    if not subj or not jobs:
        return None, {}
    best, best_len = None, 0
    for j in jobs:
        title = (j.get("title") or "").strip()
        core = _job_core_title(title)
        for cand, weight in ((title, 2), (core, 1)):
            if not cand:
                continue
            if cand in subj and len(cand) * weight > best_len:
                best, best_len = j, len(cand) * weight
    if best:
        return best["id"], best.get("jd_json") or {}
    return None, {}


def match_job_by_direction(conn: sqlite3.Connection, direction: str) -> tuple[int | None, dict]:
    """按「应聘方向」段匹配岗位（`match_job_by_subject` 的弱兜底）。

    为什么需要：投递方在标题里写的方向常与岗位名不完全一致——岗位叫「工艺技术」，
    方向写「材料工艺」；岗位叫「检验检测」，方向写「理化检测」。强匹配（岗位名
    出现在标题里）在这种情况下落空，而**方向段是投递方明确表达的意向**，
    不该直接丢掉。

    匹配规则（仍然保守，宁可不归岗也不归错）：
    1. 岗位标题或核心词**包含**方向段（方向是岗位名的子串）——如方向「科研」→「科学研究」；
    2. 方向段**包含**岗位标题核心词（方向更细）——如方向「材料工艺技术」→「工艺技术」；
    3. 两个方向都要求**共有至少 2 个连续汉字**且长度不短于 2，避免单字误撞。
    多条命中取共有片段最长的那个；仍然命中不了就返回 None（保持待指定，只出建议）。
    """
    import re as _re                       # 与 _job_core_title 同一风格：就近导入

    d = _re.sub(r"\s+", "", str(direction or "")).strip()
    if len(d) < 2:
        return None, {}
    jobs = [j for j in list_jobs(conn, include_inactive=False) if (j.get("title") or "").strip()]
    best, best_len = None, 0
    for j in jobs:
        title = _re.sub(r"\s+", "", str(j.get("title") or ""))
        core = _re.sub(r"\s+", "", _job_core_title(title))
        for cand in (title, core):
            if not cand or len(cand) < 2:
                continue
            if cand in d or d in cand:
                overlap = min(len(cand), len(d))
                if overlap > best_len:
                    best, best_len = j, overlap
    if best:
        return best["id"], best.get("jd_json") or {}
    return None, {}


def match_job_soft(conn: sqlite3.Connection, text: str) -> tuple[int | None, dict]:
    """宽口径"能对应上"的岗位匹配（**只用于建议岗位的优先序**，不自动归岗）。

    v1.29.5（业务方）：投递方在标题/文件名里写明的应聘方向，只要能和某个在招岗位
    "对应上"，就该优先于按正文内容让模型去猜——它是**本人写下的意向**。

    与 `match_job_by_direction` 的保守关爱不同：这里允许**共有连续片段**命中
    （方向「数字化中心」↔ 岗位「数字化工程师」共有「数字化」）。宽一点是安全的：
    输出只是"建议"，错了 HR 一眼能看见并纠正；漏掉意向反而误导。
    规则：与岗位标题/核心词的**最长公共连续子串 ≥ 2 字、且不少于较短一侧的一半**；
    多条命中取更长者。仍匹配不到 → (None, {})。
    """
    import re as _re

    d = _re.sub(r"\s+", "", str(text or "")).strip()
    if len(d) < 2:
        return None, {}

    def _lcs(a: str, b: str) -> int:
        # 最长公共**连续**子串长度（两串都很短，直接 O(n*m)）
        best = 0
        prev = [0] * (len(b) + 1)
        for ca in a:
            cur = [0] * (len(b) + 1)
            for j, cb in enumerate(b, 1):
                if ca == cb:
                    cur[j] = prev[j - 1] + 1
                    if cur[j] > best:
                        best = cur[j]
            prev = cur
        return best

    jobs = [j for j in list_jobs(conn, include_inactive=False)
            if (j.get("title") or "").strip()]
    best, best_score = None, 0
    for j in jobs:
        title = _re.sub(r"\s+", "", str(j.get("title") or ""))
        core = _re.sub(r"\s+", "", _job_core_title(title))
        for cand in (title, core):
            if not cand or len(cand) < 2:
                continue
            n = _lcs(d, cand)
            # ≥2 字、且不少于较短一侧的一半 —— 避免只共用一个"工/学"字就命中
            if n >= 2 and n * 2 >= min(len(d), len(cand)) and n > best_score:
                best, best_score = j, n
    if best:
        return best["id"], best.get("jd_json") or {}
    return None, {}


# ============================================================
# 候选人（人）
# ============================================================

def insert_candidate(conn: sqlite3.Connection, rec: dict) -> int:
    stamp = now()
    cur = conn.execute(
        """INSERT INTO candidates
           (identity_key, name, gender, birth_year, phone_enc, email_enc, phone_bidx, email_bidx,
            edu_level, school, major, years_exp, current_org, source_first,
            first_seen_at, last_active_at, pool_status, pii_level, blind, grad_date, in_school, cet,
            first_degree_school, edu_history, work_history_json,
            created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (rec.get("identity_key"), rec.get("name"), rec.get("gender"), rec.get("birth_year"),
         rec.get("phone_enc"), rec.get("email_enc"), rec.get("phone_bidx"), rec.get("email_bidx"),
         rec.get("edu_level"), rec.get("school"), rec.get("major"), rec.get("years_exp"),
         rec.get("current_org"), rec.get("source_first"),
         rec.get("first_seen_at", stamp), rec.get("last_active_at", stamp),
         rec.get("pool_status", "在池"), rec.get("pii_level", "普通"),
         1 if rec.get("blind") else 0,
         # 毕业时间（v1.13.6 补写）：ingest 明明传了却曾被静默丢弃，
         # 导致新人"应届/往届未就业"永远判不出来——只能靠启动时的存量补写救。
         rec.get("grad_date"),
         # v1.29.4：在读（同一个显式列清单坑的第四次）
         rec.get("in_school"),
         # v1.27：英语四六级原文表述。本函数是**显式列清单**（不是字典展开），
         # 漏加这一列的症状与其他字段一样是"传了却静默丢弃"——已修过 grad_date 一次。
         rec.get("cet"),
         # v1.29：第一学历（本科）院校。同一个坑第三次了（grad_date、cet 各一次）——
         # 本函数是**显式列清单**，新增列别忘了同步加进来，否则"传了却静默丢弃"。
         rec.get("first_degree_school"),
         # v1.29.2：完整学历院校经历（本科/硕士/博士各一段）。JSON 字符串。
         rec.get("edu_history"),
         rec.get("work_history_json"),
         stamp, stamp),
    )
    conn.commit()
    return cur.lastrowid


def _resolve_candidate_root(conn: sqlite3.Connection, row: dict | None) -> dict | None:
    """沿 merged_into 找到仍然有效的根档；带环保护。

    合并只把投递/附件搬走，源档行仍保留原 identity_key/phone_bidx。
    如果查重继续排除 merged 行，源档的 UNIQUE identity_key 就永远“查不到但占着键”，
    后续同一人再投递会在 INSERT 时撞唯一键（2026-11-16 数据安全修复）。
    """
    if not row:
        return None
    seen: set[int] = set()
    while row.get("merged_into"):
        try:
            nxt_id = int(row["merged_into"])
            cur_id = int(row.get("id") or 0)
        except (TypeError, ValueError):
            break
        if nxt_id in seen or nxt_id == cur_id:
            break
        seen.add(cur_id)
        nxt = _row(conn.execute("SELECT * FROM candidates WHERE id = ?", (nxt_id,)).fetchone())
        if not nxt:
            # 合并目标已被彻底删除：源档不能继续挂在悬空 merged_into 上，
            # 否则它永远不出现在人才库/归档页，后续投递也会挂到“隐形档”。
            try:
                conn.execute(
                    "UPDATE candidates SET merged_into = NULL, pool_status = '在池', "
                    "updated_at = ? WHERE id = ? AND merged_into = ?",
                    (now(), cur_id, nxt_id))
                conn.commit()
                row = _row(conn.execute(
                    "SELECT * FROM candidates WHERE id = ?", (cur_id,)).fetchone()) or row
            except sqlite3.Error:
                pass
            break
        row = nxt
    return row


def find_candidate_by_identity(conn: sqlite3.Connection, identity_key: str) -> dict | None:
    """按身份键查人；**包含已合并行并解析到根档**。"""
    row = _row(conn.execute(
        "SELECT * FROM candidates WHERE identity_key = ?", (identity_key,)).fetchone())
    return _resolve_candidate_root(conn, row)


def find_by_bidx(conn: sqlite3.Connection, phone_bidx: str | None,
                 email_bidx: str | None) -> list[dict]:
    """用于"疑似重复"提示：手机号或邮箱命中；合并档解析到根档后去重。"""
    hits: dict[int, dict] = {}
    for col, val in (("phone_bidx", phone_bidx), ("email_bidx", email_bidx)):
        if not val:
            continue
        for r in conn.execute(
            f"SELECT * FROM candidates WHERE {col} = ?", (val,)
        ).fetchall():
            root = _resolve_candidate_root(conn, _row(r))
            if root:
                hits[int(root["id"])] = root
    return list(hits.values())


def _assert_valid_columns(conn: sqlite3.Connection, table: str, fields: dict) -> None:
    """校验 update_* 的键名都在真实列里，杜绝把键名拼进 SQL 列位置造成注入。

    值走参数化（?），但**列名无法参数化**，是用 f-string 拼的。若一个提案
    写入路径把非白名单键塞进 fields（如 `{'name, pii_level=(SELECT 1)': 2}`），
    就会被原样拼进 SQL。这里对照 PRAGMA table_info 做白名单校验。
    """
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    bad = [k for k in fields if k not in cols]
    if bad:
        raise ValueError(f"非法字段名（不在 {table} 列中）：{bad}")


def update_candidate(conn: sqlite3.Connection, cid: int, **fields) -> None:
    if not fields:
        return
    _assert_valid_columns(conn, "candidates", fields)
    fields["updated_at"] = now()
    sets = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE candidates SET {sets} WHERE id = ?", (*fields.values(), cid))
    conn.commit()


def get_candidate(conn: sqlite3.Connection, cid: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM candidates WHERE id = ?", (cid,)).fetchone())


_LATEST_APP_JOIN = """
SELECT c.*,
       a.id            AS application_id,
       a.job_id        AS job_id,
       a.channel       AS channel,
       a.applied_at    AS applied_at,
       a.score         AS score,
       a.tier_suggested AS tier_suggested,
       a.tier_final    AS tier_final,
       a.stage         AS stage,
       a.status        AS app_status,
       a.note          AS app_note,     -- v1.25.7：投递备注改用 app_note（note 让位给候选人备注）
       a.needs_review  AS needs_review,
       a.reasons       AS reasons,
       a.risks         AS risks,
       a.hits          AS hits,
       a.miss          AS miss,
       a.preferred_hit AS preferred_hit,
       a.breakdown     AS breakdown,
       a.extract_mode  AS extract_mode,
       a.confidence    AS confidence,
       -- v6.6.11：大模型分析状态（「待分析」判定只看它，不看档位是否为空）
       a.insight_at    AS insight_at,
       a.insight_state AS insight_state,
       -- v6.6.11：这个**人**最近一次被模型分析的时间。多条投递时，旧投递分析过、
       -- 这条新投递还没分析，也不能说"这个人从没进过模型"——HR 的口径是按人算的。
       (SELECT i.created_at FROM candidate_insights i
         WHERE i.candidate_id = c.id AND COALESCE(i.model, '') != ''
         ORDER BY i.id DESC LIMIT 1) AS candidate_insight_at,
       a.resume_doc_id AS resume_doc_id,
       a.suggested_job_id AS suggested_job_id,
       sj2.title          AS suggested_job_title,
       a.suggested_job_reason AS suggested_job_reason,
       -- v1.29：面试与录用流程字段。**必须在这里显式列出**（本视图是列清单不是 `a.*`），
       -- 漏列的症状与 insert 的显式列清单一样：库里明明有值，界面永远读不到。
       a.outcome       AS outcome,
       a.interview_unit  AS interview_unit,
       a.interview_date  AS interview_date,
       a.interview_slot  AS interview_slot,
       a.interview_mode  AS interview_mode,
       a.interview_place AS interview_place,
       a.interviewed_at  AS interviewed_at,
       a.offer_sent_at   AS offer_sent_at,
       a.signed_at       AS signed_at,
       a.onboard_deadline AS onboard_deadline,
       a.onboard_status  AS onboard_status,
       a.hire_unit       AS hire_unit,   -- v4.0.16：录用单位（招聘进度归属）
       a.sign_status     AS sign_status, -- v4.0.17：签约情况（未签约/已签约/拒签/毁约）
       j.title         AS job_title,
       j.active        AS job_active,
       -- v1.24.9：区分「简历读不出」与「信息缺失」，两者过去共用 needs_review
       d0.parse_ok     AS doc_parse_ok
FROM candidates c
LEFT JOIN applications a ON a.id = (
    SELECT id FROM applications WHERE candidate_id = c.id
    ORDER BY COALESCE(applied_at,'') DESC, id DESC LIMIT 1
)
LEFT JOIN jobs j ON j.id = a.job_id
LEFT JOIN jobs sj2 ON sj2.id = a.suggested_job_id
LEFT JOIN documents d0 ON d0.id = (
    -- v1.27：**只取简历附件**（kind='resume'）。原来这里取"最新一条附件"，
    -- 多附件邮件下最新那条很可能是作品集/证书扫描件（kind='other'），
    -- 它的 parse_ok 常年为真 → 列表里"简历读不出"会假性消失。
    -- `COALESCE(kind,'resume')` 兜住老库没补列的极端情况（此时恒不命中 → NULL，安全）。
    SELECT id FROM documents WHERE candidate_id = c.id
      AND COALESCE(kind, 'resume') != 'other'
    ORDER BY id DESC LIMIT 1
)
"""


def app_status_display(item: dict) -> tuple[str, str]:
    """投递状态的**展示文案 + 下一步动作**（v1.14：取消"待确认"）。

    为什么取消「待确认」：查过代码，这个状态**不驱动任何自动化**——确认与否，
    系统后续行为完全一样（不自动推进、不自动发信、不自动归档，统计也不依赖它）。
    它只是"你看过没有"的标记，却天天挂在绝大多数卡片上。HR 说得对：
    **认同默认档位的人不需要任何动作**，凭什么要他点一下？

    所以现在只提示**真正卡住的事**：
      待归岗 → 没岗位就判不了档（学历门槛无从判定），先归岗
      分析中 → 刚归岗/改岗位，系统正在后台按新岗位 JD 重跑模型
      待分析 → **从没进过大模型**（insight_at 为空），可点「重新分析」
      待重算 → 以前分析过（insight_at 有值），但当前岗位的档位还没出来
                （本次后台重算失败或还没跑），可点「重新分析」重试
      待复核 → 模型给了判断、HR 还没表达过态度（**唯一带"待办"味道的**，
                而且它提示的是"看一眼"，不是"必须做动作"）

    v6.6.11：`待分析` 的判定从"档位为空"改成"从没被模型分析过"（看 `insight_at`）。
    为什么：归岗/改岗位会清空 `tier_suggested`（要按新岗位重判），旧口径会把一个
    早就分析过的人打回「待分析」，看起来像从没分析过；HR 已明确指出这一点。
    其余情况返回空字符串——**不打扰**。HR 真的改了档位时，档位徽章本身就是信号。

    返回 `(标签, 说明)`；说明直接当界面 title 用。
    两种调用方的键名不同（列表接口 `app_status`、完整档案投递行 `status`），都认。
    """
    confirmed = (item.get("app_status") or item.get("status") or "") == "已确认"
    tier = item.get("tier_final") or item.get("tier_suggested")
    if not item.get("job_id"):
        return "待归岗", ("这条投递还没归到岗位。未归岗不判档（学历门槛无从判定），"
                          "请先归岗或采纳系统给出的建议岗位")
    if not tier:
        state = str(item.get("insight_state") or "").strip().lower()
        if state in ("queued", "running"):
            return "分析中", ("已归岗，正在后台按该岗位 JD 用大模型分析档位；"
                              "完成后状态会自动更新，无需手动操作")
        if item.get("insight_at") or item.get("candidate_insight_at"):
            return "待重算", ("这个人之前用大模型分析过，但当前岗位的档位还没出来"
                              "（本次重算未完成或失败）；可点「重新分析」重试")
        return "待分析", ("已归岗，但还没用大模型分析过；可点「重新分析」补上，"
                          "或到列表上方点「分析未分析的人」批量补齐")
    if not confirmed:
        # 只在"模型给了判断、人还没看过"时提一句；不写成"必须确认"的口气
        return "待复核", ("还没复核过这个人的信息。认同系统给的建议档就点「复核」"
                          "（不改档位）；不同意就改档位或拒绝。")
    return "已复核", "这个人的信息已核对完毕（档位是 HR 自己定的，与复核分开记）"



def _attach_skills(conn: sqlite3.Connection, items: list[dict],
                   with_skills: bool = True, with_detail: bool = True) -> list[dict]:
    """给列表项补技能明细与派生字段。

    `with_skills=False`（v1.23.5）：**只补不查库的派生字段**，跳过技能查询。
    用途是"先过滤、再只为当前页装配"：1000 人时把全库都装配出来要 59ms，
    而界面一屏只有 20 条——先轻量过一遍筛出这 20 条 id，再装配它们即可。
    派生的三个字段（tier_effective / status_display / status_hint）两种模式都要，
    因为筛选与 facets 依赖它们。
    """
    if not items:
        return items
    if with_skills:
        ids = [i["id"] for i in items]
        marks = ",".join("?" * len(ids))
        rows = conn.execute(
            f"""SELECT cs.candidate_id, s.canonical_name, cs.level, cs.verified, cs.evidence
                FROM candidate_skills cs JOIN skills s ON s.id = cs.skill_id
                WHERE cs.candidate_id IN ({marks})
                ORDER BY cs.verified DESC, s.canonical_name""",
            ids,
        ).fetchall()
        bucket: dict[int, list[str]] = {}
        detail: dict[int, list[dict]] = {}
        for r in rows:
            bucket.setdefault(r["candidate_id"], []).append(r["canonical_name"])
            detail.setdefault(r["candidate_id"], []).append(
                {"name": r["canonical_name"], "level": r["level"],
                 "verified": bool(r["verified"]), "evidence": r["evidence"]}
            )
    for i in items:
        if with_skills:
            i["skills"] = bucket.get(i["id"], [])
            # 列表卡片只用技能名；带证据的 skill_detail 在 50 人页里约 180KB，
            # 只有详情/助手分析需要。with_detail=False 时不下发。
            i["skill_detail"] = detail.get(i["id"], []) if with_detail else []
        else:
            i["skills"] = []
            i["skill_detail"] = []
        i["tier_effective"] = i.get("tier_final") or i.get("tier_suggested")
        # 状态标签按实际情况给（待归岗 / 待分析 / 待确认 / 已确认），
        # 不再直接把库里的默认值「待确认」原样贴上去
        i["status_display"], i["status_hint"] = app_status_display(i)
    return items


def list_candidates(conn: sqlite3.Connection, tier: str | None = None, keyword: str | None = None,
                    # 2026-11-25：显式院校/专业筛选。关键词是“全字段包含”，
                    # 会把备注、邮件正文里提到校名的人也带出来；HR 说“西电的人”
                    # 要的是**就读院校**是西电，不是备注里提过西电。两者分开。
                    school: str | None = None, major: str | None = None,
                    skill: str | list[str] | None = None, min_years: int | None = None,
                    education: str | None = None, job_id: int | None = None,
                    univ: str | None = None,
                    # v1.27：`strong` = 特定院校（逗号分隔的多个校名，**并集**语义），
                    # `cet` = 英语四六级（逗号分隔，归一档位；"未提供"是特殊值）。
                    # 两者在**这一层**实现而不是只在 server 层 —— 否则智能助手的
                    # `search_candidates` 与导出走的是同一个 `list_candidates`，
                    # 却拿不到这两个参数，"界面上能筛、助手查不到"必然发生
                    #（与 v1.23.4 把 univ 筛选下沉到 db 的道理完全一样）。
                    strong: str | None = None, cet: str | None = None,
                    # v1.29：新增筛选维度。全部在**这一层**实现，理由同 strong/cet ——
                    # 智能助手的 `search_candidates` 与导出共用本函数，
                    # 只在 server 层筛会出现"界面上能筛、助手查不到"。
                    #   overseas = 海外院校：1=名单内 / 0=名单外 / 未识别=学校为空
                    #   bachelor = 第一学历层次：985 / 211 / 特殊 / 未识别
                    #   date_from / date_to = 投递时间段（按 applied_at，含当天）
                    #   interview_unit = 面试部门（逗号分隔 = 并集）
                    overseas: str | None = None, bachelor: str | None = None,
                    date_from: str | None = None, date_to: str | None = None,
                    interview_date: str | None = None,
                    interview_unit: str | None = None,
                    # v2.25：面试结论筛选（拟录用/不录用/已签约/拒签）。
                    # 与其它筛选一样**下沉到 db 层**：智能助手的 search_candidates
                    # 与导出共用本函数，只在 server 层筛会出现"界面上能筛、助手查不到"。
                    # 逗号分隔 = 并集；精确匹配（结论是枚举值，不存在子串误命中问题）。
                    outcome: str | None = None,
                    # v5.1.1：来源邮件的标题 / 发件人（子串匹配）。简历原件里
                    # 有 source_message_id，关联 email_messages 即可按邮件检索人。
                    mail_subject: str | None = None,
                    mail_from: str | None = None,
                    mail_body: str | None = None,
                    certificate: str | None = None,
                    # 2026-11-25：性别下沉到这一层。部分工种明确要求男性/女性，
                    # 名单导出、简历打包和 assistant 检索都必须能直接按性别筛；
                    # 只在 server 层筛会出现"列表能筛、导出筛不了"。
                    gender: str | None = None,
                    stage: str | None = None, pool_status: str | None = None,
                    needs_review: bool | None = None, include_merged: bool = False,
                    archived: bool | None = None, limit: int | None = None,
                    ids: list[int] | None = None,
                    light: bool = False) -> list[dict]:
    """`archived` 参数三态（v1.4 软归档）：
    `None`（默认）不过滤——统计、合并等内部口径保持全量，行为与旧版完全一致；
    `False` 只看未归档——人才库列表与检索走这个口径，归档的不再展示；
    `True` 只看已归档（「归档」页用）。
    """
    sql = _LATEST_APP_JOIN
    where: list[str] = []
    args: list = []
    if not include_merged:
        where.append("c.merged_into IS NULL")
    if archived is not None:
        where.append("c.archived_at IS " + ("NOT NULL" if archived else "NULL"))
    # job_id = -1 是「未归岗」哨兵：最新一条投递没有 job_id（含还没有投递的人）。
    # 其它负数（如 -2 表示按名称没解析到唯一岗位）按普通 id 处理 → 自然返回空集。
    if job_id == -1:
        where.append("a.job_id IS NULL")
    elif job_id:
        where.append("a.job_id = ?")
        args.append(job_id)
    if gender:
        _g = str(gender).strip()
        if _g == "未标注":
            # 与 `gender_matches` 同一口径：没写性别的档案不能因为筛选而消失。
            where.append("COALESCE(TRIM(c.gender), '') = ''")
        elif _g:
            where.append("TRIM(c.gender) = ?")
            args.append(_g)
    if stage:
        where.append("a.stage = ?")
        args.append(stage)
    if pool_status:
        where.append("c.pool_status = ?")
        args.append(pool_status)
    if needs_review is not None:
        where.append("a.needs_review = ?")
        args.append(1 if needs_review else 0)
    # 投递时间段：按 applied_at（**投递时间**，不是入库时间）——
    # 补录历史简历时两者能差几个月，按入库时间筛会把"上个月投的"当成"今天投的"。
    # 比较用字符串（库里存的是 `YYYY-MM-DD HH:MM:SS`，字典序即时间序）。
    if date_from:
        where.append("COALESCE(a.applied_at,'') >= ?")
        args.append(str(date_from).strip()[:10])
    if date_to:
        # 含当天：界面只给到「日」，所以上界取**次日**。
        # 写成 `<= date_to` 会把当天 00:00 之后投的全漏掉
        # （字符串比较下 `2026-10-15 09:00` > `2026-10-15`）——HR 会以为"今天没人投"。
        where.append("COALESCE(a.applied_at,'') < ?")
        args.append(_plus_one_day(str(date_to).strip()[:10]))
    # 面试日期精确到某一天（导出「待面试」名单用；库里可能带时分秒，按前缀比）
    if interview_date:
        where.append("substr(COALESCE(a.interview_date,''), 1, 10) = ?")
        args.append(str(interview_date).strip()[:10])
    if interview_unit:
        # v1.29.11：面试单位支持**多选**（「分析测试中心、稀土研究院」）。
        # 旧实现是 IN（整串相等），多值记录谁也筛不到；现在把 , ， 、 一律当
        # 分隔符，用「以逗号为边界」的 LIKE 命中任一所选单位 —— 避免
        # 「第一实验室」误中「第十一实验室」这类子串假命中。
        _units = [u.strip() for u in re.split(r"[、,，]+", str(interview_unit)) if u.strip()]
        if _units:
            _norm = ("REPLACE(REPLACE(REPLACE(COALESCE(a.interview_unit,''),"
                     " '、', ','), '，', ','), ' ', '')")
            conds = []
            for u in _units:
                conds.append(f"(',' || {_norm} || ',') LIKE ?")
                args.append("%," + u.replace(" ", "") + ",%")
            where.append("(" + " OR ".join(conds) + ")")
    if outcome:
        _outs = [o.strip() for o in re.split(r"[、,，]+", str(outcome)) if o.strip()]
        if _outs:
            conds = []
            for o in _outs:
                if o == "未判":
                    conds.append("COALESCE(a.outcome, '') = ''")
                else:
                    conds.append("a.outcome = ?")
                    args.append(o)
            where.append("(" + " OR ".join(conds) + ")")
    # v5.1.1：按来源邮件的标题 / 发件人检索。候选人 → documents.source_message_id
    # → email_messages。用 EXISTS 而不是 JOIN，避免一个人有多份附件时重复出行。
    _mail_doc = ("EXISTS (SELECT 1 FROM documents dm "
                 "JOIN email_messages mm ON mm.message_id = dm.source_message_id "
                 "WHERE dm.candidate_id = c.id AND {cond})")
    if mail_subject:
        where.append(_mail_doc.format(
            cond="LOWER(COALESCE(mm.subject,'')) LIKE ?"))
        args.append("%" + str(mail_subject).strip().lower() + "%")
    if mail_from:
        where.append(_mail_doc.format(
            cond="LOWER(COALESCE(mm.from_addr,'')) LIKE ?"))
        args.append("%" + str(mail_from).strip().lower() + "%")
    if mail_body:
        where.append(_mail_doc.format(
            cond="(LOWER(COALESCE(mm.body_text,'')) LIKE ?"
                 " OR LOWER(COALESCE(mm.body_html,'')) LIKE ?)"))
        _mb = "%" + str(mail_body).strip().lower() + "%"
        args.extend([_mb, _mb])
    if certificate:
        where.append("LOWER(COALESCE(c.certificates_json,'')) LIKE ?")
        args.append("%" + str(certificate).strip().lower() + "%")
    if keyword:
        # v1.23.5：关键词改为**在 SQL 里筛**（原来是把全库装配成对象后在 Python 里逐条比）。
        # 两个原因：
        #   ① 轻量模式（light=True）不装配技能，Python 版本会因为 skills 为空而
        #      **静默搜不到技能** —— 迁到 SQL 才能与分页优化共存；
        #   ② 少装配 95% 的行。
        # 口径：姓名/学历/院校/专业/岗位名/建议岗位名/技能，任一**包含**即命中。
        #
        # 2026-11-16 修正：关键词本身**就是学校名**（以大学/学院/学校/研究院/研究所结尾）
        # 时只按院校筛。此前搜「清华大学」会把邮件正文/备注里提到清华的人也带出来，
        # HR 看到华北电力、中国石油大学的候选人与结果混在一起，以为搜索坏了。
        like = "%" + keyword.strip().lower() + "%"
        _kw = keyword.strip()
        _school_kw = re.fullmatch(
            r"[一-龥A-Za-z·（）()\-]{2,40}(?:大学|学院|学校|研究院|研究所)", _kw)
        if _school_kw:
            where.append(
                "(LOWER(COALESCE(c.school,'')) LIKE ?"
                " OR LOWER(COALESCE(c.first_degree_school,'')) LIKE ?"
                " OR LOWER(COALESCE(c.edu_history,'')) LIKE ?)")
            args.extend([like] * 3)
        else:
            where.append(
                "(LOWER(COALESCE(c.name,'')) LIKE ? OR LOWER(COALESCE(c.edu_level,'')) LIKE ?"
                " OR LOWER(COALESCE(c.school,'')) LIKE ? OR LOWER(COALESCE(c.major,'')) LIKE ?"
                " OR LOWER(COALESCE(c.first_degree_school,'')) LIKE ?"
                " OR LOWER(COALESCE(c.edu_history,'')) LIKE ?"
                " OR LOWER(COALESCE(j.title,'')) LIKE ?"
                " OR LOWER(COALESCE(sj2.title,'')) LIKE ?"
                " OR LOWER(COALESCE(c.note,'')) LIKE ?"   # v1.25.7：备注可搜（"内推""谈薪"能找到人）
                " OR LOWER(COALESCE(c.certificates_json,'')) LIKE ?"
                " OR EXISTS (SELECT 1 FROM documents dk"
                "            JOIN email_messages mk ON mk.message_id = dk.source_message_id"
                "            WHERE dk.candidate_id = c.id"
                "              AND (LOWER(COALESCE(mk.subject,'')) LIKE ?"
                "                   OR LOWER(COALESCE(mk.from_addr,'')) LIKE ?"
                "                   OR LOWER(COALESCE(mk.body_text,'')) LIKE ?"
                "                   OR LOWER(COALESCE(mk.body_html,'')) LIKE ?))"
                " OR EXISTS (SELECT 1 FROM candidate_skills cs3 JOIN skills s3 ON s3.id = cs3.skill_id"
                "            WHERE cs3.candidate_id = c.id"
                "              AND LOWER(COALESCE(s3.canonical_name,'')) LIKE ?))")
            args.extend([like] * 15)
    # 显式院校 / 专业筛选：逗号、顿号、分号分隔 = 并集。
    # 用 LIKE 而不是等值：库里校名常带校区/括号后缀（“西安电子科技大学(南校区)”），
    # HR 说“西安电子科技大学”时应当能命中；显式字段也不会误伤备注里提到校名的人。
    # ⚠️ 教育经历包含本科/硕士/博士多段（edu_history）：只查最高学历字段会漏掉
    # 「本科材料+硕士计算机」这类交叉背景（实测吴辰辰被 材料 专业筛选漏掉）。
    _filter_cols = {
        "school": ("c.school", "c.first_degree_school", "c.edu_history"),
        "major": ("c.major", "c.edu_history"),
    }
    for _key, _val in (("school", school), ("major", major)):
        if not _val:
            continue
        _terms = [x.strip() for x in re.split(r"[,，、;；]+", str(_val)) if x.strip()]
        if not _terms:
            continue
        _cl = []
        for _t in _terms:
            _pat = "%" + _t.lower() + "%"
            _cols = _filter_cols[_key]
            _cl.append("(" + " OR ".join(
                f"LOWER(COALESCE({_c},'')) LIKE ?" for _c in _cols) + ")")
            args.extend([_pat] * len(_cols))
        where.append("(" + " OR ".join(_cl) + ")")
    # 只取指定 id（技能检索命中的那批）：避免 `search_candidates_by_skills`
    # 把全库装配一遍再在 Python 里过滤。空列表直接返回空集。
    if ids is not None:
        _ids = [int(x) for x in ids]
        if not _ids:
            return []
        where.append("c.id IN (" + ",".join("?" * len(_ids)) + ")")
        args.extend(_ids)
    if where:
        sql += " WHERE " + " AND ".join(where)
    # 默认排序（v4.0.15，业务方 2026-11-02；2026-11-13 调整）：
    # **按最近一次收到简历的导入时间，最新在前**。
    # 不再按档位做任何特殊处理，也不再按分数排 —— 分数受"是否识别出年限/技能词表
    # 命中"影响，不能当排序依据；档位是判断结果，不是时间。
    # 用 `last_active_at` 而不是 `applied_at`：同一岗位的新版本简历会并入原投递，
    # `applied_at` 仍是首次投递时间；只看它的话，HR 刚收到的新版本不会浮上来。
    # `last_active_at` 在每次收到简历（含重复件）时刷新，正好是"最新导入时间"。
    sql += " ORDER BY COALESCE(c.last_active_at, a.applied_at, '') DESC, c.id DESC"
    items = [_decode(dict(r)) for r in conn.execute(sql, args).fetchall()]
    # v1.24.9：把"缺哪些字段"与"简历有没有读出来"解出来给界面用。
    # 过去只有 needs_review 一个布尔，两种情况都显示"待人工判读"，
    # HR 不知道该去补字段还是去修文件——现在分开。
    for it in items:
        bd = it.get("breakdown")
        it["missing_fields"] = (bd.get("missing_fields") or []) if isinstance(bd, dict) else []
        # v1.25.6：旧数据（v1.24.9 之前的投递）breakdown 里没有清单，界面上只能显示
        # 一个笼统的"待补录"。这里按**当前数据**实时兜底算一遍，让"缺什么"永远
        # 说得出来（用户要求：要说明缺失的信息是什么，而不是只提示缺失）。
        # 姓名/年限两项在列表端可靠可判；技能因轻量模式不装配，不在此处妄断。
        if it.get("needs_review") and not it["missing_fields"]:
            _mf = []
            if not (it.get("name") or "").strip():
                _mf.append("姓名")
            if it.get("years_exp") is None:
                _mf.append("年限")
            it["missing_fields"] = _mf
        it["parse_failed"] = (it.get("doc_parse_ok") is not None
                              and not it.get("doc_parse_ok"))
    # 轻量模式（列表分页 / 打包导出）不返回详情专用的大字段：
    # honors_json / projects_json / edu_history 在 50 人页里合计约 300KB，
    # 列表卡片一个都用不到，只有完整档案才需要。
    if light:
        for it in items:
            for _heavy in ("honors_json", "projects_json", "edu_history"):
                it.pop(_heavy, None)
    # 院校层次标签（v1.7.3）：每条都挂上（不限筛选时卡片也要显示 985/211 标签）。
    # **筛选也放这里**（v1.23.4）：原来只在 server 层筛，导致智能助手的
    # `search_candidates` 根本没这个参数——HR 问"985 的人有哪些"，
    # 助手只能回"没有标注 985/211 的候选人"，而列表页明明挂着这些标签。
    # 同一份口径只能有一处实现，否则两处必然漂移。
    for _i in items:
        _i["uni_tier"] = univ_mod.uni_tier(_i.get("school") or "")
        # v1.27：英语四六级归一后的档位。**在这一处算**（与 uni_tier 同一原则）：
        # 列表接口、智能体 `search_candidates`、导出都读这一个字段，
        # 不然"界面上筛六级"与"助手查六级"会给出两拨人。
        # 归一规则在 `pipeline.extract.cet_level`（唯一口径）。
        _i["cet_level"] = extract_mod.cet_level(_i.get("cet"))
        # v1.29.2：学历院校经历（JSON → 列表）。解析失败给空列表，
        # 绝不让一个脏值把整个列表接口带崩（这个字段只用于展示）。
        _i["edu_history"] = _loads_edu_history(
            _i.get("edu_history"),
            top_school=_i.get("school"), top_degree=_i.get("edu_level"))
        # v1.29：第一学历（本科）院校层次 + 海外院校标记。
        # **两个独立维度**（海外校既不是 985 也不是 211），也在这里算一次给三处用。
        _i["bachelor_tier"] = univ_mod.uni_tier(_i.get("first_degree_school") or "")
        _i["overseas"] = univ_mod.is_overseas(_i.get("school") or "")
        _i["verdict"] = stages_mod.verdict(
            _i.get("stage"), _i.get("outcome"), effective_sign_status(_i))
    # v1.29：国内院校层次。取值 985/211/**特殊**/**未识别**。
    # 「特殊」= v1.27 的 strong 名单（非 985/211 的强校）；v1.29 把它并进这一个维度，
    # 界面上不再有第二个入口指向同一批人（原来「院校层次」与「特定院校」是两个下拉，
    # 其中的"强势"与"特定院校"说的是同一集合）。
    # 「未识别」= **学校字段为空**，与"不是 985/211"严格分开：前者要人工补录，
    # 后者可以直接排除，混在一起 HR 会读成"这人不是 985"。
    if univ:
        _u = str(univ).strip()
        if _u == "未识别":
            items = [i for i in items if not (i.get("school") or "").strip()]
        elif _u == "特殊":
            items = [i for i in items if i.get("uni_tier") == "强势"]
        elif _u == "985":
            items = [i for i in items if i.get("uni_tier") == "985"]
        elif _u == "211":
            # 985 院校全部同时是 211，所以选 211 时 985 也算（与界面提示一致）
            items = [i for i in items
                     if i.get("uni_tier") in ("985", "211")]
    # v1.29：海外院校（**独立维度**，不与上面的国内层次混）。1 / 0 / 未识别。
    if overseas:
        _o = str(overseas).strip()
        if _o == "未识别":
            items = [i for i in items if i.get("overseas") is None]
        elif _o in ("1", "海外"):
            items = [i for i in items if i.get("overseas") is True]
        elif _o in ("0", "非海外"):
            items = [i for i in items if i.get("overseas") is False]
    # v1.29：第一学历层次。985 / 211 / 特殊 / 未识别（未识别 = 本科院校没抽到，需补录）
    if bachelor:
        _b = str(bachelor).strip()
        if _b == "未识别":
            items = [i for i in items
                     if not (i.get("first_degree_school") or "").strip()]
        elif _b == "特殊":
            items = [i for i in items if i.get("bachelor_tier") == "强势"]
        elif _b == "985":
            items = [i for i in items if i.get("bachelor_tier") == "985"]
        elif _b == "211":
            items = [i for i in items
                     if i.get("bachelor_tier") in ("985", "211")]
    # v1.27：特定院校（strong）。逗号分隔 = 并集（"看下这几所学校的人"）。
    # 比较前走 `univ._norm/_base` 归一，否则「中国科学院大学（北京）」这类
    # 带括号/校区的写法会漏。
    if strong:
        _names = [s for s in str(strong).split(",") if s.strip()]
        _want = {univ_mod._norm(s) for s in _names} | {univ_mod._norm(univ_mod._base(s)) for s in _names}
        items = [i for i in items
                 if univ_mod._norm(i.get("school") or "") in _want
                 or univ_mod._norm(univ_mod._base(i.get("school") or "")) in _want]
    # v1.27：英语四六级。逗号分隔 = 并集；"未提供"是**特殊值**（简历里没写）。
    # ⚠️ 三种语义必须严格分开：`cet_level` 有三个取值域 ——
    #   归一档位（'六级'/'专业四级'…）、'无'（简历明写未通过）、''（简历里没写）。
    # 不能写成 `i.get("cet_level") or "" in _want_lv`：
    # Python 里 `'' in ['六级']` 恒为 True（空串是任何串的子串），
    # 于是筛"六级"会把**全部没写四六级的人**都放进来 —— 看起来"筛了没用"。
    # 也不能让 '' 命中'未提供'之外的任何值，两者对 HR 的含义完全相反。
    if cet:
        _parts = [c.strip() for c in str(cet).split(",") if c.strip()]
        _want_lv = [c for c in _parts if c != "未提供"]
        _want_missing = "未提供" in _parts
        items = [i for i in items
                 if ((i.get("cet_level") or "") in _want_lv
                     if (i.get("cet_level") or "") else _want_missing)]

    if tier and tier != "ALL":
        if tier == "REVIEW":
            items = [i for i in items if i.get("needs_review")]
        elif tier == "UNCONFIRMED":
            items = [i for i in items if (i.get("app_status") or "待确认") != "已确认"]
        else:
            items = [i for i in items if (i.get("tier_final") or i.get("tier_suggested")) == tier]
    if education:
        # v2.0.2：**精确档位多选**（原来是"≥ 最低学历"，选大专会带出硕博）。
        # 解析规则与 server 层共用 `parse_education()`，不各写一份。
        _edu_want = parse_education(education)
        if _edu_want:
            items = [i for i in items
                     if _EDU_RANK.get(i.get("edu_level") or "", 0) in _edu_want]
    if min_years is not None:
        items = [i for i in items if (i.get("years_exp") or 0) >= int(min_years)]

    # 技能必须**先挂载再过滤**（v1.6 修复）：此前 `if skill:` 写在
    # `_attach_skills()` 之前，而 skills 字段是 `_attach_skills` 才填上的，
    # 于是 `i.get("skills", [])` 恒为空列表、`any(...)` 恒为 False——
    # 任何带技能条件的筛选都会返回 0 条（表现为"库里明明有 Java 候选人，
    # 对话却答『没有会 Java 的候选人』"）。keywords 过滤本来就在挂载之后，
    # 两处口径此前不一致，这也是它没被发现的原因。
    items = _attach_skills(conn, items, with_skills=not light)

    if skill:
        raw = [skill] if isinstance(skill, str) else list(skill)
        wants = [str(s).strip().lower() for s in raw if str(s).strip()]
        if wants:
            items = [i for i in items
                     if any(w in str(s).lower()
                            for w in wants for s in (i.get("skills") or []))]

    if keyword:
        # 关键词已在 SQL 阶段筛过（见上），这里无需重复——重复会导致
        # "轻量模式下二次过滤把技能命中的人筛掉"的老问题回归。
        pass
    # LIMIT 必须放在所有 Python 侧筛选之后：否则先截断再筛院校/学历/技能，
    # 会漏掉本应命中的候选人。
    if limit:
        items = items[:int(limit)]
    return items


_EDU_RANK = {"大专": 1, "专科": 1, "本科": 2, "学士": 2, "研究生": 3, "硕士": 3, "博士": 4}
# 公开别名：server 层做「学历」筛选与"无法判定人数"统计时复用同一把尺子，
# 避免两处各写一份阶梯、将来口径漂移。
EDU_RANK = _EDU_RANK


def parse_education(education: str | None) -> set[int]:
    """`education` 参数 → **精确档位集合**（v2.0.2：多选、精确匹配）。

    语义变更（业务方 2026-10-19）：原来是**最低学历**（≥ 该档），
    想筛"只要大专"时会把硕博一起带出来，用不了。现在改成**精确档位多选**：
    `education=大专,硕士` 只回这两档的人，不选 = 不限。

    同义档合并：`专科→大专`、`学士→本科`、`研究生→硕士`（都按 `_EDU_RANK` 归到同一档）。
    不合并会漏人 —— 简历里真会写"研究生"，选"硕士"时那个人就消失了。

    **为什么单独一个函数**：这条筛选在**两处**用到 ——
    `list_candidates()`（导出、智能助手、`/api/sources` 等）和
    `api_candidates()`（人才库界面，且它还要数"学历无法判定被隐藏了几人"）。
    解析规则只留一份，否则"界面筛出来的"和"导出的"迟早分叉
    （本项目在"两处各写一份组装"上已踩过多次）。
    """
    out: set[int] = set()
    for x in str(education or "").split(","):
        r = _EDU_RANK.get(x.strip(), 0)
        if r:
            out.add(r)
    return out

# 性别分组（含"未标注"）。**只用于展示与筛选，绝不进入 `tier.grade()`**。
# “未标注”是一个真实分组：简历没写性别的档案不能因为筛选而凭空消失。
GENDER_GROUPS = ("男", "女", "未标注")


def gender_matches(value: str | None, want: str | None) -> bool:
    """性别筛选的**唯一口径**：分布统计与结果过滤都走它，避免两处规则不一致。"""
    if not want:
        return True
    cur = (value or "").strip()
    if want == "未标注":
        return not cur
    return cur == want



def _group_honors(raw) -> dict:
    """把 honors_json 按 奖学金/荣誉/论文/专利 分组（缺类补空）。"""
    out = {"奖学金": [], "荣誉": [], "论文": [], "专利": []}
    try:
        items = json.loads(raw) if raw else []
    except (ValueError, TypeError):
        items = []
    for it in items or []:
        k = (it or {}).get("kind")
        if k in out:
            out[k].append({"name": (it or {}).get("name") or "",
                           "evidence": (it or {}).get("evidence") or ""})
    return out


def _load_certificates(raw) -> list[str]:
    """证书列表（只读展示/检索；抽取时已按证书词表过滤）。"""
    try:
        items = json.loads(raw) if raw else []
    except (ValueError, TypeError):
        items = []
    return [str(x).strip() for x in (items or []) if str(x).strip()]


def load_projects(raw) -> dict | None:
    """解析 projects_json 缓存。

    返回 None 表示**尚未提炼**（界面会懒加载一次）；返回
    `{"projects": [], "direction_summary": ""}` 表示**已提炼、确实没有项目**
    （界面不显示该区块，也不该反复调模型）。
    """
    if raw is None:
        return None
    try:
        data = json.loads(raw) if raw else {}
    except (ValueError, TypeError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    items = []
    for it in data.get("projects") or []:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "").strip()
        summary = str(it.get("summary") or "").strip()
        if name and summary:
            items.append({"name": name, "summary": summary,
                          "evidence": str(it.get("evidence") or "").strip()})
    return {"projects": items,
            "direction_summary": str(data.get("direction_summary") or "").strip()}


def candidate_detail(conn: sqlite3.Connection, cid: int) -> dict | None:
    """完整档案：人 + 全部投递 + 全部附件 + 技能（含证据）+ 标签。"""
    c = get_candidate(conn, cid)
    if not c:
        return None
    apps = [_decode(dict(r)) for r in conn.execute(
        """SELECT a.*, j.title AS job_title, j.dept AS job_dept
           FROM applications a LEFT JOIN jobs j ON j.id = a.job_id
           WHERE a.candidate_id = ? ORDER BY COALESCE(a.applied_at,'') DESC, a.id DESC""",
        (cid,)).fetchall()]
    # v6.6.11：这个人是否有过模型分析（按人算，不只按当前投递）——
    # 状态判定区分「从没分析过」和「分析过但这条投递的档位还没出」。
    _ci = conn.execute(
        "SELECT created_at FROM candidate_insights WHERE candidate_id = ? "
        "AND COALESCE(model, '') != '' ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    _cand_insight_at = _ci["created_at"] if _ci else None
    for _a in apps:
        # 每条投递的状态标签同样按实际情况给（完整档案的投递记录表要用）
        if _cand_insight_at:
            _a["candidate_insight_at"] = _cand_insight_at
        _a["status_display"], _a["status_hint"] = app_status_display(_a)
    docs = [_decode(dict(r)) for r in conn.execute(
        "SELECT * FROM documents WHERE candidate_id = ? ORDER BY id DESC", (cid,)).fetchall()]
    # v1.27：档案里简历附件与其他附件**分开两组**下发。
    # 为什么在服务端拆而不是让前端 filter：`documents[0]`（原文取用）必须是简历
    # ——若让前端自己过滤，它按下标取"最新一条"时可能取到作品集，简历原文就空了。
    # 口径：老库无 kind 列时 `_ensure_columns` 已补 'resume' 默认值，
    # 兜底再判一次 `kind != 'other'`（而不是 `== 'resume'`），
    # 免得手工改过库的记录两边都不显示。
    resume_docs = [d for d in docs if (d.get("kind") or "resume") != "other"]
    other_docs = [d for d in docs if (d.get("kind") or "resume") == "other"]
    for _d in docs:
        _d["kind"] = _d.get("kind") or "resume"
    skills = [_decode(dict(r)) for r in conn.execute(
        """SELECT s.canonical_name AS name, s.category, cs.level, cs.verified,
                  cs.evidence, cs.source, cs.from_doc_id
           FROM candidate_skills cs JOIN skills s ON s.id = cs.skill_id
           WHERE cs.candidate_id = ? ORDER BY cs.verified DESC, s.category, s.canonical_name""",
        (cid,)).fetchall()]
    tags = [_decode(dict(r)) for r in conn.execute(
        """SELECT t.name, t.category, ct.evidence, ct.source
           FROM candidate_tags ct JOIN tags t ON t.id = ct.tag_id
           WHERE ct.candidate_id = ? ORDER BY t.category, t.name""",
        (cid,)).fetchall()]
    # 命中/缺失来自最近一次投递
    latest = apps[0] if apps else {}
    # v1.25.6：完整档案里也给出"缺什么"——按**当前数据**实时算（姓名 / 年限 / 技能，
    # 与 tier.py 的口径一致），不看旧 breakdown，老数据也能说清；
    # 档案端有装配好的 skills，三项都可靠可判。
    _missing: list[str] = []
    if not (c.get("name") or "").strip():
        _missing.append("姓名")
    if c.get("years_exp") is None:
        _missing.append("年限")
    if not skills:
        _missing.append("技能")
    _raw_text = (resume_docs[0].get("raw_text") if resume_docs else "") or ""
    _age = extract_mod.resume_age(_raw_text, c.get("birth_year"))
    return {
        **c,
        # 年龄从简历原文读取（现有库 birth_year 多为空时实时计算，不改库）
        "age": _age,
        "applications": apps,
        "documents": docs,
        # 每次投递（含同一份简历的重复投递）的时间线；documents 仍只保留一份原件
        "submissions": list_submissions(conn, cid),
        # v1.27：简历附件 / 其他附件分开。`documents` 保留全量（老消费方不变），
        # 界面用这两个分组渲染两张表。
        "resume_documents": resume_docs,
        "other_documents": other_docs,
        "skills": skills,
        "tags": tags,
        "latest": latest,
        "tier_suggested": latest.get("tier_suggested"),
        "tier_final": latest.get("tier_final"),
        "score": latest.get("score"),
        "stage": latest.get("stage"),
        "status": latest.get("status"),
        # v1.29.2：面试信息**提到顶层**。档案弹层的「面试信息」区读的是 `d.*`，
        # 而这些值只存在于最新那条投递上 —— 之前没往顶层拷，界面输入框**永远是空的**，
        # HR 看到"这一步必填"的提示却又看不到已登记的单位，
        # 很可能就再填一遍（值倒是一样的，但会多一条审计，看着像改过）。
        # 与 `stage`/`status` 同一处理：那也是"当前这条投递的状态"。
        "application_id": latest.get("id"),
        "interview_unit": latest.get("interview_unit"),
        "interview_date": latest.get("interview_date"),
        "interview_slot": latest.get("interview_slot"),
        "interview_mode": latest.get("interview_mode"),
        "interview_place": latest.get("interview_place"),
        "outcome": latest.get("outcome"),
        "offer_sent_at": latest.get("offer_sent_at"),
        "signed_at": latest.get("signed_at"),
        "onboard_deadline": latest.get("onboard_deadline"),
        "onboard_status": latest.get("onboard_status"),
        "hire_unit": latest.get("hire_unit"),
        "sign_status": effective_sign_status(latest),
        # v1.25.7：投递备注不再占用顶层 note（改名 app_note 保留数据）；
        # 顶层 note 现在由 **c 提供 = 候选人的人工备注（HR 工作记录）。
        "app_note": latest.get("note"),
        "needs_review": latest.get("needs_review"),
        # v1.25.6：给完整档案用的"缺什么"清单与"原文是否读得出"（界面直接展示）
        "missing_fields": _missing,
        # v1.27：`parse_failed` / `raw_text` / `file_name` / `file_path` 全部改用
        # **简历附件组**（resume_docs）而不是 docs。
        # 原因：docs 是按 id 倒序的全量附件，最新一条很可能是作品集（kind='other'），
        # 而作品集 `parse_ok` 常为真、`raw_text` 是空的 —— 那样"简历读不出"
        # 会假性消失、简历原文变空。全程只读 docs[0] 的写法在这条数据下是错的。
        "parse_failed": bool(resume_docs) and resume_docs[0].get("parse_ok") is not None
                        and not resume_docs[0].get("parse_ok"),
        "reasons": latest.get("reasons") or [],
        "risks": latest.get("risks") or [],
        "hits": latest.get("hits") or [],
        "miss": latest.get("miss") or [],
        "raw_text": _raw_text,
        "file_name": resume_docs[0].get("file_name") if resume_docs else None,
        # 注意：守卫必须在**取值之前**。此前写成
        # `docs[0].get("archived_path") or (docs[0].get("file_path") if docs else None)`
        # —— `or` 左侧先求值，`docs` 为空时 `docs[0]` 直接 IndexError，
        # 于是"没有任何附件的候选人"（手工录入、或附件被清理过的）打开完整档案会 500。
        "file_path": ((resume_docs[0].get("archived_path") or resume_docs[0].get("file_path"))
                      if resume_docs else None),
        "tier_effective": latest.get("tier_final") or latest.get("tier_suggested"),
        # v1.27：英语四六级。`cet` 是简历原文表述（库里存的那份），
        # `cet_level` 是归一后的档位（界面下拉与人才库筛选都用它）。
        # 两个都下发：档案里 HR 要看到原文（与原件一致），也要能按档位改。
        "cet_level": extract_mod.cet_level(c.get("cet")),
        # v1.29.2：学历院校经历（库里是 JSON 字符串，这里解成列表给界面）
        "edu_history": _loads_edu_history(
            c.get("edu_history"),
            top_school=c.get("school"), top_degree=c.get("edu_level")),
        # v6.3.8：工作经历起止时间 + 时间线问题（教育断档 / 在读期间工作）。
        "work_history": _loads_work_history(c.get("work_history_json")),
        "timeline_issues": timeline_mod.analyze_timeline(
            _loads_edu_history(c.get("edu_history"),
                               top_school=c.get("school"),
                               top_degree=c.get("edu_level")),
            _loads_work_history(c.get("work_history_json"))),
        # v1.29.4（业务方）：档案「教育经历」要标 985/211 —— 与列表层同一口径
        # （`list_candidates` 里早就有这两个字段，详情层此前漏了），
        # 最高学历院校与第一学历院校的层次在这里一并算好下发。
        "uni_tier": univ_mod.uni_tier(c.get("school") or ""),
        "bachelor_tier": univ_mod.uni_tier(c.get("first_degree_school") or ""),
        # v2.0.6：最高学历 / 第一学历院校的**软科名次**（档案里两处都要显示排名）
        "uni_rank": (univ_mod.school_band(c.get("school") or "") or (None, None))[1],
        "uni_band": (univ_mod.school_band(c.get("school") or "") or (None, None))[0],
        "bachelor_rank": (univ_mod.school_band(c.get("first_degree_school") or "") or (None, None))[1],
        # v2.23（业务方 2026-10-21）：境外院校的 **QS 名次**。
        # 境外院校不在软科主榜里，硬用软科会全部显示"无排名"——
        # 两把尺子并列下发，界面按"有哪个显示哪个"决定标签文案。
        "uni_qs": univ_mod.school_qs(c.get("school") or ""),
        "bachelor_qs": univ_mod.school_qs(c.get("first_degree_school") or ""),
        "uni_overseas": univ_mod.is_overseas(c.get("school") or ""),
        "bachelor_overseas": univ_mod.is_overseas(c.get("first_degree_school") or ""),
        # 2026-11-23：院校的学科强项，**按对应的专业过滤**（最高学历按 major）。
        # 只读权威名单，不在这里调用模型——档案页要快；模型补全只在分析时按需发生并缓存。
        # 第一学历没有单独的专业字段，无法判断相关性，宁可不显示也不挂全校清单。
        "school_subjects": subject_mod.subjects_for_major(
            c.get("school") or "", c.get("major") or "")[:8],
        "bachelor_subjects": [],
        # v1.29.4（业务方）：来源邮件（标题/发件人/收信时间）随档案下发，
        # 展示在「简历附件」上方；非邮件来源（文件夹/上传）为 None。
        "source_mail": _source_mail_of(conn, resume_docs),
        # v2.0.8：**校名清洗**（展示口径）。库里实测有 `本硕太原理工大学` 这种脏值 ——
        # 它会让院校层次/排名匹配不上（连带校实力不参与档位判断），档案里也很难看。
        # 这里只改**下发值不写库**：HR 在档案里点保存时，干净的值才会落回库里。
        "school": univ_mod.clean_school_name(c.get("school")),
        "first_degree_school": univ_mod.clean_school_name(c.get("first_degree_school")),
        # v1.17：荣誉/论文/专利（按类分组，界面直接渲染）
        "honors": _group_honors(c.get("honors_json")),
        # v5.1.1：资格类证书（与荣誉/论文/专利分开）
        "certificates": _load_certificates(c.get("certificates_json")),
        # v4.0.18：AI 提炼的项目经历；None = 尚未提炼，界面据此懒加载一次
        "projects": load_projects(c.get("projects_json")),
        "projects_checked": c.get("projects_json") is not None,
    }


def merge_candidates(conn: sqlite3.Connection, src_id: int, dst_id: int,
                     operator: str = "HR", role: str = "recruiter") -> dict:
    """软合并：把 src 的投递/文档/技能/标签挂到 dst，src 标记 merged_into（可拆）。"""
    if src_id == dst_id:
        return {"ok": False, "error": "不能与自身合并"}
    src, dst = get_candidate(conn, src_id), get_candidate(conn, dst_id)
    if not src or not dst:
        return {"ok": False, "error": "候选人不存在"}
    if src.get("merged_into") or dst.get("merged_into"):
        return {"ok": False,
                "error": "源档或目标档已经处于合并状态；请先拆分，不能形成 A→B→A 的环"}
    # 先拿写锁，避免两个并发合并各自通过上面的校验
    begin_immediate(conn)
    src, dst = get_candidate(conn, src_id), get_candidate(conn, dst_id)
    if not src or not dst or src.get("merged_into") or dst.get("merged_into"):
        conn.rollback()
        return {"ok": False, "error": "合并状态已变化，请刷新后重试"}
    if dst.get("archived_at"):
        conn.rollback()
        return {"ok": False,
                "error": "目标档案在归档区，合并进去会让人从人才库/检索里消失；"
                         "请先取消归档再合并"}
    # v1.13.6：搬过去的同时**记下来源**，否则"撤销合并"无法把它们搬回来
    conn.execute("UPDATE applications SET candidate_id = ?, merged_from_candidate = ?, "
                 "updated_at = ? WHERE candidate_id = ?",
                 (dst_id, src_id, now(), src_id))
    conn.execute("UPDATE documents SET candidate_id = ?, merged_from_candidate = ? "
                 "WHERE candidate_id = ?", (dst_id, src_id, src_id))
    # 投递时间线也属于档案；不搬会让合并后看不到源档的投递事件。
    conn.execute("UPDATE submission_events SET candidate_id = ? WHERE candidate_id = ?",
                 (dst_id, src_id))
    # 技能：冲突时保留已有，其余迁移
    conn.execute(
        """INSERT OR IGNORE INTO candidate_skills
           (candidate_id, skill_id, level, evidence, verified, from_doc_id, source, created_at)
           SELECT ?, skill_id, level, evidence, verified, from_doc_id, source, created_at
           FROM candidate_skills WHERE candidate_id = ?""",
        (dst_id, src_id),
    )
    conn.execute(
        """INSERT OR IGNORE INTO candidate_tags (candidate_id, tag_id, evidence, source, created_at)
           SELECT ?, tag_id, evidence, source, created_at FROM candidate_tags WHERE candidate_id = ?""",
        (dst_id, src_id),
    )
    # 分析结论与向量也属于档案的一部分；只搬投递/附件会让合并后的档案“少了判断”。
    conn.execute(
        """INSERT OR IGNORE INTO candidate_insights
           (candidate_id, application_id, summary, reasons, risks, evidence,
            source, model, created_at)
           SELECT ?, application_id, summary, reasons, risks, evidence,
                  source, model, created_at
           FROM candidate_insights WHERE candidate_id = ?""",
        (dst_id, src_id),
    )
    conn.execute(
        """INSERT OR IGNORE INTO embeddings
           (owner_type, owner_id, model, dim, vector, text_hash, created_at)
           SELECT owner_type, ?, model, dim, vector, text_hash, created_at
           FROM embeddings WHERE owner_type = 'candidate' AND owner_id = ?""",
        (dst_id, src_id),
    )
    conn.execute("UPDATE candidates SET merged_into = ?, pool_status = '已归档', updated_at = ? WHERE id = ?",
                 (dst_id, now(), src_id))
    add_audit(conn, "candidate", str(dst_id), "merge",
              f"源档 #{src_id} {src.get('name')}", f"并入本档 #{dst_id} {dst.get('name')}",
              operator, role)
    conn.commit()
    return {"ok": True, "merged_into": dst_id, "src": src_id}


def split_candidate(conn: sqlite3.Connection, src_id: int, operator: str = "HR",
                    role: str = "recruiter") -> dict:
    """撤销软合并：**把当初搬过去的投递与附件搬回来**（v1.13.6）。

    为什么必须搬：合并只是"挂过去"，撤销就必须"挂回来"——否则拆分后源档案
    变成一个没有任何投递的空壳，而它的投递永久留在主档下（实测缺陷）。

    只搬**带 `merged_from_candidate = src_id` 标记**的行：那些才是当初从本档
    搬过去的。合并发生在加标记之前的老数据没有这个痕迹 → **如实说明无法自动搬回**，
    不假装拆干净了（HR 可以到主档手工处理）。

    技能/标签不搬：它们是派生属性，本档下次分析/刷新时会重新生成。
    """
    # 先看合并记录（拆分要写在同一批里，避免中途失败留下半拆状态）
    begin_immediate(conn)
    src = get_candidate(conn, src_id)
    dst_id = (src or {}).get("merged_into")
    moved = {"applications": 0, "documents": 0, "legacy_untracked": False}
    if dst_id:
        _aids = [r["id"] for r in conn.execute(
            "SELECT id FROM applications WHERE candidate_id = ? "
            "AND merged_from_candidate = ?", (dst_id, src_id)).fetchall()]
        cur = conn.execute(
            "UPDATE applications SET candidate_id = ?, merged_from_candidate = NULL, "
            "updated_at = ? WHERE candidate_id = ? AND merged_from_candidate = ?",
            (src_id, now(), dst_id, src_id))
        moved["applications"] = cur.rowcount or 0
        cur = conn.execute(
            "UPDATE documents SET candidate_id = ?, merged_from_candidate = NULL "
            "WHERE candidate_id = ? AND merged_from_candidate = ?", (src_id, dst_id, src_id))
        moved["documents"] = cur.rowcount or 0
        if _aids:
            _ph = ",".join("?" for _ in _aids)
            conn.execute(
                f"UPDATE submission_events SET candidate_id = ? "
                f"WHERE candidate_id = ? AND application_id IN ({_ph})",
                (src_id, dst_id, *_aids))
            # 合并时复制到目标档的分析结论也跟着投递搬回去，否则拆分后
            # 目标档会显示属于源档投递的分析。
            conn.execute(
                f"DELETE FROM candidate_insights WHERE candidate_id = ? "
                f"AND application_id IN ({_ph})", (dst_id, *_aids))
        # 合并过、但一条都没标记 → 老数据（加标记之前合的），如实说
        if not moved["applications"] and not moved["documents"]:
            moved["legacy_untracked"] = bool(conn.execute(
                "SELECT 1 FROM candidates WHERE id = ? AND merged_into = ?",
                (src_id, dst_id)).fetchone())
    conn.execute("UPDATE candidates SET merged_into = NULL, pool_status = '在池', updated_at = ? WHERE id = ?",
                 (now(), src_id))
    _detail = (f"恢复为独立档，投递搬回 {moved['applications']} 条、附件 {moved['documents']} 份"
               if not moved["legacy_untracked"] else
               "恢复为独立档；注意：这次合并发生在系统记录来源之前，"
               "投递无法自动搬回（如需归位请到主档手工处理）")
    add_audit(conn, "candidate", str(src_id), "split", "已并入其他档", _detail, operator, role)
    conn.commit()
    return {"ok": True, "id": src_id, "moved": moved, "note": _detail}


def suspicious_duplicates(conn: sqlite3.Connection, cid: int) -> list[dict]:
    """给出“疑似重复”提示（不自动合并）。

    业务口径：**只按姓名完全一致提示**。同校、同专业、同手机号、同邮箱等
    其他相似条件都不进入这里，避免把同名以外的大量正常档案误报成重复。
    """
    me = get_candidate(conn, cid)
    if not me:
        return []
    name = str(me.get("name") or "").strip()
    if not name or name in {"未识别", "未知", "姓名未识别"}:
        return []
    rows = conn.execute(
        "SELECT id, name, school, major, edu_level FROM candidates "
        "WHERE TRIM(name) = ? AND id != ? AND merged_into IS NULL",
        (name, cid),
    ).fetchall()
    return [{**_decode(dict(r)), "reason": "姓名相同"} for r in rows]


# ============================================================
# 投递
# ============================================================

def insert_application(conn: sqlite3.Connection, rec: dict) -> int:
    stamp = now()
    cur = conn.execute(
        """INSERT INTO applications
           (candidate_id, job_id, suggested_job_id, channel, applied_at, resume_doc_id,
            score, tier_suggested,
            tier_final, stage, status, note, needs_review, reasons, risks, hits, miss,
            preferred_hit, breakdown, extract_mode, confidence, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (rec.get("candidate_id"), rec.get("job_id"), rec.get("suggested_job_id"),
         rec.get("channel", "文件夹"),
         # `rec.get("applied_at", stamp)` 在 key 存在但值为 None 时会返回 None，
         # 写成 NULL 后排序会把它甩到最后（COALESCE 到空串），档案页"最新投递"就取错行。
         (rec.get("applied_at") or stamp), rec.get("resume_doc_id"), rec.get("score"),
         rec.get("tier_suggested"), None, rec.get("stage") or stages_mod.DEFAULT_STAGE,
         rec.get("status", "待确认"), rec.get("note", ""),
         1 if rec.get("needs_review") else 0,
         json.dumps(rec.get("reasons", []), ensure_ascii=False),
         json.dumps(rec.get("risks", []), ensure_ascii=False),
         json.dumps(rec.get("hit", rec.get("hits", [])), ensure_ascii=False),
         json.dumps(rec.get("miss", []), ensure_ascii=False),
         json.dumps(rec.get("preferred_hit", []), ensure_ascii=False),
         json.dumps(rec.get("breakdown", {}), ensure_ascii=False),
         rec.get("extract_mode"), rec.get("confidence"), stamp, stamp),
    )
    conn.commit()
    return cur.lastrowid


def get_application(conn: sqlite3.Connection, aid: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM applications WHERE id = ?", (aid,)).fetchone())


def latest_application(conn: sqlite3.Connection, cid: int) -> dict | None:
    return _row(conn.execute(
        "SELECT * FROM applications WHERE candidate_id = ? "
        "ORDER BY COALESCE(applied_at,'') DESC, id DESC LIMIT 1", (cid,)).fetchone())


def list_applications(conn: sqlite3.Connection, cid: int | None = None,
                      job_id: int | None = None, stage: str | None = None) -> list[dict]:
    sql = ("SELECT a.*, c.name AS candidate_name, j.title AS job_title "
           "FROM applications a LEFT JOIN candidates c ON c.id = a.candidate_id "
           "LEFT JOIN jobs j ON j.id = a.job_id")
    where, args = [], []
    if cid:
        where.append("a.candidate_id = ?")
        args.append(cid)
    if job_id:
        where.append("a.job_id = ?")
        args.append(job_id)
    if stage:
        where.append("a.stage = ?")
        args.append(stage)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY COALESCE(a.applied_at,'') DESC, a.id DESC"
    return [_decode(dict(r)) for r in conn.execute(sql, args).fetchall()]


def list_interview_events(conn: sqlite3.Connection, date_from: str, date_to: str,
                          with_contact: bool = False) -> list[dict]:
    """日程页的面试事件：只取「待面试」且已登记面试日期的投递。

    按 `interview_date` 的日期前缀过滤（列里可能存 `YYYY-MM-DD HH:MM`）。
    同一候选人投多个岗位会有多条投递，各自是独立事件，用 application_id 区分。
    `with_contact=True` 只给导出用：多取 `phone_enc`，由调用方解密成明文；
    普通日历接口必须保持默认 False，避免把密文下发到前端。
    """
    contact_col = ", c.phone_enc AS phone_enc" if with_contact else ""
    rows = conn.execute(
        f"""SELECT a.id AS application_id, a.candidate_id,
                  c.name AS candidate_name, c.edu_level, c.school, c.major,
                  a.job_id, j.title AS job_title, a.stage,
                  a.interview_date, a.interview_slot, a.interview_unit,
                  a.interview_mode, a.interview_place, a.tier_final{contact_col}
           FROM applications a
           JOIN candidates c ON c.id = a.candidate_id
           LEFT JOIN jobs j ON j.id = a.job_id
           WHERE a.stage = ?
             AND COALESCE(c.archived_at, '') = ''
             AND a.interview_date IS NOT NULL
             AND TRIM(a.interview_date) <> ''
             AND substr(a.interview_date, 1, 10) BETWEEN ? AND ?
           ORDER BY a.interview_date, c.name""",
        ("待面试", date_from, date_to)).fetchall()
    return [_decode(dict(r)) for r in rows]


def set_application_tier(conn: sqlite3.Connection, aid: int, tier: str,
                         note: str | None = None, operator: str = "HR",
                         role: str = "recruiter") -> dict | None:
    cur = get_application(conn, aid)
    if not cur:
        return None
    before = cur.get("tier_final") or cur.get("tier_suggested")
    # v1.14.1：**不再顺手把复核状态置成"已确认"**。
    # 档位（tier_final）与复核（status）是两件独立的事——HR 可以认同系统给的 A 档
    # 而不改任何值；以前逼着"改档位"才能消掉标签，等于诱导 HR 污染自己的判断。
    # 复核请走独立的 review_mark()。
    # note=None 表示“不改备注”；不能把读到的旧值再写回去，否则会覆盖
    # 同时发生的发信记录/另一条备注修改。
    if note is None:
        conn.execute(
            "UPDATE applications SET tier_final = ?, updated_at = ? WHERE id = ?",
            (tier, now(), aid))
    else:
        conn.execute(
            "UPDATE applications SET tier_final = ?, note = ?, updated_at = ? WHERE id = ?",
            (tier, note, now(), aid))
    add_audit(conn, "application", str(aid), "set_tier", str(before), str(tier), operator, role)
    conn.commit()
    return get_application(conn, aid)



def review_mark(conn: sqlite3.Connection, aid: int, operator: str = "HR",
                role: str = "recruiter") -> dict | None:
    """标记「HR 已复核这条建议」（**不改档位**）。

    为什么要有这个独立动作（v1.14.1）：系统给的建议档要么认可、要么改。
    如果"认可"只能通过改档位来表达，HR 为了消掉标签就会去动档位——
    而 HR 真正的判断（tier_final）被"顺手确认"污染了，是更坏的事。
    所以：认可 = 点一下复核（写 review 审计）；改判 = 改档位（写 set_tier 审计）。两件事分开记。
    """
    cur = get_application(conn, aid)
    if not cur:
        return None
    if (cur.get("status") or "") == "已确认":
        return cur  # 已经复核过，不重复写审计
    conn.execute("UPDATE applications SET status = '已确认', updated_at = ? WHERE id = ?",
                 (now(), aid))
    add_audit(conn, "application", str(aid), "review",
              f"建议档 {cur.get('tier_suggested') or '（无）'}",
              "HR 复核认可（未改档位）", operator, role)
    conn.commit()
    return get_application(conn, aid)


def unreview_mark(conn: sqlite3.Connection, aid: int, operator: str = "HR",
                  role: str = "recruiter") -> dict | None:
    """撤销复核（回到"未复核"）。用于 HR 觉得"我还没想清楚"时。"""
    cur = get_application(conn, aid)
    if not cur:
        return None
    conn.execute("UPDATE applications SET status = '待确认', updated_at = ? WHERE id = ?",
                 (now(), aid))
    add_audit(conn, "application", str(aid), "unreview", "已复核", "撤销复核（回到未复核）",
              operator, role)
    conn.commit()
    return get_application(conn, aid)


#: 建单**之后**可更新的 applications 字段（**白名单**）。
#: 为什么要有白名单：`insert_application` 是**显式列清单**，新增列漏加进去会
#: "传了却静默丢弃"（`cet`、`grad_date` 各栽过一次）。这个白名单让"建单后写入"
#: 有一条明确的、可枚举的通道，配合自检里的覆盖判据：
#: `_ADD['applications']` 的每一列，必须落在 insert 列清单或本白名单里 —— 二者皆无即报错。
APPLICATION_WRITABLE = (
    "outcome", "interview_unit", "interview_date", "interview_slot", "interview_mode",
    "interview_place",
    "interviewed_at", "offer_sent_at", "signed_at", "onboard_deadline", "onboard_status",
    "hire_unit", "sign_status",
)

#: 写审计时字段的中文名（缺一个就会在审计文案里露出英文键名）
APPLICATION_FIELD_LABEL = {
    "outcome": "结论", "interview_unit": "面试单位", "interview_date": "面试日期",
    "interview_slot": "面试时段", "interview_mode": "面试方式",
    "interview_place": "面试地点",
    "interviewed_at": "进入面试时间", "offer_sent_at": "录用函日期",
    "signed_at": "签约时间", "onboard_deadline": "入职最后期限",
    "onboard_status": "入职情况", "hire_unit": "录用单位",
    "sign_status": "签约情况",
}

#: 签约情况的完整取值。**未签约** 是默认，不是“空”。
SIGN_STATUSES = ("未签约", "已签约", "拒签", "毁约")


def effective_sign_status(app: dict) -> str:
    """把新字段与历史数据统一成「未签约/已签约/拒签/毁约」。

    历史库里 已签约/拒签 写在 outcome 上；还有一部分只填了 signed_at。
    迁移不做批量改库（会破坏审计口径），读取时在**这一处**兼容：
      显式 sign_status 优先 → outcome 的旧签约值 → signed_at 视为已签约。
    这样进度表、面试名单、档案页看到的永远是同一档。
    """
    s = str(app.get("sign_status") or "").strip()
    if s in SIGN_STATUSES:
        return s
    o = str(app.get("outcome") or "").strip()
    if o == "已签约":
        return "已签约"
    if o == "拒签":
        return "拒签"
    if o == "毁约":
        return "毁约"
    if app.get("signed_at"):
        return "已签约"
    return "未签约"


def _promote_onboarding_after_fields(conn: sqlite3.Connection, aid: int,
                                     cur: dict, changed: dict,
                                     operator: str, role: str) -> None:
    """维护了签约时间 / 入职期限 / 签约状态后，自动进入「待入职」（v6.6.12）。

    业务口径（2026-11-30）：**签约时间一填、或入职最后期限一填，这个人就应该
    是「待入职」**，不再要求 HR 另外手动点一次阶段。之后若改判毁约/拒签，
    阶段保持在「待入职」，进度条在当前节点画红 ×（由 stages/UI 现有逻辑处理）。

    放在 db 层而不是某个接口里：界面保存、助手提案、招聘进度快速归属
    都会走 `update_application_fields`，规则只有一份才不会漂移。
    """
    _trigger = (
        ("signed_at" in changed and str(changed.get("signed_at") or "").strip())
        or ("onboard_deadline" in changed
            and str(changed.get("onboard_deadline") or "").strip())
        or (str(changed.get("sign_status") or "").strip() == "已签约")
    )
    if not _trigger:
        return
    order = stages_mod.all_stages()
    if "待入职" not in order:
        return
    stage = stages_mod.normalize_stage(cur.get("stage"))
    if stage not in order:
        return
    # 已到待入职 / 已结束（在待入职之后）都不回退，避免把人工推进改回去
    if order.index(stage) >= order.index("待入职"):
        return
    try:
        set_application_stage(conn, aid, "待入职", operator=operator, role=role,
                              skip_auto_archive=True,
                              expected_stage=str(cur.get("stage") or ""))
    except ValueError as exc:
        # 必填项/阶段并发变化等：字段已保存，阶段推进失败不应把整次保存炸掉
        print(f"[onboard] 投递#{aid} 自动进入待入职失败（字段已保存）：{exc}",
              file=sys.stderr)


def update_application_fields(conn: sqlite3.Connection, aid: int, *,
                              operator: str = "HR", role: str = "recruiter",
                              outcome: str | None = None, **fields) -> dict | None:
    """更新一条投递的业务字段（**白名单**，逐字段写审计）。

    只认 `APPLICATION_WRITABLE` 里的列，白名单外的键**直接忽略**（不报错）——
    这样调用方多传一个内部字段不会炸，但也绝不会悄悄写进库。
    返回更新后的投递；没变化则原样返回且不写审计（避免"保存了但什么都没改"制造噪音）。

    ⚠️ `outcome` 单独提出来是为了能区分"**不改结论**"与"**把结论清空**"：
    `outcome=None` 表示不改；要清空传空串 `""`。两者在流程上含义不同
    （拒签→改判拟录用时必须能把结论清掉），用一个 None 表达不了。
    """
    cur = get_application(conn, aid)
    if not cur:
        return None
    patch: dict = {}
    if outcome is not None:
        patch["outcome"] = str(outcome).strip() or None
    for k, v in fields.items():
        if k in APPLICATION_WRITABLE and k != "outcome":
            v = v if v is None or isinstance(v, str) else str(v)
            # v6.6.12：录用函只记日期，不记具体时刻（业务方 2026-11-30）。
            if k == "offer_sent_at" and v:
                v = str(v).strip()[:10] or None
            patch[k] = v

    changed = {k: v for k, v in patch.items()
               if (cur.get(k) or None) != (v or None)}
    if not changed:
        return cur
    _stamp = now()
    sets = ", ".join(f"{k} = ?" for k in changed)
    conn.execute(f"UPDATE applications SET {sets}, updated_at = ? WHERE id = ?",
                 (*changed.values(), _stamp, aid))
    # 审计逐字段写：改前改后都留痕，"谁把结论从拒签改回拟录用"能查
    for k, v in changed.items():
        add_audit(conn, "application", str(aid), "set_field",
                  str(cur.get(k) or "（空）"),
                  f"{APPLICATION_FIELD_LABEL.get(k, k)} → {v or '（空）'}", operator, role)
    conn.commit()
    # v6.6.12：签约时间/入职期限/已签约 → 自动进入「待入职」
    _promote_onboarding_after_fields(conn, aid, cur, changed, operator, role)
    return get_application(conn, aid)


def _own_transaction(func):
    """给「先查后写」的 db 函数补事务归属：自己开的事务自己提交/回滚。

    调用方已经在外层事务里时不抢边界（由外层统一提交/回滚）。这样批量循环里
    某一个人失败会立刻回滚他那半截写入；不会因为下一个人 commit 把失败者的
    阶段 UPDATE 顺手提交、审计却丢了。
    """
    @functools.wraps(func)
    def wrapper(conn, *args, **kwargs):
        own = not conn.in_transaction
        if own:
            begin_immediate(conn)
        try:
            out = func(conn, *args, **kwargs)
        except Exception:
            if own:
                conn.rollback()
            raise
        else:
            if own:
                conn.commit()
            return out
    return wrapper


@_own_transaction
def set_application_stage(conn: sqlite3.Connection, aid: int, stage: str,
                          outcome: str | None = None,
                          sign_status: str | None = None,
                          operator: str = "HR", role: str = "recruiter",
                          skip_auto_archive: bool = False,
                          expected_stage: str | None = None) -> dict | None:
    """推进投递阶段，可选同时写结论标签，并在**走到「已结束」时**归档。

    ⚠️ **归档只有两个入口**（业务方 2026-10-16 明确）：
      ① 阶段推进到「已结束」；② HR 点「归档」（单个 / 批量 / 按年）。
      **其它任何操作都不归档** —— 改档位、改面试信息、发邮件、导出、打结论标签
      （拟录用 / 不录用）都只是改字段。
      理由：归档会把人从人才库**移走**（不可逆的隐藏动作，档案与原件都还在），
      而"信息填全了""标签打好了"这类中间状态远没到该收起来的时候 ——
      之前把"打标签"顺手带上归档，就会出现"刚标了不录用、人就没了、
      HR 改判回来还得去归档页捞"的荒谬情况。

    v1.29 新增：
      - `outcome`：结论标签。**必须属于该阶段**（`已面试`→拟录用/不录用、
        `已发放offer`→已签约/拒签），否则拒绝 —— 挡住「已面试·已签约」这种
        不存在的组合。传 None 表示不改结论。**打标签不动阶段**。
      - 进入「已面试」时写 `interviewed_at`（只在首次写；重复推进不覆盖）。
        它的**唯一用途**是圈定"曾到过已面试"的导出行集 —— 详见 `list_interviewed`。
      - 走到「已结束」时：该候选人**所有**投递都到终点才归档
        （`count_pending_applications`："必须全部到终点才算处理完"）。

    ⚠️ **防双向环**：`set_candidate_archived(archived=True)` 里有反向联动 ——
    归档时把该人进行中的投递统一置为「已结束」。两个方向同时存在。
    `skip_auto_archive=True` 就是用来切断这条潜在环的：归档流程内部的写操作
    **不得**再触发归档判定。**不要**把这个参数当成可选项删掉。
    """
    cur = get_application(conn, aid)
    if not cur:
        return None
    if expected_stage is not None and str(cur.get("stage") or "") != str(expected_stage):
        raise ValueError(
            f"阶段已变化：读取时是「{expected_stage}」，现在已是「{cur.get('stage') or ''}」；"
            "为避免把人工推进改回去，本次没有执行")
    st = str(stage or "").strip()
    if not st:
        return get_application(conn, aid)
    if not stages_mod.is_valid_stage(st):
        raise ValueError(f"未知阶段「{st}」；可用阶段：{'、'.join(stages_mod.all_stages())}")
    _from = str(cur.get("stage") or "")
    # v1.29：这一步**必填**的字段没过就先拦住（业务方裁定：面试单位在进入待面试之前就要填）。
    # 放在 db 层而不是界面层：界面有三条推进路径（卡片下拉 / 管道下拉 / 智能助手提案），
    # 只在界面拦 = 另两条绕过；助手那条更糟，会生成一个注定失败的提案。
    _req = stages_mod.required_fields(_from, st)
    if _req:
        _missing = [k for k in _req if not str(cur.get(k) or "").strip()]
        if _missing:
            _labels = "、".join(stages_mod.REQUIRED_FIELD_LABEL.get(k, k) for k in _missing)
            raise ValueError(
                f"从「{_from}」推进到「{st}」之前必须先填：{_labels}。"
                + (stages_mod.require_hint(_from, st) or ""))
    oc = str(outcome).strip() if outcome is not None else None
    ss = str(sign_status).strip() if sign_status is not None else None
    # v4.0.17：历史阶段动作把「已签约/拒签/毁约」写在 outcome 上；这里把它们
    # 转成 sign_status，**不再覆盖面试结论**（outcome 留拟录用/不录用）。
    _legacy_sign = oc in ("已签约", "拒签", "毁约")
    if _legacy_sign:
        if st not in ("已发放offer", "待入职", "已结束"):
            raise ValueError("「已签约 / 拒签 / 毁约」只能在「已发放offer」、"
                             "「待入职」或「已结束」阶段登记")
        ss = oc
        oc = None
    if ss and ss not in SIGN_STATUSES:
        raise ValueError(f"签约情况只能是：{'、'.join(SIGN_STATUSES)}")
    # 结论标签必须属于"离开的那个环节"（见 stages.outcome_allowed_from）：
    # 只按目标阶段校验的话，`已面试→已结束+不录用` 会被自己拦住——流程根本走不通。
    if oc and not stages_mod.outcome_allowed_from(_from, st, oc):
        _ok = stages_mod.outcomes_of(_from) + [
            o for o in stages_mod.outcomes_of(st) if o not in stages_mod.outcomes_of(_from)]
        raise ValueError(
            f"「{_from} → {st}」这一步不能打结论「{oc}」；"
            + (f"可选：{'、'.join(_ok)}" if _ok else "这一步没有结论标签"))

    _stamp = now()
    if st != _from:
        sets = ["stage = ?", "stage_changed_at = ?", "updated_at = ?"]
        vals: list = [st, _stamp, _stamp]
    else:
        # 只改结论/签约（阶段没变）不能刷新 stage_changed_at ——
        # 否则「停留 N 天/超期」会被一次打标签清零。
        sets = ["stage = ?", "updated_at = ?"]
        vals = [st, _stamp]
    # 结论：只在调用方明确传了才动（None = 保留原值，"" = 清空）。
    # 旧的签约动作不算“改结论”，因此不写 outcome。
    if outcome is not None and not _legacy_sign:
        sets.insert(1, "outcome = ?")
        vals.insert(1, oc or None)
    if ss:
        sets.insert(1, "sign_status = ?")
        vals.insert(1, ss)
        # 显式签约状态落库时，清掉历史遗留的 outcome=已签约/拒签/毁约，
        # 避免同一行“未签约 + 已签约结论”自相矛盾。outcome=拟录用/不录用保留。
        if _legacy_sign and str(cur.get("outcome") or "") in (
                "已签约", "拒签", "毁约"):
            sets.insert(1, "outcome = ?")
            vals.insert(1, None)
        # 签约/拒签与签约时间保持一致：未签约/拒签清空日期，已签约没有日期就补今天。
        if ss in ("未签约", "拒签"):
            if cur.get("signed_at"):
                sets.insert(1, "signed_at = ?")
                vals.insert(1, None)
        elif ss == "已签约" and not cur.get("signed_at"):
            sets.insert(1, "signed_at = ?")
            vals.insert(1, today())
    # 「已面试」写首次进入时间：已有值就不覆盖，否则"第一次面试时间"会被反复改掉
    if st == "已面试" and not cur.get("interviewed_at"):
        sets.insert(1, "interviewed_at = ?")
        vals.insert(1, _stamp)
    if expected_stage is not None:
        _cur_stage = str(expected_stage)
        _cur = conn.execute(
            f"UPDATE applications SET {', '.join(sets)} "
            "WHERE id = ? AND stage = ?", (*vals, aid, _cur_stage))
        if (_cur.rowcount or 0) != 1:
            # 事务归属交给 `_own_transaction`：自己开的事务它负责回滚；
            # 外层事务则留给外层，不能在这里误回滚别人的写入。
            raise ValueError("阶段已被其他操作改动，本次没有执行；请刷新后重试")
    else:
        conn.execute(f"UPDATE applications SET {', '.join(sets)} WHERE id = ?",
                     (*vals, aid))
    _desc = st + (f"（{oc}）" if oc else "") + (f"｜签约：{ss}" if ss else "")
    add_audit(conn, "application", str(aid), "set_stage", cur.get("stage"), _desc,
              operator, role, commit=False)

    # ---- 流程走完 → 自动归档（只在该阶段被标记为 auto_archive_on 时）----
    # ⚠️ **自动归档只有这一处**。原先 `server.api_set_stage` 里还写了一份
    # "到「已结束/已入职」就归档"的**无条件**版本 —— 那是错的：一个人可能同时
    # 在两个岗位的流程里，结束其中一个不代表该归档（`count_pending_applications`
    # 的 docstring 写得很清楚："必须全部到终点"）。两处并存必然分叉，
    # 所以服务端那份已删除，改为读本函数返回的 `_auto_archived`。
    auto_archived = False
    if not skip_auto_archive and stages_mod.is_auto_archive(st):
        cid = cur.get("candidate_id")
        if cid:
            left = count_pending_applications(conn, int(cid))
            c = get_candidate(conn, int(cid))
            if left == 0 and c and not (c.get("archived_at") or ""):
                # 显式 skip：归档内部会把"进行中"的投递置为已结束，
                # 若那里回头再调本函数就会形成环（见 docstring）
                set_candidate_archived(conn, int(cid), archived=True,
                                       operator=operator, role=role,
                                       skip_auto_archive=True)
                auto_archived = True
    # 阶段变更、审计、自动归档由 `_own_transaction` 统一提交；
    # 自己开的事务失败会整笔回滚，外层事务则交给外层。
    out = get_application(conn, aid)
    if out is not None:
        # 给调用方（服务端/助手）一个明确的"刚才顺手归档了"信号。
        # 用下划线前缀与普通业务字段区分开，和 candidates 上的 `_ended_applications` 同一约定。
        out["_auto_archived"] = auto_archived
    return out


def _set_candidate_archived_locked(conn: sqlite3.Connection, cid: int,
                                   archived: bool, operator: str, role: str,
                                   skip_auto_archive: bool = False) -> dict | None:
    """单条归档的**事务内**实现：不 BEGIN / COMMIT / ROLLBACK。

    批量归档与自动归档都复用它；事务边界由调用方掌握。这样批量归档
    要么整批生效、要么整批回滚，不会出现"前 20 人已归档、第 21 人失败"。
    """
    cur = get_candidate(conn, cid)
    if not cur:
        return None
    # 合并后的壳档不是“人”：归档它会让 split 恢复出来的真档仍带 archived_at，
    # 看起来像“拆分没把人还回来”。批量/单条/自动归档一律跳过。
    if str(cur.get("merged_into") or "").strip():
        out = dict(cur)
        out["_ended_applications"] = 0
        out["_unchanged"] = True
        out["_merged"] = True
        return out
    # 幂等：重复点归档不能刷新 archived_at（它会成为 30 天保留期起算点），
    # 重复点取消归档也不应重复写审计。
    if archived and cur.get("archived_at"):
        out = dict(cur)
        out["_ended_applications"] = 0
        out["_unchanged"] = True
        return out
    if not archived and not cur.get("archived_at"):
        out = dict(cur)
        out["_ended_applications"] = 0
        out["_unchanged"] = True
        return out
    ts = now() if archived else None
    _cond = "COALESCE(archived_at,'') = ''" if archived else "COALESCE(archived_at,'') != ''"
    _cur = conn.execute(
        f"UPDATE candidates SET archived_at = ? WHERE id = ? AND {_cond}",
        (ts, cid))
    if (_cur.rowcount or 0) != 1:
        out = dict(get_candidate(conn, cid) or cur)
        out["_ended_applications"] = 0
        out["_unchanged"] = True
        return out
    ended = 0
    if archived:
        # 终态表从配置取（v1.29）：不再写死 `(已结束, 已入职)` 两个值——
        # 「已入职」已按业务方裁定去掉，写死的话历史值会被当成"未结束"，
        # 卡住上面那条自动归档，也会混进"进行中投递"统计。
        _ph, _fin = _finished_in_clause()
        cur2 = conn.execute(
            f"""UPDATE applications SET stage = ?, updated_at = ?
                WHERE candidate_id = ? AND stage NOT IN ({_ph})""",
            (STAGE_ENDED, now(), cid, *_fin))
        ended = cur2.rowcount or 0
        if ended:
            add_audit(conn, "candidate", str(cid), "auto_end_stage", "",
                      f"归档时自动结束 {ended} 条进行中的投递流程", operator, role,
                      commit=False)
    add_audit(conn, "candidate", str(cid), "archive" if archived else "unarchive",
              "未归档" if archived else "已归档",
              "已归档（移入「归档」页，不再在人才库与检索中展示）" if archived
              else "取消归档（恢复在人才库与检索中展示）", operator, role,
              commit=False)
    out = get_candidate(conn, cid) or {}
    out["_ended_applications"] = ended
    return out


def set_candidate_archived(conn: sqlite3.Connection, cid: int, archived: bool,
                           operator: str = "HR", role: str = "hr",
                           skip_auto_archive: bool = False) -> dict | None:
    """候选人软归档（v1.4）：归档后不再出现在人才库与检索，集中在「归档」页展示。

    是"归档"不是"删除"：档案、投递、附件、审计全部原样保留，可随时取消归档。
    逐次写审计（archive / unarchive），谁在什么时候归档的可追溯。

    v1.8.4：归档时**自动结束该候选人还在进行中的投递流程**。
    归档的含义就是"这个人处理完了"——若留着流程挂在"新投递/初面"，
    人才库里看不到、归档页里也不显眼，就成了没人管的孤儿数据。
    结束了多少条放在返回值的 `_ended_applications` 里，由调用方提示给 HR。

    v1.29：`skip_auto_archive` 是给**自动归档流程自己**用的标志 ——
    自动归档由 `set_application_stage` 在"所有投递都已到终点"时触发，
    而本函数内部又会把"进行中"的投递置为已结束。两向并存，
    这个参数把潜在的反向环切断（见 `set_application_stage` 的说明）。
    """
    # 已经在别的事务里时（自动归档/批量归档），不抢事务边界。
    own = not conn.in_transaction
    if own:
        begin_immediate(conn)
    try:
        out = _set_candidate_archived_locked(conn, cid, archived, operator, role,
                                             skip_auto_archive=skip_auto_archive)
        if own:
            if out is None or out.get("_unchanged"):
                conn.rollback()
            else:
                conn.commit()
        return out
    except Exception:
        if own:
            conn.rollback()
        raise


def count_pending_applications(conn: sqlite3.Connection, cid: int) -> int:
    """该候选人还有几条投递没走到终点。

    用于"流程都结束了 → 自动归档"的判断：一个人可能同时在两个岗位的流程里，
    结束其中一个不代表该归档，**必须全部到终点**才算处理完。

    ⚠️ v1.29 之前这个函数**从未被任何代码调用过**（死代码）——
    "流程全结束 → 自动归档"这个设计早就写好了，只是没接线。
    `set_application_stage` 现在会调它。
    """
    _ph, _fin = _finished_in_clause()
    row = conn.execute(
        f"""SELECT COUNT(*) AS n FROM applications
            WHERE candidate_id = ? AND stage NOT IN ({_ph})""",
        (int(cid), *_fin)).fetchone()
    return int(row["n"] if row else 0)


def set_candidates_archived(conn: sqlite3.Connection, cids: list[int], archived: bool,
                            operator: str = "HR", role: str = "hr", *,
                            before_year: int | None = None,
                            before_date: str | None = None) -> dict:
    """批量归档 / 批量取消归档（v1.5）。

    为什么要批量：这套系统**按年使用**——第二年的简历进来时，上一年的档案仍留在
    人才库里会和新人混在一起；逐条点归档不现实，所以给"一次归档一批"的入口
    （界面上是勾选多人，或按投递年份整批归档）。

    逐人写审计（与单条归档同一套动作名 archive / unarchive），
    返回 `{changed, skipped, ids}`；不存在的 id 计入 skipped，不整体失败——
    避免"列表是几分钟前刷的、其中一条已被别的操作删掉"把整批动作打断。
    """
    # 去重但不改变顺序；重复 id 不应重复写审计。
    _ids: list[int] = []
    _seen: set[int] = set()
    for cid in cids or []:
        try:
            _cid = int(cid)
        except (TypeError, ValueError):
            continue
        if _cid not in _seen:
            _seen.add(_cid)
            _ids.append(_cid)
    changed: list[int] = []
    skipped: list[int] = []
    ended = 0
    # 整批一个事务：任何意外异常都整批回滚，绝不留下“部分人已归档”的半截状态。
    # 不存在的 id / 已归档的人仍按 skipped 处理，不因此回滚整批。
    cutoffs: list[str] = []
    if archived:
        if before_date:
            cutoffs.append(str(before_date)[:10])
        if before_year is not None:
            cutoffs.append(f"{int(before_year)}-01-01")
    own = not conn.in_transaction
    if own:
        begin_immediate(conn)
    try:
        for cid in _ids:
            # 按年/按日期归档：初选在事务外完成，写锁内必须复核“最后一条投递”；
            # 否则筛选后被新投递命中的老档案会连同新流程一起被归档并置为已结束。
            if archived and cutoffs:
                _row = conn.execute(
                    "SELECT COALESCE((SELECT MAX(a.applied_at) FROM applications a "
                    "WHERE a.candidate_id = c.id), c.created_at, '') AS last_at "
                    "FROM candidates c WHERE c.id = ?", (cid,)).fetchone()
                _last = str((_row["last_at"] if _row else "") or "")
                # 同时给了年份与日期时取并集：满足任一截止线即可，只有全部不满足才跳过
                if _last and all(_last[:10] >= c for c in cutoffs):
                    skipped.append(cid)
                    continue
            # 复用事务内实现：它会同时结束进行中的投递。批量入口不能只改
            # candidates.archived_at，否则取消归档后会复活一批仍在旧阶段里的流程。
            out = _set_candidate_archived_locked(conn, cid, archived, operator, role)
            if not out or out.get("_unchanged"):
                skipped.append(cid)
                continue
            ended += int(out.get("_ended_applications") or 0)
            changed.append(cid)
        if own:
            conn.commit()
        return {"changed": len(changed), "skipped": len(skipped),
                "ids": changed, "skipped_ids": skipped, "archived": bool(archived),
                "ended_applications": ended}
    except Exception:
        if own:
            conn.rollback()
        raise


#: 归档满多少天后**彻底删除**（试用反馈："删除那个应该做成 30 天后彻底删除"）。
#: 设成 0 表示关闭自动清理（只保留手动删除入口）。
PURGE_AFTER_DAYS = 30


def purge_due_candidates(conn: sqlite3.Connection, days: int | None = None,
                         operator: str = "system", role: str = "system",
                         only_ids: list[int] | None = None) -> dict:
    """彻底删除**已归档**的档案（连带投递、附件记录、标签、技能、向量）。

    设计取舍：
    - **删除的前提是"先归档"**，不需要归档满 30 天。
      v1.24.8 起HR 要求取消冷静期：归档页点「立即彻底删除」当场生效。
      防误删改由这几道承担：必须先归档 → 界面二次确认 → 审计永久留痕
      → 原件移入 `data/removed/` 而不是直接抹掉（可手工捞回）。
    - 只删数据库记录，**原件区文件由调用方物理删除**（`file_path` / `archived_path`
      随返回值一起给出，服务层逐个 `unlink`）。
      v1.25.9：归档页「彻底删除」就是真删，不再移入回收目录堆文件。
    - 每个被删除的人写一条 `purge` 审计（含归档时间与投递/附件数量），
      审计本身**不删除**——"谁什么时候被清掉的"必须留痕。

    `only_ids`：**只删指定的几个人**（单人"彻底删除"接口用）。
    为什么必须有这个参数：原来单人接口调的是不带过滤的本函数，
    于是 HR 点"彻底删除"一个人，**所有**归档满 30 天的人都被一起删掉，
    而接口只回报他要的那一个——不可逆的数据丢失，且没有任何提示。
    传 None 时退化为"只清已满 `days` 天的"，供定时任务使用——
    **这样取消冷静期不会波及自动清理任务**。

    v4.0.16：**有已签约记录的档案不自动清理**。签约是年度招聘进度表的唯一事实源，
    删掉投递会让“已签人数/签约人”无声少一人，而且不可恢复。这类档案
    返回在 `skipped_signed` 里，由 HR 先更正结论/归属或保留档案。
    """
    days = PURGE_AFTER_DAYS if days is None else days
    if days <= 0:
        return {"purged": 0, "days": days, "people": [], "files": [],
                "skipped_signed": [], "disabled": True}
    # 归档/签约校验与删除必须在同一个写事务里：否则校验通过后另一请求
    # 刚登记“已签约”或取消归档，这边仍会把档案不可逆删掉。
    begin_immediate(conn)
    # 只要求"已归档"（archived_at 非空），**不再要求归档满 30 天**——
    # HR 要求取消冷静期：归档页点"立即彻底删除"就能删。
    # 防误删的两道闸移到别处：① 必须先归档（回收站外的人根本没这个按钮）
    # ② 界面删除前有二次确认；③ 审计永久留痕；④ 原件一并物理删除（不可恢复）。
    rows_all = conn.execute(
        "SELECT id, name, archived_at FROM candidates "
        "WHERE COALESCE(archived_at,'') != '' ORDER BY id").fetchall()
    if only_ids is not None:
        _ids = {int(x) for x in only_ids}
        rows = [r for r in rows_all if r["id"] in _ids]
        cutoff = None# 单人接口不按天数筛（v1.24.8 取消冷静期）
    else:
        # 定时任务仍只清到期者：接口走 only_ids，这里兜底批量时按天数过滤
        cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        rows = [r for r in rows_all if (r["archived_at"] or "") <= cutoff]
    people: list[dict] = []
    files: list[str] = []
    skipped_signed: list[dict] = []
    for r in rows:
        # add_audit 会在每个候选人末尾 commit；下一个人开始前重新拿写锁，
        # 保证“重查签约/归档 → 删除”仍是同一个写事务。
        begin_immediate(conn)
        cid = r["id"]
        _signed = conn.execute(
            "SELECT id FROM applications WHERE candidate_id = ? AND ("
            "outcome IN ('已签约','拒签','毁约') OR "
            "sign_status IN ('已签约','拒签','毁约') OR "
            "COALESCE(signed_at, '') != '') LIMIT 1",
            (cid,)).fetchall()
        if _signed:
            skipped_signed.append({"id": cid, "name": r["name"],
                                   "application_id": _signed[0]["id"],
                                   "reason": "有签约/拒签/毁约记录，删除会破坏进度表或面试名单"})
            continue
        # 合并到本档的源档：删除目标档前，把当初搬来的投递/附件/事件/分析
        # 搬回源档并解除合并，否则它们会随目标一起被删，源档还会变成
        # 挂在失效 merged_into 上的隐形空壳。
        for _sh in conn.execute(
                "SELECT id FROM candidates WHERE merged_into = ?", (cid,)).fetchall():
            sid = int(_sh["id"])
            _moved_aids = [x["id"] for x in conn.execute(
                "SELECT id FROM applications WHERE candidate_id = ? "
                "AND merged_from_candidate = ?", (cid, sid)).fetchall()]
            conn.execute(
                "UPDATE applications SET candidate_id = ?, "
                "merged_from_candidate = NULL, updated_at = ? "
                "WHERE candidate_id = ? AND merged_from_candidate = ?",
                (sid, now(), cid, sid))
            conn.execute(
                "UPDATE documents SET candidate_id = ?, merged_from_candidate = NULL "
                "WHERE candidate_id = ? AND merged_from_candidate = ?",
                (sid, cid, sid))
            if _moved_aids:
                _ph = ",".join("?" for _ in _moved_aids)
                conn.execute(
                    f"UPDATE submission_events SET candidate_id = ? "
                    f"WHERE candidate_id = ? AND application_id IN ({_ph})",
                    (sid, cid, *_moved_aids))
                # 合并时分析结论是复制到目标档的（源档原行仍在），删除目标副本即可。
                conn.execute(
                    f"DELETE FROM candidate_insights WHERE candidate_id = ? "
                    f"AND application_id IN ({_ph})", (cid, *_moved_aids))
            # 合并时技能/标签是“复制”到目标档（源档那份仍在，合并时未删），
            # 不需要搬回；这里只需解除合并并把源档恢复在池。
            conn.execute(
                "UPDATE candidates SET merged_into = NULL, pool_status = '在池', "
                "updated_at = ? WHERE id = ? AND merged_into = ?",
                (now(), sid, cid))
        docs = conn.execute(
            "SELECT id, file_name, file_path, archived_path FROM documents WHERE candidate_id = ?",
            (cid,)).fetchall()
        n_app = conn.execute("SELECT COUNT(*) AS n FROM applications WHERE candidate_id = ?",
                             (cid,)).fetchone()["n"]
        n_doc = len(docs)
        # 同一份文件可能被别的候选人/投递复用（跨人同哈希只复用路径，不建第二条
        # documents 行）。彻底删除 A 时若还有别人指向这条文件，不能物理删掉，
        # 否则 B 的原件和台账一起消失。
        _shared_doc = conn.execute(
            "SELECT 1 FROM applications a JOIN documents d ON a.resume_doc_id = d.id "
            "WHERE d.candidate_id = ? AND a.candidate_id <> ? LIMIT 1",
            (cid, cid)).fetchone()
        for d in docs:
            for p in (d["archived_path"], d["file_path"]):
                if not p or p in files:
                    continue
                if _shared_doc:
                    continue
                _ref = conn.execute(
                    "SELECT 1 FROM documents WHERE candidate_id <> ? AND "
                    "(archived_path = ? OR file_path = ?) LIMIT 1",
                    (cid, p, p)).fetchone()
                if _ref:
                    continue
                files.append(p)
        conn.execute("DELETE FROM candidate_skills WHERE candidate_id = ?", (cid,))
        conn.execute("DELETE FROM candidate_tags WHERE candidate_id = ?", (cid,))
        conn.execute("DELETE FROM candidate_insights WHERE candidate_id = ?", (cid,))
        conn.execute("DELETE FROM embeddings WHERE owner_type = 'candidate' AND owner_id = ?",
                     (cid,))
        conn.execute("DELETE FROM submission_events WHERE candidate_id = ?", (cid,))
        # 跨人复用的原件（同一文档行被别人的投递 resume_doc_id 指着）：
        # 不能跟 A 一起删，否则 B 的 resume_doc_id 变悬空。把台账改挂到引用者。
        _keep_doc_ids = set()
        for _d in docs:
            _other = conn.execute(
                "SELECT candidate_id, id FROM applications WHERE resume_doc_id = ? "
                "AND candidate_id <> ? ORDER BY id LIMIT 1", (_d["id"], cid)).fetchone()
            if _other:
                conn.execute("UPDATE documents SET candidate_id = ?, application_id = ? "
                             "WHERE id = ?", (_other["candidate_id"], _other["id"], _d["id"]))
                _keep_doc_ids.add(_d["id"])
        _del_docs = [d["id"] for d in docs if d["id"] not in _keep_doc_ids]
        if _del_docs:
            conn.execute("DELETE FROM documents WHERE id IN (%s)" % ",".join("?" * len(_del_docs)),
                         _del_docs)
        conn.execute("DELETE FROM applications WHERE candidate_id = ?", (cid,))
        _del = conn.execute(
            "DELETE FROM candidates WHERE id = ? AND COALESCE(archived_at,'') != ''",
            (cid,))
        if (_del.rowcount or 0) != 1:
            # 事务内被取消归档/已经删掉 → 不能继续删附件和投递。
            conn.rollback()
            raise ValueError("候选人状态已变化（可能已取消归档），本次彻底删除已取消")
        how = (f"归档 {r['archived_at']} 后由 HR 立即彻底删除" if cutoff is None
              else f"归档满 {days} 天自动清理")
        add_audit(conn, "candidate", str(cid), "purge",
                  f"{r['name']}（{r['archived_at']} 归档）",
                  f"{how}：{n_app} 条投递、{n_doc} 份附件（原件已物理删除）",
                  operator, role)
        people.append({"id": cid, "name": r["name"], "archived_at": r["archived_at"],
                       "applications": n_app, "documents": n_doc})
    conn.commit()
    return {"purged": len(people), "days": days, "cutoff": cutoff,
            "people": people, "files": files, "skipped_signed": skipped_signed}


def archive_meta(conn: sqlite3.Connection, days: int | None = None) -> dict:
    """归档页用的口径：每人的归档时间、已归档天数、还有几天被彻底删除。

    天数同时给 `days_left`（前端直接展示），`purge_at` 是到期时间点——
    让界面能写"将于 X 月 X 日彻底删除"，而不是让 HR 自己算。
    """
    days = PURGE_AFTER_DAYS if days is None else days
    rows = conn.execute(
        "SELECT id, archived_at FROM candidates WHERE COALESCE(archived_at,'') != ''").fetchall()
    out: dict[int, dict] = {}
    for r in rows:
        left = None
        if days > 0 and r["archived_at"]:
            try:
                ts = datetime.strptime(r["archived_at"][:19], "%Y-%m-%d %H:%M:%S")
                left = max(0, days - (datetime.now() - ts).days)
                due = (ts + timedelta(days=days)).strftime("%Y-%m-%d")
            except ValueError:
                due = ""
        else:
            due = ""
        out[r["id"]] = {"archived_at": r["archived_at"], "days_left": left,
                        "purge_at": due, "purge_after_days": days}
    return out


def add_note(conn: sqlite3.Connection, aid: int, note: str, operator: str = "HR",
             role: str = "recruiter") -> dict | None:
    cur = get_application(conn, aid)
    if not cur:
        return None
    conn.execute("UPDATE applications SET note = ?, updated_at = ? WHERE id = ?", (note, now(), aid))
    add_audit(conn, "application", str(aid), "add_note", cur.get("note", ""), note, operator, role)
    conn.commit()
    return get_application(conn, aid)


# ============================================================
# 附件（原件）
# ============================================================

def exists_hash(conn: sqlite3.Connection, file_hash: str) -> bool:
    return conn.execute("SELECT 1 FROM documents WHERE file_hash = ?", (file_hash,)).fetchone() is not None


def insert_document(conn: sqlite3.Connection, rec: dict) -> int:
    """写入附件台账。返回文档 id。

    v1.23.5：**不再用裸 `INSERT OR IGNORE`**。它的本意只是"同一哈希不重复写"，
    但 `OR IGNORE` 会连**列不存在、类型不符、非空约束**这类真错误一起吞掉——
    实测踩到：新加的 `sensitive_found` 列在旧库上还没迁移时，
    插入被静默忽略，结果是**简历进了库、附件台账却没有这一条**（丢记录还查不出来）。
    现在只吞唯一键冲突：命中则返回既有 id；其它异常照抛。
    """
    try:
        cur = conn.execute(
            """INSERT INTO documents
               (file_hash, candidate_id, application_id, file_name, file_path, archived_path,
                mime, size, received_at, source_message_id, raw_text, text_len,
                parse_engine, parse_ok, sensitive_found, kind, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rec.get("file_hash"), rec.get("candidate_id"), rec.get("application_id"),
             rec.get("file_name"), rec.get("file_path"), rec.get("archived_path"),
             rec.get("mime"), rec.get("size"), rec.get("received_at", now()),
             rec.get("source_message_id"), rec.get("raw_text", ""), len(rec.get("raw_text") or ""),
             rec.get("parse_engine"),
             # v1.27：`parse_ok` 有三态 —— True 解析成功 / False 解析失败 /
             # **None 未解析**（非简历附件刻意不解析）。
             # 原来写的是 `1 if rec.get("parse_ok", True) else 0`：显式传 None
             # 会被当成 False，界面把作品集显示成"简历读不出"——又是一次
             # "None 当 False"的坑（与 pipeline 里 db.get_setting 同类）。
             # 只有 `is False` / `0` 才记 0，None 原样存 NULL。
             (None if rec.get("parse_ok", True) is None
              else (1 if rec.get("parse_ok", True) else 0)),
             rec.get("sensitive_found"),
             # v1.27：附件性质。老库/未显式给的一律按 'resume'，
             # 与列默认值一致 —— 不给会让"完整档案"里的简历附件表少行。
             (rec.get("kind") or "resume"), now()),
        )
        conn.commit()
        return cur.lastrowid
    except sqlite3.IntegrityError:
        # 唯一键冲突：同一份文件（file_hash）已经入过账。
        # **不能直接把它返回给另一个候选人**：并发上传同一份文件时，
        # 会把 B 的 application.resume_doc_id 指向 A 的文档（跨档污染）。
        row = conn.execute(
            "SELECT id, candidate_id FROM documents WHERE file_hash = ?",
            (rec.get("file_hash"),)).fetchone()
        if row:
            rid = int(row["id"] if not isinstance(row, tuple) else row[0])
            rcid = (row["candidate_id"] if not isinstance(row, tuple) else row[1])
            want = rec.get("candidate_id")
            if want is not None and rcid is not None and int(rcid) != int(want):
                raise ValueError(
                    f"同一份文件已归档到候选人 #{rcid}，拒绝挂到 #{want}；"
                    "请先核对是否重复投递")
            return rid
        raise


def update_document(conn: sqlite3.Connection, did: int, **fields) -> None:
    if not fields:
        return
    _assert_valid_columns(conn, "documents", fields)
    sets = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE documents SET {sets} WHERE id = ?", (*fields.values(), did))
    conn.commit()


def get_document(conn: sqlite3.Connection, did: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM documents WHERE id = ?", (did,)).fetchone())


def list_documents(conn: sqlite3.Connection, candidate_id: int | None = None,
                   parse_ok: bool | None = None) -> list[dict]:
    sql, args = "SELECT * FROM documents", []
    where = []
    if candidate_id:
        where.append("candidate_id = ?")
        args.append(candidate_id)
    if parse_ok is not None:
        where.append("parse_ok = ?")
        args.append(1 if parse_ok else 0)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC"
    return [_decode(dict(r)) for r in conn.execute(sql, args).fetchall()]


def record_submission(conn: sqlite3.Connection, rec: dict) -> int:
    """记录一次投递（含重复投递）。**不参与去重**，只做时间线展示。"""
    cur = conn.execute(
        """INSERT INTO submission_events
           (candidate_id, application_id, document_id, file_hash, file_name,
            channel, submitted_at, source_message_id, duplicate, note, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (rec.get("candidate_id"), rec.get("application_id"), rec.get("document_id"),
         rec.get("file_hash"), rec.get("file_name"), rec.get("channel"),
         rec.get("submitted_at") or now(), rec.get("source_message_id"),
         1 if rec.get("duplicate") else 0, rec.get("note"), now()),
    )
    conn.commit()
    return cur.lastrowid


def list_submissions(conn: sqlite3.Connection, candidate_id: int,
                     limit: int = 200) -> list[dict]:
    """投递时间线：submission_events 为主，历史简历原件补齐。

    投递事件表是后加的；更早入库的简历只有 `documents`，没有事件行。
    只读事件会出现「投递来源有 2 份原件、投递记录只有 1 条」——看起来像丢记录。
    这里把**没有被任何事件引用过**的原件补进时间线（`_from_document=True`），
    不重复插入、不改库；有事件的原件仍以事件为准。
    """
    rows = [_decode(dict(r)) for r in conn.execute(
        """SELECT * FROM submission_events WHERE candidate_id = ?
           ORDER BY COALESCE(submitted_at,'') DESC, id DESC LIMIT ?""",
        (candidate_id, int(limit))).fetchall()]
    seen_doc = {r.get("document_id") for r in rows if r.get("document_id") is not None}
    seen_hash = {r.get("file_hash") for r in rows if r.get("file_hash")}
    try:
        docs = conn.execute(
            """SELECT id, application_id, file_hash, file_name,
                      COALESCE(received_at, created_at) AS received_at,
                      source_message_id
               FROM documents WHERE candidate_id = ?
                 AND COALESCE(kind, 'resume') != 'other'
               ORDER BY COALESCE(received_at,'') DESC, id DESC LIMIT ?""",
            (candidate_id, int(limit))).fetchall()
    except sqlite3.Error:
        docs = []
    for d in docs:
        if d["id"] in seen_doc:
            continue
        if d["file_hash"] and d["file_hash"] in seen_hash:
            continue
        rows.append({
            "candidate_id": candidate_id,
            "application_id": d["application_id"],
            "document_id": d["id"],
            "file_hash": d["file_hash"],
            "file_name": d["file_name"],
            "channel": "",
            "submitted_at": d["received_at"],
            "source_message_id": d["source_message_id"],
            "duplicate": 0,
            "note": "历史简历原件（当时未记录投递事件）",
            "_from_document": True,
        })
    rows.sort(key=lambda r: str(r.get("submitted_at") or ""), reverse=True)
    return rows[:int(limit)]


# ============================================================
# 技能本体
# ============================================================

def upsert_skill(conn: sqlite3.Connection, canonical: str, category: str = "其他",
                 aliases: list[str] | None = None, commit: bool = True) -> int:
    """建/取技能本体条目。`aliases` 是**追加**语义（并集，不覆盖）。

    `commit=False` 给**批量**调用方用（v3.0.3）：一个人身上十几项技能，
    每项各提交一次就是十几次 fsync 级写事务，而每次提交之间写锁都短暂释放——
    后台线程与用户操作因此反复抢锁。批量方在循环外自己提交一次即可。

    ⚠️ 别名追加走 `UPDATE`：行数与 `MAX(id)` 都不变。
    `_skill_alias_index` 的版本戳因此不能只看 (COUNT, MAX(id))，
    必须靠 `trg_skills_alias_rev` 触发器维护的计数（见那里的说明）。
    改这一段时要保证 **事务真的提交**，否则触发器写入的计数只有当前连接可见，
    别的连接（含后台线程）仍会读陈旧索引。
    """
    row = conn.execute("SELECT id, aliases FROM skills WHERE canonical_name = ?", (canonical,)).fetchone()
    if row:
        if aliases:
            try:
                existing = set(json.loads(row["aliases"] or "[]"))
            except (ValueError, TypeError):
                existing = set()
            merged = sorted(existing | set(aliases))
            if len(merged) != len(existing):
                conn.execute("UPDATE skills SET aliases = ? WHERE id = ?",
                             (json.dumps(merged, ensure_ascii=False), row["id"]))
                if commit:
                    conn.commit()
        return row["id"]
    cur = conn.execute(
        "INSERT INTO skills (canonical_name, aliases, category) VALUES (?,?,?)",
        (canonical, json.dumps(aliases or [], ensure_ascii=False), category),
    )
    if commit:
        conn.commit()
    return cur.lastrowid


def find_skill(conn: sqlite3.Connection, name: str) -> dict | None:
    """按本体名或别名精确查找。

    v3.0.2 性能：别名不再靠"全表扫描 + 逐行 json 解码"。
    原实现未命中 canonical_name 时会 `SELECT * FROM skills` 把整张表
    取出来、对每行 `_decode` 一次（606 行 × json.loads），单次 1.8 ms。
    而 `persist_skills` 对**每一项技能**都调一次（一次 refresh_skills 约 1 万次）
    → 光这一步就 18 秒，是启动慢 35 秒的一半。

    现在：
      · 命中 canonical_name 仍走 UNIQUE 索引（一条 SQL，最快路径）；
      · 别名走进程内索引，版本戳含**别名修订计数器**，所以追加别名也会失效——
        不能只用 (COUNT(*), MAX(id))：别名是 UPDATE，行数与最大 id 都不变
        （实测踩到过：追加「新别名B」后 find_skill 仍返回 None）。
    """
    row = conn.execute("SELECT * FROM skills WHERE canonical_name = ?", (name,)).fetchone()
    if row:
        return _decode(dict(row))
    idx = _skill_alias_index(conn)
    hit = idx.get(name)
    return dict(hit) if hit else None


#: 别名索引缓存：db_path → (版本戳, {别名或本体名: 行 dict})
_SKILL_ALIAS_CACHE: dict[str, tuple[tuple, dict[str, dict]]] = {}


def _skill_alias_index(conn: sqlite3.Connection) -> dict[str, dict]:
    """`skills` 表的别名索引（含本体名），按表版本戳自动失效。

    ⚠️ **版本戳必须能感知别名变更**。Alias 是"追加"语义
    （`upsert_skill` 用 `UPDATE skills SET aliases = ?`），
    行数不变、`MAX(id)` 也不变 —— 最初用 `(COUNT(*), MAX(id))` 做版本戳，
    结果**加了别名却查不到**（实测：追加「新别名B」后 `find_skill` 仍返回 None）。
    这个 bug 当时触发不到（唯一调用点不传 aliases），但 `upsert_skill` 是公开接口，
    将来谁带别名调用就会静默失效。

    现在版本戳 = `(COUNT(*), MAX(id), meta_counters.skills_alias_rev)`：
    第三项由 `trg_skills_alias_rev` 触发器在 `UPDATE OF aliases` 时 +1，
    跨连接/跨线程都能看到（不像进程内计数器）。
    插入新技能靠 `COUNT/MAX(id)` 就能发现，触发器只管别名更新。

    额外成本：多查一张单行表，实测 22.5 µs → 43.6 µs。相对它替代掉的
    全表扫描（1820 µs/次）仍然快 40 倍，可以接受。
    """
    try:
        ver_row = conn.execute(
            """SELECT (SELECT COUNT(*) FROM skills) AS n,
                      (SELECT COALESCE(MAX(id), 0) FROM skills) AS m,
                      (SELECT v FROM meta_counters WHERE k = 'skills_alias_rev') AS r"""
        ).fetchone()
        ver = (int(ver_row["n"]), int(ver_row["m"]), int(ver_row["r"] or 0))
    except sqlite3.Error:
        # 触发器/计数器还没建好（老库首次打开）：退化为"每次都重建"，
        # 正确性优先于那点性能 —— 宁可慢，不能返回陈旧结果。
        ver = None
    key = ""
    try:
        for r in conn.execute("PRAGMA database_list").fetchall():
            if r["name"] == "main":
                key = os.path.abspath(r["file"] or "")
                break
    except sqlite3.Error:
        key = ""
    if ver is not None:
        cached = _SKILL_ALIAS_CACHE.get(key)
        if cached and cached[0] == ver:
            return cached[1]
    idx: dict[str, dict] = {}
    for r in conn.execute("SELECT * FROM skills").fetchall():
        d = _decode(dict(r))
        idx.setdefault(d["canonical_name"], d)
        for a in (d.get("aliases") or []):
            idx.setdefault(a, d)
    if ver is not None:
        _SKILL_ALIAS_CACHE[key] = (ver, idx)
    return idx


def link_skill(conn: sqlite3.Connection, candidate_id: int, skill_id: int,
               level: str | None = None, evidence: str | None = None,
               from_doc_id: int | None = None, source: str = "rule",
               commit: bool = True) -> None:
    """挂技能到候选人。**没有原文片段时 verified=0**（不计入岗位命中）。

    `commit=False`：批量挂载时由调用方统一提交（理由见 `upsert_skill`）。
    """
    verified = 1 if (evidence or "").strip() else 0
    conn.execute(
        """INSERT INTO candidate_skills
           (candidate_id, skill_id, level, evidence, verified, from_doc_id, source, created_at)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(candidate_id, skill_id) DO UPDATE SET
             level = COALESCE(excluded.level, level),
             evidence = CASE WHEN LENGTH(excluded.evidence) > LENGTH(COALESCE(evidence,''))
                             THEN excluded.evidence ELSE evidence END,
             verified = MAX(verified, excluded.verified),
             source = excluded.source""",
        (candidate_id, skill_id, level, evidence, verified, from_doc_id, source, now()),
    )
    if commit:
        conn.commit()


def candidate_skill_rows(conn: sqlite3.Connection, candidate_id: int,
                         verified_only: bool = False) -> list[dict]:
    sql = ("SELECT s.id, s.canonical_name AS name, s.category, cs.level, cs.verified, "
           "cs.evidence, cs.source FROM candidate_skills cs JOIN skills s ON s.id = cs.skill_id "
           "WHERE cs.candidate_id = ?")
    if verified_only:
        sql += " AND cs.verified = 1"
    sql += " ORDER BY s.category, s.canonical_name"
    return [_decode(dict(r)) for r in conn.execute(sql, (candidate_id,)).fetchall()]


def candidate_skill_names(conn: sqlite3.Connection, candidate_id: int,
                          verified_only: bool = True) -> list[str]:
    return [r["name"] for r in candidate_skill_rows(conn, candidate_id, verified_only)]


def candidate_skill_rows_many(conn: sqlite3.Connection, candidate_ids: list[int],
                              verified_only: bool = False) -> dict[int, list[dict]]:
    """一次取回多个候选人的技能明细（按 candidate_id 分组）。

    技能检索原来对每个命中的人各查一次 `candidate_skill_rows`（N+1）；
    命中 100 人就是 100 条 SQL。这里改成一条 IN 查询。
    """
    ids = [int(x) for x in candidate_ids]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    sql = ("SELECT cs.candidate_id, s.id, s.canonical_name AS name, s.category, "
           "cs.level, cs.verified, cs.evidence, cs.source "
           "FROM candidate_skills cs JOIN skills s ON s.id = cs.skill_id "
           f"WHERE cs.candidate_id IN ({marks})")
    if verified_only:
        sql += " AND cs.verified = 1"
    sql += " ORDER BY cs.candidate_id, s.category, s.canonical_name"
    out: dict[int, list[dict]] = {}
    for r in conn.execute(sql, ids).fetchall():
        d = _decode(dict(r))
        out.setdefault(int(d["candidate_id"]), []).append(d)
    return out


def search_candidates_by_skills(conn: sqlite3.Connection, names: list[str],
                                mode: str = "all", verified_only: bool = True) -> list[dict]:
    """按技能本体名检索候选人。mode: all=全中 / any=任一命中。

    原来的实现先取全库候选人 id，再逐人查技能（N+1），命中后又把全库
    `list_candidates()` 重载一遍。现在用一条 GROUP BY 找出命中的人，
    再按 id 只装配这批人的投递/档案字段。
    """
    want = sorted({n.strip() for n in names if n and n.strip()})
    if not want:
        return []
    marks = ",".join("?" * len(want))
    sql = ("SELECT cs.candidate_id AS cid, "
           "COUNT(DISTINCT s.canonical_name) AS hits "
           "FROM candidate_skills cs JOIN skills s ON s.id = cs.skill_id "
           f"WHERE s.canonical_name IN ({marks})")
    args: list = list(want)
    if verified_only:
        sql += " AND cs.verified = 1"
    sql += " GROUP BY cs.candidate_id"
    if mode == "all":
        sql += " HAVING hits >= ?"
        args.append(len(want))
    ids = [int(r["cid"]) for r in conn.execute(sql, args).fetchall()]
    if not ids:
        return []
    return list_candidates(conn, ids=ids)


# ============================================================
# 标签
# ============================================================

def upsert_tag(conn: sqlite3.Connection, name: str, category: str = "能力") -> int:
    row = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute("INSERT INTO tags (name, category) VALUES (?,?)", (name, category))
    conn.commit()
    return cur.lastrowid


def link_tag(conn: sqlite3.Connection, candidate_id: int, tag_id: int,
             evidence: str | None = None, source: str = "rule") -> None:
    conn.execute(
        """INSERT OR IGNORE INTO candidate_tags (candidate_id, tag_id, evidence, source, created_at)
           VALUES (?,?,?,?,?)""",
        (candidate_id, tag_id, evidence, source, now()),
    )
    conn.commit()


def candidate_tag_rows(conn: sqlite3.Connection, candidate_id: int) -> list[dict]:
    return [_decode(dict(r)) for r in conn.execute(
        """SELECT t.name, t.category, ct.evidence, ct.source
           FROM candidate_tags ct JOIN tags t ON t.id = ct.tag_id
           WHERE ct.candidate_id = ? ORDER BY t.category, t.name""", (candidate_id,)).fetchall()]


def list_tags(conn: sqlite3.Connection) -> list[dict]:
    return [_decode(dict(r)) for r in conn.execute(
        """SELECT t.*, (SELECT COUNT(*) FROM candidate_tags ct WHERE ct.tag_id = t.id) AS uses
           FROM tags t ORDER BY uses DESC, t.name""").fetchall()]


# ============================================================
# 审计
# ============================================================

def add_audit(conn: sqlite3.Connection, entity: str, entity_id: str, action: str,
              before: str = "", after: str = "", operator: str = "system",
              role: str = "system", ip: str | None = None, *,
              commit: bool = True) -> None:
    conn.execute(
        """INSERT INTO audit_log (entity, entity_id, action, before, after, operator, role, ip, ts)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (entity, str(entity_id), action, str(before), str(after), operator, role, ip, now()),
    )
    if commit:
        conn.commit()


# ============================================================
# 操作审计的中文表述（v1.25）
# ============================================================
# 背景（用户反馈）：
#   ① 界面上直接把 `view` / `set_stage` 这种**英文动作码**摊给 HR 看，读不懂；
#   ② 「查看档案」这类**只看不改**的记录混在里面，纯噪音；
#   ③ 已发过邮件的候选人没有标记。
#
# 口径：**审计照旧全量落库**（本地日志该留的都留），
#       但**给 HR 看的列表只显示"确实改动了数据"的动作**，且一律中文、
#       一句话说明"做了什么"。
#
# ⚠️ 动作名是从代码里 `add_audit(...)` 的真实调用点**扫出来**的
#   （`_scan_audit_actions.py`，55 组），不是凭记忆列的 ——
#   只看数据库会漏掉"将来才会用到"的动作，到时界面又冒英文。

#: 只读 / 无数据变更的动作：不进 HR 视图（数据仍在库里，随时可查）。
AUDIT_READONLY = {
    "view",                 # 查看档案
    "preview",              # 预览来源文件
    "download",             # 下载原件
    "bundle_download",      # 打包下载
    "export",               # 导出
    "scan",                 # 系统巡检（只建提案、不改档案）
    "analyze_pending",      # 统计待分析数量
    "duplicate_skipped",    # 导入时跳过重复
    "oversize_skipped",     # 导入时跳过超大文件
    "identity_weak_match",  # 弱身份匹配提示
    # 系统自动重建技能：确实写库，但它是**系统自动触发**且量极大
    # （实测一个库里 50 条），对 HR 的决策没有任何含义。
    # 归入"不展示"，避免把真正该看的改动淹掉。
    "refresh_skills",
    "backfill_grad_date",   # 自动回填毕业时间，同上
}

#: 动作 → 中文。多个实体同名动作语义不同时，用 `AUDIT_LABEL_BY_ENTITY` 覆盖。
AUDIT_LABEL = {
    "view": "查看了档案", "preview": "预览了来源文件", "download": "下载了简历原件",
    "bundle_download": "打包下载了简历", "export": "导出了数据", "scan": "跑了一次系统巡检",
    "analyze_pending": "统计了待分析数量", "duplicate_skipped": "导入时跳过了重复简历",
    "oversize_skipped": "导入时跳过了超大文件", "identity_weak_match": "提示了身份存疑",
    "refresh_skills": "系统重建了技能", "backfill_grad_date": "系统回填了毕业时间",
    "ingest": "导入了简历", "set_stage": "推进了阶段", "set_tier": "调整了档位",
    "set_field": "修改了档案字段", "edit_fields": "更正了字段", "edit_edu_segment": "修改了教育经历",
    "avatar_refresh": "重新抽取了证件照", "avatar_clear": "去掉了证件照",
    "upload": "上传了附件", "truncate": "整理了记录", "set": "更新了设置",
    "add_tag": "加了标签", "add_note": "加了备注",
    "archive": "归档了", "unarchive": "取消归档了",
    "unarchive_on_reapply": "重新投递，自动取消归档",
    "reapply_while_archived": "归档状态下重新投递",
    "merge": "合并了重复档案", "split": "撤销了合并", "review": "标记为已复核",
    "unreview": "取消了已复核", "reanalyze": "重跑了分析", "reanalyze_full": "完整重新分析",
    "reanalyze_batch": "批量重跑了分析", "regrade": "按岗位 JD 重算了档位",
    "regrade_batch": "批量重算了岗位档位", "update_jd": "修改了岗位 JD",
    "job_bound": "归到了岗位", "assign_job": "归到了岗位", "reassign_job": "修改了岗位",
    "suggest_job": "给出岗位建议", "route_suggest": "给出了岗位建议",
    "auto_end_stage": "系统自动结束了投递", "purge": "清理了到期数据",
    "delete": "删除了数据", "clear": "清空了数据", "remove": "移入了回收站",
    "detach": "从草稿移除了附件",
    "restore": "从回收站恢复", "archive_pinned": "归档了原件",
    # v3.0.3 账号管理
    "create": "新建了", "update": "修改了", "set_password": "重置了密码",
    "import_domain": "导入了领域词表", "send": "发送了邮件",
    "chat_clear": "清空了对话", "chat_restore": "恢复了对话", "chat_purge": "清理了对话记录",
    "context_alert": "触发了上下文告警",
    "projects_cache_reset": "清空了项目经历缓存",
    "update": "修改了", "edit_settings": "修改了系统设置", "edit_config": "修改了配置",
    # 提案的处置：`db.decide_proposal` 传的 action 就是 decision 本身
    "approve": "确认执行了提案", "reject": "拒绝了提案",
}

#: 审计文案里**必须打码/解密**的字段。
AUDIT_MASK_FIELDS = {"phone_enc", "email_enc", "phone", "email"}


#: 字段名 → 中文（审计 before/after 里出现的裸字段名要翻译成 HR 能看懂的字）。
AUDIT_FIELD_LABEL = {
    "name": "姓名", "edu_level": "学历", "school": "学校", "major": "专业",
    "years_exp": "工作年限", "gender": "性别", "grad_date": "毕业时间",
    "current_org": "现单位", "phone": "电话", "email": "邮箱",
    "phone_enc": "电话", "email_enc": "邮箱", "tier_suggested": "建议档",
    "tier_final": "最终档", "stage": "阶段", "job_id": "岗位", "note": "备注",
    "tags": "标签", "score": "匹配分",
    # v1.27：英语四六级。放在这个 dict 的位置无关 —— `humanize_audit` 会按
    # key **长度倒序**替换（短的先替会把长的切碎），加新键不必考虑书写顺序。
    "cet": "英语四六级",
    "first_degree_school": "第一学历（本科）院校",
    "edu_history": "教育经历", "in_school": "在读状态",
    "work_history_json": "工作经历",
}


#: 系统级操作人 → 中文展示名（单 HR 系统里用户名就是 hr，直接显示太像英文）。
AUDIT_OPERATOR_LABEL = {"hr": "招聘 HR", "system": "系统", "anonymous": "未登录"}


def audit_field_value(field: str, value) -> str:
    """给审计文案用的字段值：**解密 + 电话打码**。

    为什么要这一步（v1.25 实测踩到）：`update_candidate_fields` 的入参里，
    电话/邮箱可能已经是 `enc:…` 密文（前端或工具层先加密过）。
    原样写进 `after`，界面上就是这种东西：

        更正了字段：… → 电话=enc:B+3i8tlA6rhm8ZztuDBjOfq0l0zswK4GEYQiGEmrK5YkRlBZxvb0

    —— 对 HR 毫无意义，还等于把密文抄进了日志。**审计是为了给人读的**，
    写进去的东西必须是人能看懂的。
    顺带：电话一律打码，避免审计表变成一份新的 PII 台账。
    """
    v = str(value or "")
    if v.startswith("enc:"):
        try:
            from .crypto import decrypt          # 延迟导入：避免 db↔crypto 循环
            v = decrypt(v) or ""
        except Exception:
            return "（已加密，无法还原）"
    v = v.strip()
    if not v:
        return "（空）"
    if field in AUDIT_MASK_FIELDS:
        # 电话保留前 3 后 4，邮箱保留首字符 + 域名 —— 审计是"谁改了什么"的
        # 追溯记录，不是第二份 PII 台账。原实现只判断了 "phone"，
        # 改邮箱时会把完整邮箱明文写进 audit_log（候选人 purge 后仍残留）。
        if "email" in field and len(v) >= 5:
            try:
                from . import crypto             # 延迟导入：避免 db↔crypto 循环
                return crypto.mask_email(v)
            except Exception:                    # noqa: BLE001
                return v[:1] + "***@" + (v.split("@", 1)[1] if "@" in v else "")
        if "phone" in field and len(v) >= 7:
            return v[:3] + "*" * max(4, len(v) - 7) + v[-4:]
    return v

#: 同名的动作在实体不同时说法不同（如 create）。
AUDIT_LABEL_BY_ENTITY = {
    ("candidate", "create"): "新建了候选人档案",
    ("job", "create"): "新建了岗位",
    ("department", "create"): "新建了部门",
    ("application", "new_version"): "收到该候选人的一份新投递",
    ("application", "new_version_archived"): "收到新投递（档案已归档，未自动恢复）",
    ("job", "deactivate"): "停用了岗位",
    ("department", "deactivate"): "停用了部门",
    ("settings", "update"): "修改了系统设置",
}

#: entity → 中文对象名（没有就用原值，避免显示成英文）
AUDIT_ENTITY_LABEL = {
    "candidate": "候选人", "application": "投递", "job": "岗位",
    "department": "部门", "document": "简历原件", "mail": "邮件",
    "proposal": "提案", "settings": "系统设置", "source_file": "来源文件",
    "ontology": "领域词表", "chat": "对话", "bundle": "打包", "feedback": "反馈",
    "insight": "分析", "interview_dict": "面试字典", "mailbox": "邮箱配置",
    "user": "账号", "agent_run": "助手运行",
}


def audit_label(entity: str, action: str) -> str:
    """把 (实体, 动作) 翻成一句中文。查不到就退化成去掉下划线的原文，
    **绝不把英文动作码直接摊给 HR**。"""
    key = (entity or "", action or "")
    if key in AUDIT_LABEL_BY_ENTITY:
        return AUDIT_LABEL_BY_ENTITY[key]
    if action in AUDIT_LABEL:
        return AUDIT_LABEL[action]
    return (action or "").replace("_", " ")


def audit_visible(entity: str, action: str) -> bool:
    """这条记录该不该出现在 HR 的审计列表里（只看不改的不展示）。"""
    return (action or "") not in AUDIT_READONLY


_ENC_RE = re.compile(r"enc:[A-Za-z0-9+/=_\-]{8,}")


def _translate_field_names(text: str) -> str:
    """把审计文案里裸字段名替换成中文，兼容历史记录。

    典型场景：完整重新分析写入
        years_exp=（空）；current_org=（空） → years_exp=0；current_org=西安电子科技大学
    展示层替换成：
        工作年限=（空）；现单位=（空） → 工作年限=0；现单位=西安电子科技大学
    """
    if not text:
        return text or ""
    out = text
    # 先替换最长的，避免短的把长的前缀吃掉（如 phone 不应影响 phone_enc）
    for k, v in sorted(AUDIT_FIELD_LABEL.items(), key=lambda x: -len(x[0])):
        pattern = rf"(^|[；：,\s]){re.escape(k)}(?==|[；：,\s]|$)"
        out = re.sub(pattern, rf"\1{v}", out)
    return out


def sanitize_audit_text(text: str) -> str:
    """把审计文案里嵌着的 `enc:…` 密文换成可读内容。

    为什么展示层也要做一遍：写入点已经改成走 `audit_field_value` 了，
    但**历史记录**里已经躺着几条密文（实测 3 条）。只修写入点的话，
    老记录仍然是一串看不懂的字符 —— 而审计的意义就是让人看懂。
    这层是**只读展示**的清洗，不回头改库（审计一经写入就不该被静默篡改）。
    解密失败时只说"（加密内容）"，不猜、不留半截密文。
    """
    if not text:
        return ""

    def _rep(m):
        try:
            from .crypto import decrypt               # 延迟导入：避免循环依赖
            plain = decrypt(m.group(0)) or ""
        except Exception:
            return "（加密内容）"
        return _ENC_RE.sub("（加密内容）", plain) if "enc:" in plain else (plain or "（加密内容）")

    out = _ENC_RE.sub(_rep, text)
    # 顺手把电话打码，避免审计表变成新的 PII 台账
    out = re.sub(r"(?<!\d)(1\d{2})\d{4}(\d{4})(?!\d)", r"\1****\2", out)
    # 历史记录里曾有 Python None 直接字符串化：eg. "归到 ... 建议为 None（None）"
    out = re.sub(r"\bNone\b", "—", out)
    return out


def _decorate_audit(row: dict) -> dict:
    row["before"] = _translate_field_names(sanitize_audit_text(row.get("before") or ""))
    row["after"] = _translate_field_names(sanitize_audit_text(row.get("after") or ""))
    row["action_label"] = audit_label(row.get("entity"), row.get("action"))
    row["entity_label"] = AUDIT_ENTITY_LABEL.get(row.get("entity"), row.get("entity"))
    # 「做了什么」：一句中文 + 变化。before/after 都为空时（多数动作）就只留中文。
    b, a = (row.get("before") or "").strip(), (row.get("after") or "").strip()
    row["readable"] = row["action_label"] + (f"：{b} → {a}" if b and a else (f"：{a}" if a else ""))
    # 操作人：系统默认角色用中文展示，真实用户名保持原样。
    op = (row.get("operator") or "").strip().lower()
    row["operator"] = AUDIT_OPERATOR_LABEL.get(op, row.get("operator"))
    return row


def list_audit(conn: sqlite3.Connection, entity: str | None = None,
               entity_id: str | None = None, limit: int = 100,
               include_readonly: bool = False) -> list[dict]:
    """读审计记录。默认**只返回确实改动了数据的**（HR 视图）。

    只读动作（查看档案、下载、预览…）默认不出现在这里 —— 它们量最大、
    对 HR 的判断没有意义。但**数据一条没删**：需要全量时传
    `include_readonly=True`（等价于查 `/api/audit?include_readonly=1`），
    智能助手的 list_audit 工具走的就是这条全量路径。

    每行都补三个给界面用的字段：`action_label`（中文动作）、
    `entity_label`（中文对象）、`readable`（一句话"做了什么"）。
    """
    sql, args = "SELECT * FROM audit_log", []
    where = []
    if entity:
        where.append("entity = ?")
        args.append(entity)
    if entity_id:
        where.append("entity_id = ?")
        args.append(str(entity_id))
    if not include_readonly:
        # 只读动作不进 HR 视图。数据仍在库里（这是**展示过滤**，不是删除），
        # 需要全量时传 include_readonly=True。
        skip = sorted(AUDIT_READONLY)
        where.append("COALESCE(action,'') NOT IN (%s)" % ",".join("?" * len(skip)))
        args.extend(skip)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(int(limit))
    return [_decorate_audit(_decode(dict(r))) for r in conn.execute(sql, args).fetchall()]


#: 简历导入相关审计动作。`duplicate_skipped` 在普通审计视图里被当作只读噪音过滤，
#: 但它正是"这份简历为什么没入库"的答案，导入历史要单独把它们查出来。
IMPORT_AUDIT_ACTIONS = (
    "ingest", "duplicate_skipped", "new_version", "new_version_archived",
    "oversize_skipped", "identity_weak_match",
)


def list_import_history(conn: sqlite3.Connection, *, days: int = 30,
                        action: str | None = None, limit: int = 200) -> list[dict]:
    """最近的简历导入 / 重复检测记录（含普通审计视图刻意隐藏的 duplicate_skipped）。

    `audit_log` 里本来就有这些记录，但 `list_audit` 默认把 `duplicate_skipped`
    当只读动作过滤掉了，所以 HR 在界面上一直看不到"这批谁被判定重复"。
    这里按时间窗直接查，并为每条记录补上候选人姓名：
      · application 实体：投递 → 候选人
      · document 实体：附件哈希前缀 → 候选人
    """
    days = max(1, min(int(days or 30), 3650))
    limit = max(1, min(int(limit or 200), 1000))
    acts = [action] if action in IMPORT_AUDIT_ACTIONS else list(IMPORT_AUDIT_ACTIONS)
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    sql = ("SELECT * FROM audit_log WHERE action IN (%s) AND ts >= ? "
           "ORDER BY id DESC LIMIT ?" % ",".join("?" * len(acts)))
    rows = [_decorate_audit(_decode(dict(r)))
            for r in conn.execute(sql, (*acts, cutoff, limit)).fetchall()]
    for r in rows:
        name = ""
        if r.get("entity") == "application":
            hit = conn.execute(
                "SELECT c.name FROM applications a JOIN candidates c ON c.id = a.candidate_id "
                "WHERE a.id = ?", (r.get("entity_id"),)).fetchone()
            name = str(hit[0] or "") if hit else ""
        elif r.get("entity") == "document":
            hit = conn.execute(
                "SELECT c.name FROM documents d JOIN candidates c ON c.id = d.candidate_id "
                "WHERE substr(COALESCE(d.file_hash,''),1,16) = ?",
                (r.get("entity_id"),)).fetchone()
            name = str(hit[0] or "") if hit else ""
        r["candidate_name"] = name
    return rows


def candidate_audit(conn: sqlite3.Connection, cid: int, limit: int = 50) -> list[dict]:
    """某个候选人的完整操作轨迹（档案 + 名下投递 + 涉及附件）。

    只查 `entity='candidate'` 是不够的：改档、改阶段、合并、保留 HR 结论这些动作
    都记在 `application` 上，"重复附件未重复落盘"记在 `document` 上。
    保密检查要的是"这个人的档案被谁在什么时候动过"，
    因此这里把三类实体合并成一条时间线。
    """
    keys: list[tuple[str, str]] = [("candidate", str(cid))]
    for r in conn.execute("SELECT id FROM applications WHERE candidate_id = ?",
                          (cid,)).fetchall():
        keys.append(("application", str(r["id"])))
    for r in conn.execute("SELECT file_hash FROM documents WHERE candidate_id = ?",
                          (cid,)).fetchall():
        if r["file_hash"]:
            keys.append(("document", r["file_hash"][:16]))
    # v1.25：把**发信记录**并进这条时间线。
    # 原来只并了 candidate/application/document 三类，于是"给这个人发过面试邀请"
    # 这件事在他的档案里看不到 —— 而 HR 恰恰最需要这一条（重复发信就是这么发生的）。
    keys.append(("mail", str(cid)))
    clauses = " OR ".join("(entity = ? AND entity_id = ?)" for _ in keys)
    args: list = []
    for ent, eid in keys:
        args.extend([ent, eid])
    skip = sorted(AUDIT_READONLY)
    clauses = f"({clauses}) AND COALESCE(action,'') NOT IN (%s)" % ",".join("?" * len(skip))
    args.extend(skip)
    args.append(int(limit))
    sql = f"SELECT * FROM audit_log WHERE {clauses} ORDER BY id DESC LIMIT ?"
    return [_decorate_audit(_decode(dict(r))) for r in conn.execute(sql, args).fetchall()]


def insert_mail_send(conn: sqlite3.Connection, rec: dict) -> int:
    """登记一封已发送邮件；正文与附件清单由发信路径写入。"""
    cur = conn.execute(
        "INSERT INTO mail_sends (candidate_id, application_id, to_addr, subject,"
        " body_text, body_html, template_name, attachments_json, ok, error,"
        " operator, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (rec.get("candidate_id"), rec.get("application_id"), rec.get("to_addr"),
         rec.get("subject"), rec.get("body_text"), rec.get("body_html"),
         rec.get("template_name"), rec.get("attachments_json"),
         1 if rec.get("ok") else 0, rec.get("error"), rec.get("operator"),
         rec.get("created_at") or now()))
    conn.commit()
    return int(cur.lastrowid)


def set_mail_send_attachments(conn: sqlite3.Connection, sid: int, raw: str) -> None:
    conn.execute("UPDATE mail_sends SET attachments_json=? WHERE id=?", (raw, sid))
    conn.commit()


def get_mail_send(conn: sqlite3.Connection, sid: int) -> dict | None:
    row = conn.execute("SELECT * FROM mail_sends WHERE id=?", (int(sid),)).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["attachments"] = json.loads(d.get("attachments_json") or "[]")
    except (TypeError, ValueError):
        d["attachments"] = []
    return d


def candidate_email_state(conn: sqlite3.Connection, cid: int) -> dict:
    """这位候选人**发过邮件没有**，以及最近时间、主题与历史正文入口。

    v6.6.29：新发送写入 `mail_sends`（正文+附件副本）；旧数据只有 audit_log，
    主题从审计摘要解析、正文标记为不可回看。两者合并时，`mail_sends` 出现
    之前的旧审计才补充，避免同一封在新表/旧审计里显示两次。
    """
    rows = conn.execute(
        "SELECT id, subject, ok, created_at, attachments_json, body_text "
        "FROM mail_sends WHERE candidate_id=? ORDER BY id DESC LIMIT 50",
        (cid,)).fetchall()
    items: list[dict] = []
    for r in rows:
        try:
            atts = json.loads(r["attachments_json"] or "[]")
        except (TypeError, ValueError):
            atts = []
        items.append({"at": r["created_at"] or "", "subject": r["subject"] or "",
                      "ok": bool(r["ok"]), "send_id": r["id"],
                      "has_body": bool(r["body_text"]),
                      "attachments": [a.get("filename") for a in atts if a.get("filename")]})
    # 新表出现之前的旧审计记录：正文无法补回，但时间/主题/成败仍要保留。
    earliest = items[-1]["at"] if items else ""
    audit_rows = conn.execute(
        "SELECT ts, COALESCE(after,'') AS a, COALESCE(before,'') AS b FROM audit_log "
        "WHERE entity='mail' AND action='send' AND entity_id=? "
        "ORDER BY id DESC LIMIT 50",
        (str(cid),)).fetchall()
    for r in audit_rows:
        ts = r["ts"] or ""
        if earliest and ts >= earliest:
            continue
        after = r["a"] or ""
        ok = (r["b"] == "ok") or ("成功" in after)
        subject = ""
        m = re.search(r"主题：([^｜]*)", after)
        if m:
            subject = m.group(1).strip()
        items.append({"at": ts, "subject": subject, "ok": ok,
                      "send_id": None, "has_body": False, "attachments": []})
    items.sort(key=lambda x: x.get("at") or "", reverse=True)
    sent = [x for x in items if x["ok"]]
    if not sent:
        return {"sent": False, "count": 0, "last_at": "", "last_subject": "",
                "items": items[:20]}
    return {"sent": True, "count": len(sent),
            "last_at": sent[0]["at"], "last_subject": sent[0]["subject"],
            "items": items[:20]}


def candidate_mail_history(conn: sqlite3.Connection, cid: int,
                           email_plain: str = "", limit: int = 8) -> dict:
    """汇总候选人的全部历史来信（inbound）与发信（outbound），供发信 AI 建议参考。"""
    inbound: list[dict] = []
    seen_mids: set[str] = set()
    try:
        # 1) 关联简历附件的来源邮件
        doc_rows = conn.execute(
            """SELECT DISTINCT em.message_id, em.subject, em.from_addr,
                      em.received_at, em.body_text
               FROM documents d
               JOIN email_messages em ON em.message_id = d.source_message_id
               WHERE d.candidate_id = ? AND COALESCE(d.source_message_id, '') != ''
               ORDER BY COALESCE(em.received_at, '') DESC LIMIT ?""",
            (int(cid), int(limit)),
        ).fetchall()
        for r in doc_rows:
            mid = str(r["message_id"] or "")
            if mid and mid in seen_mids:
                continue
            if mid:
                seen_mids.add(mid)
            inbound.append({
                "message_id": mid,
                "received_at": str(r["received_at"] or ""),
                "from": str(r["from_addr"] or ""),
                "subject": str(r["subject"] or ""),
                "body": str(r["body_text"] or "")[:1000],
            })
        # 2) 按候选人邮箱补充同发件人的所有历史来信（如改期、补材料、进度咨询）
        em_addr = str(email_plain or "").strip().lower()
        if em_addr and "@" in em_addr:
            addr_rows = conn.execute(
                """SELECT message_id, subject, from_addr, received_at, body_text
                   FROM email_messages
                   WHERE LOWER(COALESCE(from_addr, '')) LIKE ?
                   ORDER BY COALESCE(received_at, '') DESC LIMIT ?""",
                (f"%{em_addr}%", int(limit)),
            ).fetchall()
            for r in addr_rows:
                mid = str(r["message_id"] or "")
                if mid and mid in seen_mids:
                    continue
                if mid:
                    seen_mids.add(mid)
                inbound.append({
                    "message_id": mid,
                    "received_at": str(r["received_at"] or ""),
                    "from": str(r["from_addr"] or ""),
                    "subject": str(r["subject"] or ""),
                    "body": str(r["body_text"] or "")[:1000],
                })
        inbound.sort(key=lambda x: x.get("received_at") or "", reverse=True)
    except Exception:                                        # noqa: BLE001
        pass

    outbound: list[dict] = []
    try:
        out_rows = conn.execute(
            """SELECT id, subject, body_text, ok, created_at, attachments_json
               FROM mail_sends WHERE candidate_id = ?
               ORDER BY id DESC LIMIT ?""",
            (int(cid), int(limit)),
        ).fetchall()
        for r in out_rows:
            try:
                atts = json.loads(r["attachments_json"] or "[]")
            except (TypeError, ValueError):
                atts = []
            outbound.append({
                "send_id": r["id"],
                "sent_at": str(r["created_at"] or ""),
                "ok": bool(r["ok"]),
                "subject": str(r["subject"] or ""),
                "body": str(r["body_text"] or "")[:1000],
                "attachments": [a.get("filename") for a in atts if isinstance(a, dict) and a.get("filename")],
            })
        if not outbound:
            st = candidate_email_state(conn, int(cid))
            for it in (st.get("items") or [])[:int(limit)]:
                outbound.append({
                    "send_id": it.get("send_id"),
                    "sent_at": str(it.get("at") or ""),
                    "ok": bool(it.get("ok")),
                    "subject": str(it.get("subject") or ""),
                    "body": "",
                    "attachments": list(it.get("attachments") or []),
                })
    except Exception:                                        # noqa: BLE001
        pass

    return {"inbound": inbound[:int(limit)], "outbound": outbound[:int(limit)]}


# ============================================================
# 提案（写入类工具的前置确认）
# ============================================================

#: 修改类提案的「创建时快照」字段：HR 隔很久才确认时，若期间数据已被改动，
#: 执行前对比快照避免旧提案覆盖新改动。
_PREIMAGE_SPEC = {
    "set_tier": ("applications", "application_id",
                 ("tier_final", "note")),
    "set_sign_status": ("applications", "application_id",
                        ("sign_status", "hire_unit", "onboard_deadline", "signed_at")),
    "set_interview_info": ("applications", "application_id",
                           ("interview_unit", "interview_date", "interview_slot",
                            "interview_mode", "interview_place", "hire_unit",
                            "signed_at", "onboard_deadline", "onboard_status",
                            "offer_sent_at", "stage", "outcome")),
    "set_archive": ("candidates", "candidate_id", ("archived_at",)),
    "assign_job": ("applications", "application_id", ("job_id",)),
    "set_job_active": ("jobs", "job_id", ("active",)),
    "update_job_jd": ("jobs", "job_id", ("jd_json",)),
}


def _capture_pre_image(conn, tool: str, args: dict) -> dict | None:
    if not isinstance(args, dict):
        return None
    try:
        if tool == "update_candidate_fields":
            table, idkey = "candidates", "candidate_id"
            want = [str(k) for k in (args.get("fields") or {}).keys()]
            cols_info = conn.execute("PRAGMA table_info(candidates)").fetchall()
            valid = {str(r[1]) for r in cols_info}
            fields = tuple(sorted((set(want) & valid) | {"updated_at"}))
        else:
            spec = _PREIMAGE_SPEC.get(tool)
            if not spec:
                return None
            table, idkey, fields = spec
        rid = int(args.get(idkey))
    except (TypeError, ValueError):
        return None
    if not fields:
        return None
    try:
        row = conn.execute(
            f"SELECT {','.join(fields)} FROM {table} WHERE id = ?", (rid,)).fetchone()
    except Exception:                                        # noqa: BLE001
        return None
    if not row:
        return None
    return {"table": table, "id": rid,
            "values": {k: (row[k] if row[k] is not None else "") for k in fields}}


def create_proposal(conn: sqlite3.Connection, session_id: str, tool: str, args: dict,
                    summary: str, risk: str = "中",
                    source: str = "hr_asked", dedup_key: str | None = None) -> int:
    """建一条待确认提案。

    `source`：hr_asked = HR 提问后模型产生；agent_auto = 系统自己巡检发现。
    两者**走同一条确认流**，绝不因为"是系统自己发现的"就自动执行。
    `dedup_key`：主动提案的去重键（如 `stage_stuck:app#12`），配合
    `recent_proposal_exists()` 防止同一件事天天提醒、把 HR 烦到忽略整个列表。
    """
    # set_stage 提案要记下「创建时档案在哪个阶段」：HR 可能隔很久才确认，
    # 期间别人已经推进过。没有这个快照就没法判断提案是否过期，
    # 过期提案执行会把阶段**回退**（review 2026-11-04 的 Critical）。
    if tool == "set_stage" and isinstance(args, dict) and "expected_stage" not in args:
        _aid = args.get("application_id")
        try:
            _aid = int(_aid) if _aid is not None else None
        except (TypeError, ValueError):
            _aid = None
        if _aid:
            _row = conn.execute("SELECT stage FROM applications WHERE id = ?",
                                (_aid,)).fetchone()
            if _row:
                args = {**args, "expected_stage": _row["stage"] or ""}
    # 其它修改类提案也记录创建时快照，避免旧提案覆盖期间的新改动。
    if isinstance(args, dict) and "_pre_image" not in args:
        _pre = _capture_pre_image(conn, tool, args)
        if _pre:
            args = {**args, "_pre_image": _pre}
    # 查重与插入必须在同一个写事务里，否则两个并发请求会同时看到“没有”
    # 然后各插一条完全相同的待确认提案，HR 批量确认时同一操作执行两次。
    begin_immediate(conn)
    # 同一工具+同一参数若已有**待确认**提案，直接复用，不再堆一条重复提案。
    # 限定在同一会话内：不同会话/账号不应拿到别人创建的待确认提案。
    if dedup_key:
        _dup = conn.execute(
            "SELECT id FROM proposals WHERE dedup_key = ? AND status = '待确认' "
            "AND session_id = ? ORDER BY id DESC LIMIT 1",
            (dedup_key, session_id)).fetchone()
        if _dup:
            # 复用待确认提案时，用**本次最新读取到的参数/快照/摘要**刷新旧提案：
            # 如果期间档案阶段/字段变了，旧行里的 expected_stage / _pre_image
            # 已经过期。若不刷新，HR 重新发同一句指令会一直拿回那条“注定失败”
            # 的旧提案（卡片摘要也停在旧阶段），看起来像助手不更新档案。
            _new_args = _seal_sensitive_args(args)
            conn.execute(
                "UPDATE proposals SET args = ?, summary = ?, risk = ?, source = ? "
                "WHERE id = ? AND status = '待确认'",
                (json.dumps(_new_args, ensure_ascii=False), summary, risk,
                 source, int(_dup["id"])),
            )
            # 读事务也占着写锁。commit（而不是 rollback）释放锁的同时
            # 不会撤销调用方在同一连接上已有的写入。
            conn.commit()
            return int(_dup["id"])
    # 敏感值（SMTP 授权码 / 模型 API Key / 候选人电话邮箱）**不能明文落库**：
    # proposals.args 用 json.dumps 原样存、decide_proposal 又不清 args，
    # 明文会永久留存并随库备份流动。这里用 AES-GCM 加密后落库，
    # apply_proposal 执行时再解密（见 actions 里对应的 decrypt 处）。
    # 注意：db 层不 import crypto（避免环），走延迟导入。
    args = _seal_sensitive_args(args)
    cur = conn.execute(
        """INSERT INTO proposals (session_id, tool, args, summary, risk, status,
                                  source, dedup_key, created_at)
           VALUES (?,?,?,?,?,'待确认',?,?,?)""",
        (session_id, tool, json.dumps(args, ensure_ascii=False), summary, risk,
         source, dedup_key, now()),
    )
    conn.commit()
    return cur.lastrowid


#: 提案 args 里需要加密落库的敏感键（见 _seal_sensitive_args）。
#: 命中的键值会被 AES-GCM 加密为 `enc:<ciphertext>` 形式，apply_proposal 再解密。
_SENSITIVE_ARG_KEYS = {"password", "pass", "api_key", "apikey", "secret",
                       "token", "auth_code", "phone_enc", "email_enc"}


def _seal_sensitive_args(args: dict) -> dict:
    """递归加密提案 args 里的敏感值，避免明文落库。返回新 dict，不改入参。

    直接用 crypto.encrypt 的 enc:/plain: 约定——有主密钥时是 AES-GCM 密文，
    降级（无密钥）时是 plain: 前缀的明文标记，与 phone_enc/email_enc 同口径。
    """
    from . import crypto
    out: dict = {}
    for k, v in (args or {}).items():
        key = str(k).lower()
        if key in _SENSITIVE_ARG_KEYS and isinstance(v, str) and v \
                and not v.startswith(("enc:", "plain:")):
            out[k] = crypto.encrypt(v) or ""
        elif isinstance(v, dict):
            out[k] = _seal_sensitive_args(v)
        else:
            out[k] = v
    return out


def open_sensitive_args(args: dict) -> dict:
    """解密 _seal_sensitive_args 落库后的 args（apply_proposal 用）。幂等。"""
    from . import crypto
    out: dict = {}
    for k, v in (args or {}).items():
        if isinstance(v, str) and v.startswith(("enc:", "plain:")) and len(v) > 6:
            out[k] = crypto.decrypt(v) or v[6:]
        elif isinstance(v, dict):
            out[k] = open_sensitive_args(v)
        else:
            out[k] = v
    return out


def _mask_sensitive_args(args: dict) -> dict:
    """把敏感键（含已加密的 enc:...）掩码为「已设置」，供前端展示。"""
    out: dict = {}
    for k, v in (args or {}).items():
        if k == "_pre_image":
            continue
        if str(k).lower() in _SENSITIVE_ARG_KEYS and v not in (None, ""):
            out[k] = "（已设置）"
        elif isinstance(v, dict):
            out[k] = _mask_sensitive_args(v)
        else:
            out[k] = v
    return out


def dismiss_auto_stage_proposals(conn: sqlite3.Connection) -> int:
    """过滤历史主动提醒里的「阶段推进」提案（不再作为待办提醒）。

    规则变更后，老库里仍可能残留大量由系统巡检产生的 set_stage 待确认提案，
    会把真正需要 HR 处理的提案淹没。这里统一标为「已忽略」，保留在审计里、
    不再出现在待确认列表。只处理 source=agent_auto / auto-* 会话，HR 主动发起
    的 set_stage 提案不受影响。
    """
    cur = conn.execute(
        """UPDATE proposals
           SET status='已忽略', decided_by='system', decided_at=?,
               result='阶段推进类系统提醒已停用'
           WHERE status='待确认' AND tool='set_stage'
             AND (source='agent_auto' OR source IS NULL OR source=''
                  OR session_id LIKE 'auto-%')""",
        (now(),))
    conn.commit()
    return int(cur.rowcount or 0)


def dismiss_routine_mail_proposals(conn: sqlite3.Connection) -> int:
    """过滤历史遗留的「普通投递/通知邮件」待办提案（只有需要处理的邮件才生成待办）。"""
    cur = conn.execute(
        """UPDATE proposals
           SET status='已忽略', decided_by='system', decided_at=?,
               result='普通投递/通知邮件无需待办'
           WHERE status='待确认' AND tool='add_note'
             AND dedup_key LIKE 'mail_todo:%'
             AND (
               summary LIKE '%· 投递简历%' OR summary LIKE '%· 通知%'
               OR EXISTS (
                 SELECT 1 FROM mail_agent_analysis a
                 WHERE ('mail_todo:' || a.message_id) = proposals.dedup_key
                   AND a.intent IN ('application', 'notification')
               )
             )""",
        (now(),))
    conn.execute(
        "UPDATE mail_agent_analysis SET proposal_id=0 "
        "WHERE intent IN ('application', 'notification') AND COALESCE(proposal_id, 0) != 0")
    conn.commit()
    return int(cur.rowcount or 0)


def recent_proposal_exists(conn: sqlite3.Connection, dedup_key: str, days: int = 7) -> bool:
    """去重窗口：同一 dedup_key 在 N 天内出现过（不论是否已处理）就不再重复提。"""
    if not dedup_key:
        return False
    row = conn.execute(
        """SELECT 1 FROM proposals
           WHERE dedup_key = ? AND created_at >= datetime('now', ?) LIMIT 1""",
        (dedup_key, f"-{int(days)} days"),
    ).fetchone()
    return bool(row)


def get_proposal(conn: sqlite3.Connection, pid: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM proposals WHERE id = ?", (pid,)).fetchone())


def list_proposals(conn: sqlite3.Connection, status: str | None = None, limit: int = 50,
                   source: str | None = None) -> list[dict]:
    sql, args = "SELECT * FROM proposals", []
    conds, cond_args = [], []
    if status:
        conds.append("status = ?")
        cond_args.append(status)
    if source:
        conds.append("source = ?")
        cond_args.append(source)
    if conds:
        sql += " WHERE " + " AND ".join(conds)
    args.extend(cond_args)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(int(limit))
    out = []
    for r in conn.execute(sql, args).fetchall():
        d = _decode(dict(r))
        # v1.25：带上中文工具名。界面上原来直接显示 `set_stage` 这种英文码，
        # HR 读不懂。复用已有的 TOOL_LABEL（与提案卡、对话历史同源，
        # 不另建一份映射 —— 否则"三处说法不一致"的老问题会再来一遍）。
        d["tool_label"] = TOOL_LABEL.get(d.get("tool") or "",
                                         audit_label("proposal", d.get("tool") or ""))
        # 敏感值已加密落库（enc:...），下发给前端前统一掩码，
        # 既不出密文也不出明文，只提示「已设置」。
        # ⚠️ `_decode()` 在上一步已经把 args 从 JSON 字符串解析成 dict，
        # 原来只判断 isinstance(str) 的掩码分支**永远不执行** ——
        # 等于把 enc: 密文（或降级时的明文）原样下发到了前端。
        _args = d.get("args")
        if isinstance(_args, dict):
            d["args"] = _mask_sensitive_args(_args)
        elif isinstance(_args, str):
            try:
                _a = json.loads(_args)
                d["args"] = json.dumps(_mask_sensitive_args(_a), ensure_ascii=False)
            except Exception:
                pass
        out.append(d)
    return out


# ============================================================
# 系统自动分析结果（入库即分析）
# ============================================================

def upsert_insight(conn: sqlite3.Connection, candidate_id: int, application_id: int, *,
                   summary: str, reasons: list | None = None, risks: list | None = None,
                   evidence: list | None = None, source: str = "auto_ingest",
                   model: str = "", business_direction: str | None = None) -> None:
    """写入/覆盖某条投递的分析结果（同投递只留最新一条，重分析即覆盖）。

    `business_direction`：模型从简历提炼的「业务方向」（如 材料工艺 / 后端开发），
    与专业方向互补——专业看学历背景，业务看实际干过的事。
    """
    conn.execute(
        """INSERT INTO candidate_insights
               (candidate_id, application_id, summary, reasons, risks, evidence,
                source, model, business_direction, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT (candidate_id, application_id) DO UPDATE SET
               summary = excluded.summary, reasons = excluded.reasons,
               risks = excluded.risks, evidence = excluded.evidence,
               source = excluded.source, model = excluded.model,
               business_direction = excluded.business_direction,
               created_at = excluded.created_at""",
        (candidate_id, application_id, summary,
         json.dumps(reasons or [], ensure_ascii=False),
         json.dumps(risks or [], ensure_ascii=False),
         json.dumps(evidence or [], ensure_ascii=False),
         source, model, business_direction, now()),
    )
    conn.commit()


def candidates_needing_insight(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    """列出**还没有分析结论**的投递（"手动批量补分析"用，v1.13.4）。

    口径：每个人的**最新一条投递**，且它在 `candidate_insights` 里没有记录。
    为什么要它：把"入库即分析"做成可关的开关后，如果不给一条明确的补分析路径，
    库里就会积一批"从没分析过"的档案，而且没人知道——直到有人问"为什么这个人没有分析"。
    同一条投递只列一次（避免一人多投递时重复出现）。

    排序按投递时间从早到晚：先补最早进来的（等得最久的）。
    """
    rows = conn.execute(
        """SELECT a.id AS application_id, a.candidate_id, c.name, a.job_id,
                  COALESCE(a.applied_at, a.created_at) AS since
             FROM applications a
             JOIN candidates c ON c.id = a.candidate_id
             WHERE COALESCE(c.archived_at, '') = ''
               AND a.id = (SELECT id FROM applications WHERE candidate_id = c.id
                           ORDER BY COALESCE(applied_at, '') DESC, id DESC LIMIT 1)
               AND NOT EXISTS (SELECT 1 FROM candidate_insights i
                               WHERE i.candidate_id = a.candidate_id
                                 AND i.application_id = a.id)
             ORDER BY since ASC LIMIT ?""", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


def count_needing_insight(conn: sqlite3.Connection) -> int:
    """待分析人数（只算数量，用于列表页显示按钮上的数字）。"""
    return int(conn.execute(
        """SELECT COUNT(*) AS n FROM applications a
             JOIN candidates c ON c.id = a.candidate_id
            WHERE COALESCE(c.archived_at, '') = ''
              AND a.id = (SELECT id FROM applications WHERE candidate_id = c.id
                          ORDER BY COALESCE(applied_at, '') DESC, id DESC LIMIT 1)
              AND NOT EXISTS (SELECT 1 FROM candidate_insights i
                              WHERE i.candidate_id = a.candidate_id
                                AND i.application_id = a.id)""").fetchone()["n"])


def get_insight(conn: sqlite3.Connection, candidate_id: int,
                application_id: int | None = None) -> dict | None:
    """取分析结果；不指定投递时取该候选人最新一条。"""
    if application_id is None:
        row = conn.execute(
            """SELECT * FROM candidate_insights WHERE candidate_id = ?
               ORDER BY id DESC LIMIT 1""", (candidate_id,)).fetchone()
    else:
        row = conn.execute(
            """SELECT * FROM candidate_insights
               WHERE candidate_id = ? AND application_id = ?""",
            (candidate_id, application_id)).fetchone()
    if not row:
        return None
    return _decode_insight(dict(row))


def insights_for(conn: sqlite3.Connection, candidate_ids: list[int]) -> dict[int, dict]:
    """批量取多个候选人的最新分析（列表页用，一次查询避免 N+1）。"""
    ids = [int(c) for c in candidate_ids if c is not None]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT * FROM candidate_insights WHERE candidate_id IN ({marks})
            ORDER BY id ASC""", ids).fetchall()
    out: dict[int, dict] = {}
    for r in rows:              # ASC 遍历：后面的覆盖前面的，最终留下最新一条
        d = _decode_insight(dict(r))
        out[d["candidate_id"]] = d
    return out


def _decode_insight(d: dict) -> dict:
    for k in ("reasons", "risks", "evidence"):
        try:
            d[k] = json.loads(d.get(k) or "[]")
        except (ValueError, TypeError):
            d[k] = []
    return d


# ============================================================
# 每日待办摘要
# ============================================================

def save_brief(conn: sqlite3.Connection, brief_date: str, payload: dict) -> None:
    """按日期存摘要（同一天重算即覆盖，保证幂等）。"""
    conn.execute(
        """INSERT INTO daily_briefs (brief_date, payload, created_at) VALUES (?,?,?)
           ON CONFLICT (brief_date) DO UPDATE SET
               payload = excluded.payload, created_at = excluded.created_at""",
        (brief_date, json.dumps(payload, ensure_ascii=False), now()),
    )
    conn.commit()


def get_brief(conn: sqlite3.Connection, brief_date: str) -> dict | None:
    row = conn.execute("SELECT * FROM daily_briefs WHERE brief_date = ?",
                       (brief_date,)).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["payload"] = json.loads(d.get("payload") or "{}")
    except (ValueError, TypeError):
        d["payload"] = {}
    return d


# ============================================================
# 邮件模板（v1.8.3）
# ============================================================

def list_mail_templates(conn: sqlite3.Connection, enabled_only: bool = False) -> list[dict]:
    sql = "SELECT * FROM mail_templates"
    if enabled_only:
        sql += " WHERE enabled = 1"
    sql += " ORDER BY scene, id"
    return [dict(r) for r in conn.execute(sql).fetchall()]


def get_mail_template(conn: sqlite3.Connection, tid: int) -> dict | None:
    row = conn.execute("SELECT * FROM mail_templates WHERE id = ?", (int(tid),)).fetchone()
    return dict(row) if row else None


def upsert_mail_template(conn: sqlite3.Connection, name: str, scene: str,
                         subject: str, body: str, tid: int | None = None,
                         kind: str | None = None) -> int:
    """新增或更新模板。模板名唯一——重名时报错优于静默覆盖别人写的模板。

    `kind` = 模板用途：`interview_invite` / `offer` / `other`。
    **由使用者显式选**（界面上「用途」一栏，默认 other），不按模板名猜：
    模板名随时会改（「录用通知」改成「录用函-2026」），按名字匹配的话
    改个名"发信自动回写录用时间"就静默失效了（db 里那一列的存在理由同此）。
    `kind=None` 表示"这次不动用途"，避免老调用点把它刷成 other。
    """
    now_ = now()
    if tid:
        if kind is None:
            conn.execute(
                """UPDATE mail_templates SET name=?, scene=?, subject=?, body=?, updated_at=?
                   WHERE id=?""",
                (name, scene, subject, body, now_, int(tid)))
        else:
            conn.execute(
                """UPDATE mail_templates SET name=?, scene=?, subject=?, body=?, kind=?,
                       updated_at=? WHERE id=?""",
                (name, scene, subject, body, kind, now_, int(tid)))
        conn.commit()
        return int(tid)
    cur = conn.execute(
        """INSERT INTO mail_templates (name, scene, subject, body, enabled,
                                       created_at, updated_at, kind)
           VALUES (?,?,?,?,1,?,?,?)""",
        (name, scene, subject, body, now_, now_, kind or "other"))
    conn.commit()
    return cur.lastrowid


def delete_mail_template(conn: sqlite3.Connection, tid: int) -> None:
    conn.execute("DELETE FROM mail_templates WHERE id = ?", (int(tid),))
    conn.commit()


# 阶段口径：**从 config/stages.json 读**，不再在这里写字面量（v1.29 收口）。
#: 流程终点：到了这个阶段就不再推进。原来是 `(已入职, 已结束)` 两个，
#: v1.29 按业务方裁定去掉「已入职」（已签约的人停在「已发放offer」），只留「已结束」。
STAGE_ENDED = "已结束"
_FINISHED_STAGES = tuple(stages_mod.terminal_stages()) or (STAGE_ENDED,)


def _loads_work_history(raw) -> list:
    """`candidates.work_history_json` → [{org,title,start,end}]；坏值给空列表。"""
    if not raw:
        return []
    try:
        v = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return []
    out = []
    for it in (v if isinstance(v, list) else []):
        if not isinstance(it, dict):
            continue
        org = str(it.get("org") or "").strip()[:80]
        title = str(it.get("title") or "").strip()[:60]
        kind = str(it.get("kind") or "").strip()
        if kind not in ("正式", "实习", "兼职", "不明"):
            kind = "不明"
        start = str(it.get("start") or "").strip()[:10]
        end = str(it.get("end") or "").strip()[:10]
        if org or title:
            out.append({"org": org, "title": title, "kind": kind,
                        "start": start, "end": end})
    return out



def _loads_edu_history(raw, *, top_school: str | None = None,
                       top_degree: str | None = None) -> list:
    """`candidates.edu_history`（JSON 字符串）→ 列表。坏值给空列表，绝不抛。

    `top_school` / `top_degree`（v2.0.8）：传入「最高学历院校 / 学历层次」时，
    把**同层次但校名不同**的那一段剔除 —— 那种段是旧解析的残留，与基本信息自相矛盾。

    为什么必须收这一刀（业务方 2026-10-20 实地截图）：`school` 是档位/排名/筛选的依据，
    而 `edu_history` 来自另一次抽取；两者不一致时档案里会同时出现
    「西北工业大学（旧）」和「西安电子科技大学（当前）」两条硕士，HR 没法判断哪个是真的。
    规则：**最高学历这一档以 `school` 为准**，剔掉后由界面用 `school + edu_level` 补齐那一条
    （界面早就有这个补齐分支）。同校不同译名 —— "澳大利亚国立大学 / 澳洲国立大学" —— 也靠这条收掉。
    """
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        v = json.loads(raw)
    except (ValueError, TypeError):
        return []
    if not isinstance(v, list):
        return []
    # v1.29.2：**逐段挂院校层次**（985/211/强势）。HR 判断学校水平是顺着学历
    # 一路看下去的 —— 只在档案开头标一个「最高学历」等于把中间的段抹掉了。
    # 层次判定复用 `univ.uni_tier`（同一份名单，前端不自己判）。
    for h in v:
        if isinstance(h, dict):
            # v2.0.8：**读取时也清洗校名** —— 库里已有历史脏数据（`在太原理工大学`、
            # `本硕太原理工大学`），不清洗的话即使重新分析也只修新数据，老档案照样花。
            # 清洗是幂等的，重复读不会变样；这里**不改库**，只在展示/分析口径上纠正。
            h["school"] = univ_mod.clean_school_name(h.get("school"))
            h["tier"] = univ_mod.uni_tier(h.get("school") or "")
            # v2.0.6（业务方 2026-10-20）：档案「教育经历」每所学校后面要能看到**软科排名**。
            # 985/211 只是身份标签、看不出强弱（西电 211 排在第 40，比 985 的西北农林第 71 强），
            # 所以把名次一并算好下发 —— 前端不自己判，口径与卡片/分析完全一致。
            _band = univ_mod.school_band(h.get("school") or "")
            h["rank_band"] = _band[0] if _band else None
            h["rank_no"] = _band[1] if _band else None
            # v2.23：境外院校补 QS 名次（软科主榜查不到海外校，会全部显示"无排名"）
            h["qs_no"] = univ_mod.school_qs(h.get("school") or "")
            h["overseas"] = univ_mod.is_overseas(h.get("school") or "")
            # 2026-11-23：每段学历挂上**与这段专业相关**的学科强项。
            # 不能下发全校强项清单：本科电子信息、硕士光学工程会显示同一串
            # "电子/通信 A+"，看起来像专业被认错了（业务方反馈）。没有相关强项就不显示。
            h["subjects"] = subject_mod.subjects_for_major(
                h.get("school") or "", h.get("major") or "")[:6]
    # 清洗后同一段可能重名（"太原理工大学" 与 "在太原理工大学" 归一成同一条）→ 去重，
    # 按 (层次, 校名) 判；保留先出现的（简历里通常按时间倒序，前面那条更权威）。
    _top = univ_mod.clean_school_name(top_school) if top_school else ""
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for h in v:
        if not isinstance(h, dict):
            continue
        deg = str(h.get("degree") or "").strip()
        sch = str(h.get("school") or "").strip()
        if not sch:
            continue
        # 与基本信息矛盾的"最高学历那一段"：剔除，界面会用 school 补齐正确的那条。
        # 校名比较用 same_school_name：母体写法（中国石油大学）与带校区写法
        # （中国石油大学（华东））视为同一所，不因写法差异误删或误补成两段。
        if (_top and top_degree and deg == str(top_degree).strip()
                and not univ_mod.same_school_name(sch, _top)):
            continue
        key = (deg, sch)
        if any(d0 == deg and univ_mod.same_school_name(s0, sch) for d0, s0 in seen):
            continue
        seen.add(key)
        out.append(h)
    return out


def _source_mail_of(conn: sqlite3.Connection, resume_docs: list) -> dict | None:
    """简历附件对应的**来源邮件**（标题 / 发件人 / 收信时间）。取不到返回 None。

    v1.29.4（业务方）：邮件标题本身是"应聘意向的表达"（也参与按标题归岗），
    展示在档案「简历附件」上方；文件夹导入 / 上传没有来源邮件 → None，界面不渲染。
    纯展示信息，任何异常都不该影响档案打开。
    """
    try:
        sid = next((d.get("source_message_id") for d in resume_docs
                    if d.get("source_message_id")), None)
        if not sid:
            return None
        row = conn.execute(
            "SELECT subject, from_addr, received_at, body_text, body_html "
            "FROM email_messages WHERE message_id = ?", (sid,)).fetchone()
        if not row:
            return None
        return {"subject": row["subject"] or "", "from": row["from_addr"] or "",
                "received_at": row["received_at"] or "",
                "body_text": row["body_text"] or "",
                "body_html": row["body_html"] or ""}
    except Exception:                                    # noqa: BLE001
        return None


def _plus_one_day(day: str) -> str:
    """`YYYY-MM-DD` → 次日（同格式）。解析不出来就原样返回（宁可筛松也不报错）。

    用途：投递时间段的上界。界面只给到「日」，而库里是 `YYYY-MM-DD HH:MM:SS`，
    字符串比较下 `2026-10-15 09:00` > `2026-10-15` —— 用 `<= date_to` 会把
    当天投的全漏掉，HR 会以为"今天没人投"。取次日再比 `<` 才是"含当天"。
    """
    try:
        return (datetime.strptime(str(day)[:10], "%Y-%m-%d")
                + timedelta(days=1)).strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return str(day)[:10]


def _finished_in_clause() -> tuple[str, tuple]:
    """终态集合的 `NOT IN (?, ?, ...)` 占位串与参数（跟着配置走，不写死个数）。

    为什么要有这个 helper：原来两处 SQL 都写死 `NOT IN (?, ?)` 并绑
    `(已结束, 已入职)`。终态个数一变（v1.29 就去掉了一个），写死的地方
    要么漏改、要么得手动数问号——**问号个数和参数个数对不上是会静默取错的**。
    """
    return ",".join("?" * len(_FINISHED_STAGES)), _FINISHED_STAGES


def pending_workload(conn: sqlite3.Connection, stuck_days: int = 7,
                     limit: int = 20) -> dict:
    """待办全景：主动提案与每日摘要共用这一个查询源。

    为什么不各写各的：如果提案用一套口径、摘要用另一套，两边数字对不上，
    HR 第一反应会是"系统自己都没搞清"，信任度直接掉。**一个来源，两处消费。**
    """
    threshold = (datetime.now() - timedelta(days=int(stuck_days))).strftime("%Y-%m-%d %H:%M:%S")
    base = """
        FROM applications a
        JOIN candidates c ON c.id = a.candidate_id
        LEFT JOIN jobs j ON j.id = a.job_id
        WHERE COALESCE(c.archived_at, '') = ''
    """
    # 1) 待确认档位（系统给了建议，HR 还没背书）
    #    v1.13 收窄：**必须真的有建议档位**才算——未归岗、或档位还没算出来的投递
    #    没有档可确认，混进来会让「确认 X 位候选人的档位」这条待办名不副实。
    #    排序也改按投递时间（v1.12 已删掉加权打分，score 恒为 NULL，按它排没有意义）。
    confirm = conn.execute(
        f"""SELECT a.id, a.candidate_id, c.name, a.score, a.tier_suggested,
                   a.tier_final, a.stage, a.job_id, j.title AS job_title,
                   COALESCE(a.applied_at, a.created_at) AS since
            {base} AND a.tier_final IS NULL AND a.tier_suggested IS NOT NULL
                  AND a.status != '已确认'
            ORDER BY COALESCE(a.applied_at, a.created_at) DESC LIMIT ?""",
        (int(limit),)).fetchall()
    # 2) 待指定岗位（有建议岗位但没归岗）
    #    这里不复用 base：需要额外 join 一次 jobs（拿"建议岗位"的标题），
    #    FROM 子句与 base 不同，硬拼会漏 join 导致 no such column。
    pending_job = conn.execute(
        """SELECT a.id, a.candidate_id, c.name, a.score, a.tier_suggested,
                  a.suggested_job_id, sj.title AS suggested_job_title,
                  COALESCE(a.applied_at, a.created_at) AS since
           FROM applications a
           JOIN candidates c ON c.id = a.candidate_id
           LEFT JOIN jobs j  ON j.id  = a.job_id
           LEFT JOIN jobs sj ON sj.id = a.suggested_job_id
           WHERE COALESCE(c.archived_at, '') = ''
             AND a.job_id IS NULL AND a.suggested_job_id IS NOT NULL
           ORDER BY a.score DESC LIMIT ?""", (int(limit),)).fetchall()
    # 3) 重要节点停滞（只含已进入流程的关键环节，排除「新投递」「待入职」「已结束」
    #    及已明确否定结论「不录用/拒签/毁约」的投递）
    _active_flow = ("初筛通过", "待面试", "已面试", "已发放offer")
    _neg_outcomes = ("不录用", "拒签", "毁约")
    stuck = conn.execute(
        f"""SELECT a.id, a.candidate_id, c.name, a.score, a.tier_suggested,
                   a.tier_final, a.stage, a.outcome, a.job_id, j.title AS job_title,
                   COALESCE(a.stage_changed_at, a.applied_at, a.created_at) AS since
            {base} AND a.stage IN ({','.join('?' * len(_active_flow))})
                  AND COALESCE(a.outcome, '') NOT IN ({','.join('?' * len(_neg_outcomes))})
                  AND COALESCE(a.stage_changed_at, a.applied_at, a.created_at) <= ?
            ORDER BY since ASC LIMIT ?""",
        (*_active_flow, *_neg_outcomes, threshold, int(limit))).fetchall()
    # 3b) 新投递积压（超期未初筛的非 A 档新投递：归为次要待整理，不混入流程停滞）
    new_backlog = conn.execute(
        f"""SELECT a.id, a.candidate_id, c.name, a.tier_suggested, a.stage,
                   a.job_id, j.title AS job_title,
                   COALESCE(a.applied_at, a.created_at) AS since
            {base} AND a.stage = '新投递'
                  AND COALESCE(a.tier_suggested, '') != 'A'
                  AND COALESCE(a.tier_final, '') != 'A'
                  AND COALESCE(a.applied_at, a.created_at) <= ?
            ORDER BY since DESC LIMIT ?""",
        (threshold, int(limit))).fetchall()
    # 4) 待人工判读（信息缺失，等人看一眼）
    review = conn.execute(
        f"""SELECT a.id, a.candidate_id, c.name, a.stage, a.needs_review,
                   COALESCE(a.applied_at, a.created_at) AS since
            {base} AND a.needs_review = 1
            ORDER BY since DESC LIMIT ?""", (int(limit),)).fetchall()
    # 5) 高分未确认（最该先看的那批：A 档优先，排除已否定结论）
    high = conn.execute(
        f"""SELECT a.id, a.candidate_id, c.name, a.score, a.tier_suggested, a.stage,
                   a.job_id, j.title AS job_title,
                   COALESCE(a.applied_at, a.created_at) AS since
            {base} AND a.tier_final IS NULL
                  AND (a.tier_suggested = 'A' OR a.score >= 0.85)
                  AND COALESCE(a.outcome, '') NOT IN ({','.join('?' * len(_neg_outcomes))})
                  AND a.stage NOT IN ({','.join('?' * len(_FINISHED_STAGES))})
            ORDER BY COALESCE(a.applied_at, a.created_at) DESC LIMIT ?""",
        (*_neg_outcomes, *_FINISHED_STAGES, int(limit))).fetchall()

    def rows(rs) -> list[dict]:
        return [dict(r) for r in rs]

    items = {"pending_confirm": rows(confirm), "pending_job": rows(pending_job),
             "stuck": rows(stuck), "new_backlog": rows(new_backlog),
             "needs_review": rows(review), "high_score": rows(high)}
    counts = {k: len(v) for k, v in items.items()}
    return {"stuck_days": int(stuck_days), "threshold": threshold,
            "counts": counts, "items": items}


def decide_proposal(conn: sqlite3.Connection, pid: int, decision: str,
                    operator: str = "HR", role: str = "recruiter",
                    result: str = "") -> dict | None:
    cur = get_proposal(conn, pid)
    if not cur:
        return None
    status = "已执行" if decision == "approve" else "已拒绝"
    conn.execute("UPDATE proposals SET status = ?, decided_by = ?, decided_at = ?, result = ? WHERE id = ?",
                 (status, operator, now(), result, pid))
    add_audit(conn, "proposal", str(pid), decision, cur.get("status"), status, operator, role)
    conn.commit()
    return get_proposal(conn, pid)


def claim_proposal(conn: sqlite3.Connection, pid: int, operator: str = "HR") -> bool:
    """原子地把「待确认」提案标记为「执行中」。

    两个并发 decide 请求原来都读到「待确认」，然后各自执行一遍副作用
    （建岗位/加备注/合并档案……），最后都写「已执行」——重复执行既难查也难回滚。
    `UPDATE ... WHERE status='待确认'` 的 rowcount 是唯一的裁决：只有一个请求能拿到 1。
    """
    cur = conn.execute(
        "UPDATE proposals SET status='执行中', decided_by=?, decided_at=? "
        "WHERE id=? AND status='待确认'",
        (operator, now(), pid))
    conn.commit()
    return (cur.rowcount or 0) == 1


def release_proposal(conn: sqlite3.Connection, pid: int) -> None:
    """执行失败/提前返回时把「执行中」放回「待确认」，避免提案卡死。"""
    conn.execute(
        "UPDATE proposals SET status='待确认', decided_by=NULL, decided_at=NULL "
        "WHERE id=? AND status='执行中'", (pid,))
    conn.commit()


def release_stale_proposals(conn: sqlite3.Connection, stale_minutes: int = 60) -> int:
    """启动时释放在「执行中」卡住超过阈值的提案（进程崩溃/被杀留下的）。

    正常路径由 `actions.apply_proposal` 的 finally 放回；但进程直接退出时
    finally 不会跑，提案会永久停在「执行中」，HR 再也无法处理。
    """
    cutoff = (datetime.now() - timedelta(minutes=max(1, int(stale_minutes)))
              ).strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        "UPDATE proposals SET status='待确认', decided_by=NULL, decided_at=NULL "
        "WHERE status='执行中' AND COALESCE(decided_at, '') <= ?", (cutoff,))
    conn.commit()
    return cur.rowcount or 0


# ============================================================
# 收信台账
# ============================================================

def record_email(conn: sqlite3.Connection, rec: dict) -> int:
    mid = rec.get("message_id")
    # 先 INSERT OR IGNORE，再统一 SELECT：两个并发收取可能同时看到“没有”，
    # 旧写法会让后到者抛 UNIQUE 冲突并中断这封邮件。
    if mid:
        conn.execute(
            """INSERT OR IGNORE INTO email_messages
               (message_id, uid, mailbox, uidvalidity, from_addr, subject, body_text, body_html,
                received_at, has_attachment, attachment_count, processed, added, skipped,
                failed, error, fetched_at, processed_at, attachment_skipped_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (mid, rec.get("uid"), rec.get("mailbox"), rec.get("uidvalidity"),
             rec.get("from_addr"),
             rec.get("subject"), rec.get("body_text") or "", rec.get("body_html") or "",
             rec.get("received_at"),
             1 if rec.get("has_attachment") else 0, rec.get("attachment_count", 0),
             1 if rec.get("processed") else 0, rec.get("added", 0), rec.get("skipped", 0),
             rec.get("failed", 0), rec.get("error"), rec.get("fetched_at", now()),
             rec.get("processed_at"), rec.get("attachment_skipped_json")),
        )
        row = conn.execute("SELECT id FROM email_messages WHERE message_id = ?",
                           (mid,)).fetchone()
        if row:
            # 老库里的邮件可能只有主题/发件人；拿到正文时补上（不覆盖已有正文）。
            if rec.get("body_text") or rec.get("body_html"):
                conn.execute(
                    "UPDATE email_messages SET body_text = COALESCE(NULLIF(body_text,''), ?),"
                    " body_html = COALESCE(NULLIF(body_html,''), ?) WHERE id = ?",
                    (rec.get("body_text") or "", rec.get("body_html") or "", row["id"]))
            # 重收/占位行升级：附件数与清单以**本次实际结果**为准；
            # JSON 为空时写入 NULL（不保留上一次的旧清单）。
            conn.execute(
                "UPDATE email_messages SET has_attachment = ?, attachment_count = ?, "
                "attachment_skipped_json = ?, "
                "uidvalidity = COALESCE(NULLIF(?, ''), uidvalidity) WHERE id = ?",
                (1 if rec.get("has_attachment") else 0,
                 rec.get("attachment_count", 0),
                 rec.get("attachment_skipped_json"),
                 str(rec.get("uidvalidity") or ""), row["id"]))
            conn.commit()
            return int(row["id"])
    cur = conn.execute(
        """INSERT INTO email_messages
           (message_id, uid, mailbox, uidvalidity, from_addr, subject, body_text, body_html,
            received_at, has_attachment, attachment_count, processed, added, skipped,
            failed, error, fetched_at, processed_at, attachment_skipped_json)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (mid, rec.get("uid"), rec.get("mailbox"), rec.get("uidvalidity"),
         rec.get("from_addr"),
         rec.get("subject"), rec.get("body_text") or "", rec.get("body_html") or "",
         rec.get("received_at"),
         1 if rec.get("has_attachment") else 0, rec.get("attachment_count", 0),
         1 if rec.get("processed") else 0, rec.get("added", 0), rec.get("skipped", 0),
         rec.get("failed", 0), rec.get("error"), rec.get("fetched_at", now()),
         rec.get("processed_at"), rec.get("attachment_skipped_json")),
    )
    conn.commit()
    return cur.lastrowid


def update_email(conn: sqlite3.Connection, message_id: str, **fields) -> None:
    if not fields:
        return
    _assert_valid_columns(conn, "email_messages", fields)
    sets = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE email_messages SET {sets} WHERE message_id = ?", (*fields.values(), message_id))
    conn.commit()


def bump_email_retry(conn: sqlite3.Connection, message_id: str, error: str = "") -> int:
    """记录一次入库失败，返回累计失败次数；同一封不会无限重试。"""
    if not message_id:
        return 0
    conn.execute(
        "UPDATE email_messages SET retry_count=COALESCE(retry_count,0)+1, "
        "error=COALESCE(?, error) WHERE message_id=?", (error or "", message_id))
    conn.commit()
    row = conn.execute("SELECT retry_count FROM email_messages WHERE message_id=?",
                       (message_id,)).fetchone()
    return int(row["retry_count"] or 0) if row else 0


def get_email_retry(conn: sqlite3.Connection, message_id: str) -> int:
    row = conn.execute("SELECT retry_count FROM email_messages WHERE message_id=?",
                       (message_id,)).fetchone()
    return int(row["retry_count"] or 0) if row else 0


def mark_email_dead(conn: sqlite3.Connection, message_id: str, error: str = "") -> bool:
    """把一封反复失败的邮件转入死信：保留台账、游标可以越过，之后可手动重试。"""
    if not message_id:
        return False
    cur = conn.execute(
        "UPDATE email_messages SET dead_letter=1, dead_at=?, processed=0, "
        "error=COALESCE(?, error) WHERE message_id=?",
        (now(), error or "", message_id))
    conn.commit()
    return bool(cur.rowcount)


def revive_email(conn: sqlite3.Connection, message_id: str) -> bool:
    """把死信重新放回待处理：清空失败计数，下一次收取重试。"""
    cur = conn.execute(
        "UPDATE email_messages SET dead_letter=0, dead_at=NULL, retry_count=0, "
        "processed=0, error=NULL WHERE message_id=?", (message_id,))
    conn.commit()
    return bool(cur.rowcount)


def list_dead_letters(conn: sqlite3.Connection, limit: int = 100) -> list[dict]:
    return [_decode(dict(r)) for r in conn.execute(
        "SELECT id,message_id,uid,mailbox,uidvalidity,from_addr,subject,received_at,"
        "attachment_count,retry_count,error,dead_at FROM email_messages "
        "WHERE dead_letter=1 ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()]


def dead_letter_retry_uids(conn: sqlite3.Connection, mailbox: str,
                           limit: int = 5, max_retry: int = 10,
                           uidvalidity: str = "") -> list[str]:
    """下次收取时值得自动重试的死信 UID（最老的先来，单批限量）。

    只取带 UID 的：没有 UID 的死信（eml/手工导入）走不了 IMAP 定点重抓。
    `retry_count` 超过上限的不再自动试，避免一封永久坏的邮件每批都拖时间；
    HR 仍可在死信页面手动重试。

    当前邮箱 UIDVALIDITY 已知时，只取同一命名空间的死信；否则邮箱重建后
    旧 UID 会被当成新命名空间里的浮标抓取，串到别的邮件或跳过新邮件。
    """
    sql = ("SELECT uid FROM email_messages WHERE dead_letter=1 AND mailbox=? "
           "AND COALESCE(uid,'')<>'' AND COALESCE(retry_count,0)<=? ")
    args: list = [str(mailbox or "INBOX"), int(max_retry)]
    if uidvalidity:
        sql += "AND COALESCE(uidvalidity,'')=? "
        args.append(str(uidvalidity))
    sql += "ORDER BY COALESCE(dead_at,''), id LIMIT ?"
    args.append(max(0, int(limit)))
    rows = conn.execute(sql, args).fetchall()
    return [str(r["uid"]) for r in rows]


def clear_dead_by_uid(conn: sqlite3.Connection, mailbox: str, uid: str) -> int:
    """按 UID 清掉同一封邮件的死信占位行。

    FETCH 失败时可能先写入 `imap:folder:uv:uid` 占位行，之后 FETCH 成功拿到的
    message_id 是真实 Message-ID；如果只按本次 mid 清死信，占位行会永远 dead=1，
    每批都被重新抓取。
    """
    if not uid:
        return 0
    cur = conn.execute(
        "UPDATE email_messages SET dead_letter=0, dead_at=NULL, retry_count=0 "
        "WHERE mailbox=? AND uid=?", (str(mailbox or "INBOX"), str(uid)))
    conn.commit()
    return int(cur.rowcount or 0)


def list_emails(conn: sqlite3.Connection, limit: int = 100) -> list[dict]:
    return [_decode(dict(r)) for r in conn.execute(
        "SELECT * FROM email_messages ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()]


def email_cursor(conn: sqlite3.Connection, mailbox: str) -> str | None:
    return get_setting(conn, f"imap_cursor:{mailbox}")


def set_email_cursor(conn: sqlite3.Connection, mailbox: str, cursor: str) -> None:
    set_setting(conn, f"imap_cursor:{mailbox}", cursor)


# ============================================================
# 智能体运行记录
# ============================================================

def ensure_conversation(conn: sqlite3.Connection, cid: str, operator: str,
                        question: str = "", ts: str | None = None) -> None:
    """确保会话行存在，并刷新活跃时间；标题只在第一次写入时落定。

    `INSERT OR IGNORE` + `WHERE operator=?` 同时挡住两种情况：
      · 同一会话第二次提问（只更新 updated_at，不覆盖用户改过的标题）；
      · 另一个账号拿同一个 id 发消息（不会改到别人的会话行）。
    不在这里 commit：调用方 `log_agent_run` 会连同运行记录一起提交。
    """
    cid = str(cid or "").strip()[:64]
    if not cid:
        return
    operator = str(operator or "HR").strip()[:64] or "HR"
    stamp = ts or now()
    title = re.sub(r"\s+", " ", str(question or "")).strip()[:48] or "新对话"
    conn.execute(
        """INSERT OR IGNORE INTO agent_conversations
           (id, operator, title, created_at, updated_at)
           VALUES (?,?,?,?,?)""",
        (cid, operator, title, stamp, stamp))
    conn.execute(
        """UPDATE agent_conversations
           SET updated_at = ?,
               title = CASE WHEN COALESCE(title, '') = '' THEN ? ELSE title END
           WHERE id = ? AND operator = ?""",
        (stamp, title, cid, operator))


#: 会话记忆保留多少轮。太多会重新把上下文撑爆；12 轮足够覆盖"上次说到哪"。
MEMORY_KEEP = 12


def _memory_load(conn: sqlite3.Connection, cid: str, operator: str) -> list[dict]:
    cid = str(cid or "").strip()[:64]
    if not cid:
        return []
    try:
        row = conn.execute(
            "SELECT memory_json FROM agent_conversations WHERE id=? AND operator=?",
            (cid, str(operator or "HR"))).fetchone()
        if not row:
            return []
        items = json.loads((row["memory_json"] if isinstance(row, sqlite3.Row)
                            else row[0]) or "[]")
    except (ValueError, sqlite3.Error):
        return []
    return [x for x in items if isinstance(x, dict)]


def _append_conversation_memory(conn: sqlite3.Connection, cid: str, operator: str,
                                question: str, answer: str,
                                tool_calls: list | None, ts: str | None = None) -> None:
    """把本轮问答压成一条要点，留在会话行上。

    为什么不用模型总结：这一步每轮都跑，模型总结既慢又花钱；而"用户问过什么、
    当时结论是什么、用了哪些工具"本身就是最有效的记忆。需要语义提炼时，
    以后可以在这个结构上再加一层异步摘要，不必改存储。
    """
    cid = str(cid or "").strip()[:64]
    if not cid:
        return
    items = _memory_load(conn, cid, operator)
    tools: list[str] = []
    for tc in (tool_calls or []):
        if isinstance(tc, dict) and tc.get("tool") and tc["tool"] not in tools:
            tools.append(str(tc["tool"]))
    q = re.sub(r"\s+", " ", str(question or "")).strip()[:240]
    if not q:
        return
    a = re.sub(r"\s+", " ", str(answer or "")).strip()[:360]
    # 反幻觉：没有调用任何工具的回答可能是模型凭印象编的（实测编造过候选人
    # 院校/专业）。这类结论不存入会话记忆，避免后续轮次把它当成事实回灌。
    if not tools:
        a = ""
    items.append({"q": q, "a": a, "tools": tools[:8],
                  "grounded": bool(tools), "ts": ts or now()})
    items = items[-MEMORY_KEEP:]
    try:
        conn.execute(
            "UPDATE agent_conversations SET memory_json=? WHERE id=? AND operator=?",
            (json.dumps(items, ensure_ascii=False), cid, str(operator or "HR")))
    except sqlite3.Error:
        pass


def conversation_memory(conn: sqlite3.Connection, cid: str, operator: str,
                        skip_recent: int = 4, limit: int = 6) -> str:
    """取"最近 N 轮之前"的会话要点，给模型补上被历史窗口截掉的上下文。

    `skip_recent` 与 UI 传上来的最近消息重叠，跳过它们避免重复。
    """
    items = _memory_load(conn, cid, operator)
    if len(items) <= skip_recent:
        return ""
    older = items[:-skip_recent] if skip_recent > 0 else items
    older = older[-limit:]
    lines: list[str] = []
    for it in older:
        q = str(it.get("q") or "").strip()
        a = str(it.get("a") or "").strip()
        tools = [str(x) for x in (it.get("tools") or []) if x]
        if not q:
            continue
        line = f"- 用户问「{q}」"
        # 只有调用过工具的回答才作为「结论」注入；旧数据里无工具的编造结论直接丢弃。
        if a and tools:
            line += f" → 结论「{a}」"
        if tools:
            line += f"（工具：{'、'.join(tools)}）"
        else:
            line += "（本轮未调用工具，无已核实结论）"
        lines.append(line)
    return "\n".join(lines)


def begin_agent_run(conn: sqlite3.Connection, session_id: str, operator: str,
                    question: str) -> int:
    """提问时就落库：先建会话行 + 一条 running 运行记录，返回记录 id。

    为什么必须提前写：会话列表与历史都从 `agent_runs` 组装。若等整轮跑完
    才写，用户在生成过程中刷新页面（SSE 断开）时，这条对话在库里根本不存在，
    界面上就会“未完成的对话突然没了”。提前写之后，刷新/断线至少能看到问题，
    收尾时再用 `log_agent_run(run_id=...)` 回填答案。
    """
    session_id = str(session_id or "").strip()[:64]
    operator = str(operator or "HR").strip()[:64] or "HR"
    stamp = now()
    ensure_conversation(conn, session_id, operator, question, stamp)
    cur = conn.execute(
        """INSERT INTO agent_runs
           (session_id, question, answer, thinking, context_json, model,
            tool_calls, rounds, tokens_in, tokens_out, cache_hit_tokens,
            cache_reported, tool_tokens, tool_ratio, tool_calls_count,
            tool_errors, tool_error_rate, context_budget, context_trimmed,
            alert_level, alerts_json, metrics_json,
            latency_ms, status, mode, operator, ts)
           VALUES (?,?,'','','',NULL,'[]',0,0,0,0,0,0,0,0,0,0,0,0,'','[]','{}',0,'running','',?,?)""",
        (session_id, question, operator, stamp))
    conn.commit()
    return int(cur.lastrowid)


def abort_agent_run(conn: sqlite3.Connection, run_id: int | None,
                    message: str = "") -> None:
    """生成过程抛异常时把 running 记录收尾，避免它永远停在“生成中”。"""
    if not run_id:
        return
    note = f"（生成失败：{message}）" if message else "（生成失败）"
    conn.execute(
        "UPDATE agent_runs SET status='error', answer=?, ts=? "
        "WHERE id=? AND status='running'", (note, now(), int(run_id)))
    conn.commit()


def mark_interrupted_agent_runs(conn: sqlite3.Connection) -> int:
    """启动时把上次进程遗留的 running 记录标成中断（单实例，不可能还在跑）。"""
    cur = conn.execute(
        "UPDATE agent_runs SET status='interrupted', "
        "answer=CASE WHEN COALESCE(answer,'')='' "
        "THEN '（上次生成被中断，未完成）' ELSE answer END "
        "WHERE status='running'")
    conn.commit()
    return int(cur.rowcount or 0)


def get_user_memory(conn: sqlite3.Connection, operator: str) -> list[str]:
    """跨会话的显式长期偏好（HR/助手主动“记住”的事项）。"""
    try:
        raw = get_setting(conn, f"user_memory:{str(operator or 'HR')[:64]}", None)
        items = json.loads(raw) if isinstance(raw, str) and raw else (raw or [])
    except (ValueError, TypeError):
        items = []
    return [str(x).strip() for x in (items or []) if str(x).strip()][-20:]


def set_user_memory(conn: sqlite3.Connection, operator: str, items: list[str]) -> None:
    clean = [str(x).strip() for x in (items or []) if str(x).strip()][-20:]
    set_setting(conn, f"user_memory:{str(operator or 'HR')[:64]}",
                json.dumps(clean, ensure_ascii=False))


def get_effective_preferences(conn: sqlite3.Connection, operator: str = "HR",
                              job_title: str = "", limit: int = 6) -> list[str]:
    """取出对当前场景生效的偏好记忆：岗位级匹配项优先，其次全局偏好。"""
    raw = get_user_memory(conn, operator or "HR")
    if not raw and (operator or "HR") != "HR":
        raw = get_user_memory(conn, "HR")
    jt = str(job_title or "").strip().lower()
    scoped: list[str] = []
    global_prefs: list[str] = []
    for item in raw:
        s = str(item or "").strip()
        if not s:
            continue
        m = re.match(r"^[\[【]岗位[:：]\s*([^\]】]+)[\]】]\s*(.*)$", s)
        if m:
            target_job = m.group(1).strip().lower()
            content = m.group(2).strip() or s
            if jt and target_job and (target_job in jt or jt in target_job):
                scoped.append(f"[{m.group(1).strip()}] {content}")
        else:
            global_prefs.append(s)
    merged: list[str] = []
    for x in scoped + global_prefs:
        if x not in merged:
            merged.append(x)
            if len(merged) >= max(1, int(limit)):
                break
    return merged


def log_agent_run(conn: sqlite3.Connection, rec: dict) -> int:
    _stamp = now()
    _q = rec.get("question") or ""
    _a = rec.get("answer") or ""
    _th = rec.get("thinking") or ""
    _ctx_json = json.dumps(rec.get("context") or {}, ensure_ascii=False)
    _tools_json = json.dumps(rec.get("tool_calls", []), ensure_ascii=False)
    _alerts_json = json.dumps(rec.get("alerts") or [], ensure_ascii=False)
    _metrics_json = json.dumps(rec.get("metrics") or {}, ensure_ascii=False)
    if rec.get("session_id"):
        ensure_conversation(conn, rec["session_id"], rec.get("operator", "HR"),
                            _q, _stamp)
    _append_conversation_memory(
        conn, rec.get("session_id"), rec.get("operator", "HR"),
        _q, _a, rec.get("tool_calls") or [], _stamp)
    _values = (rec.get("session_id"), _q, _a, _th,
               _ctx_json, rec.get("model"),
               _tools_json, rec.get("rounds", 0),
               rec.get("tokens_in", 0), rec.get("tokens_out", 0),
               rec.get("cache_hit_tokens", 0), rec.get("cache_reported", 0),
               rec.get("tool_tokens", 0), rec.get("tool_ratio", 0),
               rec.get("tool_calls_count", 0), rec.get("tool_errors", 0),
               rec.get("tool_error_rate", 0), rec.get("context_budget", 0),
               rec.get("context_trimmed", 0), rec.get("alert_level", ""),
               _alerts_json, _metrics_json,
               rec.get("latency_ms", 0),
               rec.get("status", "ok"), rec.get("mode"),
               rec.get("operator", "HR"), _stamp)
    _run_id = rec.get("run_id")
    if _run_id:
        conn.execute(
            """UPDATE agent_runs SET
                 session_id=?, question=?, answer=?, thinking=?,
                 context_json=?, model=?, tool_calls=?, rounds=?,
                 tokens_in=?, tokens_out=?, cache_hit_tokens=?, cache_reported=?,
                 tool_tokens=?, tool_ratio=?, tool_calls_count=?, tool_errors=?,
                 tool_error_rate=?, context_budget=?, context_trimmed=?,
                 alert_level=?, alerts_json=?, metrics_json=?,
                 latency_ms=?, status=?, mode=?, operator=?, ts=?
               WHERE id=?""",
            (*_values, int(_run_id)))
        conn.commit()
        return int(_run_id)
    cur = conn.execute(
        """INSERT INTO agent_runs
           (session_id, question, answer, thinking, context_json, model,
            tool_calls, rounds, tokens_in, tokens_out, cache_hit_tokens,
            cache_reported, tool_tokens, tool_ratio, tool_calls_count,
            tool_errors, tool_error_rate, context_budget, context_trimmed,
            alert_level, alerts_json, metrics_json,
            latency_ms, status, mode, operator, ts)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        _values,
    )
    conn.commit()
    return cur.lastrowid


def list_agent_runs(conn: sqlite3.Connection, limit: int = 50,
                    operator: str | None = None) -> list[dict]:
    sql = "SELECT * FROM agent_runs"
    args: list = []
    if operator:
        sql += " WHERE operator = ?"
        args.append(operator)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(int(limit))
    out = []
    for row in conn.execute(sql, args).fetchall():
        rec = _decode(dict(row))
        # 给 API/界面一个稳定别名；数据库列名保留 *_json，避免和旧列冲突。
        rec["alerts"] = rec.get("alerts_json") or []
        rec["metrics"] = rec.get("metrics_json") or {}
        out.append(rec)
    return out


# ============================================================
# 对话历史（v1.6）
# ============================================================
# 背景：前端 CHAT 只是一个内存数组，刷新页面就没了，看起来像"历史被删了"。
# 实际上每次问答**早就落库在 agent_runs 里**（question/answer/工具链/成本）——
# 丢的是"没去读"，不是"没存"。所以这里只补读取口径，**不另建一份会话存储**：
# 同一内容存两处，迟早会对不上。

CHAT_CLEARED_KEY = "chat_cleared_at"
# 清空点以**运行序号**为准，时间戳只作展示与审计。原因见 `_chat_since`。
CHAT_CLEARED_ID_KEY = "chat_cleared_run_id"
# 清空后的保留期截止时间（v1.6）。**与归档彻底删除共用 `PURGE_AFTER_DAYS`**：
# 本产品里"缓冲期"只应该有一个数字，两处各写一个迟早会不一致。
CHAT_PURGE_AFTER_KEY = "chat_purge_after"


def _parse_ts(value) -> datetime | None:
    try:
        return datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def _chat_since(conn: sqlite3.Connection) -> tuple[str, list]:
    """构造"清空点之后"的 WHERE 片段，供历史读取与清空计数共用。

    **为什么以序号为准而不是时间戳**：`now()` 只精确到秒，而"点清空 → 同一秒内
    再问一句"是很自然的操作（规则路由下几乎必然同秒）。此时新记录的 `ts` 等于
    清空点，`ts > since` 判定为"在清空点之前"，于是刚问的那句话在历史里看不见——
    自检「S续」正是这样抓到了它。`agent_runs.id` 是自增的、严格单调，
    不存在同秒歧义。老库只有时间戳时退回按时间戳过滤，不至于读不出历史。
    """
    st = chat_clear_state(conn)
    if st["cleared_through_run"]:
        return " WHERE id > ?", [st["cleared_through_run"]]
    if st["cleared_at"]:
        return " WHERE ts > ?", [st["cleared_at"]]
    return "", []


def chat_clear_state(conn: sqlite3.Connection) -> dict:
    """当前清空状态：清空点、清空时间、到期时间、还剩几天、能否恢复。

    **清空 = 软清空**（v1.6，用户口径：「删除三十天之后自动清理，30 天之内可以恢复」）：
    点「清空」只是把清空点推进到当前最大运行号，那批对话在界面上消失、但记录还在，
    保留 `PURGE_AFTER_DAYS` 天内可随时**恢复**；到期后由系统自动清理底层记录。

    `restorable` 只取决于"清空点还在不在"，不再卡到期时间：到期清理由后台任务执行
    （启动一次 + 每 24 小时一次），因此到期与真正清理之间最多有 24 小时窗口。
    **这段窗口里允许恢复是有意为之**——系统还没删掉的，人能捞回来；
    一旦清理执行就不可恢复。宁可让人多救一次，也不抢在人前面做不可逆决定。
    界面上如实显示"将于 X 自动清理"，不假装没有这条线。

    老库只有 `chat_cleared_at` 没有 `chat_purge_after` 时由清空时间现算；
    连清空时间都读不出来（脏数据）就**不设到期时间**——宁可永不自动删，
    也不能因为解析失败就把一批记录清掉。
    """
    rid_raw = get_setting(conn, CHAT_CLEARED_ID_KEY)
    try:
        rid = int(rid_raw or 0)
    except (TypeError, ValueError):
        rid = 0
    ts = str(get_setting(conn, CHAT_CLEARED_KEY) or "")
    due = str(get_setting(conn, CHAT_PURGE_AFTER_KEY) or "")
    if rid and not due:
        base = _parse_ts(ts)
        if base:
            due = (base + timedelta(days=PURGE_AFTER_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    left = None
    if due:
        d = _parse_ts(due)
        if d:
            # 向上取整，与归档的 `days - (now - ts).days` 同一口径：**刚清空显示"还剩 30 天"**。
            # 向下取整会在清空后立刻显示 29 天（30 天整减去毫秒级执行耗时），
            # 读起来像"系统偷偷少给了一天"；向上取整后两个功能的倒计时数字对得上。
            secs = (d - datetime.now()).total_seconds()
            left = max(0, -(-int(secs) // 86400))
    return {"cleared_through_run": rid, "cleared_at": ts, "purge_after": due,
            "retention_days": PURGE_AFTER_DAYS, "days_left": left,
            "restorable": bool(rid)}


#: 提案工具名 → HR 看得懂的中文（v1.25）。
#: 放在 db 层是因为**两个地方都要用**：实时对话（loop）与历史回放（chat_history）。
#: 分成两份迟早会分叉——本项目已经吃过"两处定义不一致"的亏（权限名 archive、
#: 写工具清单 5 vs 14）。一份定义，两处引用。
TOOL_LABEL = {
    # 读类工具（v4.0.17：右侧调用轨迹要显示中文名，不能只露函数标识符）
    "pool_stats": "人才库统计", "search_candidates": "检索候选人",
    "get_candidate": "读取档案", "get_candidates": "批量读取档案",
    "list_jobs": "岗位列表", "job_detail": "岗位详情", "recruit_overview": "招聘进度总览",
    "pipeline_overview": "招聘管道", "search_by_skills": "技能检索",
    "semantic_search": "语义检索", "similar_candidates": "相似人才",
    "mailbox_status": "邮箱状态", "list_audit": "审计记录",
    "list_proposals": "提案列表",
    "ingest_resumes": "导入 / 收取简历", "import_diagnostics": "导入诊断",
    "list_source_files": "待导入文件", "list_import_history": "导入记录",
    "daily_brief": "今日待办", "assistant_capabilities": "能力清单",
    "recruit_progress": "招聘进度", "recruit_gaps": "招聘缺口",
    "recruit_roster": "面试名单",
    "set_stage": "推进阶段", "set_tier": "调整档位", "add_tag": "添加标签",
    "add_note": "添加备注", "merge_candidates": "合并档案",
    "split_candidate": "撤销合并", "assign_job": "归岗 / 改岗位",
    "unassign_job": "取消归岗",
    "suggest_job": "建议岗位", "mark_review": "标记已复核",
    "set_archive": "归档 / 取消归档", "archive_batch": "批量归档",
    "archive_by_year": "按年归档", "create_job": "新建岗位",
    "update_job_jd": "修改岗位 JD", "regrade_job": "重算岗位档位",
    "update_candidate_fields": "更正候选人字段",
    "reanalyze_candidate": "完整重新分析", "reanalyze_batch": "批量重新分析",
    "route_pending": "待归岗批处理",
    "bulk_initial_pass": "批量初筛通过", "bulk_assign_job": "批量归岗",
    "set_sign_status": "登记签约情况", "export_roster": "导出名单",
    "export_interview_schedule": "导出面试日程",
    "export_resume_bundle": "打包简历附件",
    "export_interview_ics": "导出面试日历",
    "update_interview_dict": "维护面试字典",
    "save_mail_config": "修改发信配置", "save_mailbox_config": "修改收信配置",
    "save_model_config": "修改模型配置",
    "save_settings": "修改系统设置",
    "remove_source_files": "移入回收站", "restore_source_files": "从回收站恢复",
    "rebuild_brief": "重算今日待办", "clear_chat_history": "清空对话历史",
    "manage_conversation": "管理会话",
    "manage_dead_letter": "处理发信死信",
    "save_embedding_config": "修改向量配置",
    "rebuild_search_index": "重建语义索引",
    "manage_school_subject": "维护院校学科判断",
    "draft_email": "起草邮件", "preview_mail": "预览邮件模板",
    "list_mail_templates": "查看邮件模板", "get_mail_template": "查看模板正文",
}


def proposal_changes(conn: sqlite3.Connection, proposal: dict) -> list[dict]:
    """把提案 args 拆成「字段 / 改前 / 改后」，供卡片直接展示。

    ⚠️ **改前值要现查库**，不能用工具当时读到的值缓存进 args ——
    提案可能隔几分钟、甚至跨天才被 HR 点确认，期间别人（或巡检）可能已经改过。
    展示一个过期值会让 HR 以为"现在是这样"，比不显示更危险。
    查不到就留空（前端显示「（空）」），绝不猜。
    """
    a = proposal.get("args")
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except Exception:
            a = None
    if not isinstance(a, dict):
        return []
    # 敏感值落库前被加密（create_proposal → _seal_sensitive_args），展示前先解密，
    # 否则「改后」栏会把 enc:... 密文显示出来。解密失败（密钥已变）时退回掩码。
    try:
        a = open_sensitive_args(a)
    except Exception:
        a = {k: ("（已设置）" if str(k).lower() in _SENSITIVE_ARG_KEYS else v)
             for k, v in a.items()}
    out: list[dict] = []

    def _q(sql, params):
        try:
            return conn.execute(sql, params).fetchone()
        except Exception:
            return None

    tool = proposal.get("tool")
    if tool == "update_candidate_fields":
        fields = a.get("fields") or {}
        label = {"name": "姓名", "edu_level": "学历", "school": "学校",
                 "major": "专业", "phone_enc": "电话", "email_enc": "邮箱"}
        cid = a.get("candidate_id")
        cur = {}
        if cid is not None:
            row = _q("SELECT name, edu_level, school, major, phone_enc, email_enc "
                     "FROM candidates WHERE id=?", (cid,))
            if row:
                try:
                    from .crypto import decrypt
                    cur = {"name": row["name"] or "", "edu_level": row["edu_level"] or "",
                           "school": row["school"] or "", "major": row["major"] or "",
                           "phone_enc": decrypt(row["phone_enc"]) or "",
                           "email_enc": decrypt(row["email_enc"]) or ""}
                except Exception:
                    cur = {}
        for k, v in fields.items():
            if k in label:
                out.append({"field": k, "label": label[k],
                            "before": cur.get(k, ""), "after": v or ""})

    elif tool == "set_stage":
        aid, stage = a.get("application_id"), a.get("stage")
        row = _q("SELECT stage FROM applications WHERE id=?", (aid,)) if aid else None
        out.append({"field": "stage", "label": "阶段",
                    "before": (row["stage"] if row else ""), "after": stage or ""})

    elif tool == "set_tier":
        aid, tier = a.get("application_id"), a.get("tier")
        row = _q("SELECT COALESCE(tier_final, tier_suggested, '') AS t "
                 "FROM applications WHERE id=?", (aid,)) if aid else None
        out.append({"field": "tier", "label": "档位",
                    "before": (row["t"] if row else ""), "after": tier or ""})

    elif tool in ("set_archive", "archive_batch", "archive_by_year"):
        out.append({"field": "archived", "label": "归档",
                    "before": ("在池" if a.get("archived") else "已归档"),
                    "after": ("已归档" if a.get("archived") else "在池")})
    return out


def proposal_live_summary(conn: sqlite3.Connection, proposal: dict,
                          args: dict | None = None) -> str:
    """待确认的 set_stage 提案摘要随当前阶段实时刷新。

    旧提案是在「新投递」时生成的，后来 HR 把阶段手工改成「初筛通过」，
    存储的 summary 仍写着“从「新投递」推进到「待面试」”，而卡片 changes
    已经显示当前「初筛通过 → 待面试」——两行自相矛盾。摘要不是业务数据，
    展示前把阶段词同步为当前阶段即可。
    """
    s = str(proposal.get("summary") or "")
    if proposal.get("tool") != "set_stage" or not s:
        return s
    if (proposal.get("status") or "待确认") != "待确认":
        return s
    a = args if args is not None else proposal.get("args")
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except Exception:
            a = None
    if not isinstance(a, dict):
        return s
    aid = a.get("application_id")
    try:
        aid = int(aid) if aid is not None else None
    except (TypeError, ValueError):
        aid = None
    if not aid:
        return s
    try:
        row = conn.execute("SELECT stage FROM applications WHERE id = ?",
                           (aid,)).fetchone()
    except Exception:                                        # noqa: BLE001
        return s
    if not row:
        return s
    cur = str(row["stage"] or "").strip()
    if not cur:
        return s
    out = re.sub(r"从「[^」]*」推进到", f"从「{cur}」推进到", s, count=1)
    if out == s:
        out = re.sub(r"从「[^」]*」改为", f"从「{cur}」改为", s, count=1)
    return out


def card_for_proposal(conn: sqlite3.Connection, pid: int) -> dict | None:
    """按提案 id 组装卡片。历史回放用 —— 让"我做过的操作"能重现在对话里。"""
    p = get_proposal(conn, pid)
    if not p:
        return None
    cid = None
    a = p.get("args")
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except Exception:
            a = None
    if isinstance(a, dict):
        def _as_int(v):
            try:
                return int(v) if v is not None else None
            except (TypeError, ValueError):
                return None
        cid = _as_int(a.get("candidate_id"))
        if cid is None:
            aid = _as_int(a.get("application_id"))
            if aid is not None:
                row = conn.execute(
                    "SELECT candidate_id FROM applications WHERE id=?", (aid,)).fetchone()
                if row:
                    cid = _as_int(row["candidate_id"])
    cname = None
    if cid:
        try:
            _cn = conn.execute("SELECT name FROM candidates WHERE id=?", (cid,)).fetchone()
            if _cn:
                cname = _cn["name"]
        except Exception:                                  # noqa: BLE001
            cname = None
    return {"proposal_id": p["id"], "tool": p["tool"],
            "tool_label": TOOL_LABEL.get(p["tool"], p["tool"]),
            "summary": proposal_live_summary(conn, p, a if isinstance(a, dict) else {}),
            "risk": p["risk"],
            "status": p["status"],            # 待确认 / 已执行 / 已拒绝
            "candidate_id": cid,
            "candidate_name": cname,
            "changes": proposal_changes(conn, p)}


def _draft_with_sent(conn: sqlite3.Connection, draft: dict) -> dict:
    """给历史里的草稿卡补一个 `sent` 标记。

    ⚠️ 为什么必须补：草稿卡上有个「确认并发送」按钮，一点就**真的寄出**。
    重建历史时若无条件还原这个按钮，HR 切一次页面再点，
    就会**给候选人重复发一封一模一样的邮件** —— 这比"卡片消失"严重得多。
    判据取审计表：发信成功会写 `entity='mail'` + `action='send'`，
    `after` 里含收件人与主题。用 instr() 做子串匹配（不用 LIKE：
    主题里可能带 % 或 _，会被当通配符）。
    """
    out = dict(draft or {})
    to_addr = (out.get("to") or "").strip()
    subj = (out.get("subject") or "").strip()
    if not to_addr:
        out["sent"] = False
        return out
    try:
        row = conn.execute(
            "SELECT 1 FROM audit_log WHERE entity='mail' AND action='send' "
            "AND instr(COALESCE(after,''), ?) > 0 "
            "AND instr(COALESCE(after,''), '成功') > 0 LIMIT 1",
            (to_addr,)).fetchone()
        out["sent"] = bool(row)
    except Exception:
        out["sent"] = False
    # 主题相同才更可信；但主题可能被改过。这里只在"收件人命中"时保守判为
    # **可能已发**，前端据此只改文案（不再给发送按钮），不影响其他判断。
    out["sent_subject_hint"] = subj
    return out


def chat_history(conn: sqlite3.Connection, limit: int = 300,
                 conversation_id: str | None = None,
                 operator: str | None = None) -> dict:
    """把 `agent_runs` 组装成前端可直接渲染的对话流（按时间正序）。

    - 传 `conversation_id`：只读这一条会话，并强制 `operator` 归属；
      用于新的“Claude 式”会话列表。
    - 不传：保持旧口径（全局、按清空点过滤），兼容旧调用方。

    运行失败的记录（没有 answer）仍保留用户那一条——"我问过什么"是事实，
    不该因为回答失败就从历史里消失。
    """
    st = chat_clear_state(conn)
    if conversation_id:
        # 编辑/重发会把旧分支软隐藏（hidden_at），历史只显示当前分支。
        where = " WHERE session_id = ? AND COALESCE(hidden_at, '') = ''"
        base_args: list = [str(conversation_id)[:64]]
        if operator:
            where += " AND operator = ?"
            base_args.append(operator)
    else:
        where, base_args = _chat_since(conn)
        where = (where + " AND " if where else " WHERE ") + "COALESCE(hidden_at, '') = ''"
        if operator:
            where = (where + " AND " if where else " WHERE ") + "operator = ?"
            base_args.append(operator)

    # 取**最近** N 条，再按正序返回；直接 ORDER BY id ASC LIMIT 300
    # 在超过 300 轮的长会话里会永远只显示最早的 300 条，最近回答看不到。
    sql = ("SELECT * FROM ("
           "SELECT id, question, answer, thinking, context_json, mode, rounds, "
           "tool_calls, status, ts, tokens_in, tokens_out, latency_ms, "
           "metrics_json, alerts_json "
           "FROM agent_runs" + where + " ORDER BY id DESC LIMIT ?"
           ") ORDER BY id ASC")
    query_args = list(base_args) + [int(limit)]

    messages: list[dict] = []
    for r in conn.execute(sql, query_args).fetchall():
        d = _decode(dict(r))
        q = (d.get("question") or "").strip()
        a = (d.get("answer") or "").strip()
        if not q:
            continue
        messages.append({"role": "user", "content": q, "at": d.get("ts"),
                         "run_id": d.get("id"), "status": d.get("status")})
        if a:
            # v1.25：把本轮产生的**卡片**一并带出去（提案 + 邮件草稿）。
            tcs = d.get("tool_calls") or []
            props, drafts = [], []
            downloads = []
            for tc in tcs:
                if not isinstance(tc, dict):
                    continue
                pid = tc.get("proposal_id")
                if pid:
                    card = card_for_proposal(conn, int(pid))
                    if card:
                        props.append(card)
                if tc.get("draft"):
                    drafts.append(_draft_with_sent(conn, tc["draft"]))
                if isinstance(tc.get("download"), dict):
                    downloads.append(tc["download"])
            # 旧版本没把 download 写进 tool_calls：从答复里的导出链接补回来
            if not downloads:
                for _u in re.findall(
                        r"/api/export/(?:roster|interview-schedule|interview-ics)\?[^\s)\"'<]+",
                        a)[:5]:
                    downloads.append({"download_url": _u, "scope": "历史导出"})
            _ctx_obj = {}
            try:
                _ctx_obj = json.loads(d.get("context_json") or "{}")
            except (ValueError, TypeError):
                _ctx_obj = {}
            messages.append({"role": "assistant", "content": a, "at": d.get("ts"),
                             "run_id": d.get("id"), "mode": d.get("mode"),
                             # 思考过程随历史回放；老库该字段为空，界面自动不显示
                             "thinking": d.get("thinking") or "",
                             "context": _ctx_obj,
                             "rounds": d.get("rounds") or 0,
                             "tools": tcs,
                             "downloads": downloads,
                             "latency_ms": d.get("latency_ms"),
                             "metrics": d.get("metrics_json") or {},
                             "alerts": d.get("alerts_json") or [],
                             "proposals": props, "drafts": drafts,
                             "tokens": (d.get("tokens_in") or 0) + (d.get("tokens_out") or 0)})

    shown = conn.execute(
        "SELECT COUNT(*) AS n FROM agent_runs" + where, base_args).fetchone()["n"]
    if conversation_id:
        total = shown
        hidden = 0
    else:
        total = conn.execute("SELECT COUNT(*) AS n FROM agent_runs").fetchone()["n"]
        hidden = conn.execute("SELECT COUNT(*) AS n FROM agent_runs WHERE id <= ?",
                              (st["cleared_through_run"],)).fetchone()["n"] \
            if st["cleared_through_run"] else 0
    return {"messages": messages, "runs_shown": shown, "runs_total": total,
            "runs_cleared": hidden, "conversation_id": conversation_id, **st}


# ============================================================
# 会话列表（v4.0.17）：Claude 式“新建 / 切换 / 改名 / 删除”
# ============================================================

def agent_session_stats(conn: sqlite3.Connection, conversation_id: str,
                        operator: str | None = None) -> dict:
    """一条会话的汇总指标：**对话轮数**与**整会话缓存命中率**。

    轮数 = 该会话的问答轮数（agent_runs 行数）；缓存命中率按输入 token 加权：
    `SUM(cache_hit_tokens) / SUM(tokens_in)`。模型端点没上报缓存时返回 None，
    前端显示「—」，不要拿 0% 冒充“没有命中”。
    """
    cid = str(conversation_id or "").strip()[:64]
    if not cid:
        return {"turns": 0, "tokens_in": 0, "cache_hit_tokens": 0,
                "cache_reported": 0, "cache_rate": None, "mode": ""}
    where = " WHERE session_id = ? AND COALESCE(hidden_at, '') = ''"
    args: list = [cid]
    if operator:
        where += " AND operator = ?"
        args.append(operator)
    row = conn.execute(
        "SELECT COUNT(*) AS turns, COALESCE(SUM(tokens_in), 0) AS tokens_in, "
        "COALESCE(SUM(cache_hit_tokens), 0) AS cache_hit, "
        "COALESCE(SUM(cache_reported), 0) AS cache_reported "
        "FROM agent_runs" + where, args).fetchone()
    last = conn.execute(
        "SELECT mode FROM agent_runs" + where + " ORDER BY id DESC LIMIT 1",
        args).fetchone()
    tokens = int(row["tokens_in"] or 0)
    hit = int(row["cache_hit"] or 0)
    reported = int(row["cache_reported"] or 0)
    return {"turns": int(row["turns"] or 0), "tokens_in": tokens,
            "cache_hit_tokens": hit, "cache_reported": reported,
            "cache_rate": (round(hit / tokens, 4) if tokens and reported else None),
            "mode": (last["mode"] if last else "") or ""}


def list_conversations(conn: sqlite3.Connection, operator: str,
                       limit: int = 80) -> list[dict]:
    rows = conn.execute(
        """SELECT c.*,
                  (SELECT COUNT(*) FROM agent_runs r
                     WHERE r.session_id = c.id AND r.operator = c.operator
                       AND COALESCE(r.hidden_at, '') = '') AS message_count,
                  (SELECT r.question FROM agent_runs r
                     WHERE r.session_id = c.id AND r.operator = c.operator
                       AND COALESCE(r.hidden_at, '') = ''
                     ORDER BY r.id ASC LIMIT 1) AS first_question
           FROM agent_conversations c
           WHERE c.operator = ? AND COALESCE(c.archived_at, '') = ''
           ORDER BY c.updated_at DESC, c.id DESC LIMIT ?""",
        (str(operator or "HR"), int(limit))).fetchall()
    out: list[dict] = []
    for r in rows:
        d = _row(r)
        d["title"] = (d.get("title") or d.get("first_question") or "新对话")[:60]
        if d.get("first_question"):
            d["preview"] = str(d["first_question"])[:80]
        out.append(d)
    return out


def get_conversation(conn: sqlite3.Connection, cid: str,
                     operator: str) -> dict | None:
    return _row(conn.execute(
        """SELECT * FROM agent_conversations
           WHERE id = ? AND operator = ? AND COALESCE(archived_at, '') = ''""",
        (str(cid)[:64], str(operator or "HR"))).fetchone())


def rename_conversation(conn: sqlite3.Connection, cid: str, operator: str,
                        title: str, actor: str = "HR", role: str = "hr") -> dict | None:
    cur = get_conversation(conn, cid, operator)
    if not cur:
        return None
    title = re.sub(r"\s+", " ", str(title or "")).strip()[:60] or "新对话"
    if title == (cur.get("title") or ""):
        return cur
    conn.execute(
        "UPDATE agent_conversations SET title = ?, updated_at = ? WHERE id = ? AND operator = ?",
        (title, now(), str(cid)[:64], str(operator or "HR")))
    add_audit(conn, "chat_conversation", str(cid)[:64], "rename",
              cur.get("title") or "", title, actor, role)
    return get_conversation(conn, cid, operator)


def truncate_conversation(conn: sqlite3.Connection, cid: str, operator: str,
                          before_run_id: int,
                          actor: str = "HR", role: str = "hr") -> dict | None:
    """编辑/重发：从 `before_run_id` 起的旧分支软隐藏，运行记录不删除。

    · 只隐藏不删除：成本/审计记录仍保留，但会话历史与会话列表只显示新分支；
    · 清空会话记忆，避免下一次回答又带进旧分支的内容；
    · 如果被截断的是自动生成标题的首条问题，标题一并清空，由新一轮重新生成；
      用户手动改过的标题保持不变。
    """
    cur = get_conversation(conn, cid, operator)
    if not cur:
        return None
    cid = str(cid)[:64]
    operator = str(operator or "HR").strip()[:64] or "HR"
    try:
        before = int(before_run_id)
    except (TypeError, ValueError):
        return None
    if before <= 0:
        return None
    hit = conn.execute(
        "SELECT id, question FROM agent_runs "
        "WHERE id = ? AND session_id = ? AND operator = ? "
        "AND COALESCE(hidden_at, '') = ''",
        (before, cid, operator)).fetchone()
    if not hit:
        return None
    first = conn.execute(
        "SELECT id, question FROM agent_runs "
        "WHERE session_id = ? AND operator = ? AND COALESCE(hidden_at, '') = '' "
        "ORDER BY id ASC LIMIT 1",
        (cid, operator)).fetchone()
    title = (cur.get("title") or "").strip()
    clear_title = False
    if first:
        first_q = re.sub(r"\s+", " ", str(first["question"] or "")).strip()[:48]
        if before <= int(first["id"]) and (not title or title == first_q):
            clear_title = True
    stamp = now()
    conn.execute(
        "UPDATE agent_runs SET hidden_at = ? "
        "WHERE session_id = ? AND operator = ? AND id >= ? "
        "AND COALESCE(hidden_at, '') = ''",
        (stamp, cid, operator, before))
    conn.execute(
        """UPDATE agent_conversations
           SET memory_json = NULL, updated_at = ?,
               title = CASE WHEN ? THEN '' ELSE title END
           WHERE id = ? AND operator = ?""",
        (stamp, 1 if clear_title else 0, cid, operator))
    add_audit(conn, "chat_conversation", cid, "truncate",
              f"隐藏 run >= {before} 的旧分支", "编辑/重发", actor, role)
    return get_conversation(conn, cid, operator)


def archive_conversation(conn: sqlite3.Connection, cid: str, operator: str,
                         actor: str = "HR", role: str = "hr") -> bool:
    """删除会话 = 软删除（从列表隐藏），运行记录保留给成本/审计。"""
    cur = get_conversation(conn, cid, operator)
    if not cur:
        return False
    conn.execute(
        "UPDATE agent_conversations SET archived_at = ?, updated_at = ? "
        "WHERE id = ? AND operator = ?",
        (now(), now(), str(cid)[:64], str(operator or "HR")))
    add_audit(conn, "chat_conversation", str(cid)[:64], "archive",
              cur.get("title") or "", "已删除（运行记录保留）", actor, role)
    return True


def clear_chat(conn: sqlite3.Connection, operator: str = "HR", role: str = "hr") -> dict:
    """清空对话展示 = **软清空**：推进清空点，并给出保留期，到期后自动清理。

    为什么不是立刻物理删除：`agent_runs` 同时承担两件事——① token 成本核算，
    ② 治理审计（这一问调了哪些工具、是否走到降级、有没有越权尝试）。
    立刻删掉等于把"这段对话花了多少、系统做了什么"一起抹了。

    所以给一个 `PURGE_AFTER_DAYS` 天的缓冲期，与归档档案完全同一套口径：
    **30 天内随时能恢复，期满由系统自动清理**（`purge_due_chats`）。
    到期清理前会先把这批记录的**汇总**（条数、token 合计、运行号与时间区间）
    写进审计，**明细才删**——成本与治理的"总量"证据不随明细一起消失。

    **多次清空以最后一次为准**：清空点取当前最大运行号，保留期从这次清空重新起算。
    即"只要还在清空，就不会有东西被清掉"，整批一起在最后一次清空后 30 天清理。
    这样比逐批记各自到期日简单，而且方向是**保留更久**，不会提前删。
    """
    before = chat_clear_state(conn)
    where, args = _chat_since(conn)
    n = conn.execute("SELECT COUNT(*) AS n FROM agent_runs" + where, args).fetchone()["n"]
    through = conn.execute("SELECT COALESCE(MAX(id), 0) AS n FROM agent_runs").fetchone()["n"]
    stamp = now()
    due = (datetime.now() + timedelta(days=PURGE_AFTER_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    set_setting(conn, CHAT_CLEARED_ID_KEY, through)
    set_setting(conn, CHAT_CLEARED_KEY, stamp)
    set_setting(conn, CHAT_PURGE_AFTER_KEY, due)
    add_audit(conn, "chat", "default", "chat_clear",
              before["cleared_at"] or "（未清空过）",
              f"清空 {n} 条对话展示（清空至运行 #{through}）；保留 {PURGE_AFTER_DAYS} 天可恢复，"
              f"将于 {due} 自动清理底层运行记录",
              operator=operator, role=role)
    return {"cleared": n, "cleared_at": stamp, "cleared_through_run": through,
            "purge_after": due, "retention_days": PURGE_AFTER_DAYS, "restorable": True}


def restore_chat(conn: sqlite3.Connection, operator: str = "HR", role: str = "hr") -> dict:
    """撤销清空：清空点复位，被清空的对话重新回到界面上。

    只在清空点还在时有效（即系统尚未清理那批记录）。**恢复本身也写审计**——
    "什么时候清空过、又什么时候恢复过"是一条完整的行为链，缺一半就说不清。
    """
    st = chat_clear_state(conn)
    if not st["cleared_through_run"]:
        return {"ok": False, "restored": 0,
                "note": "当前没有可恢复的清空记录（未清空过，或那批记录已被清理）。"}
    n = conn.execute("SELECT COUNT(*) AS n FROM agent_runs WHERE id <= ?",
                     (st["cleared_through_run"],)).fetchone()["n"]
    set_setting(conn, CHAT_CLEARED_ID_KEY, 0)
    set_setting(conn, CHAT_CLEARED_KEY, "")
    set_setting(conn, CHAT_PURGE_AFTER_KEY, "")
    add_audit(conn, "chat", "default", "chat_restore",
              f"{st['cleared_at'] or '（未知时间）'} 清空至运行 #{st['cleared_through_run']}",
              f"撤销清空，恢复 {n} 条对话展示（在保留期内，未走自动清理）",
              operator=operator, role=role)
    conn.commit()
    return {"ok": True, "restored": n, "cleared_at": st["cleared_at"]}


def purge_due_chats(conn: sqlite3.Connection, days: int | None = None,
                    operator: str = "system", role: str = "system") -> dict:
    """把**已清空满 `days` 天**的对话运行记录真正删除（与归档彻底删除同一套规则）。

    三条设计取舍：

    1. **先汇总、再删明细**。删除前把条数、token 合计、运行号与时间区间写进
       `chat_purge` 审计。这样"这段时期一共跑了多少次、花了多少 token"这个总量证据
       留得住，被抹掉的只是逐条明细——成本核算与治理复盘都还有据可依。
    2. **审计不删**。`chat_clear` / `chat_restore` / `chat_purge` 三条记录永久保留，
       "谁什么时候清空过、什么时候又恢复过、系统什么时候清掉的"可以完整回答。
    3. **没有可解析的到期时间就不动手**。宁可永不自动删，也不因为脏数据误删一批记录。

    `days<=0` 视为关闭该功能（返回 `disabled`），与 `purge_due_candidates` 同口径。
    """
    days = PURGE_AFTER_DAYS if days is None else days
    if days <= 0:
        return {"purged": 0, "days": days, "disabled": True}
    st = chat_clear_state(conn)
    due = _parse_ts(st["purge_after"])
    if not st["cleared_through_run"]:
        return {"purged": 0, "days": days, "reason": "没有清空记录"}
    if not due:
        return {"purged": 0, "days": days, "reason": "清空记录没有可解析的到期时间，不自动清理"}
    if datetime.now() < due:
        return {"purged": 0, "days": days, "reason": "未到期",
                "purge_after": st["purge_after"], "days_left": st["days_left"]}

    agg = conn.execute(
        """SELECT COUNT(*) AS n, COALESCE(SUM(tokens_in),0) AS tin,
                  COALESCE(SUM(tokens_out),0) AS tout, MIN(id) AS lo, MAX(id) AS hi,
                  MIN(ts) AS t0, MAX(ts) AS t1
           FROM agent_runs WHERE id <= ?""", (st["cleared_through_run"],)).fetchone()
    n = agg["n"]
    detail = ""
    if n:
        detail = (f"（运行 #{agg['lo']}–#{agg['hi']}，{agg['t0'] or '—'} ~ {agg['t1'] or '—'}，"
                  f"合计 tokens {agg['tin'] + agg['tout']}）")
    conn.execute("DELETE FROM agent_runs WHERE id <= ?", (st["cleared_through_run"],))
    set_setting(conn, CHAT_CLEARED_ID_KEY, 0)
    set_setting(conn, CHAT_CLEARED_KEY, "")
    set_setting(conn, CHAT_PURGE_AFTER_KEY, "")
    add_audit(conn, "chat", "default", "chat_purge",
              f"{st['cleared_at']} 清空、{st['purge_after']} 到期的对话",
              f"清空满 {days} 天自动清理：删除 {n} 条运行记录{detail}；"
              f"逐条明细已清除，汇总与清空/恢复痕迹永久保留",
              operator, role)
    conn.commit()
    return {"purged": n, "days": days, "cleared_at": st["cleared_at"],
            "purge_after": st["purge_after"], "tokens": agg["tin"] + agg["tout"]}


def agent_cost_summary(conn: sqlite3.Connection) -> dict:
    r = conn.execute(
        """SELECT COUNT(*) AS runs, COALESCE(SUM(tokens_in),0) AS tin,
                  COALESCE(SUM(tokens_out),0) AS tout, COALESCE(AVG(latency_ms),0) AS lat
           FROM agent_runs""").fetchone()
    return {"runs": r["runs"], "tokens_in": r["tin"], "tokens_out": r["tout"],
            "avg_latency_ms": round(r["lat"] or 0, 1)}


def agent_metrics(conn: sqlite3.Connection, days: int = 7) -> dict:
    """最近 N 天的运行指标：请求数、成功率、延迟分位、token。

    只读聚合，不依赖任何模型。成本由服务层按配置单价换算——没配单价
    就如实返回 `cost=None`，不要凭空编一个金额。
    """
    days = max(1, min(int(days or 7), 90))
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    rows = conn.execute(
        """SELECT latency_ms, status, tokens_in, tokens_out, cache_hit_tokens,
                  cache_reported, mode, ts, rounds, tool_tokens, tool_calls_count,
                  tool_errors, alert_level, context_trimmed
           FROM agent_runs WHERE ts >= ? ORDER BY id""", (since,)).fetchall()
    n = len(rows)
    ok = sum(1 for r in rows if (r["status"] or "") == "ok")
    lat = sorted(int(r["latency_ms"] or 0) for r in rows if int(r["latency_ms"] or 0) > 0)

    def _pct(p: float) -> int:
        if not lat:
            return 0
        i = min(len(lat) - 1, max(0, int(round((len(lat) - 1) * p))))
        return lat[i]

    by_mode: dict[str, int] = {}
    for r in rows:
        k = str(r["mode"] or "unknown")
        by_mode[k] = by_mode.get(k, 0) + 1
    today = datetime.now().strftime("%Y-%m-%d 00:00:00")
    today_rows = [r for r in rows if str(r["ts"] or "") >= today]
    t_in = sum(int(r["tokens_in"] or 0) for r in today_rows)
    t_out = sum(int(r["tokens_out"] or 0) for r in today_rows)
    t_hit = sum(int(r["cache_hit_tokens"] or 0) for r in today_rows)
    t_cache_reported = sum(1 for r in today_rows if int(r["cache_reported"] or 0))
    tool_tokens = sum(int(r["tool_tokens"] or 0) for r in rows)
    tool_calls = sum(int(r["tool_calls_count"] or 0) for r in rows)
    tool_errors = sum(int(r["tool_errors"] or 0) for r in rows)
    t_tool_tokens = sum(int(r["tool_tokens"] or 0) for r in today_rows)
    t_tool_calls = sum(int(r["tool_calls_count"] or 0) for r in today_rows)
    t_tool_errors = sum(int(r["tool_errors"] or 0) for r in today_rows)
    alert_rows = [r for r in rows if str(r["alert_level"] or "").strip()]
    today_alert_rows = [r for r in today_rows if str(r["alert_level"] or "").strip()]
    high_alert_rows = [r for r in alert_rows if str(r["alert_level"]) == "high"]

    def _rate(hit: int, prompt: int):
        return round(hit * 100.0 / prompt, 1) if prompt else None

    return {
        "days": days, "since": since, "runs": n, "ok": ok,
        "ok_rate": round(ok * 100.0 / n, 1) if n else 0,
        "latency_p50": _pct(0.5), "latency_p95": _pct(0.95),
        "latency_avg": round(sum(lat) / len(lat), 1) if lat else 0,
        "tokens_in": sum(int(r["tokens_in"] or 0) for r in rows),
        "tokens_out": sum(int(r["tokens_out"] or 0) for r in rows),
        "cache_hit_tokens": sum(int(r["cache_hit_tokens"] or 0) for r in rows),
        # 上下文治理 / 工具质量：百分比与 today_* 口径一致，None=没有可算的样本。
        "tool_tokens": tool_tokens,
        "tool_calls": tool_calls,
        "tool_errors": tool_errors,
        "tool_ratio": _rate(tool_tokens, sum(int(r["tokens_in"] or 0) for r in rows)),
        "tool_error_rate": _rate(tool_errors, tool_calls),
        "avg_rounds": round(sum(int(r["rounds"] or 0) for r in rows) / n, 1) if n else 0,
        "context_trimmed": sum(int(r["context_trimmed"] or 0) for r in rows),
        "alert_runs": len(alert_rows),
        "high_alert_runs": len(high_alert_rows),
        "alert_rate": round(len(alert_rows) * 100.0 / n, 1) if n else 0,
        "today_runs": len(today_rows),
        "today_tokens": t_in + t_out,
        "today_tokens_in": t_in,
        "today_tokens_out": t_out,
        "today_cache_hit_tokens": t_hit,
        "today_cache_reported": t_cache_reported,
        # 只有服务商真的上报过缓存字段才给百分比；报了 0 就是 0%，
        # 没报才是“未上报”，两者不能混。
        "today_cache_rate": (_rate(t_hit, t_in)
                             if t_cache_reported and t_in else None),
        "today_tool_ratio": _rate(t_tool_tokens, t_in),
        "today_tool_error_rate": _rate(t_tool_errors, t_tool_calls),
        "today_alert_runs": len(today_alert_rows),
        "by_mode": by_mode,
    }


# ============================================================
# 向量
# ============================================================

def save_embedding(conn: sqlite3.Connection, owner_type: str, owner_id: int, model: str,
                   vector: list[float], text_hash: str | None = None) -> None:
    import array

    blob = array.array("f", vector).tobytes()
    conn.execute(
        """INSERT INTO embeddings (owner_type, owner_id, model, dim, vector, text_hash, created_at)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(owner_type, owner_id, model) DO UPDATE SET
             vector = excluded.vector, dim = excluded.dim,
             text_hash = excluded.text_hash, created_at = excluded.created_at""",
        (owner_type, owner_id, model, len(vector), blob, text_hash, now()),
    )
    conn.commit()


def load_embeddings(conn: sqlite3.Connection, model: str,
                    owner_type: str = "candidate") -> list[tuple[int, list[float]]]:
    import array

    out = []
    for r in conn.execute(
        "SELECT owner_id, dim, vector FROM embeddings WHERE model = ? AND owner_type = ?",
        (model, owner_type),
    ).fetchall():
        arr = array.array("f")
        arr.frombytes(r["vector"])
        out.append((r["owner_id"], list(arr)))
    return out


def embedding_count(conn: sqlite3.Connection, model: str | None = None) -> int:
    if model:
        row = conn.execute("SELECT COUNT(*) AS n FROM embeddings WHERE model = ?", (model,)).fetchone()
    else:
        row = conn.execute("SELECT COUNT(*) AS n FROM embeddings").fetchone()
    return row["n"]


# ============================================================
# 账号与会话
# ============================================================

def create_user(conn: sqlite3.Connection, username: str, password: str, role: str = "viewer",
                display_name: str = "", must_change: bool = False) -> int:
    from .crypto import hash_password

    pw, salt = hash_password(password)
    cur = conn.execute(
        """INSERT INTO users (username, display_name, role, password_hash, salt, active,
                              must_change_password, created_at)
           VALUES (?,?,?,?,?,1,?,?)
           ON CONFLICT(username) DO UPDATE SET role = excluded.role,
             password_hash = excluded.password_hash, salt = excluded.salt,
             display_name = excluded.display_name, active = 1,
             must_change_password = excluded.must_change_password""",
        (username, display_name or username, role, pw, salt,
         1 if must_change else 0, now()),
    )
    conn.commit()
    return cur.lastrowid


def set_user_must_change(conn: sqlite3.Connection, username: str,
                         must_change: bool) -> None:
    conn.execute("UPDATE users SET must_change_password = ? WHERE username = ?",
                 (1 if must_change else 0, username))
    conn.commit()


def get_user(conn: sqlite3.Connection, username: str) -> dict | None:
    return _row(conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone())


def list_users(conn: sqlite3.Connection) -> list[dict]:
    """账号列表。**不返回密码哈希与盐**——这两个字段没有任何界面用途。"""
    return [_decode(dict(r)) for r in conn.execute(
        "SELECT id, username, display_name, role, active, created_at FROM users ORDER BY id").fetchall()]


def set_user_password(conn: sqlite3.Connection, username: str, password: str) -> bool:
    """改密码。改完**必须清掉该用户的全部会话**（见 `delete_user_sessions`）——
    否则旧 token 还能用到过期，等于改了密码没生效。"""
    from .crypto import hash_password

    if not get_user(conn, username):
        return False
    pw, salt = hash_password(password)
    conn.execute("UPDATE users SET password_hash = ?, salt = ?, "
                 "must_change_password = 0, password_changed_at = ? WHERE username = ?",
                 (pw, salt, now(), username))
    conn.commit()
    return True


def set_user_active(conn: sqlite3.Connection, username: str, active: bool) -> bool:
    """启用/停用账号。停用后 `authenticate` 会直接拒绝（见 auth.authenticate）。"""
    if not get_user(conn, username):
        return False
    conn.execute("UPDATE users SET active = ? WHERE username = ?",
                 (1 if active else 0, username))
    conn.commit()
    return True


def set_user_role(conn: sqlite3.Connection, username: str, role: str) -> bool:
    if not get_user(conn, username):
        return False
    conn.execute("UPDATE users SET role = ? WHERE username = ?", (role, username))
    conn.commit()
    return True


def delete_user_sessions(conn: sqlite3.Connection, username: str) -> int:
    """踢掉某人所有会话（改密 / 停用 / 改角色后调用）。返回清掉的条数。"""
    cur = conn.execute("DELETE FROM sessions WHERE username = ?", (username,))
    conn.commit()
    return cur.rowcount or 0


def begin_immediate(conn: sqlite3.Connection) -> None:
    """开启写事务（立即拿写锁），用于"先查后写"的并发校验。

    SQLite 的默认事务只在第一条 DML 时才拿写锁：两个请求都先 SELECT
    「还有几个管理员」/「届期是否重叠」，都能通过校验，然后各自写入。
    这里提前 BEGIN IMMEDIATE，让校验与写入落进同一个写事务。
    已在事务中时不做任何事（调用方可能复用了连接）。
    """
    try:
        conn.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as exc:
        if "within a transaction" not in str(exc).lower():
            raise


def count_active_admins(conn: sqlite3.Connection) -> int:
    """还能登录的管理员数量。**防止把最后一个管理员停用/降级导致没人能管账号。**"""
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND active = 1").fetchone()
    return int(row["n"]) if row else 0


#: 登录会话有效期：7 天。每次有效使用都会滑动续期（见 `get_session`），
#: 所以一直在用的人不会被强制下线；连续 7 天没打开才会过期。
SESSION_TTL_HOURS = 24 * 7
#: 剩余不足这个时长时才写库续期。避免每个请求都 UPDATE sessions：
#: 续期一次管一小时，活跃用户实际永远保持在 7 天有效期。
SESSION_RENEW_WINDOW_HOURS = SESSION_TTL_HOURS - 1


def create_session(conn: sqlite3.Connection, username: str, role: str,
                   ttl_hours: int = SESSION_TTL_HOURS) -> str:
    import secrets

    token = secrets.token_urlsafe(32)
    created = datetime.now()
    conn.execute(
        "INSERT INTO sessions (token, username, role, created_at, expires_at) VALUES (?,?,?,?,?)",
        (token, username, role, created.strftime("%Y-%m-%d %H:%M:%S"),
         (created + timedelta(hours=ttl_hours)).strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()
    return token


def get_session(conn: sqlite3.Connection, token: str) -> dict | None:
    # 带上用户当前角色/启用状态：只信 sessions.role 会让“停用/降级后旧 token
    # 仍按旧权限使用”持续到会话过期。改密时间用于兜底踢掉改密前的旧会话
    # （即使 delete_user_sessions 那一步因锁失败没执行）。
    row = conn.execute(
        "SELECT s.*, COALESCE(u.must_change_password, 0) AS must_change_password, "
        "COALESCE(u.role, s.role) AS current_role, u.active AS user_active, "
        "COALESCE(u.password_changed_at, '') AS password_changed_at "
        "FROM sessions s LEFT JOIN users u ON u.username = s.username "
        "WHERE s.token = ?", (token,)).fetchone()
    if not row:
        return None
    d = dict(row)
    if d.get("user_active") in (0, None):
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        return None
    if d.get("current_role"):
        d["role"] = d["current_role"]
    _pw_changed = str(d.get("password_changed_at") or "")
    if _pw_changed and str(d.get("created_at") or "") < _pw_changed:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        return None
    expires_at = d.get("expires_at") or ""
    exp = None
    if expires_at:
        try:
            exp = datetime.strptime(expires_at, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            exp = None
    if exp is not None and exp < datetime.now():
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        return None
    # 自动续期：每次带着有效令牌使用（打开页面、调接口）都把到期时间推回
    # 7 天后。为控制写库频率，剩余时间超过「7 天 - 1 小时」时不写。
    if exp is not None and exp - datetime.now() < timedelta(
            hours=SESSION_RENEW_WINDOW_HOURS):
        new_exp = datetime.now() + timedelta(hours=SESSION_TTL_HOURS)
        d["expires_at"] = new_exp.strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("UPDATE sessions SET expires_at = ? WHERE token = ?",
                     (d["expires_at"], token))
        conn.commit()
    return d


def delete_session(conn: sqlite3.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    conn.commit()


# ============================================================
# 设置
# ============================================================

def get_setting(conn: sqlite3.Connection, key: str, default=None):
    row = conn.execute("SELECT v FROM settings WHERE k = ?", (key,)).fetchone()
    if not row:
        return default
    try:
        return json.loads(row["v"])
    except (ValueError, TypeError):
        return row["v"]


def set_setting(conn: sqlite3.Connection, key: str, value, *, commit: bool = True) -> None:
    conn.execute(
        "INSERT INTO settings (k, v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v = excluded.v",
        (key, json.dumps(value, ensure_ascii=False)),
    )
    if commit:
        conn.commit()


# ============================================================
# 统计
# ============================================================

TIER_LABELS = tiers_mod.labels()
#: v1.29：阶段表**不再在这里写**，统一读 `config/stages.json`（见 app/stages.py）。
#: 保留这个名字是为了不动所有 `db.STAGES` 的调用方（含 test 与 agent），
#: 但它现在是"计算出来的"，不是"抄下来的"。
STAGES = stages_mod.all_stages()


def pool_stats(conn: sqlite3.Connection) -> dict:
    """人才库**现状**统计（v1.8.9：只算未归档的人）。

    为什么改口径：归档 = 从人才库收起来。统计若把归档的人算进去，
    HR 归档完一整批人，页面上的"候选人数 / 投递数 / 各档位"纹丝不动，
    看起来像归档没生效——和"管道里还挂着归档的人"是同一类问题。
    需要"一共收过多少"的台账数字用 `*_total`（附件、邮件本来就是台账，不随归档增减）。

    `stages` 的口径（v1.26.0）：每人取最新一条投递；stage 为空、或出现不在 `STAGES`
    里的历史值（旧数据/手工改过），**一律归「新投递」**。前端只渲染 `STAGES` 那 7 个键，
    不归并的话这些人会在比例环里凭空消失，导致环总数 ≠ 候选人数。
    """
    _ARCH = "COALESCE(c.archived_at, '') = ''"
    # 人数也直接数（不再把全库装配成对象）
    people = conn.execute(
        f"""SELECT COUNT(*) AS n FROM candidates c
            WHERE {_ARCH} AND c.merged_into IS NULL""").fetchone()["n"]
    # 档位/阶段分布改用 SQL 聚合（v1.23.5）：原来是把**全库候选人装配成对象**
    # 再在 Python 里数一遍——1000 人时要 60ms，且随人数线性增长。
    # 口径与 list_candidates 完全一致：取每人**最新一条投递**、排除已归档、
    # 档位取 tier_final 优先于 tier_suggested（`tier_effective`）。
    _LATEST = ("a.id = (SELECT id FROM applications WHERE candidate_id = c.id "
               "ORDER BY COALESCE(applied_at,'') DESC, id DESC LIMIT 1)")
    tiers = {t: 0 for t in tiers_mod.all_tiers()}
    for r in conn.execute(
            f"""SELECT COALESCE(a.tier_final, a.tier_suggested) AS t, COUNT(*) AS n
                FROM candidates c JOIN applications a ON {_LATEST}
                WHERE {_ARCH} AND c.merged_into IS NULL
                GROUP BY t""").fetchall():
        if r["t"]:
            tiers[r["t"]] = tiers.get(r["t"], 0) + r["n"]
    stages = {s: 0 for s in STAGES}
    # v1.25.10：环的统计口径 = 人才库里的**所有人**，不看"怎么来的"。
    # 原来 INNER JOIN applications 只数"有投递记录"的人，没投递记录的人凭空消失，
    # 导致环总数 ≠ 候选人数。改 LEFT JOIN：没投递 / stage 为空的都归「新投递」。
    # 非标准 stage 值同样归并（口径见本函数 docstring）。
    for r in conn.execute(
            f"""SELECT COALESCE(NULLIF(a.stage, ''), '新投递') AS s, COUNT(*) AS n
                FROM candidates c LEFT JOIN applications a
                  ON a.candidate_id = c.id AND a.id = (
                     SELECT id FROM applications WHERE candidate_id = c.id
                     ORDER BY COALESCE(applied_at,'') DESC, id DESC LIMIT 1)
                WHERE {_ARCH} AND c.merged_into IS NULL
                GROUP BY s""").fetchall():
        _k = r["s"] if r["s"] in stages else "新投递"
        stages[_k] = stages.get(_k, 0) + r["n"]
    apps = conn.execute(
        f"""SELECT COUNT(*) AS n FROM applications a
            JOIN candidates c ON c.id = a.candidate_id WHERE {_ARCH}""").fetchone()["n"]
    apps_total = conn.execute("SELECT COUNT(*) AS n FROM applications").fetchone()["n"]
    people_total = conn.execute(
        """SELECT COUNT(*) AS n FROM candidates
           WHERE merged_into IS NULL""").fetchone()["n"]
    docs = conn.execute("SELECT COUNT(*) AS n FROM documents").fetchone()["n"]
    mails = conn.execute("SELECT COUNT(*) AS n FROM email_messages").fetchone()["n"]
    pending_mails = conn.execute(
        "SELECT COUNT(*) AS n FROM email_messages WHERE processed = 0").fetchone()["n"]
    # v1.25.6：统计区新元素（HR 要求）——"近 7 天新增简历"与"最近导入"。
    # received_at 是本地时间字符串；date('now','localtime') 保证与它同口径。
    docs_7d = conn.execute(
        "SELECT COUNT(*) AS n FROM documents "
        "WHERE date(received_at) >= date('now','localtime','-6 days')").fetchone()["n"]
    _last_doc_row = conn.execute(
        "SELECT d.received_at, c.name FROM documents d "
        "LEFT JOIN candidates c ON c.id = d.candidate_id "
        "ORDER BY d.received_at DESC, d.id DESC LIMIT 1").fetchone()
    return {
        "people": people,
        # 含归档的总数：回答"这些年一共收了多少人"时才用得上
        "people_total": people_total,
        "archived": max(0, people_total - people),
        "applications": apps,
        "applications_total": apps_total,
        "documents": docs,
        # v1.6：总览里补岗位口径——问"现在招几个岗位"过去拿不到数（没有对应字段），
        # 只能答人才库人数，属于答非所问。岗位数是招聘侧最基本的现状数字。
        "jobs_open": conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE active = 1").fetchone()["n"],
        "jobs_total": conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"],
        "merged": conn.execute(
            "SELECT COUNT(*) AS n FROM candidates WHERE merged_into IS NOT NULL").fetchone()["n"],
        "tiers": tiers,
        "stages": stages,
        "pending": conn.execute(
            f"""SELECT COUNT(*) AS n FROM candidates c JOIN applications a ON {_LATEST}
                WHERE {_ARCH} AND c.merged_into IS NULL
                  AND COALESCE(a.status, '待确认') != '已确认'""").fetchone()["n"],
        "confirmed": conn.execute(
            f"""SELECT COUNT(*) AS n FROM candidates c JOIN applications a ON {_LATEST}
                WHERE {_ARCH} AND c.merged_into IS NULL
                  AND COALESCE(a.status, '') = '已确认'""").fetchone()["n"],
        "needs_review": conn.execute(
            f"""SELECT COUNT(*) AS n FROM candidates c JOIN applications a ON {_LATEST}
                WHERE {_ARCH} AND c.merged_into IS NULL AND a.needs_review = 1""").fetchone()["n"],
        "in_pool": conn.execute(
            f"""SELECT COUNT(*) AS n FROM candidates c
                WHERE {_ARCH} AND c.merged_into IS NULL
                  AND COALESCE(c.pool_status, '在池') = '在池'""").fetchone()["n"],
        "emails": mails,
        "emails_pending": pending_mails,
        "skills": conn.execute("SELECT COUNT(*) AS n FROM skills").fetchone()["n"],
        "tags": conn.execute("SELECT COUNT(*) AS n FROM tags").fetchone()["n"],
        "proposals_pending": conn.execute(
            "SELECT COUNT(*) AS n FROM proposals WHERE status = '待确认'").fetchone()["n"],
        "embeddings": embedding_count(conn),
        "docs_7d": docs_7d,
        "last_doc": ({"name": _last_doc_row["name"] or "未识别",
                      "at": _last_doc_row["received_at"]} if _last_doc_row else None),
    }


def pipeline_stats(conn: sqlite3.Connection) -> dict:
    """招聘管道视图：各阶段数量 + 停留天数 + 来源分布。

    v1.8.9：**排除已归档的人**。归档的含义就是"这个人这一轮处理完了、从人才库收起来"，
    管道是"在招流程看板"——归档完一批人，管道里还挂着他们，会让 HR 以为归档没生效
    （实测反馈）。要看历史，去「归档」页。
    """
    rows = conn.execute(
        """SELECT a.stage, a.channel, a.applied_at, a.id, a.candidate_id,
                  c.name AS candidate_name, j.title AS job_title,
                  -- v1.29：待面试那一列要能看出"这人归哪个单位面"，否则 HR 认领不了
                  a.interview_unit AS interview_unit,
                  -- v1.29.2：结论标签要展示在管道里（拟录用/已签约/不录用/拒签）
                  a.outcome AS outcome
           FROM applications a
           JOIN candidates c ON c.id = a.candidate_id
           LEFT JOIN jobs j ON j.id = a.job_id
           WHERE COALESCE(c.archived_at, '') = ''
           ORDER BY COALESCE(a.applied_at,'') ASC""").fetchall()
    stages: dict[str, list] = {s: [] for s in STAGES}
    channels: dict[str, int] = {}
    today_str = today()
    for r in rows:
        # ⚠️ 必须归一化再分列（2026-11-02）：阶段改名「全部简历 → 新投递」后，
        # 老库里仍可能留着旧名字的行。原来直接拿 raw stage 当 key，
        # 于是这些行落进一个配置里不存在的列，界面上那一列永远是 0。
        st = stages_mod.normalize_stage(r["stage"])
        days = 0
        if r["applied_at"]:
            try:
                d0 = datetime.strptime(r["applied_at"][:10], "%Y-%m-%d")
                d1 = datetime.strptime(today_str, "%Y-%m-%d")
                days = max(0, (d1 - d0).days)
            except ValueError:
                days = 0
        item = {"application_id": r["id"], "candidate_id": r["candidate_id"],
                "candidate_name": r["candidate_name"],
                "job_title": r["job_title"], "days": days, "applied_at": r["applied_at"],
                "channel": r["channel"],
                # v1.29：面试单位（待面试那一列按它认领人）
                "interview_unit": r["interview_unit"],
                # v1.29.2：结论标签（界面与导出同款口径）
                "outcome": r["outcome"]}
        stages.setdefault(st, []).append(item)
        channels[r["channel"] or "未知"] = channels.get(r["channel"] or "未知", 0) + 1
    # v1.25.7：超期阈值可配置（HR 在管道上的「超期设置」里改；默认 15 天）。
    # 在这里读一次设置，别在列表推导里反复查。
    _overdue_days = int(get_setting(conn, "pipeline_overdue_days", 15) or 15)
    return {
        # v1.7.4：管道看板嵌入人才库后要**全部展示**，不再截断每阶段前 20 条
        # （本地单 HR 场景量级小；此前下拉形态截断是为省那一屏）。
        "stages": {s: {"count": len(v), "items": v,
                       "overdue": sum(1 for i in v if i["days"] >= _overdue_days)}
                   for s, v in stages.items()},
        "channels": channels,
        "open_total": sum(len(v) for s, v in stages.items()
                          if s not in set(stages_mod.terminal_stages())),
        "overdue_days": _overdue_days,
    }


def tier_history(conn: sqlite3.Connection, cid: int) -> list[dict]:
    return list_audit(conn, entity=None, entity_id=str(cid), limit=200)


# ============================================================
# 招聘届别 / 年度计划（v4.0.16）
# ============================================================
# 这一组只做“存取”，不做口径判断：
#   - 哪些签算本届、去重、体检、计划数学，全部在 app/recruit.py；
#   - 这里不把“已签约”与“计划行”做业务匹配，避免数据层偷偷替 HR 做决定。
# 这样智能助手、页面、导出都调同一套业务函数，不会各写一份口径。

RECRUIT_EDU_LEVELS = ("博士", "硕士", "本科", "大专")


def recruit_unit_key(name: str) -> str:
    """单位名的归一键：全角/半角统一、去所有空白。

    展示名仍存 `unit_name`（保留“钛所”这类写法）；唯一约束和匹配用本函数。
    不做同义词/别名合并 —— 单位别名必须由人确认，猜错比匹配不上更糟。
    """
    s = unicodedata.normalize("NFKC", str(name or ""))
    return re.sub(r"\s+", "", s).strip()


def list_recruit_years(conn: sqlite3.Connection) -> list[dict]:
    return [_row(r) for r in conn.execute(
        "SELECT * FROM recruit_years ORDER BY period_start DESC, id DESC").fetchall()]


def get_recruit_year(conn: sqlite3.Connection, year_id: int | None = None,
                     label: str | None = None) -> dict | None:
    if year_id is not None:
        return _row(conn.execute("SELECT * FROM recruit_years WHERE id = ?", (year_id,)).fetchone())
    if label:
        return _row(conn.execute("SELECT * FROM recruit_years WHERE label = ?",
                                 (str(label).strip(),)).fetchone())
    return None


def get_default_recruit_year(conn: sqlite3.Connection, today_str: str | None = None) -> dict | None:
    """当前日期落在哪个届期就取哪个；没有则取最近一届。"""
    day = str(today_str or today())[:10]
    row = conn.execute(
        "SELECT * FROM recruit_years WHERE period_start <= ? AND period_end >= ? "
        "ORDER BY period_start DESC LIMIT 1", (day, day)).fetchone()
    if row:
        return _row(row)
    return _row(conn.execute(
        "SELECT * FROM recruit_years ORDER BY period_start DESC, id DESC LIMIT 1").fetchone())


def create_recruit_year(conn: sqlite3.Connection, label: str, period_start: str,
                        period_end: str, org_label: str = "院本部", note: str = "",
                        operator: str = "HR", role: str = "hr") -> int:
    stamp = now()
    cur = conn.execute(
        """INSERT INTO recruit_years
           (label, period_start, period_end, org_label, note, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?)""",
        (str(label).strip(), str(period_start)[:10], str(period_end)[:10],
         str(org_label or "院本部").strip(), str(note or ""), stamp, stamp))
    add_audit(conn, "recruit_year", str(cur.lastrowid), "create", "",
              f"{label}（{period_start} 至 {period_end}）", operator, role)
    return int(cur.lastrowid)


def update_recruit_year(conn: sqlite3.Connection, year_id: int, fields: dict,
                        operator: str = "HR", role: str = "hr") -> dict | None:
    cur = get_recruit_year(conn, year_id=year_id)
    if not cur:
        return None
    allowed = ("label", "period_start", "period_end", "org_label", "note")
    patch = {k: (str(v).strip() if k != "note" else str(v or ""))
             for k, v in (fields or {}).items() if k in allowed}
    if "period_start" in patch:
        patch["period_start"] = patch["period_start"][:10]
    if "period_end" in patch:
        patch["period_end"] = patch["period_end"][:10]
    changed = {k: v for k, v in patch.items() if (cur.get(k) or "") != (v or "")}
    if not changed:
        return cur
    sets = ", ".join(f"{k} = ?" for k in changed)
    conn.execute(f"UPDATE recruit_years SET {sets}, updated_at = ? WHERE id = ?",
                 (*changed.values(), now(), year_id))
    add_audit(conn, "recruit_year", str(year_id), "update",
              "；".join(f"{k}={cur.get(k) or '（空）'}" for k in changed),
              "；".join(f"{k}={changed[k] or '（空）'}" for k in changed),
              operator, role)
    return get_recruit_year(conn, year_id=year_id)


def list_recruit_plans(conn: sqlite3.Connection, year_id: int) -> list[dict]:
    return [_row(r) for r in conn.execute(
        "SELECT * FROM recruit_plans WHERE year_id = ? ORDER BY sort_order, id",
        (year_id,)).fetchall()]


def get_recruit_plan(conn: sqlite3.Connection, plan_id: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM recruit_plans WHERE id = ?", (plan_id,)).fetchone())


def save_recruit_plan(conn: sqlite3.Connection, *, year_id: int, unit_name: str,
                      edu_level: str, plan_approved: int = 0, plan_extra: int = 0,
                      plan_carryover: int = 0, plan_cancel: int = 0, note: str = "",
                      sort_order: int = 0, mode: str = "merge") -> dict:
    """插入/更新一行计划。`mode=merge` 时已有行不改（导入默认），`overwrite` 覆盖。"""
    key = recruit_unit_key(unit_name)
    row = conn.execute(
        "SELECT * FROM recruit_plans WHERE year_id = ? AND unit_key = ? AND edu_level = ?",
        (year_id, key, edu_level)).fetchone()
    if row:
        if mode != "overwrite":
            return {"id": int(row["id"]), "action": "skipped"}
        conn.execute(
            """UPDATE recruit_plans SET unit_name = ?, sort_order = ?,
               plan_approved = ?, plan_extra = ?, plan_carryover = ?, plan_cancel = ?,
               note = ?, updated_at = ? WHERE id = ?""",
            (str(unit_name).strip(), int(sort_order or 0), int(plan_approved or 0),
             int(plan_extra or 0), int(plan_carryover or 0), int(plan_cancel or 0),
             str(note or ""), now(), int(row["id"])))
        return {"id": int(row["id"]), "action": "updated"}
    cur = conn.execute(
        """INSERT INTO recruit_plans
           (year_id, unit_name, unit_key, sort_order, edu_level,
            plan_approved, plan_extra, plan_carryover, plan_cancel, note,
            created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (year_id, str(unit_name).strip(), key, int(sort_order or 0), edu_level,
         int(plan_approved or 0), int(plan_extra or 0), int(plan_carryover or 0),
         int(plan_cancel or 0), str(note or ""), now(), now()))
    return {"id": int(cur.lastrowid), "action": "inserted"}


def delete_recruit_unit(conn: sqlite3.Connection, year_id: int, unit_name: str,
                        operator: str = "HR", role: str = "hr") -> dict:
    """删除某届某个单位的全部计划行（用户明确要求“编辑计划可删除单位”）。

    不阻止有签约人员的单位：删除后这些人会落进「单位不在计划」体检，
    HR 能看见并重新归属；返回 `signed_count` 让界面提醒。
    """
    key = recruit_unit_key(unit_name)
    rows = conn.execute(
        "SELECT id, edu_level, plan_approved, plan_extra, plan_carryover, plan_cancel "
        "FROM recruit_plans WHERE year_id = ? AND unit_key = ?",
        (int(year_id), key)).fetchall()
    if not rows:
        return {"deleted": 0, "unit_name": str(unit_name or ""), "signed_count": 0}
    # 这个单位下**本届**已签约的人数（只用于提醒，不阻断删除）
    signed = 0
    try:
        _y = conn.execute("SELECT period_start, period_end FROM recruit_years WHERE id = ?",
                          (int(year_id),)).fetchone()
        for app in list_recruit_applications(conn):
            if effective_sign_status(app) != "已签约":
                continue
            if recruit_unit_key(app.get("hire_unit") or "") != key:
                continue
            _sd = str(app.get("signed_at") or "")[:10]
            if _y and _sd and not (_y["period_start"] <= _sd <= _y["period_end"]):
                continue
            signed += 1
    except Exception:                                            # noqa: BLE001
        signed = 0
    conn.execute("DELETE FROM recruit_plans WHERE year_id = ? AND unit_key = ?",
                 (int(year_id), key))
    add_audit(conn, "recruit_plan", str(year_id), "delete_unit",
              f"{unit_name}：{len(rows)} 行",
              f"删除单位「{unit_name}」全部计划行（已签约 {signed} 人保留，进入待归属）",
              operator, role)
    return {"deleted": len(rows), "unit_name": str(unit_name or ""),
            "signed_count": signed}


def update_recruit_plans_batch(conn: sqlite3.Connection, year_id: int,
                               rows: list[dict], operator: str = "HR",
                               role: str = "hr") -> list[dict]:
    """批量保存计划数。**一次事务 + 一条汇总审计**，不逐行 commit。"""
    changed: list[dict] = []
    fields = ("plan_approved", "plan_extra", "plan_carryover", "plan_cancel")
    for item in rows or []:
        try:
            pid = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        cur = conn.execute(
            "SELECT * FROM recruit_plans WHERE id = ? AND year_id = ?",
            (pid, year_id)).fetchone()
        if not cur:
            continue
        before = {k: int(cur[k] or 0) for k in fields}
        after = {k: int(item.get(k) or 0) for k in fields}
        if before == after:
            continue
        conn.execute(
            "UPDATE recruit_plans SET plan_approved = ?, plan_extra = ?, "
            "plan_carryover = ?, plan_cancel = ?, updated_at = ? WHERE id = ?",
            (after["plan_approved"], after["plan_extra"], after["plan_carryover"],
             after["plan_cancel"], now(), pid))
        changed.append({"id": pid, "unit_name": cur["unit_name"],
                        "edu_level": cur["edu_level"], "before": before, "after": after})
    if changed:
        # add_audit 会 commit，正好把上面这批 UPDATE 一起落盘（一次事务）。
        add_audit(conn, "recruit_plan", str(year_id), "batch_update", "",
                  f"{len(changed)} 行计划数变更", operator, role)
    return changed


def list_recruit_applications(conn: sqlite3.Connection) -> list[dict]:
    """招聘进度/面试名单的**全量投递视图**（含已归档候选人）。

    为什么不复用 `list_candidates`：它只取每人**最新一条**投递，而签约可能发生在
    更早那条；按最新投递汇总会漏人/错人。这里按投递行返回，业务层再按
    candidate_id 去重、判断冲突。
    """
    sql = """
    SELECT a.id            AS application_id,
           a.candidate_id  AS candidate_id,
           a.job_id        AS job_id,
           a.stage         AS stage,
           a.outcome       AS outcome,
           a.hire_unit     AS hire_unit,
           a.interview_unit AS interview_unit,
           a.interview_date AS interview_date,
           a.interview_slot AS interview_slot,
           a.interview_mode AS interview_mode,
           a.interviewed_at AS interviewed_at,
           a.offer_sent_at  AS offer_sent_at,
           a.signed_at      AS signed_at,
           a.onboard_deadline AS onboard_deadline,
           a.onboard_status AS onboard_status,
           a.sign_status    AS sign_status,
           a.note           AS app_note,
           a.applied_at     AS applied_at,
           c.name           AS name,
           c.edu_level      AS edu_level,
           c.school         AS school,
           c.grad_date      AS grad_date,
           c.note           AS candidate_note,
           c.archived_at    AS archived_at,
           c.phone_enc      AS phone_enc,
           j.title          AS job_title,
           j.dept           AS job_dept,
           j.dept_id        AS job_dept_id
    FROM applications a
    JOIN candidates c ON c.id = a.candidate_id
    LEFT JOIN jobs j ON j.id = a.job_id
    WHERE c.merged_into IS NULL
    ORDER BY COALESCE(a.signed_at, ''), a.id
    """
    return [_row(r) for r in conn.execute(sql).fetchall()]


def list_recruit_plan_units(conn: sqlite3.Connection) -> list[str]:
    """所有届别里出现过的单位名（给档案页“录用单位”下拉用）。"""
    return [r[0] for r in conn.execute(
        "SELECT unit_name FROM recruit_plans GROUP BY unit_key ORDER BY MIN(sort_order), MIN(id)"
    ).fetchall()]
