"""FastAPI router for the isolated NetQA experimental channel.

All routes are under /api/experimental/netqa/*.
Provides endpoints for:
- /status: Overview of corpus chunks, concepts, relations, and CQs.
- /search: Adaptive retrieval with mode selection (dense, hybrid, scaffold, contrast, full).
- /ask: LLM question answering with scaffolding & contrastive matrix context.
- /eval/results: Net-Eval benchmark results.
- /ontology: Concepts and relations topology inspection.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.llm import LLM
from app.db.database import AsyncSessionLocal
from app.experimental.netqa.ontology import load_seed_concepts
from app.experimental.netqa.retrieval import search

router = APIRouter(prefix="/experimental/netqa", tags=["experimental-netqa"])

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


class SearchRequest(BaseModel):
    query: str = Field(..., description="用户提问或检索关键词")
    mode: str = Field("full", description="检索模式: dense(M0) | hybrid(M1) | graph(M2) | contrast(M3) | scaffold(M4) | full(M5)")
    top_k: int = Field(5, ge=1, le=20)
    max_context_tokens: int = Field(1500, ge=200, le=4000)
    source_type: str | None = Field("slides", description="检索源: slides | exam | null")


class AskRequest(BaseModel):
    query: str = Field(..., description="学生提问")
    mode: str = Field("full", description="检索与增强模式: dense(M0) | hybrid(M1) | graph(M2) | contrast(M3) | scaffold(M4) | full(M5)")
    top_k: int = Field(5, ge=1, le=20)
    max_context_tokens: int = Field(1500, ge=200, le=4000)
    source_type: str | None = Field("slides", description="检索源: slides | exam | null")
    stream: bool = Field(False, description="是否流式返回")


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
    )
    # 与 /ask 同一套证据卡序列化：检索模式下前端也要能显示切片坐标
    res["sources"] = _serialize_sources(res.get("context_chunks", []))
    return res


@router.post("/ask")
async def ask_question(req: AskRequest) -> Any:
    """Adaptive answer generation using topological scaffolding and disambiguation context."""
    retrieval_res = await search(
        req.query,
        mode=req.mode,
        top_k=req.top_k,
        max_context_tokens=req.max_context_tokens,
        source_type=req.source_type,
    )
    context = retrieval_res["context"]
    prompt = f"""你是一名《计算机网络》资深课程教学助教。请基于以下提供的课程参考资料，准确、详尽、通俗易懂地解答学生的问题。

【参考资料】
{context}

【学生问题】
{req.query}

【答题要求】
1. 若资料中提供了【前置支架知识】，请首先简明回顾前置支撑机理（帮助学生打通认知阶梯），再深入讲解核心问题。
2. 若资料中提供了【概念辨析对比矩阵】，请在回答中显式使用 Markdown 表格横向对比概念差异，消除混淆。
3. 紧扣参考资料，条理清晰、层次分明，若资料未提及请如实说明。"""

    llm = LLM()
    messages = [
        {"role": "system", "content": "你是一名严谨专业的《计算机网络》自适应教学助教。"},
        {"role": "user", "content": prompt},
    ]

    if req.stream:
        async def event_generator():
            # 首包下发检索侧元数据（与下方非流式返回同一份构造函数，防字段漂移）
            yield f"data: {json.dumps({'type': 'meta', **_retrieval_meta(retrieval_res, req.mode, req.query)}, ensure_ascii=False)}\n\n"

            try:
                async for chunk in llm.chat_stream(messages, temperature=0.3):
                    payload = {"type": "token", "content": chunk}
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            except Exception as e:
                payload = {"type": "error", "error": str(e)}
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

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

    return {
        **_retrieval_meta(retrieval_res, req.mode, req.query),
        "answer": answer,
        "error": error,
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
