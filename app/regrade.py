"""重新分析：岗位 JD（评分尺子）改动后，把该岗位下已有投递按新尺子重算一遍。

## 为什么从 `documents.raw_text` 重跑，而不是直接读库里的画像

`certificates`（证书加分项）、`unverified_skills`、`skill_detail`（技能证据）
这三样**都没有落库**——库里只有 `candidates` 的几列基础字段与 `candidate_skills` 的技能清单。
若只读库里的画像去重算，证书加分项会被当成"不存在"，
算出来分数凭空往下掉，看起来像"改了 JD 导致降档"，实际与 JD 无关，是画像被读残了。
所以这里统一从存库的简历原文重跑一次抽取，保证前后两次评分用的是**同一套画像口径**。

## 三条硬约束

1. **绝不覆盖 HR 已确认的结论**：`tier_final` 或状态为「已确认」的投递，
   只记差异、不改数据。系统只给建议，决定权在 HR。
2. **只走规则通道、不调模型**：可重复、可预期——不把"这台机器当时连不连得上模型"
   混进"改 JD 之后变成什么样"的结论里。若该投递当初是模型通道抽的，
   报告里会明确标注 `old_extract_mode`，让差异可解释。
3. **默认先看不改**：`apply=False` 是"预演"——只算差异、一个字都不写回库，
   让 HR 看完"谁变了、变成什么"再决定落不落地。写入时逐条留审计（含变更前后）。

## 输出

逐人给出 存储值 → 重算值（分数、系统建议档位），并列出变化原因（命中/缺失项、风险项），
外加一条汇总。界面据此展示"哪些人的建议档位变了"。整批重算一次写一条审计。
"""
from __future__ import annotations

import json
import sqlite3
import sys

from . import db, stages as stages_mod
from .pipeline.extract import extract
from .pipeline import tier as tier_mod
from .pipeline.tier import grade


def _reprofile(conn: sqlite3.Connection, doc_id: int | None, jd: dict) -> dict | None:
    """用简历原文重跑规则通道，得到与入库时同口径的画像。

    优先用投递指向的附件（`resume_doc_id`），取不到再退到该候选人最新一份有文本的附件；
    都没有文本返回 None（例如扫描件 PDF 解析失败），由调用方标为"无法重算"。
    """
    row = None
    if doc_id:
        row = conn.execute(
            "SELECT raw_text FROM documents WHERE id = ? AND raw_text IS NOT NULL",
            (doc_id,)).fetchone()
    if not row:
        return None
    text = row["raw_text"] if not isinstance(row, tuple) else row[0]
    if not (text or "").strip():
        return None
    try:
        return extract(text, jd, use_llm=False)
    except Exception:
        return None


def _major_of(conn: sqlite3.Connection, candidate_id) -> dict:
    """取候选人已归一的专业（v1.11）。没有就返回空 dict，调用方照旧。"""
    try:
        row = conn.execute("SELECT major_canonical, major_via FROM candidates WHERE id = ?",
                           (candidate_id,)).fetchone()
        return dict(row) if row else {}
    except Exception:                                       # noqa: BLE001
        return {}


def regrade_job(conn: sqlite3.Connection, job_id: int, jd: dict, tiers: dict,
                operator: str = "hr", role: str = "hr", apply: bool = True,
                use_llm: bool = True) -> dict:
    """把 `job_id` 下所有投递按当前 JD 重算系统建议。返回逐人差异报告。

    v1.12 口径：档位不再由规则打分决定，所以重算 = **学历门槛重判 + 重新问一次模型**。
    学历不达标直接判最差档（当前配置为 C，不问模型）；达标才调模型给 A/B/C。
    `apply=False` 为预演：完整算一遍差异，但**不写任何业务数据**，
    只留一条 `regrade_preview` 审计（"谁在何时看了这次重算的结果"本身值得留痕）。
    """
    apps = conn.execute(
        """SELECT a.*, c.name AS candidate_name, c.gender
           FROM applications a JOIN candidates c ON c.id = a.candidate_id
           WHERE a.job_id = ? AND COALESCE(c.archived_at, '') = ''
           ORDER BY a.id""", (job_id,)).fetchall()

    items: list[dict] = []
    changed = kept = no_text = 0

    for raw in apps:
        a = dict(raw)
        cand = _reprofile(conn, a.get("resume_doc_id"), jd)

        # HR 已确认的投递：只算差异、不动数据
        confirmed = bool(a.get("tier_final")) or (a.get("status") or "") == "已确认"

        if cand is None:
            no_text += 1
            items.append({
                "application_id": a["id"], "candidate_id": a.get("candidate_id"),
                "name": a.get("candidate_name"),
                "old_score": a.get("score"), "new_score": None,
                "old_tier": a.get("tier_suggested"), "new_tier": None,
                "tier_final": a.get("tier_final"), "kept": confirmed,
                "changed": False, "skipped": "简历原文不可用（解析失败或缺失），无法重算",
                "old_extract_mode": a.get("extract_mode"),
            })
            continue

        _mj = _major_of(conn, a.get("candidate_id"))
        if _mj.get("major_canonical"):
            cand["major_canonical"] = _mj["major_canonical"]
            cand["major_via"] = _mj.get("major_via") or "规则"
        # 按某个具体岗位重算它下面的投递：岗位明确 -> 学历门槛照常判（最差档）
        g = grade(cand, jd, job_confirmed=True)
        # **档位重算（v1.12）**：规则只给学历门槛结论（不达标判最差档），
        # 达标时再问一次模型——HR 改的是 JD/尺子，档位本就该跟着新要求重新判断。
        # 学历不达标就不问了：结论已定（最差档），省一次调用也避免模型把硬门槛"说上去"。
        tier_src = "学历门槛"
        _gate = tier_mod.edu_gate(cand, jd)
        if use_llm and not _gate.get("failed"):
            try:
                from .pipeline import analyze as analyze_mod

                cand["jd"] = jd
                _fit = analyze_mod.analyze_fit({**cand, "jd": jd}, jd)
                # 模型漏给档位时会单独追问一次（见 analyze.resolve_tier）
                _mt = analyze_mod.resolve_tier(cand, jd, _fit)
                # v1.24.15：裁决统一走 lock_tier（学历门槛唯一出口），
                # 不再在这里自己写 `if g["tier_suggested"] != "D"`。
                _new_tier, _src = tier_mod.lock_tier(g["tier_suggested"], _mt, _gate)
                if _new_tier and _new_tier != g["tier_suggested"]:
                    g["tier_suggested"] = _new_tier
                    tier_src = _src
                    g["reasons"] = ([f"{_src}判断建议 {_new_tier} 档"]
                                    + [x for x in (g.get("reasons") or [])])[:4]
            except Exception as exc:                           # noqa: BLE001
                print(f"[regrade_job] 模型重判档位失败，保留学历结论："
                      f"{type(exc).__name__}: {exc}", file=sys.stderr)
        old_tier, new_tier = a.get("tier_suggested"), g["tier_suggested"]
        old_score, new_score = a.get("score"), None            # v1.12 起不再有分数
        diff = (old_tier or "") != (new_tier or "")

        item = {
            "application_id": a["id"], "candidate_id": a.get("candidate_id"),
            "name": a.get("candidate_name"),
            "old_score": old_score, "new_score": new_score,
            "old_tier": old_tier, "new_tier": new_tier, "tier_source": tier_src,
            "tier_final": a.get("tier_final"), "kept": confirmed,
            "changed": bool(diff and not confirmed),
            "reasons": g["reasons"], "risks": g["risks"],
            "hits": g["hit"], "miss": g["miss"], "preferred_hit": g["preferred_hit"],
            "old_extract_mode": a.get("extract_mode"),
        }

        # 画像口径提示：当初走模型通道的，这次是规则通道重算，差异未必全来自 JD
        if (a.get("extract_mode") or "") not in ("", "heuristic"):
            item["note"] = (f"该投递当初由「{a['extract_mode']}」通道抽取，"
                            f"本次统一用规则通道重算，差异不全部来自 JD")

        if confirmed:
            kept += 1
            item["note"] = ((item.get("note") + "；" if item.get("note") else "")
                            + "HR 已确认该档位，本次只记录差异、不修改")
        elif diff:
            changed += 1
            if apply:
                conn.execute(
                    """UPDATE applications SET score = ?, tier_suggested = ?, needs_review = ?,
                       reasons = ?, risks = ?, hits = ?, miss = ?, preferred_hit = ?,
                       breakdown = ?, updated_at = ?
                       WHERE id = ?""",
                    (new_score, new_tier, 1 if g["needs_review"] else 0,
                     json.dumps(g["reasons"], ensure_ascii=False),
                     json.dumps(g["risks"], ensure_ascii=False),
                     json.dumps(g["hit"], ensure_ascii=False),
                     json.dumps(g["miss"], ensure_ascii=False),
                     json.dumps(g["preferred_hit"], ensure_ascii=False),
                     json.dumps(g["breakdown"], ensure_ascii=False),
                     db.now(), a["id"]))
                db.add_audit(conn, "application", str(a["id"]), "regrade",
                             f"{old_tier or '未判档'}",
                             f"JD 变更后重算为 {new_tier or '待分析'}（来源：{tier_src}）",
                             operator, role)
        items.append(item)

    conn.commit()

    # 档位发生变化的排在前面，便于 HR 只看重点
    items.sort(key=lambda x: (not x["changed"], x.get("name") or ""))

    summary = (f"按当前 JD 重算 {len(apps)} 条投递：{changed} 条建议档位"
               f"{'变化' if apply else '将变化'}、{kept} 条已确认未改动、"
               f"{no_text} 条无法重算")
    db.add_audit(conn, "job", str(job_id),
                 "regrade_batch" if apply else "regrade_preview", "",
                 summary, operator, role)

    return {
        "job_id": job_id, "total": len(apps), "changed": changed,
        "applied": bool(apply), "kept_hr_confirmed": kept, "cannot_regrade": no_text,
        "channel_note": ("学历门槛由规则重判、档位由模型重新判断"
                          + ("（本次未调模型：模型未启用）" if not use_llm else "")
                          + "；HR 已确认的档位不会被覆盖。"),
        "summary": summary,
        "items": items,
    }


# ============================================================
# C 方案：待指定投递的岗位建议（只建议、HR 确认才归岗）
# ============================================================

def route_pending(conn: sqlite3.Connection, tiers: dict, apply: bool = True,
                  operator: str = "system", role: str = "system",
                  use_llm: bool = True) -> dict:
    """给所有「待指定」投递补上**建议岗位**，并按该岗位的尺子重算系统建议（v1.12）。

    为什么需要它（而不是只靠入库时算）：
    - **存量数据**：早期入库的投递，`suggested_job_id` 是按"默认尺子打分最高"给的；
      加权打分已在 v1.12 删除，这些结论需要按新口径（模型判断）重刷一遍；
    - **岗位表变了**：新建了岗位、或改了某个岗位的 JD，"最像哪个岗位"就变了。

    v1.12 口径：**每份待指定简历调一次模型**判断最像哪个在招岗位（不再逐岗位打分——
    没有分数就无法排序，逐岗位"试算"无从比较）。模型说不出来 → 保持待指定、清掉旧建议，
    不硬凑一个岗位。**绝不覆盖 HR 已确认的档位**（`tier_final` 不动，只刷新"系统建议"）。
    `apply=False` 时只算不写（预演）。只对**尚未归岗**的投递生效。
    """
    from .pipeline import analyze as analyze_mod

    jobs = db.open_jobs_with_jd(conn)
    rows = conn.execute(
        "SELECT id, candidate_id, resume_doc_id, score, tier_suggested, suggested_job_id "
        "FROM applications WHERE job_id IS NULL ORDER BY id").fetchall()
    items: list[dict] = []
    changed = 0
    no_text = 0
    for r in rows:
        if not jobs:
            break
        # 先用默认尺子抽一次画像（只为让模型读懂这份简历），再问模型最像哪个岗位
        cand = _reprofile(conn, r["resume_doc_id"], jobs[0].get("jd") or {})
        if cand is None:
            no_text += 1
            items.append({"application_id": r["id"], "candidate_id": r["candidate_id"],
                          "name": None, "cannot_route": "简历原文不可用（未上传或解析失败）"})
            continue
        _mjc = _major_of(conn, r["candidate_id"])
        if _mjc.get("major_canonical"):
            cand["major_canonical"] = _mjc["major_canonical"]
            cand["major_via"] = _mjc.get("major_via") or "规则"
        pick = analyze_mod.suggest_job(cand, jobs) if use_llm else None
        j = next((x for x in jobs
                  if (x.get("title") or "").strip() == (pick or {}).get("title")), None)
        if j is not None:
            # 用该岗位的 JD 尺子重抽：技能词表来自岗位 JD，命中口径才与岗位一致
            cj = _reprofile(conn, r["resume_doc_id"], j["jd"]) or cand
            if _mjc.get("major_canonical"):
                cj["major_canonical"] = _mjc["major_canonical"]
                cj["major_via"] = _mjc.get("major_via") or "规则"
            cand = cj
            g = grade(cj, j["jd"], job_confirmed=False)
            usable = True
        else:
            # 模型未判断出岗位：保持待指定。档位无从判定——没有岗位门槛可比
            g = {"tier_suggested": None, "score": None,
                 "reasons": ["未归岗：模型未判断出对应岗位" if use_llm
                             else "未归岗：模型未启用，未做归岗判断"],
                 "risks": [], "hit": [], "miss": [], "preferred_hit": [],
                 "hit_detail": [], "breakdown": {}, "needs_review": False}
            usable = False
        name = conn.execute("SELECT name FROM candidates WHERE id = ?",
                            (r["candidate_id"],)).fetchone()
        moved = (r["suggested_job_id"] != (j["id"] if usable else None)
                 or (r["tier_suggested"] or "") != (g["tier_suggested"] or ""))
        if moved:
            changed += 1
        items.append({
            "application_id": r["id"], "candidate_id": r["candidate_id"],
            "name": (name["name"] if name else None),
            "before": {"job_id": r["suggested_job_id"], "tier": r["tier_suggested"]},
            "after": {"job_id": j["id"] if usable else None,
                      "title": (j or {}).get("title") or "",
                      "reason": (pick or {}).get("reason") or "",
                      "tier": g["tier_suggested"], "usable": usable},
            "considered": len(jobs)})
        if not apply:
            continue
        # 技能清单也要跟着这次归位刷新：识别用的词表变了（多了岗位 JD 的技能词），
        # 不刷新就会出现"命中 Java / Spring Boot，但技能栏里没有 Java"这种自相矛盾的档案
        if usable:
            try:
                from . import ingest as _ingest

                _ingest.persist_skills(conn, r["candidate_id"], cand, None)
            except Exception as exc:                           # noqa: BLE001
                # 不静默吞：技能没刷新会让档案自相矛盾，必须留痕（缺陷 #40 的教训）
                print(f"[route_pending] 技能刷新失败（归位结论不受影响）："
                      f"{type(exc).__name__}: {exc}", file=sys.stderr)
        cur = conn.execute(
            """UPDATE applications SET suggested_job_id = ?, suggested_job_reason = ?,
               score = ?, tier_suggested = ?,
               reasons = ?, risks = ?, hits = ?, miss = ?, preferred_hit = ?, breakdown = ?,
               updated_at = ? WHERE id = ? AND job_id IS NULL""",
            ((j["id"] if usable else None),
             ((pick or {}).get("reason") or None) if usable else None,
             g["score"], g["tier_suggested"],
             json.dumps(g["reasons"], ensure_ascii=False),
             json.dumps(g["risks"], ensure_ascii=False),
             json.dumps(g["hit"], ensure_ascii=False),
             json.dumps(g["miss"], ensure_ascii=False),
             json.dumps(g["preferred_hit"], ensure_ascii=False),
             json.dumps(g["breakdown"], ensure_ascii=False),
             db.now(), r["id"]))
        if (cur.rowcount or 0) != 1:
            # HR 在模型思考期间已经手动归岗：不要再用旧建议覆盖。
            continue
        if moved:
            _why = ((f"模型从 {len(jobs)} 个在招岗位中判断最像「{j['title']}」#{j['id']}"
                     + (f"（依据：{pick['reason']}）" if (pick or {}).get("reason") else ""))
                    if usable else
                    (f"模型未判断出对应岗位（在招 {len(jobs)} 个），保持待指定" if use_llm
                     else f"模型未启用，未做归岗判断（在招 {len(jobs)} 个），保持待指定"))
            db.add_audit(conn, "application", str(r["id"]), "route_suggest",
                         f"建议岗位 {r['suggested_job_id'] or '—'} / "
                         f"{r['tier_suggested'] if r['tier_suggested'] is not None else '—'}",
                         _why, operator, role)
    if apply:
        conn.commit()
    return {"ok": True, "applied": bool(apply), "total": len(items), "changed": changed,
            "cannot_route": no_text, "open_jobs": len(jobs),
            "note": ("按模型判断重算「建议岗位」；HR 已确认的档位不受影响。" if apply
                     else "预演：只算不写。"),
            "items": items}


def suggest_job_for_application(conn: sqlite3.Connection, candidate_id: int,
                                operator: str = "hr", role: str = "hr") -> dict:
    """为某位候选人的「待指定」投递**主动判断一次**建议岗位，并把结论落库（v1.13.2）。

    为什么必须落库、而不是每次展示时现算：模型判断一次要 6-8 秒且消耗 token，
    而"建议岗位"是看一眼就够的东西。原来的列表接口对没有存储结论的投递
    **每次打开人才库都现调一次模型**——HR 实测反馈「每次点击人才库页面都会重新调用模型，
    这完全没必要，应该存储」。现在改成：库里有结论就直接读（免费），
    想更新时点一次这个动作，结论落 `suggested_job_id` + `suggested_job_reason`。

    只处理**未归岗**的投递（已归岗不需要建议）。模型判断不出 →
    清掉旧建议并如实说明，由 HR 手动「指定岗位」。
    """
    from .pipeline import analyze as analyze_mod

    row = conn.execute(
        "SELECT id, resume_doc_id, job_id FROM applications WHERE candidate_id = ? "
        "ORDER BY COALESCE(applied_at,'') DESC, id DESC LIMIT 1", (candidate_id,)).fetchone()
    if not row:
        return {"ok": False, "error": "该候选人没有投递记录"}
    if row["job_id"]:
        return {"ok": False, "error": "该候选人已归岗，不需要建议岗位（改归岗请用「指定岗位」）"}
    jobs = db.open_jobs_with_jd(conn)
    if not jobs:
        return {"ok": False, "error": "还没有在招岗位，请先到「岗位管理」建一个岗位"}
    cand = _reprofile(conn, row["resume_doc_id"], jobs[0].get("jd") or {})
    if cand is None:
        return {"ok": False, "error": "简历原文不可用（未上传或解析失败），无法判断建议岗位"}
    _mj = _major_of(conn, candidate_id)
    if _mj.get("major_canonical"):
        cand["major_canonical"] = _mj["major_canonical"]
        cand["major_via"] = _mj.get("major_via") or "规则"
    pick = analyze_mod.suggest_job(cand, jobs)
    j = next((x for x in jobs
              if (x.get("title") or "").strip() == (pick or {}).get("title")), None)
    jid = j["id"] if j else None
    reason = ((pick or {}).get("reason") or "") if jid else ""
    _cur = conn.execute(
        "UPDATE applications SET suggested_job_id = ?, suggested_job_reason = ?, updated_at = ? "
        "WHERE id = ? AND job_id IS NULL", (jid, reason or None, db.now(), row["id"]))
    if (_cur.rowcount or 0) != 1:
        conn.rollback()
        return {"ok": False, "error": "该候选人已在判断期间被归岗，本次建议未写入"}
    db.add_audit(conn, "application", str(row["id"]), "suggest_job",
                 "（原建议已清空）" if not jid else f"建议岗位 {jid}",
                 (f"模型判断最像「{j['title']}」：{reason}" if jid
                  else "模型未能判断出对应岗位，保持待指定"),
                 operator, role)
    conn.commit()
    return {"ok": True, "job_id": jid, "title": (j or {}).get("title") or "",
            "reason": reason,
            "note": ("已判断并落库：下次打开人才库直接读库，不再调用模型" if jid
                     else "模型未能判断出对应岗位；可在卡片上手动「指定岗位」")}


def _conn_db_path(conn: sqlite3.Connection) -> str:
    """取连接对应的主库文件路径（后台分析线程要自己开连接）。

    `:memory:` 库返回空串——测试里不启动后台线程（没有文件、也没必要调模型）。
    """
    try:
        for r in conn.execute("PRAGMA database_list").fetchall():
            name = r["name"] if not isinstance(r, tuple) else r[1]
            path = r["file"] if not isinstance(r, tuple) else r[2]
            if name == "main":
                return str(path or "")
    except sqlite3.Error:
        pass
    return ""


def _queue_assign_analysis(conn: sqlite3.Connection, queue: list | None,
                           application_id: int, candidate_id: int,
                           job_id: int) -> bool:
    """归岗后安排一次「按新岗位 JD」的模型重算（v6.6.11）。

    `queue is not None`：批量调用方（bulk_assign_job / bulk_initial_pass）
    先收集，循环结束统一排一次，避免逐人起线程；
    否则单条归岗立即排后台（不阻断接口返回）。
    """
    entry = {"candidate_id": candidate_id, "application_id": application_id,
             "job_id": job_id}
    if queue is not None:
        queue.append(entry)
        return True
    try:
        from . import ingest as _ingest

        path = _conn_db_path(conn)
        if not path:
            return False
        return _ingest.spawn_assign_analysis(path, [entry]) > 0
    except Exception as exc:                               # noqa: BLE001
        print(f"[assign_job] 安排自动分析失败（归岗本身已完成）："
              f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return False


def bulk_initial_pass(conn: sqlite3.Connection, candidate_ids: list[int],
                      tiers: dict, operator: str = "hr", role: str = "hr") -> dict:
    """批量：采纳建议岗位（如果有）+ 推进到「初筛通过」。

    规则（业务方 2026-11-04）：
      · 先看候选人**最新一条投递**；
      · 未归岗且有建议岗位 → 采纳建议并重算（assign_job，写审计）；
      · 未归岗且无建议岗位 → **仍然推进**到初筛通过，但在结果里单列
        `no_suggestion`，提醒 HR 后续指定岗位（不替 HR 猜岗位）；
      · 已在「初筛通过」或更后 → 不动阶段；如果未归岗且有建议，仍会补归岗；
      · 已是该建议岗位/已归岗 → 不重复写。
    逐条用现有 `assign_job` / `set_application_stage`，所以权限、审计、必填校验
    与单条操作完全同一条路径，不另写一套写库逻辑。
    """
    order = stages_mod.all_stages()
    try:
        first_idx = order.index("初筛通过")
    except ValueError:
        first_idx = 1
    out = {"advanced": 0, "assigned": 0, "no_suggestion": 0,
           "already_passed": 0, "failed": 0, "analysis_queued": 0, "items": []}
    _analysis_q: list[dict] = []          # v6.6.11：归岗后统一排后台重算
    terminal = set(stages_mod.terminal_stages())
    seen: set[int] = set()
    for _cid in candidate_ids or []:
        try:
            cid = int(_cid)
        except (TypeError, ValueError):
            out["failed"] += 1
            continue
        if cid in seen:
            continue
        seen.add(cid)
        try:
            rows = conn.execute(
                """SELECT a.*, c.name AS candidate_name, c.archived_at AS archived_at
                   FROM applications a
                   JOIN candidates c ON c.id = a.candidate_id
                   WHERE a.candidate_id = ?
                   ORDER BY COALESCE(a.applied_at,'') DESC, a.id DESC""",
                (cid,)).fetchall()
            if not rows:
                out["failed"] += 1
                out["items"].append({"candidate_id": cid, "status": "failed",
                                     "reason": "没有投递记录"})
                continue
            # 优先取**最新一条未结束**的投递：最新投递已结束时，不要漏掉仍在流程中的
            # 上一条（多投递候选人是本项目的常态）。
            _rows = [dict(r) for r in rows]
            _inflight = [r for r in _rows
                         if stages_mod.normalize_stage(r.get("stage")) not in terminal]
            a = _inflight[0] if _inflight else _rows[0]
            cur_stage = stages_mod.normalize_stage(a.get("stage"))
            item = {"candidate_id": cid, "application_id": a["id"],
                    "name": a.get("candidate_name") or "",
                    "before_stage": a.get("stage") or "", "assigned_job": None,
                    "advanced": False, "status": ""}
            if a.get("archived_at"):
                out["already_passed"] += 1
                item["status"] = "already_passed"
                item["reason"] = "已归档，未改动"
                out["items"].append(item)
                continue
            # 已结束的投递不再回退/归岗：批量按钮只服务“还没走完初筛”的人
            if cur_stage in terminal:
                out["already_passed"] += 1
                item["status"] = "already_passed"
                item["reason"] = "已结束，未改动"
                out["items"].append(item)
                continue
            # 1) 未归岗：优先采纳建议岗位（不猜、不硬塞）
            if not a.get("job_id"):
                sjid = a.get("suggested_job_id")
                if sjid:
                    job = db.get_job(conn, int(sjid))
                    if job:
                        r = assign_job(conn, int(a["id"]), int(sjid),
                                       job.get("jd_json") or {}, tiers, operator, role,
                                       analysis_queue=_analysis_q)
                        if r.get("error"):
                            # 建议岗位已停用/已删除等：**不阻断推进**，
                            # 当作“没有可用建议”处理，让 HR 之后手工指定。
                            out["no_suggestion"] += 1
                            item["reason"] = f"建议岗位不可用（{r['error']}），已推进未归岗"
                        else:
                            out["assigned"] += 1
                            item["assigned_job"] = job.get("title") or f"#{sjid}"
                    else:
                        out["no_suggestion"] += 1
                        item["reason"] = "建议岗位已不存在，已推进未归岗"
                else:
                    out["no_suggestion"] += 1
                    item["reason"] = "没有建议岗位，已推进但未归岗"
            # 2) 推进阶段：只在「初筛通过」之前推进；已通过/更后不动
            if cur_stage in order and order.index(cur_stage) < first_idx:
                try:
                    db.set_application_stage(
                        conn, int(a["id"]), "初筛通过", None,
                        operator=operator, role=role)
                    out["advanced"] += 1
                    item["advanced"] = True
                    if not item["status"]:
                        item["status"] = "advanced"
                except ValueError as exc:
                    out["failed"] += 1
                    item["status"] = "failed"
                    item["reason"] = str(exc)
            else:
                out["already_passed"] += 1
                if not item["status"]:
                    item["status"] = "already_passed"
            out["items"].append(item)
        except Exception as exc:                                 # noqa: BLE001
            # 单个人失败不拖垮整批；前面已提交的保持提交（逐条审计）。
            out["failed"] += 1
            out["items"].append({"candidate_id": cid, "status": "failed",
                                 "reason": f"{type(exc).__name__}: {exc}"})
    if seen:
        db.add_audit(conn, "application", "bulk", "bulk_initial_pass", "",
                     (f"{len(seen)} 人：推进 {out['advanced']}，采纳建议岗位 "
                      f"{out['assigned']}，无可用建议 {out['no_suggestion']}，"
                      f"跳过/已过 {out['already_passed']}，失败 {out['failed']}"),
                     operator, role)
    # v6.6.11：批量归岗的分析统一在最后排一次（逐人起线程会把模型调用打满）
    if _analysis_q:
        try:
            from . import ingest as _ingest

            _path = _conn_db_path(conn)
            if _path:
                out["analysis_queued"] = _ingest.spawn_assign_analysis(_path, _analysis_q)
        except Exception as exc:                           # noqa: BLE001
            print(f"[bulk_initial_pass] 安排自动分析失败（推进结果不受影响）："
                  f"{type(exc).__name__}: {exc}", file=sys.stderr)
    return out


def assign_job(conn: sqlite3.Connection, application_id: int, job_id: int,
               jd: dict, tiers: dict, operator: str = "hr", role: str = "hr",
               analysis_queue: list | None = None) -> dict:
    """把投递归到 HR 指定的岗位（**归岗 / 改岗位通用**），并按该岗位 JD 重算系统建议。

    v1.13.3：**支持改岗位**（原来只允许「待指定 → 归岗」，已归岗的再归会被拒）。
    为什么改：HR 明确要求"给每个人一个修改岗位的按钮"——识别错、或人换了方向，
    都需要改归属；只报错不给改，等于逼 HR 去绕（实测反馈）。
    改岗位时同样重算建议档位与技能清单，并写审计（记下"从哪改到哪"）。
    HR 已确认的档位（tier_final）不受影响——重算只更新「系统建议」字段。

    v6.6.11：归岗/改岗位后**自动触发一次大模型分析**（按新岗位 JD 重判档位）。
    规则通道只能判学历门槛，档位本来就要模型给；不触发分析，归岗后档位为空，
    界面就会把早就分析过的人显示成「待分析」——用户明确指出这是错的。
    分析在后台跑（`analysis_queue` 由批量调用方收集后统一排），不阻断归岗返回。
    """
    row = conn.execute("SELECT * FROM applications WHERE id = ?",
                       (application_id,)).fetchone()
    if not row:
        return {"error": "未找到该投递"}
    a = dict(row)
    old_job_id = a.get("job_id")
    if old_job_id == job_id:
        return {"ok": True, "application_id": application_id, "job_id": job_id,
                "job_title": "", "note": "该投递已经属于这个岗位，未做改动", "unchanged": True}
    old_title = ""
    if old_job_id:
        _oj = conn.execute("SELECT title FROM jobs WHERE id = ?", (old_job_id,)).fetchone()
        old_title = (_oj["title"] if _oj else f"#{old_job_id}")
    jrow = conn.execute("SELECT title, active FROM jobs WHERE id = ?",
                        (job_id,)).fetchone()
    if not jrow:
        return {"error": "未找到该岗位"}
    if not jrow["active"]:
        return {"error": "该岗位已停用，不再接收归岗"}

    cand = _reprofile(conn, a.get("resume_doc_id"), jd)
    note = ""
    if cand is None:
        # 原文不可用（解析失败）：归岗照做（HR 的决定），但不重算，如实标出来。
        # v1.24.9：数据库仍用 needs_review 这一个字段承载（不改表结构、避免迁移风险），
        # **界面按parse_ok 区分显示**——parse_ok=0 显示"简历读不出"，
        # parse_ok=1 但字段缺失才显示"缺：年限、技能"。这里写 1 表示"需要人处理"。
        conn.execute("UPDATE applications SET job_id = ?, suggested_job_id = NULL, "
                     "needs_review = 1, updated_at = ? WHERE id = ?",
                     (job_id, db.now(), application_id))
        note = "简历原文不可用（未上传或解析失败），已归岗但未重算，请查看原件或重新导入"
        after = f"归到 {jrow['title']}（未重算：原文不可用）"
    else:
        # 归岗后重算：岗位是 HR 明确指定的 -> 学历门槛照常判
        g = grade(cand, jd, job_confirmed=True)
        # 技能清单要跟这次重算一起写库：命中用的是"本体词表 + 该岗位 JD 词表"抽出来的技能，
        # 不刷新就会出现「命中里写着 Java / Spring Boot，技能栏里却没有 Java」的
        # 自相矛盾档案。**这类"结论更新了、证据没跟上"的不一致，比算错更难发现**，
        # 所以不放在 except: pass 里静默吞掉，失败要打到 stderr 留痕（见缺陷 #40 的教训）。
        try:
            from . import ingest as _ingest

            _ingest.persist_skills(conn, a["candidate_id"], cand, a.get("resume_doc_id"))
        except Exception as exc:                               # noqa: BLE001
            print(f"[assign_job] 技能清单刷新失败（归岗结论不受影响）："
                  f"{type(exc).__name__}: {exc}", file=sys.stderr)
        conn.execute(
            """UPDATE applications SET job_id = ?, suggested_job_id = NULL, score = ?,
               tier_suggested = ?,
               needs_review = ?, reasons = ?, risks = ?, hits = ?, miss = ?,
               preferred_hit = ?, breakdown = ?, updated_at = ?
               WHERE id = ?""",
            (job_id, g["score"], g["tier_suggested"], 1 if g["needs_review"] else 0,
             json.dumps(g["reasons"], ensure_ascii=False),
             json.dumps(g["risks"], ensure_ascii=False),
             json.dumps(g["hit"], ensure_ascii=False),
             json.dumps(g["miss"], ensure_ascii=False),
             json.dumps(g["preferred_hit"], ensure_ascii=False),
             json.dumps(g["breakdown"], ensure_ascii=False),
             db.now(), application_id))
        tier_text = g['tier_suggested'] if g.get('tier_suggested') is not None else '—'
        score_text = g['score'] if g.get('score') is not None else '—'
        after = f"归到 {jrow['title']}，按岗位 JD 重算建议为 {tier_text}（{score_text}）"
    conn.commit()
    # 审计要能分清"归岗"与"改岗位"：改岗位属于**人工纠正**，不是首次归位
    _action = "reassign_job" if old_title else "assign_job"
    db.add_audit(conn, "application", str(application_id), _action,
                 (f"原岗位 {old_title}" if old_title else "岗位未指定"), after, operator, role)
    conn.commit()
    # v6.6.11：归岗后按新岗位自动重算档位（后台、不阻断返回）。
    # 没有 JD 或原文不可用时不必排队：模型没有尺子/材料，跑也出不了档位。
    _queued = bool(cand is not None and jd
                   and _queue_assign_analysis(conn, analysis_queue, application_id,
                                              int(a["candidate_id"]), int(job_id)))
    return {"ok": True, "application_id": application_id, "job_id": job_id,
            "job_title": jrow["title"], "old_job_title": old_title,
            "changed": True, "note": note, "analysis_queued": _queued}


def unassign_job(conn: sqlite3.Connection, application_id: int,
                 operator: str = "hr", role: str = "hr") -> dict:
    """取消归岗：把投递归还「未归岗」，**不删档案、不改阶段、不动 HR 已定档**。

    只清岗位相关的系统结论（job_id / suggested_job_id / score / tier_suggested /
    hits / miss / risks / reasons 等），否则档案会继续显示“已归岗到 X”的旧结论。
    简历原文、投递、附件、阶段、备注、tier_final 全部保留。
    """
    row = conn.execute(
        "SELECT a.*, c.name AS candidate_name FROM applications a "
        "LEFT JOIN candidates c ON c.id = a.candidate_id WHERE a.id = ?",
        (application_id,)).fetchone()
    if not row:
        return {"error": "未找到该投递"}
    a = dict(row)
    old_job_id = a.get("job_id")
    if not old_job_id:
        return {"ok": True, "application_id": application_id,
                "unchanged": True, "note": "该投递本来就没有归岗，未做改动"}
    jrow = conn.execute("SELECT title FROM jobs WHERE id = ?", (old_job_id,)).fetchone()
    old_title = (jrow["title"] if jrow else f"#{old_job_id}")
    conn.execute(
        """UPDATE applications
           SET job_id = NULL, suggested_job_id = NULL, score = NULL,
               tier_suggested = NULL, needs_review = 1,
               reasons = NULL, risks = NULL, hits = NULL, miss = NULL,
               preferred_hit = NULL, breakdown = NULL, updated_at = ?
           WHERE id = ?""",
        (db.now(), application_id))
    conn.commit()
    db.add_audit(conn, "application", str(application_id), "unassign_job",
                 f"原岗位 {old_title}", "未归岗（保留档案/阶段/HR 定档）",
                 operator, role)
    conn.commit()
    return {"ok": True, "application_id": application_id,
            "candidate_id": a.get("candidate_id"),
            "candidate_name": a.get("candidate_name") or "",
            "old_job_title": old_title, "job_id": None,
            "changed": True,
            "note": f"已取消归岗（原岗位「{old_title}」）；档案、阶段和 HR 定档未改动。"}


def refresh_skills(conn: sqlite3.Connection, operator: str = "hr", role: str = "hr",
                   apply: bool = True) -> dict:
    """按「对应岗位」刷新技能清单——**只为修数据，不动档位与分数**（v1.6）。

    为什么单独需要它：技能是按「本体词表 + 该岗位 JD 词表」抽取的，而刷新动作原先
    只挂在「待指定 → 归岗」那一步上（`route_pending` 只管 `job_id IS NULL`；
    `assign_job` 早期版本漏了刷新）。于是**已归岗的投递**技能栏会停在旧口径上，
    出现"命中里有 Java、技能栏里没有 Java"的自相矛盾（缺陷 #47）。

    本函数以候选人「对应岗位」（已归岗 > 建议岗位）为准重跑一次规则抽取并写技能表，
    `score` / `tier_suggested` / `hits` 等**结论字段一律不动**——它们是 HR 看过的结论，
    修数据不该顺手改结论。幂等：`link_skill` 走 ON CONFLICT DO UPDATE。
    """
    rows = conn.execute(
        """SELECT id, candidate_id, job_id, suggested_job_id, resume_doc_id
           FROM applications ORDER BY id""").fetchall()
    refreshed = 0
    skills_written = 0
    skipped: list[dict] = []
    for r in rows:
        jid = r["job_id"] or r["suggested_job_id"]
        if not jid:
            skipped.append({"application_id": r["id"], "why": "无对应岗位（未归岗且无建议）"})
            continue
        jd = db.job_of(conn, jid)
        if not jd:
            skipped.append({"application_id": r["id"], "why": f"岗位 #{jid} 没有 JD"})
            continue
        cand = _reprofile(conn, r["resume_doc_id"], jd)
        if cand is None:
            skipped.append({"application_id": r["id"], "why": "简历原文不可用（未上传或解析失败）"})
            continue
        if apply:
            from . import ingest as _ingest

            stat = _ingest.persist_skills(conn, r["candidate_id"], cand, r["resume_doc_id"])
            skills_written += int(stat.get("verified", 0)) + int(stat.get("unverified", 0))
        refreshed += 1
    if apply:
        conn.commit()
        db.add_audit(conn, "candidate", "*", "refresh_skills", "",
                     f"按「对应岗位」刷新了 {refreshed} 条投递的技能清单"
                     f"（技能 {skills_written} 项；档位与分数未改动）", operator, role)
    return {"ok": True, "applied": bool(apply), "refreshed": refreshed,
            "skills_written": skills_written, "skipped": skipped}


def bulk_assign_job(conn, candidate_ids: list[int], job_id: int, tiers: dict,
                    operator: str = "hr", role: str = "hr") -> dict:
    """批量归岗：把勾选的候选人统一归到指定岗位。

    口径与单条「指定岗位」完全一致（都走 `assign_job`），只是逐人调用：
      · 取每人**所有「待指定」的在流程投递**（没有待指定时退回最新一条）；
      · 已归档 / 已结束的跳过，不硬改；
      · 已在该岗位的计为 `unchanged`，不重复写审计；
      · 单人失败不拖垮整批，最后写一条批次审计。
    """
    job = db.get_job(conn, int(job_id))
    if not job:
        return {"ok": False, "error": f"未找到岗位 #{job_id}"}
    if not job.get("active"):
        return {"ok": False, "error": "该岗位已停用，不能归岗"}
    jd = job.get("jd_json") or {}
    out = {"assigned": 0, "unchanged": 0, "skipped": 0, "failed": 0,
           "analysis_queued": 0, "items": []}
    _analysis_q: list[dict] = []          # v6.6.11：归岗后统一排后台重算
    terminal = set(stages_mod.terminal_stages())
    seen: set[int] = set()
    for _cid in candidate_ids or []:
        try:
            cid = int(_cid)
        except (TypeError, ValueError):
            out["failed"] += 1
            continue
        if cid in seen:
            continue
        seen.add(cid)
        try:
            rows = conn.execute(
                """SELECT a.*, c.name AS candidate_name, c.archived_at AS archived_at
                   FROM applications a JOIN candidates c ON c.id = a.candidate_id
                   WHERE a.candidate_id = ?
                   ORDER BY COALESCE(a.applied_at,'') DESC, a.id DESC""",
                (cid,)).fetchall()
            if not rows:
                out["failed"] += 1
                out["items"].append({"candidate_id": cid, "status": "failed",
                                     "reason": "没有投递记录"})
                continue
            _rows = [dict(r) for r in rows]
            _inflight = [r for r in _rows
                         if stages_mod.normalize_stage(r.get("stage")) not in terminal]
            # 2026-11-16：批量归岗要把这个人**所有「待指定」的在流程投递**都归过去，
            # 不能只取最新一条——多投递候选人很常见，最新一条可能已经归岗，
            # 更早那条仍停在「待指定」，旧逻辑会把它漏掉。
            _targets = [r for r in _inflight if not r.get("job_id")]
            if not _targets:
                _targets = [_inflight[0]] if _inflight else []
            if not _targets:
                out["skipped"] += 1
                out["items"].append({"candidate_id": cid, "status": "skipped",
                                     "reason": "没有在流程中的投递"})
                continue
            for a in _targets:
                item = {"candidate_id": cid, "application_id": a["id"],
                        "name": a.get("candidate_name") or "", "status": ""}
                if a.get("archived_at"):
                    out["skipped"] += 1
                    item["status"] = "skipped"
                    item["reason"] = "已归档，未改动"
                    out["items"].append(item)
                    continue
                if stages_mod.normalize_stage(a.get("stage")) in terminal:
                    out["skipped"] += 1
                    item["status"] = "skipped"
                    item["reason"] = "投递已结束，未改动"
                    out["items"].append(item)
                    continue
                r = assign_job(conn, int(a["id"]), int(job_id), jd, tiers,
                               operator, role, analysis_queue=_analysis_q)
                if r.get("error"):
                    out["failed"] += 1
                    item["status"] = "failed"
                    item["reason"] = r["error"]
                elif r.get("unchanged"):
                    out["unchanged"] += 1
                    item["status"] = "unchanged"
                else:
                    out["assigned"] += 1
                    item["status"] = "assigned"
                    item["job_title"] = r.get("job_title") or job.get("title")
                out["items"].append(item)
        except Exception as exc:                                 # noqa: BLE001
            out["failed"] += 1
            out["items"].append({"candidate_id": cid, "status": "failed",
                                 "reason": f"{type(exc).__name__}: {exc}"})
    if seen:
        db.add_audit(conn, "application", "bulk_assign_job", "bulk_assign_job", "",
                     f"{len(seen)} 人 → 「{job.get('title') or job_id}」："
                     f"归岗 {out['assigned']}，已在该岗位 {out['unchanged']}，"
                     f"跳过 {out['skipped']}，失败 {out['failed']}",
                     operator, role)
    # v6.6.11：批量归岗后统一排一次自动重算（不阻断返回）
    if _analysis_q:
        try:
            from . import ingest as _ingest

            _path = _conn_db_path(conn)
            if _path:
                out["analysis_queued"] = _ingest.spawn_assign_analysis(_path, _analysis_q)
        except Exception as exc:                           # noqa: BLE001
            print(f"[bulk_assign_job] 安排自动分析失败（归岗结果不受影响）："
                  f"{type(exc).__name__}: {exc}", file=sys.stderr)
    return out
