"""主动提案：系统自己巡检、自己发现问题，而不是等人来问。

这是"问答式助手"与"智能体"的分界线——**没有任何人提问，系统也会开口**。

三条铁律（与项目既有约束一脉相承）：

1. **只提案，不执行**。产出的仍是"待确认"提案，走与模型提案**完全同一条**
   确认流（`actions.apply_proposal`）。"系统自己发现的"不是自动执行的理由。
2. **不轰炸**。同一件事在去重窗口内（默认 7 天）只提一次——否则 HR 会
   把整个提案列表当成噪音忽略掉，功能反而失效。
3. **可归因**。`source='agent_auto'` 标出来源，`session_id='auto-YYYYMMDD'`
   把同一轮巡检产生的提案归到一组，便于复盘"那天系统为什么提这个"。

当前只保留「需要 HR 真正介入而非机械推进」的规则（宁缺勿滥）：
- 面试临近提醒
- Offer / 入职风险（毁约、拒签、待入职缺截止日期等）
- 数据质量：在流程中但电话、邮箱都缺失

**不再主动提醒「阶段推进 / 停滞推进」**：这类提案量大且机械，会把真正需要
处理的提案淹没，导致 HR 干脆不看。阶段推进改由 HR 主动在管道/批量任务里操作。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .. import db, stages as stages_mod

#: v1.29：阶段表**不再各自抄一份**。原来这里和 agent/tools.py 各写了一遍，
#: 注释还写着"与 tools.py 保持同一口径"——靠注释约束的同步等于没有约束，
#: 人事处一调流程就必然有一处漏改。现在统一从 `app/stages.py`（配置驱动）取。
STAGES = stages_mod.all_stages()
_FINISHED = tuple(stages_mod.terminal_stages())

#: 去重窗口：同一件事多久内不重复提
DEDUP_DAYS = 7
#: 单轮巡检最多产出多少条提案（防止一次刷屏）
MAX_PER_RUN = 10
#: 高分门槛：达到即值得提请确认
HIGH_SCORE = 0.85


def _next_stage(stage: str | None) -> str | None:
    """下一个可推进的阶段；已是终点或未知阶段则返回 None。"""
    if stage in _FINISHED or stage not in STAGES:
        return None
    i = STAGES.index(stage)
    nxt = STAGES[i + 1] if i + 1 < len(STAGES) else None
    return nxt


def _stage_days(since: str | None) -> int:
    """停留天数（算不出来时返回 0，宁可少说不瞎说）。"""
    if not since:
        return 0
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return max(0, (datetime.now() - datetime.strptime(since[:len(fmt) + 2].strip(), fmt)).days)
        except ValueError:
            continue
    return 0


def _propose_if_new(conn, *, tool: str, args: dict, summary: str, risk: str,
                    dedup_key: str, session_id: str, result: dict,
                    dedup_days: int = DEDUP_DAYS) -> None:
    """带去重窗口的建提案。命中窗口就跳过并计数，不报错。"""
    if db.recent_proposal_exists(conn, dedup_key, dedup_days):
        result["skipped"] += 1
        return
    pid = db.create_proposal(conn, session_id, tool, args, summary, risk,
                             source="agent_auto", dedup_key=dedup_key)
    result["created"].append({"proposal_id": pid, "tool": tool,
                              "summary": summary, "dedup_key": dedup_key})


def scan_and_propose(conn, stuck_days: int = 7, max_per_run: int = MAX_PER_RUN,
                     session_id: str | None = None) -> dict:
    """巡检一遍待办，产出待确认提案。返回本轮结果（建了哪些、跳过了几条）。"""
    session_id = session_id or f"auto-{datetime.now():%Y%m%d}"
    w = db.pending_workload(conn, stuck_days=stuck_days, limit=max_per_run * 2)
    result: dict = {"session_id": session_id, "created": [], "skipped": 0,
                    "scanned": w["counts"], "stuck_days": stuck_days}
    # 清掉历史遗留的阶段推进类主动提醒（这些不应占用待确认列表）
    try:
        _dismissed = db.dismiss_auto_stage_proposals(conn)
        if _dismissed:
            print(f"[proactive] 已忽略 {_dismissed} 条阶段推进类历史系统提醒")
    except Exception as exc:  # noqa: BLE001
        print(f"[proactive] 清理阶段推进提醒跳过：{type(exc).__name__}: {exc}")
    # 同时清理仍停留在「新投递/已结束」阶段的旧缺联系方式低价值提案，避免刷屏淹没重要待办
    try:
        _stale_mc = conn.execute(
            """UPDATE proposals SET status='已拒绝', decided_by='system', decided_at=?,
                      result='阶段为「新投递/已结束」，自动清理低价值提醒'
               WHERE status='待确认' AND dedup_key LIKE 'missing_contact:app#%'
                 AND EXISTS (
                   SELECT 1 FROM applications a
                   WHERE a.id = CAST(substr(proposals.dedup_key, 21) AS INTEGER)
                     AND a.stage IN ('新投递', '已结束')
                 )""",
            (db.now(),),
        ).rowcount
        if _stale_mc:
            db.add_audit(conn, "proposal", "*", "cleanup_missing_contact", "",
                         f"自动清理 {_stale_mc} 条非活跃阶段的缺联系方式提醒",
                         "system", "system")
            conn.commit()
            print(f"[proactive] 已自动清理 {_stale_mc} 条非活跃阶段的缺联系方式提醒")
    except Exception as exc:  # noqa: BLE001
        print(f"[proactive] 清理低价值缺联系方式提醒跳过：{type(exc).__name__}: {exc}")

    def _room() -> bool:
        return len(result["created"]) < max_per_run

    # —— 规则 3：面试临近提醒（今明两天待面试）——
    try:
        from datetime import timedelta
        _d0, _d1 = datetime.now().strftime("%Y-%m-%d"), (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        _up = conn.execute(
            """SELECT a.id, a.candidate_id, c.name, a.stage, a.interview_date,
                      a.interview_slot, a.interview_unit, a.interview_place,
                      a.job_id, j.title AS job_title
               FROM applications a JOIN candidates c ON c.id = a.candidate_id
               LEFT JOIN jobs j ON j.id = a.job_id
               WHERE COALESCE(c.archived_at,'')='' AND a.stage='待面试'
                 AND substr(COALESCE(a.interview_date,''),1,10) IN (?,?)
               ORDER BY a.interview_date ASC, a.id ASC""",
            (_d0, _d1)).fetchall()
        for it in _up:
            if not _room():
                break
            nm = it["name"] or f"候选人#{it['candidate_id']}"
            dt = str(it["interview_date"] or "")
            slot = str(it["interview_slot"] or "")
            unit = str(it["interview_unit"] or "")
            when = (dt + (" " + slot if slot else "")).strip()
            extra = f"（{unit}）" if unit else ""
            _propose_if_new(
                conn, tool="add_note",
                args={"application_id": int(it["id"]),
                      "note": f"【面试提醒】{when}{extra} 面试，建议提前联系候选人确认到场并准备面试提纲。"},
                summary=f"{nm} 将于 {when}{extra} 面试，建议提前确认并准备提纲",
                risk="低", dedup_key=f"interview_soon:app#{it['id']}:{dt}",
                session_id=session_id, result=result)
    except Exception as exc:  # noqa: BLE001
        print(f"[proactive] 面试提醒规则跳过：{type(exc).__name__}: {exc}")

    # —— 规则 4：Offer / 入职风险（毁约、拒签、待入职缺截止日期）——
    try:
        _risk = conn.execute(
            """SELECT a.id, a.candidate_id, c.name, a.stage, a.outcome,
                      a.sign_status, a.offer_sent_at, a.onboard_deadline
               FROM applications a JOIN candidates c ON c.id = a.candidate_id
               WHERE COALESCE(c.archived_at,'')=''
                 AND (a.sign_status IN ('毁约','拒签')
                      OR (a.stage='待入职' AND COALESCE(a.onboard_deadline,'')='')
                      OR (a.stage='已发放offer' AND COALESCE(a.sign_status,'')=''
                          AND COALESCE(a.offer_sent_at,'') != '' AND a.offer_sent_at <= ?))
               ORDER BY a.id ASC""",
            ((datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d"),)).fetchall()
        for it in _risk:
            if not _room():
                break
            nm = it["name"] or f"候选人#{it['candidate_id']}"
            st = str(it["sign_status"] or "")
            if st in ("毁约", "拒签"):
                reason = f"签约状态为「{st}」"
                note = f"【入职风险】{nm} 当前签约状态为「{st}」，建议尽快确认是否释放岗位缺口并补充候选人。"
            elif it["stage"] == "待入职":
                reason = "待入职但缺少入职截止日期"
                note = f"【入职跟进】{nm} 已进入待入职，但未填写入职截止日期，建议补齐并跟进签约。"
            else:
                reason = "已发放 offer 超过 7 天仍未登记签约状态"
                note = f"【Offer 跟进】{nm} 已发放 offer 较久但尚未登记签约状态，建议联系确认意向。"
            _propose_if_new(
                conn, tool="add_note",
                args={"application_id": int(it["id"]), "note": note},
                summary=f"{nm}：{reason}",
                risk="中" if st in ("毁约", "拒签") else "低",
                dedup_key=f"offer_risk:app#{it['id']}:{st or it['stage']}",
                session_id=session_id, result=result, dedup_days=3650)
    except Exception as exc:  # noqa: BLE001
        print(f"[proactive] Offer 风险规则跳过：{type(exc).__name__}: {exc}")

    # —— 规则 5：数据质量（仅限已进入活跃流程但电话、邮箱都缺失，不扫未初筛的新投递）——
    try:
        _dq = conn.execute(
            """SELECT a.id, a.candidate_id, c.name, a.stage
               FROM applications a JOIN candidates c ON c.id = a.candidate_id
               WHERE COALESCE(c.archived_at,'')='' AND a.stage NOT IN ('新投递', '已结束')
                 AND COALESCE(c.phone_enc,'')='' AND COALESCE(c.email_enc,'')=''
               ORDER BY a.id ASC""").fetchall()
        for it in _dq:
            if not _room():
                break
            nm = it["name"] or f"候选人#{it['candidate_id']}"
            _propose_if_new(
                conn, tool="add_note",
                args={"application_id": int(it["id"]),
                      "note": "【资料补齐】档案缺少电话和邮箱，建议从简历原文或来源邮件补充联系方式。"},
                summary=f"{nm} 缺少电话和邮箱，建议补充联系方式",
                risk="低", dedup_key=f"missing_contact:app#{it['id']}",
                session_id=session_id, result=result, dedup_days=3650)
    except Exception as exc:  # noqa: BLE001
        print(f"[proactive] 数据质量规则跳过：{type(exc).__name__}: {exc}")

    result["created_count"] = len(result["created"])
    if result["created"]:
        # 一轮巡检留一条审计：能回答"这些提案是哪来的"
        db.add_audit(conn, "settings", "proactive", "scan", "",
                     f"系统巡检产出 {len(result['created'])} 条待确认提案"
                     f"（跳过 {result['skipped']} 条重复）",
                     "scheduler", "system")
    return result
