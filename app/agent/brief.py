"""每日待办摘要 + 优先级判断。

与"报表"的区别就在这里：不是把计数罗列给 HR 看，而是**让模型判断
「今天最该先处理哪件事」并说明理由**。计数谁都会数，判断才是价值。

模型不可用时**不硬编优先级**，而是退回一条明确的规则排序
（影响面 × 紧急度），并在结果里如实标注 `source="rule"`——
HR 需要知道这条建议是判断出来的还是排出来的。
"""

from __future__ import annotations

import json
from datetime import datetime

from .. import db

#: 摘要结构版本。凡是"字段含义/措辞"变动（例如分类标签与重要度分级）都要 +1，
#: 服务端据此判断"库里那份是不是旧结构"，旧的就重算，避免页面一直显示旧措辞。
BRIEF_VERSION = 6

#: 待办分类元信息：分类键 → (显示标签, 默认优先级, 默认动作类型)
CATEGORY_META = {
    "interview_flow": ("流程跟进", "high", "pipeline"),
    "tier_a": ("A 档优先", "high", "tier_a"),
    "pending_job": ("待归岗", "normal", "assign_job"),
    "info_missing": ("信息补全", "normal", "review"),
    "new_backlog": ("新投递积压", "normal", "screen_new"),
    "pending_confirm": ("待定档", "normal", "confirm_tier"),
}

_BRIEF_SYSTEM = (
    "你是企业人才库智能体的 HR 助手。下面是今天的待办统计与明细，"
    "请判断**今天最该先关注什么**，帮 HR 排优先级。"
    "要求：\n"
    "1) 只依据给出的数据，不要编造候选人或数字；\n"
    "2) **标题里必须写出具体是谁**（用数据里的真实姓名，1-3 个，多个用顿号），"
    "不要写『1 位候选人』『某候选人』这类没有信息量的说法；\n"
    "3) 优先考虑：影响面大（涉及多人/整批）、有明确截止压力、"
    "拖久了会造成损失（如关键流程停滞、投递久了失联）的事项；\n"
    "3.1) 首页不展示「A 档推荐 / 高分优先推进」类提醒，不要生成此类待办；\n"
    "4) priorities 最多 5 条，按该做的先后排序；"
    "能覆盖几类待办就列几条，不硬凑；\n"
    "5) 每条说清『做什么』和『为什么现在做』，不要复述统计数字；\n"
    "6) 你只给建议，不代替 HR 做任何决定。\n"
    "严格输出 JSON："
    '{"headline":"一句话：今天最该关注什么，**要带上姓名**（30字内）",'
    '"priorities":[{"title":"要做的事，**带上姓名**（20字内）",'
    '"why":"为什么现在做（30字内）",'
    '"action":"建议动作（20字内，如『建议核对并确认档位』）"}]}'
)


def _who(items: list[dict], limit: int = 3) -> str:
    """把"1 位候选人"换成**具体是谁**——HR 要的是能直接照着办事的名字。

    数量少时列全名；多时列前 3 个并带上总数（"张三、李四、王五 等 7 位"），
    既不啰嗦也不含糊。取不到姓名时返回空串，调用方退回原来的计数表述。
    """
    names = [str(i.get("name") or "").strip() for i in (items or [])]
    names = [n for n in names if n]
    if not names:
        return ""
    if len(names) <= limit:
        return "、".join(names)
    return "、".join(names[:limit]) + f" 等 {len(names)} 位"


def _cids(items: list[dict], limit: int = 8) -> list[int]:
    # 与 names 列表保持同序同长（只取有姓名的项，缺失 id 用 0 占位），避免芯片错位。
    out: list[int] = []
    for it in (items or []):
        if not it.get("name"):
            continue
        cid = it.get("candidate_id")
        try:
            n = int(cid) if cid is not None else 0
        except (TypeError, ValueError):
            n = 0
        out.append(n)
        if len(out) >= limit:
            break
    return out


def _rule_priorities(workload: dict) -> list[dict]:
    """规则降级：按「重要节点优先，次要待整理不漏掉」输出带分类标签的待办。"""
    c = workload["counts"]
    items = workload.get("items") or {}
    out: list[dict] = []

    if c.get("stuck"):
        _st = items.get("stuck") or []
        by_stage: dict[str, list[dict]] = {}
        for it in _st:
            sg = str(it.get("stage") or "流程中")
            by_stage.setdefault(sg, []).append(it)
        stage_order = [
            ("已发放offer", "跟进「{who}」的 Offer 签约", "Offer 已发放超期未签约，及时沟通避免拒签/流失", "打开档案发邮件或电话跟进签约"),
            ("已面试", "敲定「{who}」的面试结论", "面试已完成超期未定结论，拖久易流失意向候选人", "打开档案填写录用结论或发放 Offer"),
            ("待面试", "跟进「{who}」的面试安排", "进入待面试已超期，请确认是否已约面或记录反馈", "在投递管道核对面试进度"),
            ("初筛通过", "为「{who}」安排面试", "初筛通过已超期未约面，趁热推进避免流失", "打开投递管道安排面试或发邀请"),
        ]
        for sg, tpl, why, act in stage_order:
            grp = by_stage.get(sg)
            if not grp:
                continue
            who = _who(grp)
            out.append({
                "category": "interview_flow",
                "category_label": f"流程跟进 · {sg}",
                "priority": "high",
                "action_type": "pipeline",
                "stage": sg,
                "title": tpl.format(who=who) if who else f"跟进 {len(grp)} 位「{sg}」候选人",
                "why": f"{why}（超 {workload['stuck_days']} 天）",
                "action": act,
                "names": [i.get("name") for i in grp if i.get("name")][:8],
                "candidate_ids": _cids(grp),
                "count": len(grp),
            })

    # 首页不再生成「A 档优先 / 推荐推进」提醒（A 档数量仍保留在概览统计中）。
    if c.get("pending_job"):
        _pj = items.get("pending_job") or []
        who = _who(_pj)
        out.append({
            "category": "pending_job",
            "category_label": "待归岗",
            "priority": "normal",
            "action_type": "assign_job",
            "title": (f"给「{who}」指定岗位" if who
                      else f"为 {c['pending_job']} 条投递指定岗位"),
            "why": "未归岗的投递不会进入对应岗位的选拔流程",
            "action": "打开人才库采纳建议岗位或手动指定",
            "names": [i.get("name") for i in _pj if i.get("name")][:8],
            "candidate_ids": _cids(_pj),
            "count": c["pending_job"],
        })

    if c.get("needs_review"):
        _nr = items.get("needs_review") or []
        who = _who(_nr)
        out.append({
            "category": "info_missing",
            "category_label": "信息补全",
            "priority": "normal",
            "action_type": "review",
            "title": (f"补齐「{who}」的缺失字段" if who
                      else f"{c['needs_review']} 份简历有关键字段缺失"),
            "why": "姓名/年限/技能存在缺失，补齐后才能准确归岗与分析",
            "action": "进入待复核列表补充字段",
            "names": [i.get("name") for i in _nr if i.get("name")][:8],
            "candidate_ids": _cids(_nr),
            "count": c["needs_review"],
        })

    if c.get("new_backlog"):
        _nb = items.get("new_backlog") or []
        who = _who(_nb)
        out.append({
            "category": "new_backlog",
            "category_label": "新投递积压",
            "priority": "normal",
            "action_type": "screen_new",
            "title": (f"集中初筛「{who}」等积压新投递" if who
                      else f"有 {c['new_backlog']} 份新投递超 {workload['stuck_days']} 天未处理"),
            "why": f"停留「新投递」已超过 {workload['stuck_days']} 天，可批量初筛或归档清理",
            "action": "在人才库筛选「新投递」集中处理",
            "names": [i.get("name") for i in _nb if i.get("name")][:8],
            "candidate_ids": _cids(_nb),
            "count": c["new_backlog"],
        })

    if c.get("pending_confirm"):
        _pc = items.get("pending_confirm") or []
        who = _who(_pc)
        out.append({
            "category": "pending_confirm",
            "category_label": "待定档",
            "priority": "normal",
            "action_type": "confirm_tier",
            "title": (f"确认「{who}」的档位" if who
                      else f"确认 {c['pending_confirm']} 条待确认档位"),
            "why": "系统已给出建议档位，等待 HR 背书",
            "action": "打开人才库逐条确认档位",
            "names": [i.get("name") for i in _pc if i.get("name")][:8],
            "candidate_ids": _cids(_pc),
            "count": c["pending_confirm"],
        })

    return out[:10]


def _enrich_llm_priorities(raw_list: list[dict], workload: dict) -> list[dict]:
    """为模型生成的待办自动补全分类标签、阶段、重要度、操作类型和候选人 ID。"""
    items = workload.get("items") or {}
    name_to_cid: dict[str, int] = {}
    name_to_stage: dict[str, str] = {}
    for bucket in items.values():
        for it in (bucket or []):
            nm = str(it.get("name") or "").strip()
            if nm and it.get("candidate_id"):
                name_to_cid.setdefault(nm, int(it["candidate_id"]))
            if nm and it.get("stage"):
                name_to_stage.setdefault(nm, str(it["stage"]).strip())

    out: list[dict] = []
    for p in (raw_list or [])[:8]:
        if not isinstance(p, dict) or not p.get("title"):
            continue
        text = " ".join(str(p.get(k) or "") for k in ("title", "why", "action"))
        cat = str(p.get("category") or "").strip()
        # 首页不需要 A 档位推荐提醒：无论模型是否输出，直接过滤掉。
        if cat == "tier_a" or (cat not in CATEGORY_META
                               and any(k in text for k in ("A档", "A 档", "高分", "高匹配"))):
            continue
        if cat not in CATEGORY_META:
            if any(k in text for k in ("定岗", "归岗", "无岗位", "未定岗", "待指定岗位")):
                cat = "pending_job"
            elif any(k in text for k in ("面试", "Offer", "offer", "签约", "初筛通过", "停滞", "管道", "去留")):
                cat = "interview_flow"
            elif any(k in text for k in ("岗位", "归岗")):
                cat = "pending_job"
            elif any(k in text for k in ("缺失", "补齐", "补信息", "联系方式", "字段")):
                cat = "info_missing"
            elif "新投递" in text:
                cat = "new_backlog"
            else:
                cat = "interview_flow"
        label, default_prio, act_type = CATEGORY_META[cat]
        names = [str(x).strip() for x in (p.get("names") or []) if str(x).strip()]
        if not names:
            names = [nm for nm in name_to_cid if nm in text][:6]
        cids = [name_to_cid.get(nm, 0) for nm in names]
        stage = str(p.get("stage") or "").strip()
        if not stage and cat == "interview_flow":
            for nm in names:
                if name_to_stage.get(nm):
                    stage = name_to_stage[nm]
                    break
        if not stage and cat == "interview_flow":
            for st_kw in ("已面试", "待面试", "初筛通过", "已发放offer", "待入职"):
                if st_kw.lower() in text.lower():
                    stage = st_kw
                    break
        item = dict(p)
        item.setdefault("category", cat)
        item.setdefault("category_label", stage or label)
        item.setdefault("priority", default_prio)
        item.setdefault("action_type", act_type)
        if stage:
            item["stage"] = stage
        item["names"] = names
        item["candidate_ids"] = cids
        if names and not item.get("count"):
            item["count"] = len(names)
        out.append(item)
    return out


def _llm_priorities(workload: dict) -> dict | None:
    """让模型判断优先级。模型不可用返回 None（调用方退回规则排序）。"""
    from . import llm

    def _brief(items: list[dict], keys: list[str], limit: int = 8) -> list[dict]:
        return [{k: it.get(k) for k in keys}
                for it in (items or [])[:limit]]

    stats = dict(workload.get("counts") or {})
    stats.pop("high_score", None)
    payload = {
        "日期": f"{datetime.now():%Y-%m-%d}",
        "统计": stats,
        "停滞判定天数": workload["stuck_days"],
        "停滞投递": _brief(workload["items"]["stuck"],
                       ["name", "stage", "since", "job_title"]),
        "信息缺失": _brief(workload["items"]["needs_review"], ["name", "since"]),
        "待指定岗位": _brief(workload["items"]["pending_job"],
                        ["name", "score", "suggested_job_title"]),
    }
    try:
        r = llm.chat_json(_BRIEF_SYSTEM, json.dumps(payload, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001 — 简报不能因为模型挂了就出不来
        print(f"[brief] 模型判断失败，退回规则排序：{type(exc).__name__}: {exc}")
        return None
    if not isinstance(r, dict) or not r.get("priorities"):
        return None
    return r


def build(conn, stuck_days: int = 7, use_llm: bool = True) -> dict:
    """生成今日摘要（不落库；调用方决定是否保存）。"""
    workload = db.pending_workload(conn, stuck_days=stuck_days)
    stats = dict(workload["counts"])
    stats.pop("high_score", None)       # A 档推荐提醒不在首页待办中展示
    total = sum(stats.values())

    llm_out = _llm_priorities(workload) if use_llm else None
    if llm_out:
        priorities = _enrich_llm_priorities(llm_out.get("priorities") or [], workload)
        existing_cats = {p.get("category") for p in priorities}
        for rp in _rule_priorities(workload):
            if rp.get("category") not in existing_cats:
                priorities.append(rp)
                existing_cats.add(rp.get("category"))
        headline = (llm_out.get("headline") or "").strip()
        source = "llm"
    else:
        priorities = _rule_priorities(workload)
        source = "rule"
        headline = (priorities[0]["title"] if priorities else "今天没有待处理事项")

    if not total:
        headline = "今天没有待处理事项，人才库是干净的"
        priorities = []

    return {
        "date": f"{datetime.now():%Y-%m-%d}",
        "generated_at": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
        "brief_version": BRIEF_VERSION,
        "stuck_days": stuck_days,
        "stats": stats,
        "total": total,
        "headline": headline,
        "priorities": priorities,
        "source": source,
        "note": ("优先级由模型基于当前数据判断。" if source == "llm"
                 else "模型不可用，优先级按「影响面 × 紧急度」规则排序，"
                      "未经模型判断——仅供参考。"),
        "disclaimer": "本摘要只提示该看什么，不代替你做决定。",
    }


def build_and_save(conn, stuck_days: int = 7, use_llm: bool = True) -> dict:
    """生成并落库（按日期幂等覆盖）。"""
    payload = build(conn, stuck_days=stuck_days, use_llm=use_llm)
    db.save_brief(conn, payload["date"], payload)
    return payload
