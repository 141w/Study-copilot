"""Stage 2：Neo4j 图数据库同步（双轨存储的第二轨）。

对应任务书「导入进相关图数据库进行本体存储」。

## 职责边界

* **PostgreSQL + pgvector**：毫秒级在线 Hybrid RRF 检索（主轨，检索路径走这里）；
* **Neo4j**：图本体持久化 + Cypher 图谱推理查询 + 原生图库可视化。

两者不是主备关系，是分工——不要把检索查询改到 Neo4j 上，那会让
每次问答多一次网络往返，且丢掉 pgvector 的 HNSW 索引优势。

## 优雅降级（CI 全绿的前提）

未配置 `NEO4J_URI`、或容器没起、或连接失败，本模块所有公开函数都返回
`{"ok": False, "reason": ...}` 而**不抛异常**。后端单测因此不需要 Docker；
评阅/答辩电脑不便起容器时，系统也只是少了图库可视化，检索问答照常工作。
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable
from typing import Any

logger = logging.getLogger(__name__)

#: 每次 MERGE 的批量大小。Neo4j 单事务几千边没问题，但批量小一点
#: 便于失败重试且不会让单条查询的解析代价过高。
BATCH_SIZE = 500


def neo4j_settings() -> dict[str, Any]:
    """从环境变量读 Neo4j 连接配置。

    三项留空即视为「未启用」——这是降级模式的判定依据。
    """
    return {
        "uri": (os.getenv("NEO4J_URI") or "").strip(),
        "user": (os.getenv("NEO4J_USER") or "neo4j").strip(),
        "password": (os.getenv("NEO4J_PASSWORD") or "").strip(),
    }


def is_configured() -> bool:
    """是否配置了 Neo4j（三项齐备才算）。"""
    s = neo4j_settings()
    return bool(s["uri"] and s["password"])


def _unconfigured(reason: str = "neo4j not configured") -> dict[str, Any]:
    return {"ok": False, "reason": reason, "degraded": True}


def _open_driver():
    """打开 Neo4j 驱动。未安装依赖或配置缺失时返回 None。"""
    if not is_configured():
        return None
    try:
        from neo4j import GraphDatabase
    except ImportError:
        logger.warning("neo4j driver not installed; graph store degraded")
        return None
    s = neo4j_settings()
    try:
        return GraphDatabase.driver(s["uri"], auth=(s["user"], s["password"]))
    except Exception as exc:
        logger.warning("neo4j driver init failed: %s", exc)
        return None


#: 概念节点的 Cypher。用 MERGE 保证幂等——同一本体重复同步不会翻倍。
MERGE_CONCEPT_CYPHER = """
UNWIND $rows AS row
MERGE (c:Concept {id: row.id})
SET c.name = row.name,
    c.type = row.type,
    c.aliases = row.aliases,
    c.section_path = row.section_path,
    c.status = row.status,
    c.source = 'netqa'
SET c += row.scope
RETURN count(c) AS merged
"""

#: 关系边的 Cypher。
#:
#: **两个关键点（2026-11-26 实测踩坑后修正）**：
#:
#: 1. `MERGE (s)-[r:REL {relation_type: row.relation_type}]->(t)` ——
#:    MERGE 的模式里**必须带上 relation_type**。若只写 `[r:REL]`，
#:    同一对节点间的多条不同类型关系会被折叠成一条，后写入的
#:    SET 覆盖前一条，造成静默数据丢失。实测：v1 里
#:    `域名 -> DNS` 同时有 PrerequisiteOf 与 ImplementedBy 两种关系，
#:    不带 relation_type 的 MERGE 会把两条压成一条。
#:
#: 2. 用 `MATCH` 而非 `MERGE` 找端点——端点不存在时这条边不建，
#:    由调用方统计 skipped。若用 MERGE 建端点会产生「只有边没有节点」
#:    的幽灵概念，比丢边更难排查。
MERGE_RELATION_CYPHER = """
UNWIND $rows AS row
MATCH (s:Concept {id: row.source_id})
MATCH (t:Concept {id: row.target_id})
MERGE (s)-[r:REL {relation_type: row.relation_type}]->(t)
SET r.strength = row.strength,
    r.confidence = row.confidence,
    r.signal = row.signal,
    r.status = row.status,
    r.source = 'netqa'
SET r += row.scope
RETURN count(r) AS merged
"""


def sync_concepts(
    driver: Any,
    concepts: Iterable[dict[str, Any]],
    *,
    scope_id: str | None = None,
) -> dict[str, Any]:
    """把概念 MERGE 进 Neo4j。返回 {ok, merged, reason?}。"""
    rows = [
        {
            "id": c.get("id") or "",
            "name": c.get("name") or "",
            "type": str(c.get("type") or "").upper(),
            "aliases": list(c.get("aliases") or []),
            "section_path": c.get("section_path") or "",
            "status": c.get("status") or "active",
            "scope": {"scope_id": scope_id} if scope_id else {},
        }
        for c in concepts
        if c.get("id")
    ]
    if not rows:
        return {"ok": True, "merged": 0}

    merged = 0
    try:
        with driver.session() as sess:
            for i in range(0, len(rows), BATCH_SIZE):
                batch = rows[i : i + BATCH_SIZE]
                res = sess.run(MERGE_CONCEPT_CYPHER, rows=batch)
                merged += int(res.single()["merged"] or 0)
    except Exception as exc:
        logger.warning("neo4j sync_concepts failed: %s", exc)
        return {"ok": False, "reason": f"sync_concepts: {exc}", "degraded": True}
    return {"ok": True, "merged": merged}


def sync_relations(
    driver: Any,
    relations: Iterable[dict[str, Any]],
    *,
    scope_id: str | None = None,
) -> dict[str, Any]:
    """把关系 MERGE 进 Neo4j。返回 {ok, merged, skipped, reason?}。"""
    rows = [
        {
            "source_id": r.get("source_id") or "",
            "target_id": r.get("target_id") or "",
            "relation_type": r.get("relation_type") or "",
            "strength": r.get("strength") or "weak",
            "confidence": float(r.get("confidence") or 0.0),
            "signal": r.get("signal") or "",
            "status": r.get("status") or "pending",
            "scope": {"scope_id": scope_id} if scope_id else {},
        }
        for r in relations
        if r.get("source_id") and r.get("target_id")
    ]
    if not rows:
        return {"ok": True, "merged": 0, "skipped": 0}

    merged = 0
    try:
        with driver.session() as sess:
            for i in range(0, len(rows), BATCH_SIZE):
                batch = rows[i : i + BATCH_SIZE]
                res = sess.run(MERGE_RELATION_CYPHER, rows=batch)
                merged += int(res.single()["merged"] or 0)
    except Exception as exc:
        logger.warning("neo4j sync_relations failed: %s", exc)
        return {"ok": False, "reason": f"sync_relations: {exc}", "degraded": True}

    # MERGE 是按 (source, target, relation_type) 去重的：传入 N 条但只有
    # M 条真的建/更新了边，差集就是被端点缺失（MATCH 不上）吃掉的。
    # 这个数必须报出来——静默丢边比报错更难排查（OWL 导出侧同理）。
    skipped = len(rows) - merged
    if skipped:
        logger.warning(
            "neo4j sync_relations: %d/%d edges skipped (dangling endpoints or "
            "duplicate pairs)",
            skipped,
            len(rows),
        )

    return {"ok": True, "merged": merged, "skipped": max(0, skipped)}


CLEAR_SCOPE_RELATIONS_CYPHER = """
MATCH (c:Concept {scope_id: $scope_id})-[r:REL]-()
WITH DISTINCT r
DELETE r
RETURN count(r) AS deleted
"""

DELETE_RELATIONS_CYPHER = """
UNWIND $rows AS row
MATCH (s:Concept {id: row.source_id})-[r:REL {relation_type: row.relation_type}]->(t:Concept {id: row.target_id})
DELETE r
RETURN count(r) AS deleted
"""


def clear_scope_relations(driver: Any, scope_id: str) -> dict[str, Any]:
    """Delete every REL edge attached to a scope, including rejected/stale edges."""
    if not scope_id:
        return {"ok": False, "reason": "scope_id is required", "degraded": False}
    try:
        with driver.session() as sess:
            deleted = int(sess.run(CLEAR_SCOPE_RELATIONS_CYPHER, scope_id=scope_id).single()["deleted"] or 0)
        return {"ok": True, "deleted": deleted}
    except Exception as exc:
        logger.warning("neo4j clear_scope_relations failed: %s", exc)
        return {"ok": False, "reason": f"clear_scope_relations: {exc}", "degraded": True}


def delete_relations(driver: Any, relations: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Delete an explicit set of relationship keys before merging replacements."""
    rows = [
        {
            "source_id": relation.get("source_id") or "",
            "target_id": relation.get("target_id") or "",
            "relation_type": relation.get("relation_type") or "",
        }
        for relation in relations
        if relation.get("source_id") and relation.get("target_id") and relation.get("relation_type")
    ]
    if not rows:
        return {"ok": True, "deleted": 0}
    deleted = 0
    try:
        with driver.session() as sess:
            for index in range(0, len(rows), BATCH_SIZE):
                batch = rows[index : index + BATCH_SIZE]
                deleted += int(sess.run(DELETE_RELATIONS_CYPHER, rows=batch).single()["deleted"] or 0)
        return {"ok": True, "deleted": deleted}
    except Exception as exc:
        logger.warning("neo4j delete_relations failed: %s", exc)
        return {"ok": False, "reason": f"delete_relations: {exc}", "degraded": True}


def sync_ontology(
    concepts: Iterable[dict[str, Any]],
    relations: Iterable[dict[str, Any]],
    *,
    only_active: bool = True,
    scope_id: str | None = None,
    replace_scope: bool = False,
    relations_to_delete: Iterable[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """一键同步整个本体。未配置/未安装/连接失败都优雅降级。

    这是后端 `POST /ontology/sync-neo4j` 的直接实现。传入 scope_id +
    replace_scope=True 可先清理该 scope 的全部旧边，再写入当前快照；也可用
    relations_to_delete 显式删除被驳回的关系键。
    """
    if replace_scope and not scope_id:
        return {"ok": False, "reason": "replace_scope requires scope_id", "degraded": False}
    if not is_configured():
        return _unconfigured()

    driver = _open_driver()
    if driver is None:
        return _unconfigured("neo4j driver unavailable")

    try:
        driver.verify_connectivity()
    except Exception as exc:
        try:
            driver.close()
        except Exception:
            pass
        return _unconfigured(f"neo4j unreachable: {exc}")

    try:
        cons = [c for c in concepts]
        rels = list(relations)
        if only_active:
            rels = [r for r in rels if (r.get("status") or "pending") == "active"]

        scope_deleted = 0
        if replace_scope:
            cleaned = clear_scope_relations(driver, scope_id or "")
            if not cleaned.get("ok"):
                return {**cleaned, "stage": "scope_cleanup"}
            scope_deleted = int(cleaned.get("deleted", 0))

        explicit_deleted = 0
        if relations_to_delete is not None:
            removed = delete_relations(driver, relations_to_delete)
            if not removed.get("ok"):
                return {**removed, "stage": "explicit_cleanup"}
            explicit_deleted = int(removed.get("deleted", 0))

        c_res = sync_concepts(driver, cons, scope_id=scope_id)
        if not c_res.get("ok"):
            return {**c_res, "stage": "concepts"}

        r_res = sync_relations(driver, rels, scope_id=scope_id)
        if not r_res.get("ok"):
            return {**r_res, "stage": "relations"}

        return {
            "ok": True,
            "degraded": False,
            "concepts_merged": c_res.get("merged", 0),
            "relations_merged": r_res.get("merged", 0),
            "relations_skipped": r_res.get("skipped", 0),
            "scope_relations_deleted": scope_deleted,
            "relations_deleted": explicit_deleted,
        }
    finally:
        try:
            driver.close()
        except Exception:
            pass


#: 先修回溯查询（Neo4j 侧等价实现，供图谱展示与 Cypher 推理演示）。
#:
#: **方向（2026-11-26 实测后修正）**：`prerequisiteOf(source, target)` 的语义是
#: 「source 是 target 的先修」。所以查「X 的先修」必须找**指向 X 的入边**
#: `(prereq)-[:REL]->(start)`；写成出边查到的是后继概念，方向整个反了。
#: 与 retrieval.py scaffold 回溯的语义（沿 source 向上找先修）一致。
PREREQUISITE_PATH_CYPHER = """
MATCH path = (prereq:Concept)-[:REL*1..2]->(start:Concept {id: $seed_id})
WHERE ALL(r IN relationships(path) WHERE r.relation_type = 'PrerequisiteOf'
      AND r.status = 'active')
RETURN DISTINCT prereq.id AS id, prereq.name AS name, length(path) AS hops
ORDER BY hops, prereq.id
LIMIT $limit
"""


def query_prerequisite_paths(
    seed_id: str,
    *,
    max_hops: int = 2,
    limit: int = 20,
) -> dict[str, Any]:
    """查某概念的先修链（Cypher 变长路径）。

    与 retrieval.py 的 scaffold 回溯语义一致，但走图库——
    论文里可以用它演示「同一回溯在图数据库上的等价表达」。
    """
    if not is_configured():
        return _unconfigured()
    driver = _open_driver()
    if driver is None:
        return _unconfigured("neo4j driver unavailable")
    try:
        with driver.session() as sess:
            res = sess.run(
                PREREQUISITE_PATH_CYPHER,
                seed_id=seed_id,
                limit=int(limit),
            )
            rows = [
                {"id": r["id"], "name": r["name"], "hops": int(r["hops"])}
                for r in res
            ]
        return {"ok": True, "degraded": False, "seed_id": seed_id, "paths": rows}
    except Exception as exc:
        logger.warning("neo4j query_prerequisite_paths failed: %s", exc)
        return _unconfigured(f"query failed: {exc}")
    finally:
        try:
            driver.close()
        except Exception:
            pass


def graph_stats() -> dict[str, Any]:
    """图库规模统计，供 /status 展示。"""
    if not is_configured():
        return _unconfigured()
    driver = _open_driver()
    if driver is None:
        return _unconfigured("neo4j driver unavailable")
    try:
        with driver.session() as sess:
            nodes = int(sess.run("MATCH (c:Concept) RETURN count(c) AS n").single()["n"])
            rels = int(sess.run("MATCH ()-[r:REL]->() RETURN count(r) AS n").single()["n"])
        return {"ok": True, "degraded": False, "nodes": nodes, "relationships": rels}
    except Exception as exc:
        return _unconfigured(f"stats failed: {exc}")
    finally:
        try:
            driver.close()
        except Exception:
            pass


def clear_graph() -> dict[str, Any]:
    """清空 netqa 来源的节点与边（重同步前用）。

    只删 source='netqa' 的，不碰图库里其他应用的数据——
    Neo4j 实例可能是共用的。
    """
    if not is_configured():
        return _unconfigured()
    driver = _open_driver()
    if driver is None:
        return _unconfigured("neo4j driver unavailable")
    try:
        with driver.session() as sess:
            n = sess.run(
                "MATCH (c:Concept {source: 'netqa'}) DETACH DELETE c RETURN count(c) AS n"
            ).single()["n"]
        return {"ok": True, "degraded": False, "deleted": int(n or 0)}
    except Exception as exc:
        return _unconfigured(f"clear failed: {exc}")
    finally:
        try:
            driver.close()
        except Exception:
            pass

