"""检索层：语义召回 + 技能精确召回 + 相似人才。

三件事，优先级从高到低：

1. **技能精确召回**（`by_skills`）：走本体 ID 匹配，结果确定、可解释——
   "找做过真空熔铸的人"这种问题绝不能用语义近似去猜。
2. **语义召回**（`semantic`）：embedding + 余弦相似，用于"找跟这个项目经历像的人"
   这类说不清关键词的需求。
3. **相似人才**（`similar_to`）：以某候选人的画像向量为查询，找库内最像的 N 个人。

embedding 走 OpenAI 兼容接口（Ollama / vLLM / 内网推理服务），
**不可用时自动退化为确定性哈希向量**——功能不中断，只是语义精度下降，
状态会在 `status()` 里如实上报，绝不假装索引是好的。

向量只存本机 SQLite（`embeddings` 表），候选人文本不出内网。
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import urllib.error
import urllib.request

from . import db, net

from .paths import cfg as _cfg_path
CONFIG_PATH = _cfg_path("embedding.json")
# API Key 走独立密钥文件，不进 embedding.json——那是要随包分发的文件。
# 与 agent/llm.py 读的是同一个 config/secrets.json，同一份凭据两处用。
SECRETS_PATH = _cfg_path("secrets.json")

HASH_DIM = 384
_HASH_MODEL = "local-hash-v1"


def load_cfg() -> dict:
    cfg: dict = {"enabled": True, "base_url": "http://127.0.0.1:11434/v1",
                 "model": "embeddinggemma:latest", "timeout": 60, "batch": 16}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as fh:
                cfg.update(json.load(fh))
        except (ValueError, OSError):
            pass
    preset = cfg.get("preset")
    if preset and preset in (cfg.get("_presets") or {}):
        cfg.update(cfg["_presets"][preset])
    # 本地密钥文件：只取 api_key。base_url/model 不从这里取——
    # 那是「该连哪台服务」的决策，属于配置；密钥才是秘密。
    if os.path.exists(SECRETS_PATH):
        try:
            with open(SECRETS_PATH, encoding="utf-8") as fh:
                sec = json.load(fh)
            if sec.get("api_key"):
                cfg["api_key"] = sec["api_key"]
        except (ValueError, OSError):
            pass
    if os.environ.get("TP_EMBED_BASE_URL"):
        cfg["base_url"] = os.environ["TP_EMBED_BASE_URL"]
    if os.environ.get("TP_EMBED_MODEL"):
        cfg["model"] = os.environ["TP_EMBED_MODEL"]
    if os.environ.get("TP_EMBED_API_KEY"):
        cfg["api_key"] = os.environ["TP_EMBED_API_KEY"]
    return cfg


# ---------------------------------------------------------------- 哈希兜底向量

def hash_embed(text: str, dim: int = HASH_DIM) -> list[float]:
    """确定性哈希向量：字符 2-gram + 词 落到桶里，L2 归一。

    不是语义模型，但能反映**字面/结构相似度**，且零依赖、零延迟、完全可复现。
    混用中英文都成立（按字符而非分词）。
    """
    vec = [0.0] * dim
    text = (text or "").lower()
    tokens: list[str] = []
    tokens.extend(text.split())
    compact = "".join(ch for ch in text if not ch.isspace())
    tokens.extend(compact[i:i + 2] for i in range(max(0, len(compact) - 1)))
    for tok in tokens:
        if not tok:
            continue
        h = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "big") % dim
        sign = 1.0 if h[4] & 1 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 0:
        return vec
    return [v / norm for v in vec]


# ---------------------------------------------------------------- 远程 embedding

def _post_embeddings(texts: list[str], cfg: dict) -> list[list[float]]:
    payload = {"model": cfg.get("model"), "input": texts}
    req = urllib.request.Request(
        f"{str(cfg.get('base_url', '')).rstrip('/')}/embeddings",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {cfg.get('api_key', 'ollama')}"},
        method="POST",
    )
    with net.urlopen(req, timeout=cfg.get("timeout", 60)) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    data = body.get("data") or []
    out = []
    for item in sorted(data, key=lambda d: d.get("index", 0)):
        out.append([float(x) for x in item.get("embedding", [])])
    if len(out) != len(texts):
        raise ValueError(f"embedding 返回条数不匹配：{len(out)} != {len(texts)}")
    return out


def embed(texts: list[str], cfg: dict | None = None,
          allow_fallback: bool = True) -> tuple[list[list[float]], str, str | None]:
    """返回（向量列表，使用的模型名，错误信息）。"""
    cfg = cfg or load_cfg()
    if not texts:
        return [], cfg.get("model", ""), None
    if not cfg.get("enabled", True):
        return [hash_embed(t) for t in texts], _HASH_MODEL, "embedding 已在配置中关闭"
    try:
        batch = max(1, int(cfg.get("batch", 16)))
        out: list[list[float]] = []
        for i in range(0, len(texts), batch):
            out.extend(_post_embeddings(texts[i:i + batch], cfg))
        return out, cfg.get("model", ""), None
    except (urllib.error.URLError, ValueError, KeyError, OSError, TimeoutError) as exc:
        if not allow_fallback:
            raise
        return ([hash_embed(t) for t in texts], _HASH_MODEL,
                f"embedding 服务不可用（{exc}），本次使用本地哈希向量")


def embed_one(text: str, cfg: dict | None = None) -> tuple[list[float], str, str | None]:
    vecs, model, err = embed([text], cfg)
    return (vecs[0] if vecs else []), model, err


# ---------------------------------------------------------------- 相似度

def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return -1.0
    try:
        import numpy as np

        va, vb = np.asarray(a, dtype="float32"), np.asarray(b, dtype="float32")
        na, nb = float(np.linalg.norm(va)), float(np.linalg.norm(vb))
        if na == 0 or nb == 0:
            return -1.0
        return float(va.dot(vb) / (na * nb))
    except ImportError:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        if na == 0 or nb == 0:
            return -1.0
        return dot / (na * nb)


def cosine(a: list[float], b: list[float]) -> float:
    return _cosine(a, b)


# ---------------------------------------------------------------- 画像文本与索引

def profile_text(conn, cid: int, max_chars: int = 1500) -> str:
    """把一个人拼成一段可嵌入的画像文本（技能 + 标签 + 摘要 + 简历节选）。"""
    c = db.get_candidate(conn, cid)
    if not c:
        return ""
    skills = db.candidate_skill_rows(conn, cid, verified_only=False)
    grouped: dict[str, list[str]] = {}
    for s in skills:
        grouped.setdefault(s.get("category") or "其他", []).append(s["name"])
    tags = [f"{t['name']}" for t in db.candidate_tag_rows(conn, cid)]
    apps = db.list_applications(conn, cid=cid)
    doc = conn.execute(
        "SELECT raw_text FROM documents WHERE candidate_id = ? AND parse_ok = 1 "
        "ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    raw = (doc["raw_text"] if doc else "") or ""

    parts = [
        f"学历：{c.get('edu_level') or '未知'}；院校：{c.get('school') or '未知'}；"
        f"专业：{c.get('major') or '未知'}；工作年限：{c.get('years_exp') if c.get('years_exp') is not None else '未知'} 年",
    ]
    if c.get("current_org"):
        parts.append(f"现单位：{c['current_org']}")
    for cat, names in grouped.items():
        parts.append(f"{cat}技能：{'、'.join(names)}")
    if tags:
        parts.append(f"标签：{'、'.join(tags)}")
    if apps:
        parts.append("投递岗位：" + "、".join(
            sorted({a.get("job_title") or "未指定" for a in apps})))
    if raw:
        parts.append("简历摘要：\n" + raw[:max_chars])
    return "\n".join(parts)


def effective_model(cfg: dict) -> str:
    """本次索引**实际会写进库**的模型名，用作"要不要重算"的比对基准。

    必须用"实际模型"而不是"配置里的模型名"：embedding 服务不可达时会自动
    退化为本地哈希模型，此时落库的是 local-hash-v1。若仍拿配置名（如 bge-m3）
    去比对 text_hash，永远查不到行 → 每次都全量重算，"增量"就名存实亡。
    """
    if not cfg.get("enabled", True):
        return _HASH_MODEL
    try:
        embed(["__probe__"], cfg, allow_fallback=False)
        return cfg.get("model", "")
    except Exception:
        return _HASH_MODEL


def build_index(db_path: str, cfg: dict | None = None, force: bool = False,
                limit: int | None = None) -> dict:
    """为所有候选人建立/刷新向量索引。

    force=False 时是**增量**：画像文本哈希未变的人直接跳过，只算新增/变更的人。
    导入新简历后走的就是这条路径（见 server._auto_index），不会全量重建。

    代价说明：为了拿到"实际模型名"，增量模式下会先探测一次 embedding 服务
    （1 条极短文本）。索引为空时跳过探测——那时本来也没有可比对的行。
    """
    cfg = cfg or load_cfg()
    conn = db.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT id FROM candidates WHERE merged_into IS NULL ORDER BY id").fetchall()
        ids = [r["id"] for r in rows]
        if limit:
            ids = ids[:int(limit)]

        has_index = conn.execute(
            "SELECT 1 FROM embeddings WHERE owner_type='candidate' LIMIT 1").fetchone()
        target = effective_model(cfg) if (has_index and not force) else None

        pending: list[int] = []
        texts: list[str] = []
        skipped = 0
        for cid in ids:
            text = profile_text(conn, cid)
            if not text.strip():
                continue
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]
            if not force:
                # 比对基准优先用"实际模型名"；未探测（首次建索引）时退回配置名
                row = conn.execute(
                    "SELECT text_hash FROM embeddings WHERE owner_type='candidate' "
                    "AND owner_id=? AND model IN (?, ?)",
                    (cid, target or cfg.get("model"), cfg.get("model"))).fetchone()
                if row and row["text_hash"] == digest:
                    skipped += 1
                    continue
            pending.append(cid)
            texts.append(text)

        # 换模型后必须清掉旧模型的向量，否则库里会同时存在两套语义空间。
        # embeddings 主键是 (owner_type, owner_id, model)，新模型写进去≠ 覆盖旧的；
        # 而不同模型的维度可能相同（如 qwen3.7 与 -flash 都是 1024），
        # 维度检查拦不住 → 检索时会拿 A 模型的查询向量去比 B 模型的库向量，分数全是噪音。
        # 必须在"无pending 提前 return"**之前**做：换模型后画像文本没变，
        # 增量路径会skipped 全部并直接返回，清理放在写库那段就永远执行不到。
        # 只清真模型，保留哈希行（_load_vectors 本来就优先选非兜底模型）。
        #
        # ⚠️ 关键：**只有确确实实切换到另一个真模型时才清理旧模型行**。
        # `effective_model()` 在 embedding 服务不可达 / 未启用时返回 local-hash-v1；
        # 若拿它当删除基准，服务抖一下就会把所有真实模型的向量全部 DELETE，
        # 且 `if not pending: return` 也不会重建 → 整库语义检索静默退化。
        # 所以：服务不可达（live == 哈希）时**跳过清理**，延后到下次可达。
        stale = 0
        live = effective_model(cfg)          # 本次真正会用的模型（不可达时为哈希）
        if live != _HASH_MODEL:
            cur = conn.execute(
                "SELECT DISTINCT model FROM embeddings WHERE owner_type='candidate'").fetchall()
            for r in cur:
                if r["model"] in (live, _HASH_MODEL):
                    continue
                stale += conn.execute(
                    "DELETE FROM embeddings WHERE owner_type='candidate' AND model=?",
                    (r["model"],)).rowcount
            if stale:
                conn.commit()

        if not pending:
            return {"indexed": 0, "skipped": skipped, "total": len(ids),
                    "model": target or cfg.get("model"),
                    "dropped_stale_models": stale,
                    "note": "画像未变化，无需重建（增量索引已跳过全部候选人）"
                            + (f"；已清理 {stale} 条旧模型向量" if stale else "")}

        vecs, model, err = embed(texts, cfg)
        for cid, text, vec in zip(pending, texts, vecs):
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]
            db.save_embedding(conn, "candidate", cid, model, vec, digest)
        return {"indexed": len(pending), "skipped": skipped,
                "model": model, "dim": len(vecs[0]) if vecs else 0,
                "error": err, "total": len(ids), "dropped_stale_models": stale,
                "note": f"增量索引：新增/更新 {len(pending)} 人，跳过未变化 {skipped} 人"
                        + (f"；已清理 {stale} 条旧模型向量" if stale else "")}
    finally:
        conn.close()


def _load_vectors(conn, prefer: str = "") -> tuple[dict[int, list[float]], str]:
    """加载索引。多个模型并存时的挑选顺序：

    1. `prefer`（通常是当前配置里的模型名）；
    2. 其他非兜底模型；
    3. 哈希兜底向量（最差，只在没有任何真模型索引时用）。

    **不能只按字典序取第一个**（实测踩过）：`qwen3.7-text-embedding` 在字典序上
    排在 `qwen3.7-text-embedding-flash` 之前，于是配置已经切到 flash 了，
    检索却还在加载旧模型的向量 —— 维度一样，维度检查拦不住，分数全是噪音。
    """
    rows = conn.execute(
        "SELECT DISTINCT model FROM embeddings WHERE owner_type='candidate'").fetchall()
    models = [r["model"] for r in rows]
    if not models:
        return {}, ""
    if prefer and prefer in models:
        best = prefer
    else:
        models.sort(key=lambda m: (m == _HASH_MODEL, m))
        best = models[0]
    return dict(db.load_embeddings(conn, best, "candidate")), best


def semantic(conn, query: str, top_k: int = 10, cfg: dict | None = None) -> dict:
    """语义检索候选人。返回 {model, results:[{candidate_id, name, phone, email, score, ...}]}。
    联系方式随结果一并下发，检索列表可直接拨号/发信。"""
    cfg = cfg or load_cfg()
    vectors, model = _load_vectors(conn, prefer=cfg.get("model", ""))
    if not vectors:
        return {"model": None, "results": [],
                "note": "索引为空：导入简历后系统会自动建立增量索引，无需手动重建"}

    qvec, qmodel, err = embed_one(query, cfg)
    # 模型对不上就退回哈希向量——宁可精度低，也不能拿 A 的查询向量比B 的库向量。
    if qmodel != model or len(qvec) != len(next(iter(vectors.values()))):
        # 典型场景：真 embedding 服务挂了，查询退化为 local-hash-v1，但库里
        # 仍只有真模型索引。此时若维持原索引，384 维查询 vs 1024 维索引全部
        # 相似度 -1，界面只会看到“0 条结果”，比降级本身更糟。
        # 只要库里有哈希索引，就整轮切到哈希索引；没有则明确说明原因。
        hvecs, hmodel = _load_vectors(conn, prefer=_HASH_MODEL)
        if hvecs and hmodel == _HASH_MODEL:
            vectors, model = hvecs, hmodel
            if qmodel != _HASH_MODEL:
                qvec = hash_embed(query)
        else:
            return {"model": model, "results": [],
                    "error": ((err + "；") if err else "")
                             + "本地未建哈希索引，暂时无法做语义检索"}
    scored = [(cid, _cosine(qvec, vec)) for cid, vec in vectors.items()]
    scored = [s for s in scored if s[1] >= 0]
    scored.sort(key=lambda t: -t[1])
    scored = scored[:max(1, int(top_k))]

    items = {c["id"]: c for c in db.list_candidates(conn)}
    results = []
    for cid, score in scored:
        c = items.get(cid)
        if not c or c.get("archived_at"):
            continue  # 已归档的不再出现在检索结果里
        results.append({
            "candidate_id": cid,
            "name": c.get("name"),
            "score": round(score, 4),
            "tier": c.get("tier_effective"),
            "education": c.get("edu_level"),
            "years": c.get("years_exp"),
            "skills": c.get("skills", [])[:8],
            "matched_skills": [],
            "matched_in": ["语义向量"],
        })
    return {"model": model, "results": results, "error": err}


def _sim_norm_text(value) -> str:
    """文本归一：去空白与常见分隔符，小写。用于学校/方向/结论比对。"""
    s = str(value or "").lower()
    return "".join(ch for ch in s if ch.isalnum())


def _sim_bigrams(text: str) -> set[str]:
    compact = _sim_norm_text(text)
    if not compact:
        return set()
    if len(compact) < 2:
        return {compact}
    return {compact[i:i + 2] for i in range(len(compact) - 1)}


def _sim_text_similarity(a: str, b: str) -> float:
    """字符二元组 Dice 相似度（0~1），中文不依赖分词，可本地复现。"""
    ga, gb = _sim_bigrams(a), _sim_bigrams(b)
    if not ga or not gb:
        return 0.0
    inter = len(ga & gb)
    if not inter:
        return 0.0
    return round(2.0 * inter / (len(ga) + len(gb)), 4)


def _sim_insight_doc(ins: dict | None) -> str:
    """把 AI 结论（摘要 + 理由 + 风险）拼成用于相似度比较的文本。"""
    if not ins:
        return ""
    parts: list[str] = []
    if ins.get("summary"):
        parts.append(str(ins["summary"]))
    for key in ("reasons", "risks"):
        val = ins.get(key) or []
        if isinstance(val, str):
            parts.append(val)
        elif isinstance(val, list):
            parts.extend(str(x) for x in val if x)
    return " ".join(parts)


from functools import lru_cache as _lru_cache


@_lru_cache(maxsize=4096)
def _sim_major_info(value) -> tuple[str, str, str]:
    """专业 → (归一条目名, 学科门类, 归一 key)。目录缺失时退回原文。"""
    raw = str(value or "").strip()
    if not raw:
        return "", "", ""
    try:
        from .pipeline import majors as majors_mod
        hit = majors_mod.resolve(raw)
    except Exception:  # noqa: BLE001 — 学科目录缺失只降级，不影响相似候选人
        hit = None
    if hit:
        return (hit.get("canonical") or raw, hit.get("category") or "",
                _sim_norm_text(hit.get("canonical") or raw))
    return raw, "", _sim_norm_text(raw)


@_lru_cache(maxsize=4096)
def _sim_school_key(value) -> tuple[str, str]:
    try:
        from . import univ as univ_mod
        cleaned = univ_mod.clean_school_name(value)
        return univ_mod._norm(cleaned), univ_mod._norm(univ_mod._base(cleaned))
    except Exception:  # noqa: BLE001
        s = _sim_norm_text(value)
        return s, s


def _sim_skills_map(conn, ids: list[int]) -> dict[int, set[str]]:
    """一次查出候选人的技能集合（轻量列表不装配技能，这里单独补上）。"""
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    try:
        rows = conn.execute(
            f"""SELECT cs.candidate_id, s.canonical_name
                  FROM candidate_skills cs JOIN skills s ON s.id = cs.skill_id
                 WHERE cs.candidate_id IN ({marks})""", ids).fetchall()
    except Exception:  # noqa: BLE001 — 旧库/精简库没有技能表时退化为无技能
        return {}
    out: dict[int, set[str]] = {}
    for r in rows:
        name = str(r["canonical_name"] or "").strip()
        if name:
            out.setdefault(int(r["candidate_id"]), set()).add(name)
    return out


def similar_to(conn, cid: int, top_k: int = 5, cfg: dict | None = None) -> dict:
    """相似候选人：**多维度综合判断**，不只看向量。

    权重（各维度按是否可比自动归一）：
      向量 26% · 专业方向 12% · 技能重合 13% · 院校/学历 16%
      AI 结论文本 12% · AI 业务方向 10% · AI 档位 5% · 同岗位/年限 8%

    其中「AI 结论」来自 candidate_insights 的 summary / reasons / risks 与
    business_direction，以及投递上的档位；没有再叠加人工兜底猜测。
    任何单一维度（如向量服务降级成哈希向量）都不能把结果带偏。
    """
    cfg = cfg or load_cfg()
    vectors, model = _load_vectors(conn, prefer=cfg.get("model", ""))
    note = ""
    base_vec = None
    if cid in vectors:
        base_vec = vectors[cid]
    else:
        # 真模型索引只覆盖部分人（新增/变更的人还没重跑），但哈希索引通常全量。
        # 对没进真模型索引的人退回哈希索引，别让「相似候选人」整块空着。
        hvecs, hmodel = _load_vectors(conn, prefer=_HASH_MODEL)
        if cid in hvecs:
            vectors, model, base_vec = hvecs, hmodel, hvecs[cid]
        else:
            # 连哈希向量都没有时仍按履历 + AI 结论综合匹配，不能直接空白。
            note = f"#{cid} 尚未建立向量索引，本次按履历与 AI 结论综合匹配"

    # 轻量列表拿结构化字段；技能单独一次查询补齐，避免全库装配详情拖慢接口。
    all_items = db.list_candidates(conn, archived=None, light=True)
    items = {int(c["id"]): c for c in all_items}
    base_c = items.get(cid) or db.get_candidate(conn, cid) or {}
    if not base_c:
        return {"model": model if base_vec is not None else None,
                "results": [], "note": f"#{cid} 不存在"}

    active_ids = [int(c["id"]) for c in all_items
                  if not c.get("archived_at") and int(c["id"]) != int(cid)]
    skills_map = _sim_skills_map(conn, active_ids + [int(cid)])
    insights = db.insights_for(conn, active_ids + [int(cid)])

    base_skills = skills_map.get(int(cid), set())
    base_school, base_school_base = _sim_school_key(base_c.get("school"))
    base_first_school, base_first_school_base = _sim_school_key(
        base_c.get("first_degree_school"))
    base_major = base_c.get("major_canonical") or base_c.get("major")
    base_major_name, base_major_cat, base_major_key = _sim_major_info(base_major)
    base_ins = insights.get(int(cid)) or {}
    base_doc = _sim_insight_doc(base_ins)
    base_bd = str(base_ins.get("business_direction") or "").strip()
    base_bd_key = _sim_norm_text(base_bd)
    base_tier = str(base_c.get("tier_effective")
                    or base_c.get("tier_final")
                    or base_c.get("tier_suggested") or "").strip()
    base_job = base_c.get("job_id")
    base_years = base_c.get("years_exp")
    base_edu = str(base_c.get("edu_level") or "").strip()
    base_edu_rank = db.EDU_RANK.get(base_edu)

    def _rank(oid: int) -> tuple[float, list[str], dict]:
        c = items.get(oid) or {}
        parts: list[tuple[float, float]] = []   # (权重, 0~1 值)
        tags: list[str] = []
        detail: dict[str, float] = {}

        # 1) 语义向量
        cosine = None
        if base_vec is not None and oid in vectors:
            cosine = _cosine(base_vec, vectors[oid])
            vec_val = max(0.0, min(1.0, float(cosine)))
            parts.append((0.26, vec_val))
            detail["vector"] = round(vec_val, 4)

        # 2) 学历层次
        edu = str(c.get("edu_level") or "").strip()
        edu_rank = db.EDU_RANK.get(edu)
        same_edu = bool(base_edu and edu and base_edu == edu)
        if base_edu_rank and edu_rank:
            diff = abs(base_edu_rank - edu_rank)
            edu_val = 1.0 if diff == 0 else (0.65 if diff == 1 else 0.25)
            parts.append((0.06, edu_val))
            detail["education"] = round(edu_val, 4)
            if same_edu:
                tags.append("学历相当")

        # 3) 院校：同校 > 同本科院校 > 同层次 > 同实力档
        school, school_base = _sim_school_key(c.get("school"))
        if base_school and school:
            same_school = bool(school == base_school or school_base == base_school_base)
            if same_school:
                school_val = 1.0
            else:
                c_first, c_first_base = _sim_school_key(c.get("first_degree_school"))
                same_first = bool(
                    base_first_school and c_first
                    and (base_first_school == c_first
                         or base_first_school_base == c_first_base))
                bt = base_c.get("uni_tier")
                ct = c.get("uni_tier")
                same_uni_tier = bool(bt and ct and bt == ct
                                     and bt not in ("未识别", ""))
                if same_first:
                    school_val = 0.8
                    tags.append("同本科院校")
                elif same_uni_tier:
                    school_val = 0.6
                    tags.append("院校层次相当")
                else:
                    try:
                        from . import univ as univ_mod
                        bb = univ_mod.school_band(base_c.get("school") or "")
                        cb = univ_mod.school_band(c.get("school") or "")
                    except Exception:  # noqa: BLE001
                        bb = cb = None
                    if bb and cb and bb[0] == cb[0]:
                        school_val = 0.5
                        tags.append("院校档次相近")
                    elif bb and cb and abs(bb[1] - cb[1]) <= 30:
                        school_val = 0.4
                        tags.append("院校层次相近")
                    else:
                        school_val = 0.0
            parts.append((0.10, school_val))
            detail["school"] = round(school_val, 4)
            if same_school:
                tags.append("同校")

        # 4) 专业 / 方向
        c_major = c.get("major_canonical") or c.get("major")
        c_major_name, c_major_cat, c_major_key = _sim_major_info(c_major)
        same_major = bool(base_major_key and c_major_key
                          and base_major_key == c_major_key)
        if base_major_key and c_major_key:
            if same_major:
                major_val = 1.0
                tags.append("同专业")
            else:
                try:
                    from .pipeline import majors as majors_mod
                    major_val = float(majors_mod.major_similarity(
                        base_major_name, c_major_name))
                except Exception:  # noqa: BLE001
                    major_val = _sim_text_similarity(base_major_name, c_major_name)
                if base_major_cat and c_major_cat and base_major_cat == c_major_cat:
                    major_val = min(1.0, major_val + 0.15)
                if major_val >= 0.55:
                    tags.append("方向相近")
            parts.append((0.12, max(0.0, min(1.0, major_val))))
            detail["major"] = round(max(0.0, min(1.0, major_val)), 4)

        # 5) 技能重合（Dice 系数，避免技能多的人被一味拉低）
        c_skills = skills_map.get(oid, set())
        if base_skills:
            common = base_skills & c_skills
            skill_val = (2.0 * len(common) / (len(base_skills) + len(c_skills))
                         if c_skills else 0.0)
            parts.append((0.13, min(1.0, skill_val)))
            detail["skills"] = round(skill_val, 4)
            if common:
                tags.append("技能重合 %d 项" % len(common))

        # 6) AI 业务方向（模型从简历提炼）
        c_ins = insights.get(oid) or {}
        c_bd = str(c_ins.get("business_direction") or "").strip()
        if base_bd_key:
            if _sim_norm_text(c_bd) == base_bd_key:
                bd_val = 1.0
                tags.append("业务方向相同")
            elif c_bd:
                try:
                    from .pipeline import majors as majors_mod
                    bd_val = float(majors_mod.similarity(base_bd, c_bd))
                except Exception:  # noqa: BLE001
                    bd_val = _sim_text_similarity(base_bd, c_bd)
                if bd_val >= 0.55:
                    tags.append("业务方向相近")
            else:
                bd_val = 0.0
            parts.append((0.10, max(0.0, min(1.0, bd_val))))
            detail["business_direction"] = round(max(0.0, min(1.0, bd_val)), 4)

        # 7) AI 结论文本（摘要 + 理由 + 风险）
        if base_doc:
            c_doc = _sim_insight_doc(c_ins)
            text_val = _sim_text_similarity(base_doc, c_doc) if c_doc else 0.0
            parts.append((0.12, text_val))
            detail["ai_conclusion"] = round(text_val, 4)
            if text_val >= 0.22:
                tags.append("AI 结论相近")

        # 8) AI 档位
        c_tier = str(c.get("tier_effective") or c.get("tier_final")
                     or c.get("tier_suggested") or "").strip()
        if base_tier and c_tier:
            if base_tier == c_tier:
                tier_val = 1.0
                tags.append("同档位")
            else:
                tier_val = 0.35 if (base_tier in ("A", "B", "C")
                                    and c_tier in ("A", "B", "C")) else 0.0
            parts.append((0.05, tier_val))
            detail["tier"] = round(tier_val, 4)

        # 9) 同岗位 / 工作年限接近
        if base_job:
            job_same = c.get("job_id") == base_job
            parts.append((0.04, 1.0 if job_same else 0.0))
            if job_same:
                tags.append("同岗位")
        if isinstance(base_years, int) and isinstance(c.get("years_exp"), int):
            exp_val = 1.0 / (1.0 + abs(base_years - c["years_exp"]) / 3.0)
            parts.append((0.04, exp_val))
            detail["experience"] = round(exp_val, 4)
            if exp_val >= 0.75:
                tags.append("年限相近")

        total_w = sum(w for w, _ in parts)
        score = (sum(w * v for w, v in parts) / total_w) if total_w else 0.0
        return score, tags, detail

    scored_rows = []
    for oid in active_ids:
        score, tags, detail = _rank(oid)
        scored_rows.append((score, oid, tags, detail))
    scored_rows.sort(key=lambda t: (-t[0], t[1]))

    results = []
    for score, oid, tags, detail in scored_rows[:max(1, int(top_k))]:
        c = items.get(oid)
        if not c:
            continue
        _base_school, _ = _sim_school_key(base_c.get("school"))
        _school, _school_base_c = _sim_school_key(c.get("school"))
        _base_major_name, _, _base_major_k = _sim_major_info(
            base_c.get("major_canonical") or base_c.get("major"))
        _c_major_name, _, _c_major_k = _sim_major_info(
            c.get("major_canonical") or c.get("major"))
        # 兜底：即使所有维度都没有可解释标签，也说明是综合画像决定
        if not tags:
            tags = ["综合画像相近"]
        # 标签按“最能解释相似原因”的顺序排，避免被学历/年限等弱信号占满。
        _priority = ("同校", "同专业", "方向相近", "业务方向相同", "业务方向相近",
                     "AI 结论相近", "技能重合", "同本科院校", "院校层次",
                     "院校档次", "同档位", "同岗位", "学历相当", "年限相近")
        _order = {p: i for i, p in enumerate(_priority)}
        def _tag_key(t: str) -> int:
            for p, i in _order.items():
                if t == p or (p == "技能重合" and t.startswith(p)):
                    return i
            return len(_order)
        tags = sorted(dict.fromkeys(tags), key=_tag_key)
        results.append({
            "candidate_id": oid, "name": c.get("name"),
            "score": round(score, 4), "tier": c.get("tier_effective"),
            "education": c.get("edu_level"), "years": c.get("years_exp"),
            "school": c.get("school"), "uni_tier": c.get("uni_tier"),
            "major": c.get("major_canonical") or c.get("major"),
            "job_title": c.get("job_title"), "stage": c.get("stage"),
            "same_school": bool(
                _base_school and _school
                and (_school == _base_school or _school_base_c == base_school_base)),
            "same_major": bool(_base_major_k and _c_major_k
                               and _base_major_k == _c_major_k),
            "same_tier": bool(
                c.get("uni_tier") and c.get("uni_tier") == base_c.get("uni_tier")
                and c.get("uni_tier") not in ("未识别", "")),
            "business_direction": (insights.get(oid) or {}).get("business_direction"),
            "match_reasons": tags[:5],
            "match_detail": detail,
            "skills": sorted(skills_map.get(oid, set()))[:8]})
    out = {"model": model if base_vec is not None else None,
           "results": results, "source": cid}
    if note:
        out["note"] = note
    return out


def by_skills(conn, skills: list[str], mode: str = "all", include_tier: str | None = None) -> dict:
    """技能精确召回（走本体归一，结果确定可解释）。"""
    from .pipeline import normalize as nz

    resolved = nz.resolve_query_terms(skills)
    unknown = [s for s in skills if not nz.canonical_of(s)]
    items = db.search_candidates_by_skills(conn, resolved, mode=mode, verified_only=True)
    if include_tier and include_tier != "ALL":
        items = [i for i in items if i.get("tier_effective") == include_tier]
    items = [i for i in items if not i.get("archived_at")]  # 已归档的不再召回

    # 技能明细一次 IN 查询取回（原来每个命中的人各查一次，命中 100 人 = 100 条 SQL）
    _rows_by = db.candidate_skill_rows_many(conn, [c["id"] for c in items],
                                            verified_only=True)
    results = []
    for c in items:
        rows = {r["name"]: r for r in _rows_by.get(c["id"], [])}
        matched = [s for s in resolved if s in rows]
        results.append({
            "candidate_id": c["id"], "name": c.get("name"), "tier": c.get("tier_effective"),
            "education": c.get("edu_level"), "years": c.get("years_exp"),
            "score": c.get("score"),
            "skills": c.get("skills", [])[:10],
            "matched_skills": matched,
            "evidence": {s: rows[s].get("evidence") for s in matched},
            "matched_in": ["技能本体"],
        })
    return {"query": skills, "resolved": resolved,
            "unknown_terms": unknown, "mode": mode,
            "count": len(results), "results": results}


def status(db_path: str | None = None, probe: bool = True,
           timeout: float = 3.0) -> dict:
    """向量索引状态。

    `probe=True` 才真的连一次向量服务，且**默认只等 3 秒**（原来 60 秒）。
    设置页/启动接口只需要配置和索引统计，不该被远程服务的 DNS/连接超时拖住；
    需要确认服务通不通时，由设置页的「测试连接」显式带 `probe=1` 调用。
    """
    cfg = load_cfg()
    out = {"enabled": bool(cfg.get("enabled", True)), "base_url": cfg.get("base_url"),
           "model": cfg.get("model"), "reachable": None, "probed": False,
           "error": None, "indexed": 0, "index_model": None, "dim": 0}
    if out["enabled"] and probe:
        out["probed"] = True
        pcfg = dict(cfg)
        # 探测用短超时；真正建索引/检索仍用配置里的完整超时。
        pcfg["timeout"] = max(1.0, float(timeout))
        try:
            vecs, model, err = embed(["连通性测试"], pcfg, allow_fallback=False)
            out["reachable"] = True
            out["dim"] = len(vecs[0]) if vecs else 0
            out["error"] = err
        except Exception as exc:
            out["reachable"] = False
            out["error"] = f"embedding 服务不可达：{exc}（将使用本地哈希向量兜底）"
    if db_path:
        conn = db.connect(db_path)
        try:
            vectors, model = _load_vectors(conn, prefer=out.get("model", ""))
            out["indexed"] = len(vectors)
            out["index_model"] = model
            if vectors:
                out["dim"] = len(next(iter(vectors.values())))
            people = conn.execute(
                "SELECT COUNT(*) AS n FROM candidates WHERE merged_into IS NULL").fetchone()["n"]
            out["people"] = people
            out["coverage"] = round(len(vectors) / people, 3) if people else 0.0
        finally:
            conn.close()
    return out
