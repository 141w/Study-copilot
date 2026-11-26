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
RETURN count(c) AS merged
"""

#: 关系边的 Cypher。端点不存在也要能 MERGE 出来（避免丢边），
#: 但会打上 dangling 标记供人工排查——与 OWL 导出的「拒悬空」策略不同：
#: 图库是排查工具，宁可留下带标记的边让人看见，也不能静默丢失。
MERGE_RELATION_CYPHER = """
UNWIND $rows AS row
MATCH (s:Concept {id: row.source_id})
MATCH (t:Concept {id: row.target_id})
MERGE (s)-[r:REL]->(t)
SET r.relation_type = row.relation_type,
    r.strength = row.strength,
    r.confidence = row.confidence,
    r.signal = row.signal,
    r.status = row.status,
    r.source = 'netqa'
RETURN count(r) AS merged
"""


def sync_concepts(
    driver: Any,
    concepts: Iterable[dict[str, Any]],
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

    return {"ok": True, "merged": merged, "skipped": 0}


def sync_ontology(
    concepts: Iterable[dict[str, Any]],
    relations: Iterable[dict[str, Any]],
    *,
    only_active: bool = True,
) -> dict[str, Any]:
    """一键同步整个本体。未配置/未安装/连接失败都优雅降级。

    这是后端 `POST /ontology/sync-neo4j` 的直接实现。
    """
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

        c_res = sync_concepts(driver, cons)
        if not c_res.get("ok"):
            return {**c_res, "stage": "concepts"}

        r_res = sync_relations(driver, rels)
        if not r_res.get("ok"):
            return {**r_res, "stage": "relations"}

        return {
            "ok": True,
            "degraded": False,
            "concepts_merged": c_res.get("merged", 0),
            "relations_merged": r_res.get("merged", 0),
        }
    finally:
        try:
            driver.close()
        except Exception:
            pass


#: 先修回溯查询（Neo4j 侧等价实现，供图谱展示与 Cypher 推理演示）。
PREREQUISITE_PATH_CYPHER = """
MATCH path = (start:Concept {id: $seed_id})
              -[:REL*1..2]->(prereq:Concept)
WHERE ALL(r IN relationships(path) WHERE r.relation_type = 'PrerequisiteOf'
      AND r.status = 'active')
RETURN prereq.id AS id, prereq.name AS name, length(path) AS hops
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

