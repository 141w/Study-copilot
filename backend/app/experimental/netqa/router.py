"""FastAPI router for the isolated NetQA experimental channel.

All routes are under /api/experimental/netqa/*.
Provides endpoints for:
- /status: Overview of corpus chunks, concepts, relations, and CQs.
- /search: Adaptive retrieval with mode selection (dense, hybrid, scaffold, contrast, full).
- /ask: LLM question answering with scaffolding & contrastive matrix context.
- /eval/results: Net-Eval benchmark results.
- /ontology/stats: Ontology v1 statistics and CQ report.
- /ontology/subgraph: Local concept subgraph (nodes + edges) for visualization.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user, require_teacher
from app.config import settings
from app.core.llm import LLM
from app.db import User, get_db
from app.db.database import AsyncSessionLocal
from app.experimental.netqa import actions as netqa_actions
from app.experimental.netqa import qa_log
from app.experimental.netqa import service as netqa_service
from app.experimental.netqa.gen_eval import G3P_REQUIREMENTS
from app.experimental.netqa.ontology import load_seed_concepts
from app.experimental.netqa.retrieval import get_concept_index_for_session, search
from app.services.llm_fallback import resolve_netqa_llm_config

# 整条实验通道必须登录：15 条路由里只有 /ask 与审核端点原先显式注入 current_user，
# 其余文档删除、审核队列、本体导出、Neo4j 同步等敏感操作可直接匿名调用。
# 在 router 层统一挂载鉴权依赖，避免逐条路由遗漏；
# 需要教师权限的端点在此基础之上继续使用 require_teacher 做角色校验。
router = APIRouter(
    prefix="/experimental/netqa",
    tags=["experimental-netqa"],
    dependencies=[Depends(get_current_user)],
)

# 评测与本体产物在仓库内的 `graduation-design/` 下（与 backend/ 同级）。
# 原先写成相对路径 "../graduation-design/..."，其解析结果取决于进程 CWD：
# 从仓库根启动时指向仓库外、从 backend/ 启动时才恰好命中，容器里则必然 404。
# 这里改为按 __file__ 反推仓库根，并允许用 NETQA_ARTIFACT_DIR 覆盖（部署时
# 产物可能不随镜像打包）。
_BACKEND_ROOT = Path(__file__).resolve().parents[3]
_REPO_ROOT = _BACKEND_ROOT.parent
_DEFAULT_ARTIFACT_DIR = _REPO_ROOT / "graduation-design" / "netqa_corpus" / "_derived"
ARTIFACT_DIR = Path(os.getenv("NETQA_ARTIFACT_DIR") or _DEFAULT_ARTIFACT_DIR)

EVAL_RESULTS_PATH = ARTIFACT_DIR / "netqa_eval_v1" / "results.json"
ONTOLOGY_STATS_PATH = ARTIFACT_DIR / "netqa_ontology_v1" / "stats.json"


#: 消融实验组编号 → 检索 mode。M2 是"无向图扩展"对照组，论文核心论据
#: （M5 vs M2）依赖它，前端模式选择器与看板都需要这一档。
ABLATION_MODES: dict[str, str] = {
    "M0": "dense",
    "M1": "hybrid",
    "M2": "graph",
    "M3": "contrast",
    "M4": "scaffold",
    "M5": "full",
}


def _serialize_sources(chunks: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    """把命中切片压成前端可渲染的证据卡，保留课件/真题坐标。

    原先只给 id/title/content，`section_path`、`locator`、`unit_type` 等坐标
    字段全部丢弃，"真题课件坐标溯源"在页面上无从体现。
    """
    out: list[dict[str, Any]] = []
    for c in chunks[:limit]:
        content = (c.get("content") or "").strip()
        out.append(
            {
                "id": c.get("id"),
                "title": c.get("unit_title") or c.get("section_path") or "切片",
                "content": content[:180] + ("..." if len(content) > 180 else ""),
                "unit_type": c.get("unit_type"),
                "unit_ordinal": c.get("unit_ordinal"),
                "section_path": c.get("section_path"),
                "locator": c.get("locator"),
                "token_count": c.get("token_count"),
                "concept_id": c.get("concept_id"),
            }
        )
    return out


def _retrieval_meta(retrieval_res: dict[str, Any], mode: str, query: str) -> dict[str, Any]:
    """检索侧元数据。流式首包与非流式返回共用这一份，避免两条路径字段漂移。"""
    return {
        "query": query,
        "mode": mode,
        "query_concepts": retrieval_res.get("query_concepts", []),
        "scaffold_concepts": retrieval_res.get("scaffold_concepts", []),
        "graph_concepts": retrieval_res.get("graph_concepts", []),
        "concept_names": retrieval_res.get("concept_names", {}),
        "contrast_pairs": retrieval_res.get("contrast_pairs", []),
        "has_scaffold": retrieval_res.get("has_scaffold", False),
        "has_contrast": retrieval_res.get("has_contrast", False),
        "tokens": retrieval_res.get("tokens", 0),
        "sources": _serialize_sources(retrieval_res.get("context_chunks", [])),
    }


async def _persist_qa_log(
    *,
    current_user: Any,
    query: str,
    mode: str,
    llm_only: bool,
    retrieval_res: dict[str, Any],
    corpus_version: str | None,
    course_space_id: str | None,
    latency_ms: int,
) -> None:
    """问答完成后落 exp_netqa_qa_logs（流式/非流式共用）。

    抽成模块级函数而非内嵌闭包，便于单测统一 monkeypatch 为 no-op，
    避免单测经此路径穿透写入真实 PostgreSQL（只读/幂等写测试库不受影响）。
    """
    async with AsyncSessionLocal() as log_db:
        await qa_log.record_qa(
            log_db,
            user=current_user,
            query=query,
            mode=mode,
            llm_only=llm_only,
            retrieval_res=retrieval_res,
            corpus_version=corpus_version,
            course_space_id=course_space_id,
            latency_ms=latency_ms,
        )


class SearchRequest(BaseModel):
    query: str = Field(..., description="用户提问或检索关键词")
    mode: str = Field("full", description="检索模式: dense(M0) | hybrid(M1) | graph(M2) | contrast(M3) | scaffold(M4) | full(M5)")
    top_k: int = Field(5, ge=1, le=20)
    max_context_tokens: int = Field(1500, ge=200, le=4000)
    source_type: str | None = Field("slides", description="检索源: slides | exam | null")
    corpus_version: str | None = Field(
        None,
        description=(
            "语料版本过滤，逗号分隔多值；null/空/all = 不限版本。"
            "基线锁定传 'netqa_v3,netqa_exam_v1'，五源全集传 'netqa_v2'"
        ),
    )
    concept_index_source: str = Field(
        "file",
        description="实体链接概念索引来源: file(静态种子词表, v1基准) | db(库内active概念, v2动态)",
    )
    include_weak_scaffold: bool = Field(
        False,
        description="是否启用强先修优先+弱先修/跨源切片兜底（G3+ 策略；默认 False 保护 v1 确定性基线）",
    )


class AskRequest(BaseModel):
    query: str = Field(..., description="学生提问")
    mode: str = Field("full", description="检索与增强模式: dense(M0) | hybrid(M1) | graph(M2) | contrast(M3) | scaffold(M4) | full(M5)")
    top_k: int = Field(5, ge=1, le=20)
    max_context_tokens: int = Field(1500, ge=200, le=4000)
    source_type: str | None = Field("slides", description="检索源: slides | exam | null")
    corpus_version: str | None = Field(
        None,
        description=(
            "语料版本过滤，逗号分隔多值；null/空/all = 不限版本。"
            "基线锁定传 'netqa_v3,netqa_exam_v1'，五源全集传 'netqa_v2'"
        ),
    )
    concept_index_source: str = Field(
        "file",
        description="实体链接概念索引来源: file(静态种子词表, v1基准) | db(库内active概念, v2动态)",
    )
    include_weak_scaffold: bool = Field(
        False,
        description="是否启用强先修优先+弱先修/跨源切片兜底及 G3+ 先修解耦提示词",
    )
    llm_only: bool = Field(
        False,
        description=(
            "纯大模型模式（G0 基线）：不检索、不注入本体上下文，直接问模型。"
            "用于论文 G0-G3 生成层对比与前端同题对比演示"
        ),
    )
    stream: bool = Field(False, description="是否流式返回")
    course_space_id: str | None = Field(
        None,
        description=(
            "绑定的课程空间 id（双端架构）。用于：① 模型配置回退链定位课程教师默认配置；"
            "② 问答日志落到对应课程，驱动教师端班级学情聚合"
        ),
    )


@router.get("/status")
async def get_status() -> dict[str, Any]:
    """Return live corpus statistics from PostgreSQL."""
    async with AsyncSessionLocal() as s:
        doc_count = (await s.execute(text("SELECT count(*) FROM exp_netqa_documents"))).scalar() or 0
        chunk_count = (await s.execute(text("SELECT count(*) FROM exp_netqa_chunks"))).scalar() or 0
        concept_count = (await s.execute(text("SELECT count(*) FROM exp_netqa_concepts"))).scalar() or 0
        rel_count = (await s.execute(text("SELECT count(*) FROM exp_netqa_relations"))).scalar() or 0
        active_rel_count = (await s.execute(text("SELECT count(*) FROM exp_netqa_relations WHERE status = 'active'"))).scalar() or 0
        ann_count = (await s.execute(text("SELECT count(*) FROM exp_netqa_chunk_concepts"))).scalar() or 0

    return {
        "ok": True,
        "corpus": {
            "documents": doc_count,
            "chunks": chunk_count,
            "annotations": ann_count,
        },
        "ontology": {
            "concepts": concept_count,
            "relations_total": rel_count,
            "relations_active": active_rel_count,
            "relations_pending": rel_count - active_rel_count,
        },
    }


@router.post("/search")
async def execute_search(req: SearchRequest) -> dict[str, Any]:
    """Execute adaptive retrieval over exp_netqa_chunks."""
    res = await search(
        req.query,
        mode=req.mode,
        top_k=req.top_k,
        max_context_tokens=req.max_context_tokens,
        source_type=req.source_type,
        corpus_version=req.corpus_version,
        concept_index_source=req.concept_index_source,
        include_weak_scaffold=req.include_weak_scaffold,
    )
    # 与 /ask 同一套证据卡序列化：检索模式下前端也要能显示切片坐标
    res["sources"] = _serialize_sources(res.get("context_chunks", []))
    return res


@router.post("/ask")
async def ask_question(
    req: AskRequest,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Adaptive answer generation using topological scaffolding and disambiguation context.

    `llm_only=True` 走 G0 纯大模型基线：跳过检索与本体上下文，直接问模型。
    这是论文 G0-G3 生成层对比的最左端，也是前端同题对比演示的另一半。
    """
    if req.llm_only:
        retrieval_res = {
            "context": "",
            "context_chunks": [],
            "query_concepts": [],
            "scaffold_concepts": [],
            "graph_concepts": [],
            "concept_names": {},
            "contrast_pairs": [],
            "has_scaffold": False,
            "has_contrast": False,
            "tokens": 0,
        }
        prompt = (
            "你是一名《计算机网络》资深课程教学助教。请基于你的知识，"
            "准确、详尽、通俗易懂地解答学生的问题。若不确定请如实说明，不要编造。\n\n"
            "【学生问题】\n" + req.query
        )
    else:
        retrieval_res = await search(
            req.query,
            mode=req.mode,
            top_k=req.top_k,
            max_context_tokens=req.max_context_tokens,
            source_type=req.source_type,
            corpus_version=req.corpus_version,
            concept_index_source=req.concept_index_source,
            include_weak_scaffold=req.include_weak_scaffold,
        )
        context = retrieval_res["context"]
        if req.include_weak_scaffold:
            prompt = (
                "你是一名《计算机网络》资深课程教学助教。请结合参考资料与先修认知支架，"
                "准确、详尽、通俗易懂地解答学生的问题。\n\n"
                f"【参考资料】\n{context}\n\n"
                f"【学生问题】\n{req.query}\n\n"
                f"【答题要求】\n{G3P_REQUIREMENTS}"
            )
        else:
            prompt = f"""你是一名《计算机网络》资深课程教学助教。请基于以下提供的课程参考资料，准确、详尽、通俗易懂地解答学生的问题。

【参考资料】
{context}

【学生问题】
{req.query}

【答题要求】
1. 若资料中提供了【前置支架知识】，请首先简明回顾前置支撑机理（帮助学生打通认知阶梯），再深入讲解核心问题。
2. 若资料中提供了【概念辨析对比矩阵】，请在回答中显式使用 Markdown 表格横向对比概念差异，消除混淆。
3. 紧扣参考资料，条理清晰、层次分明，若资料未提及请如实说明。"""

    # 模型配置走双端回退链（自有 → 课程教师默认 → 系统默认 → 无）：
    # 学生端无需自配 API Key 也能问答。主问答链路（chat_service）仍旧 BYOK 优先。
    started = time.monotonic()
    async with AsyncSessionLocal() as db:
        user_cfg = await resolve_netqa_llm_config(db, current_user, req.course_space_id)
    llm = LLM.from_config(user_cfg)
    messages = [
        {"role": "system", "content": "你是一名严谨专业的《计算机网络》自适应教学助教。"},
        {"role": "user", "content": prompt},
    ]

    async def _persist_log() -> None:
        """问答完成后落 exp_netqa_qa_logs；委托模块级 _persist_qa_log，便于单测 mock。"""
        await _persist_qa_log(
            current_user=current_user,
            query=req.query,
            mode=req.mode,
            llm_only=req.llm_only,
            retrieval_res=retrieval_res,
            corpus_version=req.corpus_version,
            course_space_id=req.course_space_id,
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    if req.stream:
        async def event_generator():
            # 首包下发检索侧元数据（与非流式返回同一份构造函数 + 同一模型来源字段，防漂移）
            meta = {
                "type": "meta",
                **_retrieval_meta(retrieval_res, req.mode, req.query),
                "llm_config_source": user_cfg.get("source"),
            }
            yield f"data: {json.dumps(meta, ensure_ascii=False)}\n\n"

            try:
                async for chunk in llm.chat_stream(messages, temperature=0.3):
                    payload = {"type": "token", "content": chunk}
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            except Exception as e:
                payload = {"type": "error", "error": str(e)}
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            finally:
                # 流式结束（正常/异常/客户端断开）都落库，保证提问档案完整
                await _persist_log()

            yield "data: [DONE]\n\n"

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    # Non-streaming
    error: str | None = None
    try:
        answer = await llm.chat(messages, temperature=0.3)
    except Exception as e:
        # 原先把异常文案塞进 answer 字段，前端无从区分"模型答的"与"模型挂了"，
        # 异常字符串会被当成正常回答渲染。改为 answer 置空 + 独立 error 字段。
        answer = ""
        error = f"大模型回答生成异常: {e}"

    await _persist_log()

    return {
        **_retrieval_meta(retrieval_res, req.mode, req.query),
        "answer": answer,
        "error": error,
        "llm_config_source": user_cfg.get("source"),
    }


@router.get("/eval/results")
async def get_eval_results() -> dict[str, Any]:
    """Return latest Net-Eval M0 ~ M5 evaluation results."""
    if not EVAL_RESULTS_PATH.exists():
        raise HTTPException(status_code=404, detail="Net-Eval benchmark results not found.")
    return json.loads(EVAL_RESULTS_PATH.read_text(encoding="utf-8"))


@router.get("/ontology/stats")
async def get_ontology_stats() -> dict[str, Any]:
    """Return ontology v1 stats and CQ evaluation report."""
    if not ONTOLOGY_STATS_PATH.exists():
        raise HTTPException(status_code=404, detail="Ontology stats not found.")
    return json.loads(ONTOLOGY_STATS_PATH.read_text(encoding="utf-8"))


# ── 本体子图（可视化）────────────────────────────────────────────────────
#: 有方向的关系类型：PrerequisiteOf 的 source 是 target 的先修。
DIRECTED_RELATIONS = frozenset({"PrerequisiteOf"})

ROLE_SEED = "seed"
ROLE_PREREQ = "prerequisite"
ROLE_SUCCESSOR = "successor"
ROLE_NEIGHBOR = "neighbor"

#: 截断优先级：先修链 > 后继 > 邻接。数值越小越先保留。
ROLE_PRIORITY: dict[str, int] = {
    ROLE_SEED: 0,
    ROLE_PREREQ: 1,
    ROLE_SUCCESSOR: 2,
    ROLE_NEIGHBOR: 3,
}


class SubgraphNode(BaseModel):
    id: str
    name: str
    type: str
    section_path: str | None = None
    chunk_count: int = 0
    hop: int = 0
    role: str = ROLE_NEIGHBOR


class SubgraphEdge(BaseModel):
    source: str
    target: str
    type: str
    confidence: float = 0.0
    status: str = "active"
    strength: str = "weak"


class SubgraphResponse(BaseModel):
    seeds: list[str]
    nodes: list[SubgraphNode]
    edges: list[SubgraphEdge]
    hops: int
    truncated: bool = False
    total_nodes: int = 0


async def _fetch_incident_edges(
    sess: AsyncSession, ids: list[str], statuses: list[str]
) -> list[dict[str, Any]]:
    """取与给定概念集合相邻的全部关系边（一跳）。"""
    if not ids:
        return []
    rows = (
        await sess.execute(
            text(
                """
                SELECT source_id, target_id, relation_type, confidence, status, strength
                FROM exp_netqa_relations
                WHERE (source_id = ANY(:ids) OR target_id = ANY(:ids))
                  AND status = ANY(:statuses)
                """
            ),
            {"ids": ids, "statuses": statuses},
        )
    ).mappings().all()
    return [dict(r) for r in rows]


def _assign_roles(
    seeds: set[str], depth: dict[str, int], edges: list[dict[str, Any]]
) -> dict[str, str]:
    """按 PrerequisiteOf 方向给非种子节点定角色，供前端分层布局。

    PrerequisiteOf 的语义是 source 为 target 的先修，因此：
    - 从种子沿 source 方向走到 → prerequisite（先修，画在左侧）
    - 从种子沿 target 方向走到 → successor（后继，画在右侧）
    - 其余（ContrastsWith / PartOf 等）→ neighbor
    """
    roles: dict[str, str] = {cid: ROLE_SEED for cid in seeds}
    # 按跳数由近及远传播，保证 2 跳节点能继承 1 跳节点的角色
    for cid in sorted(depth, key=lambda c: (depth[c], c)):
        if cid in roles:
            continue
        role = ROLE_NEIGHBOR
        for e in edges:
            if e["relation_type"] not in DIRECTED_RELATIONS:
                continue
            if e["source_id"] == cid and roles.get(e["target_id"]) in (ROLE_SEED, ROLE_PREREQ):
                role = ROLE_PREREQ
                break
            if e["target_id"] == cid and roles.get(e["source_id"]) in (ROLE_SEED, ROLE_SUCCESSOR):
                role = ROLE_SUCCESSOR
                break
        roles[cid] = role
    return roles


@router.get("/ontology/subgraph", response_model=SubgraphResponse)
async def get_ontology_subgraph(
    concepts: str | None = Query(None, description="逗号分隔的概念 id，作为子图种子"),
    query: str | None = Query(None, description="自然语言问题；未给 concepts 时用本体词表链接出种子"),
    hops: int = Query(2, ge=1, le=3, description="扩展跳数，与检索期 max_hops 对齐"),
    limit: int = Query(60, ge=5, le=200, description="节点上限，防止全图退化成毛球"),
    include_pending: bool = Query(False, description="是否包含 pending 候选边（默认只画 active）"),
) -> SubgraphResponse:
    """返回以命中概念为中心的局部子图。

    只做局部邻域而非全图：582 条边全画会退化成毛球，反而比徽章更难读。
    默认只取 active 边——与检索期实际使用的边一致，保证"画出来的就是检索走的"。
    """
    seed_ids = [c.strip() for c in (concepts or "").split(",") if c.strip()]
    if not seed_ids and not (query or "").strip():
        raise HTTPException(status_code=400, detail="需要 concepts 或能链接到本体概念的 query")

    statuses = ["active", "pending"] if include_pending else ["active"]

    async with AsyncSessionLocal() as sess:
        if not seed_ids and query:
            # 使用库内 active 动态概念索引（覆盖第8版 v2 新增及教师审核概念；DB 无数据时自动回退静态词表）
            c_index = await get_concept_index_for_session(sess, "db")
            matched = c_index.match(query)
            seed_ids = [cid for cid, _ in sorted(matched.items(), key=lambda kv: -kv[1])][:5]
            if not seed_ids:
                raise HTTPException(
                    status_code=400, detail="需要 concepts 或能链接到本体概念的 query"
                )
        depth: dict[str, int] = {cid: 0 for cid in seed_ids}
        edges_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        frontier = list(seed_ids)
        for hop in range(1, hops + 1):
            rows = await _fetch_incident_edges(sess, frontier, statuses)
            next_frontier: list[str] = []
            for r in rows:
                edges_by_key.setdefault(
                    (r["source_id"], r["target_id"], r["relation_type"]), r
                )
                for nb in (r["source_id"], r["target_id"]):
                    if nb not in depth:
                        depth[nb] = hop
                        next_frontier.append(nb)
            if not next_frontier:
                break
            frontier = next_frontier

        # 角色先于截断计算：截断时按"教学意义"排序，而不是按 id 字典序，
        # 否则 1 跳的邻接概念会挤掉 2 跳的先修概念——而先修链才是论文要展示的东西。
        all_edges = list(edges_by_key.values())
        all_roles = _assign_roles(set(seed_ids) & set(depth), depth, all_edges)
        ordered = sorted(
            depth,
            key=lambda c: (ROLE_PRIORITY.get(all_roles.get(c, ROLE_NEIGHBOR), 9), depth[c], c),
        )
        kept = ordered[:limit]
        kept_set = set(kept)
        truncated = len(ordered) > len(kept)

        meta_rows = (
            await sess.execute(
                text(
                    """
                    SELECT id, name, concept_type, section_path, chunk_count
                    FROM exp_netqa_concepts
                    WHERE id = ANY(:ids)
                    """
                ),
                {"ids": kept},
            )
        ).mappings().all()
        meta = {r["id"]: dict(r) for r in meta_rows}

    edges = [
        e
        for e in edges_by_key.values()
        if e["source_id"] in kept_set and e["target_id"] in kept_set
    ]
    roles = _assign_roles(set(seed_ids) & kept_set, depth, edges)

    nodes = [
        SubgraphNode(
            id=cid,
            name=meta.get(cid, {}).get("name") or cid,
            type=meta.get(cid, {}).get("concept_type") or "CONCEPT",
            section_path=meta.get(cid, {}).get("section_path"),
            chunk_count=meta.get(cid, {}).get("chunk_count") or 0,
            hop=depth[cid],
            role=roles.get(cid, ROLE_NEIGHBOR),
        )
        for cid in kept
    ]
    return SubgraphResponse(
        seeds=[c for c in seed_ids if c in kept_set],
        nodes=nodes,
        edges=[
            SubgraphEdge(
                source=e["source_id"],
                target=e["target_id"],
                type=e["relation_type"],
                confidence=float(e["confidence"] or 0),
                status=e["status"],
                strength=e["strength"],
            )
            for e in edges
        ],
        hops=hops,
        truncated=truncated,
        total_nodes=len(ordered),
    )


# ════════════════════════════════════════════════════════════════
# Stage 3 · 五模块一体化工作台（Tab 1 文档管理 / Tab 2 抽取审核 / Tab 3 本体生成存储）
# ════════════════════════════════════════════════════════════════


class ReviewAction(BaseModel):
    action: str = Field(
        ..., description="approve(通过) | reject(驳回) | defer(暂缓)"
    )
    note: str | None = Field(None, description="人工终审意见（可选）")


@router.get("/documents")
async def list_documents(
    source_type: str | None = Query(None, description="按五类资源过滤"),
    corpus_version: str | None = Query(None, description="按语料版本过滤"),
) -> dict[str, Any]:
    """Tab 1 文档管理：文档列表 + 五类资源聚合统计。"""
    async with AsyncSessionLocal() as s:
        return await netqa_service.list_documents(
            s, source_type=source_type, corpus_version=corpus_version
        )


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: str, current_user: User = Depends(require_teacher)
) -> dict[str, Any]:
    """Tab 1 删除文档（教师专属）。v1 基线文档拒绝删除（保护 M0-M5 可复现性）。"""
    async with AsyncSessionLocal() as s:
        res = await netqa_service.delete_document(s, doc_id)
    if not res.get("ok"):
        if res.get("reason") == "not_found":
            raise HTTPException(status_code=404, detail="文档不存在")
        raise HTTPException(status_code=409, detail=res.get("detail") or "删除被拒绝")
    return res


@router.get("/relations/pending")
async def list_pending_relations(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    signal: str | None = Query(None, description="按规则信号过滤，如 quote_mismatch"),
    only_unjudged: bool = Query(False, description="只要 LLM 未复判过的"),
) -> dict[str, Any]:
    """Tab 2 人工终审队列：pending 候选边 + LLM 判定 + 原文证据。"""
    async with AsyncSessionLocal() as s:
        return await netqa_service.list_pending_relations(
            s,
            limit=limit,
            offset=offset,
            signal=signal,
            only_unjudged=only_unjudged,
        )


@router.get("/relations/review-stats")
async def get_review_stats() -> dict[str, Any]:
    """Tab 2 顶栏：各状态关系数与 LLM 复判覆盖情况。"""
    async with AsyncSessionLocal() as s:
        return await netqa_service.get_review_stats(s)


@router.patch("/relations/{relation_id}/review")
async def review_relation(
    relation_id: str,
    body: ReviewAction,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Tab 2 一键终审：approve / reject / defer（教师专属写操作）。

    审核后概念索引会失效，新 active 的边下一次检索即生效。
    """
    if not settings.ontology_object_policy_enabled:
        await require_teacher(current_user)
    if settings.ontology_object_policy_enabled:
        try:
            res = await netqa_actions.review_relation_action(
                db,
                actor=current_user,
                relation_id=relation_id,
                action=body.action,
                note=body.note,
            )
        except netqa_actions.ActionError as exc:
            raise HTTPException(
                status_code=403 if exc.reason == "policy_denied" else 422,
                detail=exc.message,
            ) from exc
    else:
        res = await netqa_service.review_relation(
            db,
            relation_id,
            action=body.action,
            reviewer_id=current_user.id,
            note=body.note,
        )
    if not res.get("ok"):
        if res.get("reason") == "not_found":
            raise HTTPException(status_code=404, detail="关系不存在")
        raise HTTPException(status_code=400, detail="非法终审动作")
    return res


@router.get("/ontology/report")
async def get_ontology_report() -> dict[str, Any]:
    """Tab 3 本体质检：CQ + C1-C3 约束 + R1-R3 推理边统计。

    在 canonical 字段（validation.rules / validation.total_violations /
    validation.passed / inference / inferred_total / cq / cq_summary）之上，
    补充前端 KPI 已兼容的**扁平别名**，避免前端两套字段名对不上：
      cq_total / cq_passed / cq_partial / cq_fail
      violations_count（= validation.total_violations）
      constraints（= validation，别名）
      reasoning（= inference + inferred_count）
    canonical 字段保持不变，既有单测与其它调用方零影响。
    """
    async with AsyncSessionLocal() as s:
        report = await netqa_service.build_ontology_report(s)

    validation = report.get("validation") or {}
    cq_summary = report.get("cq_summary") or {}
    inference = report.get("inference") or {}
    report.update(
        {
            "cq_total": cq_summary.get("total", 0),
            "cq_passed": cq_summary.get("pass", 0),
            "cq_partial": cq_summary.get("partial", 0),
            "cq_fail": cq_summary.get("fail", 0),
            "violations_count": validation.get("total_violations", 0),
            "constraints_passed": validation.get("passed", None),
            "constraints": validation,
            "reasoning": {**inference, "inferred_count": report.get("inferred_total", 0)},
            "inferred_count": report.get("inferred_total", 0),
        }
    )
    return report


@router.get("/ontology/export")
async def export_ontology(
    include_pending: bool = Query(False, description="连 pending 边一起导出"),
    current_user: User = Depends(require_teacher),
) -> dict[str, Any]:
    """Tab 3 一键导出 OWL/TTL（教师专属写操作），返回文件路径与 roundtrip 校验结果。

    导出到 `graduation-design/netqa_corpus/_derived/netqa_owl_v2/`（保护冻结的 v1 产物），
    这样论文里引用的最新导出路径与页面下载保持一致。
    """
    out_dir = ARTIFACT_DIR / "netqa_owl_v2"
    async with AsyncSessionLocal() as s:
        res = await netqa_service.export_ontology_files(
            s, out_dir, include_pending=include_pending
        )
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="库内没有可导出的概念")
    return res


@router.post("/ontology/sync-neo4j")
async def sync_neo4j(current_user: User = Depends(require_teacher)) -> dict[str, Any]:
    """Tab 3 一键同步 Neo4j（教师专属写操作）。

    未配置/连不上时返回 degraded 结果（HTTP 200），前端据此提示
    「图库未启用，已回退 PostgreSQL」——不是错误，是设计内的降级。
    """
    async with AsyncSessionLocal() as s:
        res = await netqa_service.sync_ontology_to_neo4j(s)
    if not res.get("ok") and res.get("reason") == "no_concepts":
        raise HTTPException(status_code=404, detail="库内没有可同步的概念")
    return res


@router.get("/neo4j/stats")
async def neo4j_stats() -> dict[str, Any]:
    """图库规模（Tab 3 展示用，未配置时降级）。"""
    from app.experimental.netqa import neo4j_store as ns

    return ns.graph_stats()


