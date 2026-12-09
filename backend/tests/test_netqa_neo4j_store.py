"""Stage 2 测试：Neo4j 同步的优雅降级（不依赖 Docker）。

核心断言：未配置/未安装/连不上时，所有公开函数都返回 ok=False + degraded=True，
绝不抛异常。这是 CI 不需要 Neo4j 容器也能全绿的前提，也是评阅电脑
不便起容器时系统不崩的保证。

真实连接的路径用 Fake driver 覆盖（不连真库——那会把测试绑死在
一个跑着的容器上）。
"""

from __future__ import annotations

from typing import Any

import pytest

from app.experimental.netqa import neo4j_store as ns


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """每个用例都从「未配置」状态起，避免环境变量串味。"""
    for k in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"):
        monkeypatch.delenv(k, raising=False)


# ── 降级路径 ────────────────────────────────────────────────────


def test_not_configured_by_default():
    assert ns.is_configured() is False


def test_sync_ontology_degrades_when_unconfigured():
    res = ns.sync_ontology([{"id": "A", "name": "a", "type": "CONCEPT"}], [])
    assert res["ok"] is False
    assert res["degraded"] is True
    assert "not configured" in res["reason"]


def test_query_degrades_when_unconfigured():
    res = ns.query_prerequisite_paths("A")
    assert res["ok"] is False
    assert res["degraded"] is True


def test_stats_degrades_when_unconfigured():
    assert ns.graph_stats()["ok"] is False
    assert ns.graph_stats()["degraded"] is True


def test_clear_degrades_when_unconfigured():
    assert ns.clear_graph()["ok"] is False
    assert ns.clear_graph()["degraded"] is True


def test_partial_config_still_degrades(monkeypatch):
    """只配了 URI 没配密码，仍算未启用——半配置比不配置更危险。"""
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    assert ns.is_configured() is False
    assert ns.sync_ontology([], [])["ok"] is False


def test_configured_detects_all_three(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    monkeypatch.setenv("NEO4J_USER", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "secret")
    assert ns.is_configured() is True
    s = ns.neo4j_settings()
    assert s["uri"] == "bolt://127.0.0.1:7687"
    assert s["user"] == "neo4j"


def test_user_defaults_to_neo4j(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    monkeypatch.setenv("NEO4J_PASSWORD", "secret")
    monkeypatch.delenv("NEO4J_USER", raising=False)
    assert ns.neo4j_settings()["user"] == "neo4j"


# ── Fake driver：覆盖已配置但连不上/正常路径 ────────────────────


class _FakeResult:
    """假 result。single() 的键由调用方指定——

    neo4j_store 里不同查询读的键不一样（MERGE 读 merged、DELETE 读 n），
    共用一个键会写出「看起来对但跑不通」的假。
    """

    def __init__(self, value: Any, key: str = "merged") -> None:
        self._value = value
        self._key = key

    def single(self):
        return {self._key: self._value}


class _FakeSession:
    def __init__(self, driver: _FakeDriver) -> None:
        self.driver = driver

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, cypher: str, **params: Any):
        self.driver.calls.append((cypher, params))
        # DELETE 查询读 n，MERGE 查询读 merged
        key = "deleted" if "AS deleted" in cypher else ("n" if "DELETE" in cypher else "merged")
        return _FakeResult(self.driver.merged_count, key)


class _FakeDriver:
    def __init__(self, *, merged_count: int = 1, fail_connect: bool = False) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.merged_count = merged_count
        self.fail_connect = fail_connect
        self.closed = False

    def verify_connectivity(self):
        if self.fail_connect:
            raise ConnectionError("boom")

    def session(self):
        return _FakeSession(self)

    def close(self):
        self.closed = True


def _configure(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    monkeypatch.setenv("NEO4J_USER", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "secret")


def test_unreachable_degrades_without_raising(monkeypatch):
    """连不上必须降级并关闭 driver，不能把异常抛给调用方。"""
    _configure(monkeypatch)
    holder: dict[str, Any] = {}

    def fake_open():
        d = _FakeDriver(fail_connect=True)
        holder["driver"] = d
        return d

    monkeypatch.setattr(ns, "_open_driver", fake_open)
    res = ns.sync_ontology([{"id": "A", "name": "a", "type": "CONCEPT"}], [])
    assert res["ok"] is False
    assert res["degraded"] is True
    assert "unreachable" in res["reason"]
    assert holder["driver"].closed is True


def test_sync_concepts_merges_with_idempotent_cypher(monkeypatch):
    _configure(monkeypatch)
    d = _FakeDriver(merged_count=3)
    monkeypatch.setattr(ns, "_open_driver", lambda: d)

    res = ns.sync_ontology(
        [
            {"id": "A", "name": "a", "type": "CONCEPT", "aliases": ["x"]},
            {"id": "B", "name": "b", "type": "STATE"},
        ],
        [],
    )
    assert res["ok"] is True
    assert res["degraded"] is False
    assert res["concepts_merged"] == 3
    assert d.closed is True
    cypher, params = d.calls[0]
    assert "MERGE (c:Concept {id: row.id})" in cypher
    assert len(params["rows"]) == 2


def test_sync_relations_filters_inactive_by_default(monkeypatch):
    """默认只同步 active 边——与检索期实际使用的边一致。"""
    _configure(monkeypatch)
    d = _FakeDriver(merged_count=1)
    monkeypatch.setattr(ns, "_open_driver", lambda: d)

    rels = [
        {"source_id": "A", "target_id": "B",
         "relation_type": "PrerequisiteOf", "status": "active"},
        {"source_id": "C", "target_id": "D",
         "relation_type": "ContrastsWith", "status": "pending"},
    ]
    res = ns.sync_ontology([], rels)
    assert res["ok"] is True
    assert res["relations_merged"] == 1
    rel_cypher = [c for c, _ in d.calls if "MERGE (s)-[r:REL {relation_type" in c]
    assert rel_cypher, "relation cypher should have run"


def test_sync_relations_can_include_pending(monkeypatch):
    _configure(monkeypatch)
    d = _FakeDriver(merged_count=2)
    monkeypatch.setattr(ns, "_open_driver", lambda: d)
    rels = [
        {"source_id": "A", "target_id": "B",
         "relation_type": "PrerequisiteOf", "status": "pending"},
    ]
    res = ns.sync_ontology([], rels, only_active=False)
    assert res["relations_merged"] == 2


def test_sync_concepts_skips_rows_without_id(monkeypatch):
    _configure(monkeypatch)
    d = _FakeDriver()
    monkeypatch.setattr(ns, "_open_driver", lambda: d)
    res = ns.sync_ontology([{"id": "", "name": "no-id"}, {"id": "A"}], [])
    assert res["ok"] is True
    _, params = d.calls[0]
    assert [r["id"] for r in params["rows"]] == ["A"]


def test_cypher_uses_merge_not_create():
    """必须 MERGE 而非 CREATE——重复同步不能让节点翻倍。"""
    assert "MERGE (c:Concept {id: row.id})" in ns.MERGE_CONCEPT_CYPHER
    assert "CREATE" not in ns.MERGE_CONCEPT_CYPHER
    assert "MERGE (s)-[r:REL {relation_type: row.relation_type}]->(t)" in ns.MERGE_RELATION_CYPHER
    assert "CREATE" not in ns.MERGE_RELATION_CYPHER


def test_relation_merge_pattern_includes_relation_type():
    """MERGE 模式必须带 relation_type，否则同对节点的多类型关系会被折叠。

    2026-11-26 实测踩坑：v1 里 `域名 -> DNS` 同时有 PrerequisiteOf 与
    ImplementedBy，只写 `[r:REL]` 会把两条压成一条、后一条 SET 覆盖前一条，
    造成静默数据丢失（220 条变 219 条）。
    """
    assert "relation_type: row.relation_type" in ns.MERGE_RELATION_CYPHER


def test_relation_merge_uses_match_not_merge_for_endpoints():
    """端点用 MATCH——不存在就不建这条边，由调用方统计 skipped。

    若用 MERGE 建端点会产生「只有边没有节点」的幽灵概念，比丢边更难排查。
    """
    lines = [ln.strip() for ln in ns.MERGE_RELATION_CYPHER.splitlines()]
    assert "MATCH (s:Concept {id: row.source_id})" in lines
    assert "MATCH (t:Concept {id: row.target_id})" in lines
    assert "MERGE (s" not in " ".join(lines).replace(
        "MERGE (s)-[r:REL", ""
    )  # 只有关系用 MERGE，节点不用


def test_clear_only_deletes_netqa_source(monkeypatch):
    """只删 source=netqa 的，不碰图库里其他应用的数据。"""
    _configure(monkeypatch)
    d = _FakeDriver(merged_count=7)
    monkeypatch.setattr(ns, "_open_driver", lambda: d)
    res = ns.clear_graph()
    assert res["ok"] is True
    assert res["deleted"] == 7
    cypher, _ = d.calls[0]
    assert "DETACH DELETE" in cypher
    assert "netqa" in cypher


def test_sync_ontology_replaces_scope_relations(monkeypatch):
    _configure(monkeypatch)
    driver = _FakeDriver(merged_count=2)
    monkeypatch.setattr(ns, "_open_driver", lambda: driver)

    result = ns.sync_ontology(
        [{"id": "A", "name": "a", "type": "CONCEPT"}],
        [{"source_id": "A", "target_id": "A", "relation_type": "PartOf", "status": "active"}],
        scope_id="course-1",
        replace_scope=True,
    )

    assert result["ok"] is True
    assert result["scope_relations_deleted"] == 2
    cleanup_cypher, cleanup_params = driver.calls[0]
    assert "scope_id: $scope_id" in cleanup_cypher
    assert cleanup_params["scope_id"] == "course-1"
    concept_params = driver.calls[1][1]
    assert concept_params["rows"][0]["scope"] == {"scope_id": "course-1"}


def test_sync_ontology_deletes_explicit_rejected_relations(monkeypatch):
    _configure(monkeypatch)
    driver = _FakeDriver(merged_count=1)
    monkeypatch.setattr(ns, "_open_driver", lambda: driver)

    result = ns.sync_ontology(
        [],
        [],
        relations_to_delete=[
            {"source_id": "A", "target_id": "B", "relation_type": "ContrastsWith"}
        ],
    )

    assert result["ok"] is True
    assert result["relations_deleted"] == 1
    delete_cypher, delete_params = driver.calls[0]
    assert "DELETE r" in delete_cypher
    assert delete_params["rows"] == [
        {"source_id": "A", "target_id": "B", "relation_type": "ContrastsWith"}
    ]


def test_replace_scope_requires_scope_id(monkeypatch):
    _configure(monkeypatch)
    driver = _FakeDriver()
    monkeypatch.setattr(ns, "_open_driver", lambda: driver)

    result = ns.sync_ontology([], [], replace_scope=True)

    assert result["ok"] is False
    assert result["reason"] == "replace_scope requires scope_id"
    assert driver.calls == []


def test_batch_size_is_sane():
    assert 100 <= ns.BATCH_SIZE <= 2000


def test_prerequisite_cypher_bounded_hops():
    """变长路径必须带上界，否则深链会炸。"""
    assert "*1..2" in ns.PREREQUISITE_PATH_CYPHER
    assert "PrerequisiteOf" in ns.PREREQUISITE_PATH_CYPHER


def test_prerequisite_cypher_direction_is_inbound():
    """查「X 的先修」必须找指向 X 的入边。

    prerequisiteOf(source, target) 的语义是「source 是 target 的先修」，
    所以 X 的先修在 X 的入边上。写成出边查到的是后继概念，方向整个反了
    （2026-11-26 实测踩坑）。
    """
    cypher = ns.PREREQUISITE_PATH_CYPHER
    assert "(prereq:Concept)-[:REL*1..2]->(start:Concept {id: $seed_id})" in cypher


def test_prerequisite_cypher_has_distinct():
    """变长路径会对同一节点产出多条路径，必须 DISTINCT 去重。"""
    assert "RETURN DISTINCT" in ns.PREREQUISITE_PATH_CYPHER


def test_sync_relations_reports_skipped_count(monkeypatch):
    """悬空边必须被计数报出来，不能静默丢失。"""
    _configure(monkeypatch)

    class _PartialSession(_FakeSession):
        """只 MERGE 到 3 条（模拟 5 条因端点缺失被吃掉）。"""

        def run(self, cypher: str, **params: Any):
            self.driver.calls.append((cypher, params))
            key = "deleted" if "AS deleted" in cypher else ("n" if "DELETE" in cypher else "merged")
            n = 3 if "MERGE (s)" in cypher else self.driver.merged_count
            return _FakeResult(n, key)

    class _D(_FakeDriver):
        def session(self):
            return _PartialSession(self)

    d = _D(merged_count=5)
    monkeypatch.setattr(ns, "_open_driver", lambda: d)
    rels = [
        {"source_id": f"S{i}", "target_id": f"T{i}",
         "relation_type": "PrerequisiteOf", "status": "active"}
        for i in range(5)
    ]
    res = ns.sync_ontology([], rels)
    assert res["ok"] is True
    assert res["relations_merged"] == 3
    assert res["relations_skipped"] == 2

