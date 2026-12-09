"""NetQA 本体子图端点测试。

覆盖三件事：
1. `_assign_roles` 的方向语义（PrerequisiteOf 的 source 是先修）；
2. 无种子时的 400 契约；
3. 真库上的子图结构自洽（边两端必在节点集内、种子必在节点集内）。
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.config import settings
from app.experimental.netqa.router import (
    ROLE_NEIGHBOR,
    ROLE_PREREQ,
    ROLE_SEED,
    ROLE_SUCCESSOR,
    _assign_roles,
    get_ontology_subgraph,
)

# ── 纯函数：角色判定 ────────────────────────────────────────────────────


def test_assign_roles_marks_seed_and_prerequisite():
    depth = {"A": 0, "B": 1}
    edges = [
        {"source_id": "B", "target_id": "A", "relation_type": "PrerequisiteOf"},
    ]
    roles = _assign_roles({"A"}, depth, edges)
    assert roles["A"] == ROLE_SEED
    # B 是 A 的先修（source 为 target 的先修）
    assert roles["B"] == ROLE_PREREQ


def test_assign_roles_marks_successor():
    depth = {"A": 0, "C": 1}
    edges = [
        {"source_id": "A", "target_id": "C", "relation_type": "PrerequisiteOf"},
    ]
    roles = _assign_roles({"A"}, depth, edges)
    assert roles["C"] == ROLE_SUCCESSOR


def test_assign_roles_propagates_to_second_hop():
    # A <- B <- C：C 是 B 的先修，B 是 A 的先修 → C 也应是 prerequisite
    depth = {"A": 0, "B": 1, "C": 2}
    edges = [
        {"source_id": "B", "target_id": "A", "relation_type": "PrerequisiteOf"},
        {"source_id": "C", "target_id": "B", "relation_type": "PrerequisiteOf"},
    ]
    roles = _assign_roles({"A"}, depth, edges)
    assert roles["B"] == ROLE_PREREQ
    assert roles["C"] == ROLE_PREREQ


def test_assign_roles_non_directed_relation_is_neighbor():
    depth = {"A": 0, "D": 1}
    edges = [
        {"source_id": "A", "target_id": "D", "relation_type": "ContrastsWith"},
    ]
    roles = _assign_roles({"A"}, depth, edges)
    assert roles["D"] == ROLE_NEIGHBOR


# ── 端点契约 ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_subgraph_requires_seed():
    with pytest.raises(HTTPException) as exc:
        await get_ontology_subgraph(
            concepts=None, query=None, hops=2, limit=60, include_pending=False
        )
    assert exc.value.status_code == 400


@pytest.mark.asyncio
@pytest.mark.skipif(
    settings.database_url.startswith("sqlite"),
    reason="requires PostgreSQL integration data",
)
async def test_subgraph_structure_is_self_consistent():
    res = await get_ontology_subgraph(
        concepts="NET_ALG_TCP", query=None, hops=2, limit=60, include_pending=False
    )
    node_ids = {n.id for n in res.nodes}
    assert node_ids, "子图不应为空"
    assert "NET_ALG_TCP" in res.seeds
    assert set(res.seeds) <= node_ids

    # 边两端必须都在节点集内，否则前端会画出悬空边
    for e in res.edges:
        assert e.source in node_ids, f"悬空边 source: {e.source}"
        assert e.target in node_ids, f"悬空边 target: {e.target}"

    # 默认只画 active 边，与检索期实际使用的边一致
    assert all(e.status == "active" for e in res.edges)
    assert all(n.role in {ROLE_SEED, ROLE_PREREQ, ROLE_SUCCESSOR, ROLE_NEIGHBOR} for n in res.nodes)
    assert all(n.hop <= res.hops for n in res.nodes)


@pytest.mark.asyncio
@pytest.mark.skipif(
    settings.database_url.startswith("sqlite"),
    reason="requires PostgreSQL integration data",
)
async def test_subgraph_respects_node_limit():
    res = await get_ontology_subgraph(
        concepts="NET_ALG_TCP", query=None, hops=2, limit=5, include_pending=False
    )
    assert len(res.nodes) <= 5
    assert res.truncated is True
    assert res.total_nodes > len(res.nodes)


@pytest.mark.asyncio
@pytest.mark.skipif(
    settings.database_url.startswith("sqlite"),
    reason="requires PostgreSQL integration data",
)
async def test_subgraph_resolves_seed_from_query():
    res = await get_ontology_subgraph(
        concepts=None, query="为什么 TCP 建立连接需要三次握手", hops=1, limit=30, include_pending=False
    )
    assert res.seeds, "自然语言问题应能链接出种子概念"
