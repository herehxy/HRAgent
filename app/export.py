"""导出数据组装（v1.29）：**一份名单、一套列、一个入口**。

业务方 2026-10-15 定调：「无论什么时候导出都是一个按钮入口」，表格字段固定为那 13 列；
**没进行到对应阶段的人，字段不填、用 `—` 标识；进行到该阶段的自动填好**。
所以这里只有**一张表**（候选人名单），不再是"已面试人员表 + 初筛通过表"两张。

**口径逐条钉死（这一层最容易错）**

1. **行集 = 全部候选人（含归档）**，按当前筛选条件过滤。
   归档的人**必须在里面**：「不录用 /拒签 → 已结束 → 自动归档」之后他们就从人才库
   看不见了，而这恰恰是「是否录用」列里最该出现的一批 —— 漏了他们，这张表只剩好消息。
   （之前分两张表时"已面试表"已含归档、"初筛通过表"不含；合成一张就没这个分歧了。）

2. **列固定 13 列，不随阶段变化。** 没走到的阶段给 `—`（不是空单元格 ——
   空着分不清"系统确认这里没有"与"导出漏了/串列了"）。

3. 哪些列在什么阶段才有值：
   · 姓名 / 学校 / 学历 / 电话 —— 一直有
   · 面试单位 —— **初筛通过登记时**就有了（进入待面试前必填），所以早于面试就有值
   · 面试日期 / 面试方式 —— 发面试邀请时回写
   · 是否录用 —— 由 (阶段, 结论) **推导**（`stages.verdict`），不另存字段，
     与界面显示同一口径
   · 录用函发送时间 —— 发录用函那一刻系统写
   · 签约时间 / 入职最后期限 / 入职情况 —— 人事处手工登记

4. **固定排序**：阶段顺序 → 投递时间倒序 → id。同一份数据每次导出顺序一致，
   拿两份表能直接比对"这周新增/变化了谁"。
"""
from __future__ import annotations

import os
from datetime import datetime

from . import paths as _paths
from . import stages as stages_mod
from . import xlsx as xlsx_mod

EMPTY = xlsx_mod.EMPTY

#: 人事处 2026-10-15 指定的 13 列，**顺序即列序**（不要擅自调整、不要按阶段增减）
ROSTER_COLS = ["序号", "面试日期", "面试单位", "姓名", "学校", "学历",
               "面试方式", "电话", "是否录用", "录用函发送时间",
               "签约时间", "入职最后期限", "入职情况"]

#: 旧名保留别名：外部脚本/已发的判据可能还引用它（指向同一份列定义，别分叉）
INTERVIEWED_COLS = ROSTER_COLS


def _v(val) -> str:
    """空值 → `—`（唯一出口，不许各写一份 `or "—"`）。"""
    s = "" if val is None else str(val).strip()
    return s if s and s != EMPTY else EMPTY


def preview_payload(headers, rows, *, total: int | None = None,
                    max_rows: int = 20, title: str = "") -> dict:
    """导出文件的轻量预览结构（仅前 max_rows 行，供对话内先确认再下载）。"""
    hdr = [str(x) for x in (headers or [])]
    raw_rows = list(rows or [])
    sliced = []
    for row in raw_rows[:max(1, int(max_rows))]:
        vals = []
        for cell in list(row)[:len(hdr)]:
            vals.append("" if cell is None else str(cell))
        sliced.append(vals)
    total_n = len(raw_rows) if total is None else int(total)
    return {
        "title": str(title or ""),
        "headers": hdr,
        "rows": sliced,
        "total": total_n,
        "truncated": total_n > len(sliced),
        "max_rows": int(max_rows),
    }


def _phone(c: dict) -> str:
    """从库里解出明文电话；解不开/没有都给 `—`。

    ⚠️ 演示库里 phone_enc 被 `strip_pii` 清空了（随包不含 PII 主密钥，
    密文在收件人机器上也解不开）——那种情况返回 `—`，不是一串乱码。
    """
    from .crypto import decrypt
    try:
        return _v(decrypt(c.get("phone_enc")))
    except Exception:                                   # noqa: BLE001
        return EMPTY


#: 只从“较早的正向投递”合并**录用结论相关**字段。
#: 阶段/面试日期/面试单位等**当前流程字段绝不能覆盖**：否则 HR 按“待面试 +
#: 3 月 10 日 + 新单位”筛出来的人，表里却显示旧 offer 的“1 月 5 日 + 老单位”，
#: 筛选口径与展示自相矛盾（已由并发复审复现）。
_ROSTER_POSITIVE_FIELDS = (
    "offer_sent_at", "signed_at", "onboard_deadline", "onboard_status",
)


def _apply_positive_outcomes(conn, items: list[dict], db_mod) -> None:
    """多人多投时，让**较早的拟录用/offer/签约**不被最新一次普通投递盖掉。

    `list_candidates` 每人只带“最新一次投递”。一个人先投 A 岗拿到 offer/签约，
    后来又投了 B 岗（新投递），名单原来只看 B 岗 → “是否录用/签约时间”全是空，
    年度统计就少了一个已签约的人。这里只挑**正向结论**（拟录用/已发放offer/
    已签约）覆盖；不拿“不录用/拒签”覆盖，否则会误伤另一个仍在流程中的岗位。
    筛选条件仍按最新一次投递计算，这是导出入口原有口径。
    """
    if not items:
        return
    ids = [int(i.get("id") or 0) for i in items if i.get("id") is not None]
    if not ids:
        return
    best: dict[int, tuple[tuple, dict]] = {}
    # SQLite 的 SQL 变量上限通常 999；1100 人的库直接 IN 会报
    # "too many SQL variables"。按 500 一批查询，避免导出在千人库上直接失败。
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        marks = ",".join("?" * len(chunk))
        rows = conn.execute(
            f"""SELECT id, candidate_id, stage, outcome, signed_at, offer_sent_at,
                       interview_date, interview_unit, interview_slot, interview_mode,
                       interview_place, interviewed_at, onboard_deadline,
                       onboard_status, hire_unit, sign_status, applied_at
                 FROM applications
                 WHERE candidate_id IN ({marks})
                   AND (COALESCE(signed_at,'') != ''
                        OR COALESCE(offer_sent_at,'') != ''
                        OR stage = '已发放offer'
                        OR outcome IN ('已签约', '拟录用'))""",
            chunk).fetchall()
        for row in rows:
            d = dict(row)
            ss = db_mod.effective_sign_status(d)
            # 旧投递后来被拒签/毁约的，不能再作为“正向结论”来源：
            # outcome=拟录用、offer_sent_at 仍在，但人已经拒了。
            if ss in ("拒签", "毁约"):
                continue
            if stages_mod.verdict(d.get("stage"), d.get("outcome"), ss) == "不录用":
                continue
            if ss == "已签约" or d.get("signed_at"):
                prio = 3
            elif d.get("offer_sent_at") or d.get("stage") == "已发放offer":
                prio = 2
            elif d.get("outcome") == "拟录用":
                prio = 1
            else:
                continue
            cid = int(d.get("candidate_id") or 0)
            key = (prio, str(d.get("applied_at") or ""), int(d.get("id") or 0))
            if cid not in best or key > best[cid][0]:
                best[cid] = (key, d)
    for item in items:
        # 最新一次投递本身是“不录用”（拒签/毁约/不录用）时，保留它：
        # 不能用较早的“好消息”盖掉后来实际发生的拒绝。
        # 若最新一次是正向结论（拟录用/offer），仍允许较早的“已签约”补上
        # 录用函/签约时间，但绝不覆盖阶段和面试字段。
        if stages_mod.verdict(item.get("stage"), item.get("outcome"),
                              db_mod.effective_sign_status(item)) == "不录用":
            continue
        got = best.get(int(item.get("id") or 0))
        if not got:
            continue
        d = got[1]
        for k in _ROSTER_POSITIVE_FIELDS:
            if k in d:
                item[k] = d[k]
        item["_roster_verdict"] = (stages_mod.verdict(
            d.get("stage"), d.get("outcome"), db_mod.effective_sign_status(d))
            or "拟录用")


def build_roster(conn, *, operator: str = "HR", role: str = "hr",
                 include_archived: bool = True, candidate_ids: list[int] | None = None,
                 **filters) -> tuple[list[str], list[list], set[int], int]:
    """候选人名单（固定 13 列）。返回 `(headers, rows, text_cols, n)`。

    `include_archived=True`（默认）：**归档的人也在表里**。业务方 2026-10-15 明确要求 ——
    自动归档之后他们从人才库消失了，而这恰恰是「是否录用」列最该出现的一批。

    多投递口径：最新一次投递若还没有结论，较早一次若有「拟录用 / 已发放offer /
    已签约」，用较早那次覆盖展示，避免年度统计漏掉已录用的人；如果**最新一次
    本身已有结论**（包括拒签/毁约），以最新一次为准，不能用旧的好消息盖掉
    后来实际发生的拒绝。

    `text_cols` 含「序号」与「电话」—— 后者是**必须的**：不设文本格式的话
    Excel 会把 13800138000 显示成 1.38E+10，而"看起来表是好的"，
    等对方打电话打不通才发现。
    """
    from . import db as db_mod

    items = db_mod.list_candidates(conn, archived=None if include_archived else False,
                                   light=False, **filters)
    if candidate_ids:
        wanted = {int(x) for x in candidate_ids}
        items = [i for i in items if int(i.get("id") or 0) in wanted]
    # 多投递：优先展示较早的拟录用/offer/签约，避免被最新一次普通投递覆盖。
    _apply_positive_outcomes(conn, items, db_mod)
    order = stages_mod.all_stages()
    rank = {s: i for i, s in enumerate(order)}

    def _k(i):
        st = stages_mod.normalize_stage(i.get("stage"))
        return (rank.get(st, len(order)), str(i.get("applied_at") or ""), int(i.get("id") or 0))

    items.sort(key=_k)                       # 阶段顺序 → 投递时间 → id，**升序**
    items.reverse()                          # 整体倒序：最新阶段/最新投递在前

    rows: list[list] = []
    for n, i in enumerate(items, 1):
        # 「是否录用」由 (阶段, 结论) 推导 —— 还没判的阶段给 `—`。
        # 多投递时 `_roster_verdict` 可能来自较早的正向投递；阶段/面试字段
        # 仍保留最新投递，保证筛选口径与展示一致。
        vd = (i.get("_roster_verdict")
              or stages_mod.verdict(i.get("stage"), i.get("outcome"),
                                    db_mod.effective_sign_status(i)))
        rows.append([
            n,
            _v(i.get("interview_date")),     # 发面试邀请时回写
            _v(i.get("interview_unit")),     # 初筛通过登记时就有
            _v(i.get("name")),
            _v(i.get("school")),
            _v(i.get("edu_level")),
            _v(i.get("interview_mode")),     # 发面试邀请时回写
            _phone(i),
            _v(vd) if vd else EMPTY,
            _v(i.get("offer_sent_at")),
            _v(i.get("signed_at")),
            _v(i.get("onboard_deadline")),
            _v(i.get("onboard_status")),
        ])
    return (list(ROSTER_COLS), rows, {0, 7}, len(items))





#: 面试日程表列。比 13 列名单更聚焦"哪天、在哪、面谁"。
INTERVIEW_COLS = ["序号", "面试日期", "时段", "面试单位", "姓名", "岗位",
                  "学历", "学校", "面试方式", "当前阶段", "电话"]


def build_interview_schedule(conn, *, stage: str = "待面试",
                             date_from: str | None = None,
                             date_to: str | None = None,
                             job_id: int | None = None,
                             interview_unit: str | None = None,
                             operator: str = "HR", role: str = "hr",
                             ) -> tuple[list[str], list[list], set[int], int]:
    """面试日程（xlsx 行集）。只取有 `interview_date` 的人，按日期/时段/姓名排序。"""
    from . import db as db_mod

    kw: dict = {"stage": stage or "待面试", "archived": False}
    if job_id:
        kw["job_id"] = int(job_id)
    if interview_unit and str(interview_unit).strip():
        kw["interview_unit"] = str(interview_unit).strip()
    items = db_mod.list_candidates(conn, **kw)
    df = str(date_from or "").strip()[:10]
    dt = str(date_to or "").strip()[:10]
    picked = []
    for it in items:
        day = str(it.get("interview_date") or "").strip()[:10]
        if not day:
            continue
        if df and day < df:
            continue
        if dt and day > dt:
            continue
        picked.append(it)
    picked.sort(key=lambda i: (str(i.get("interview_date") or ""),
                               str(i.get("interview_slot") or ""),
                               str(i.get("name") or "")))
    rows = []
    for n, i in enumerate(picked, 1):
        rows.append([
            n,
            _v(i.get("interview_date")),
            _v(i.get("interview_slot")),
            _v(i.get("interview_unit")),
            _v(i.get("name")),
            _v(i.get("job_title")),
            _v(i.get("edu_level")),
            _v(i.get("school")),
            _v(i.get("interview_mode")),
            _v(i.get("stage")),
            _phone(i),
        ])
    return list(INTERVIEW_COLS), rows, {0, 10}, len(picked)


def build_resume_bundle(conn, **filters) -> list[tuple[str, str]]:
    """按筛选条件收集**最新一份简历原件**，返回 [(磁盘路径, 包内文件名)]。

    与 `bundle_name` 的区别：那个只给「初筛通过」且带投递日期语义；
    这里给任意岗位/阶段/投递时间段，用于“导出这批人的名单和简历附件”。
    """
    from . import db as db_mod
    from . import naming as naming_mod

    ids = filters.pop("candidate_ids", None)
    items = db_mod.list_candidates(conn, archived=False, light=False, **filters)
    if ids:
        # 指定了候选人：只留这些人（list_candidates 没有这个筛选维度，
        # 放在上层过滤；导出的筛选条件与排序仍一致）。
        wanted = {int(x) for x in ids}
        items = [it for it in items if int(it["id"]) in wanted]
    pairs: list[tuple[str, str]] = []
    used: set[str] = set()
    for it in items:
        doc = _latest_resume_doc(conn, int(it["id"]))
        if not doc:
            continue
        path, fname = doc
        base = naming_mod.resume_filename(it, os.path.splitext(fname)[1])
        stem, ext = os.path.splitext(base)
        final, k = base, 2
        while final in used:
            final = f"{stem}({k}){ext}"
            k += 1
        used.add(final)
        pairs.append((path, final))
    return pairs


def bundle_name(conn, filters: dict, *, operator: str, role: str,
                scope: str, n: int) -> tuple[str, list[tuple[str, str]]]:
    """初筛通过人员的简历打包：`[(磁盘路径, 包内文件名)]`。

    口径（业务方 2026-11-04 明确）：`filters` 里的 `date_from/date_to`
    是**投递时间**——所选时间段投递、且当前处于「初筛通过」的人；
    不是"在这段时间里变成初筛通过"的人。`list_candidates` 的日期过滤
    本来就按 `applied_at`，这里不另算一套。

    命名模板（人事处指定）：`匹配岗位-学历-学校-最高学历专业-姓名-性别`
    —— 见 `app/naming.py`（**唯一真源**，不在这里另写一份拼串）。
    """
    from . import db as db_mod
    from . import naming as naming_mod

    items = db_mod.list_candidates(conn, archived=False, light=True, **filters)
    items = [i for i in items if stages_mod.normalize_stage(i.get("stage")) == "初筛通过"]
    items.sort(key=lambda i: int(i.get("id") or 0))
    pairs: list[tuple[str, str]] = []
    used: set[str] = set()
    for i in items:
        docs = _latest_resume_doc(conn, int(i["id"]))
        if not docs:
            continue
        path, fname = docs
        base = naming_mod.resume_filename(i, os.path.splitext(fname)[1])
        # 同名加序号（两个人都叫"张三-本科-…-男.pdf"是真会发生的）
        final = base
        k = 2
        while final in used:
            final = f"{base}({k})"
            k += 1
        used.add(final)
        pairs.append((path, final))
    stamp = datetime.now().strftime("%Y%m%d")
    _from = str((filters or {}).get("date_from") or "").strip()
    _to = str((filters or {}).get("date_to") or "").strip()
    if _from or _to:
        # 文件名带上"投递时间段"，HR 解压前就知道这一包覆盖哪一批
        span = f"{_from or '最早'}-{_to or '最新'}"
        return f"初筛通过-{span}.zip", pairs
    return f"初筛通过-{stamp}.zip", pairs


def bundle_roster(conn, *, operator: str = "HR", role: str = "hr",
                  date_from: str | None = None,
                  date_to: str | None = None) -> dict:
    """「初筛通过」名单表（xlsx 字节），随「下载初筛简历」的压缩包一起下发（v2.0.1）。

    业务方要求：下载初筛简历时附一份初筛通过的人员名单，Excel，放进压缩包里。

    **为什么不在这里另写一套列定义**：直接复用 `build_roster()` 的 13 列口径
    —— 那是业务方 2026-10-15 定的一张表（"一份名单、一套列、一个入口"）。
    另写一份"简历包里那张表"必然与导出入口分叉，本项目在"两处各写一份组装"上
    已踩过多次（写工具清单 5vs14、草稿字段清单两份），所以列定义只能有一处。

    口径与 `bundle_name()` 对齐：都取**未归档**且阶段为「初筛通过」的人。
    ⚠️ 两者仍可能差几个人：`bundle_name()` 会把"原件不在磁盘上"的人**跳过**
    （拿不到文件就没法放进 zip），而名单表按**阶段**给 ——
    那个人确实初筛通过了，只是文件丢了。这是有意的：**名单是事实，zip 是能给的交付物**；
    反过来"名单里少一个人"才会让人以为系统漏了他。
    """
    headers, rows, tcols, n = build_roster(
        conn, operator=operator, role=role,
        include_archived=False, stage="初筛通过",
        date_from=date_from, date_to=date_to)
    _from = str(date_from or "").strip()
    _to = str(date_to or "").strip()
    _span = f"{_from or '最早'}至{_to or '最新'}"
    return {
        "filename": f"初筛通过名单-{_span}.xlsx",
        "data": xlsx_mod.write_sheet(
            rows, headers, text_cols=tcols,
            meta=xlsx_mod.meta_line("初筛通过名单（随简历包）",
                                    f"初筛通过 · {_span}", n),
            sheet_title="初筛通过名单"),
        "n": n,
    }


def _latest_resume_doc(conn, cid: int) -> tuple[str, str] | None:
    """这个人最新一份**简历**原件（不含"其他附件"）的 (绝对路径, 文件名)。

    ⚠️ 必须按 `kind='resume'` 挑：附件按 id 倒序时最新一份常是作品集/成绩单，
    打包下载时把作品集当简历发出去（或反过来漏掉真简历）很难被发现。
    """
    from . import db as db_mod
    from .server import _abs_stored
    d = db_mod.candidate_detail(conn, cid) or {}
    docs = d.get("resume_documents") or []
    if not docs:
        return None
    doc = docs[0]
    rel = doc.get("archived_path") or doc.get("file_path") or ""
    p = _abs_stored(rel) if rel else ""
    if not p or not _paths.lp_exists(p):
        return None
    return p, str(doc.get("file_name") or os.path.basename(p))