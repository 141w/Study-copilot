"""已审批 T-Box 扩展在导出、服务与抽取链路的回归测试。"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from rdflib import RDF, Graph
from rdflib.namespace import OWL, RDFS

from app.db.database import ExpNetqaTboxExtension
from app.experimental.netqa import llm_extractor as ex
from app.experimental.netqa import service as svc
from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation
from app.experimental.netqa.owl_exporter import NETQA, export_owl, verify_roundtrip

EXTENSIONS = {
    "classes": [{"code_name": "RoutingProtocol", "display_name": "路由协议", "parent_class": "Concept"}],
    "relations": [
        {
            "code_name": "RoutesTo",
            "display_name": "路由到",
            "domain_class": "RoutingProtocol",
            "range_class": "RoutingProtocol",
            "axioms": ["TransitiveProperty"],
        }
    ],
}


def _payload() -> dict:
    return {
        "concepts": [
            {"name": "OSPF", "type": "RoutingProtocol", "aliases": []},
            {"name": "RIP", "type": "RoutingProtocol", "aliases": []},
        ],
        "relations": [
            {"source": "OSPF", "target": "RIP", "type": "RoutesTo", "evidence_quote": "OSPF 与 RIP"}
        ],
    }


def test_exporter_emits_extension_tbox_abox_and_roundtrip(tmp_path):
    concepts = [
        {"id": "C_OSPF", "name": "OSPF", "type": "RoutingProtocol"},
        {"id": "C_RIP", "name": "RIP", "type": "RoutingProtocol"},
        {"id": "C_TCP", "name": "TCP", "type": "CONCEPT"},
    ]
    relations = [
        {"source_id": "C_OSPF", "target_id": "C_RIP", "relation_type": "RoutesTo", "status": "active"}
    ]
    result = export_owl(concepts, relations, tmp_path, extensions=EXTENSIONS)

    graph = Graph().parse(result["owl_path"], format="xml")
    assert (NETQA.RoutingProtocol, RDFS.subClassOf, NETQA.Concept) in graph
    assert (NETQA.RoutesTo, RDF.type, OWL.ObjectProperty) in graph
    assert (NETQA.RoutesTo, RDFS.domain, NETQA.RoutingProtocol) in graph
    assert (NETQA.RoutesTo, RDFS.range, NETQA.RoutingProtocol) in graph
    assert (NETQA.RoutesTo, RDF.type, OWL.TransitiveProperty) in graph
    assert (NETQA.C_OSPF, RDF.type, NETQA.RoutingProtocol) in graph
    assert (NETQA.C_OSPF, NETQA.RoutesTo, NETQA.C_RIP) in graph

    roundtrip = verify_roundtrip(Path(result["owl_path"]), Path(result["ttl_path"]), extensions=EXTENSIONS)
    assert roundtrip["consistent"] is True
    assert roundtrip["xml"]["individuals"] == roundtrip["ttl"]["individuals"] == 3
    assert roundtrip["xml"]["relations"] == roundtrip["ttl"]["relations"] == 1
    assert roundtrip["xml"]["extension_classes"] == roundtrip["ttl"]["extension_classes"] == 1
    assert roundtrip["xml"]["extension_properties"] == roundtrip["ttl"]["extension_properties"] == 1


def test_exporter_without_extensions_skips_extension_types(tmp_path):
    result = export_owl(
        [{"id": "C_OSPF", "name": "OSPF", "type": "RoutingProtocol"}],
        [],
        tmp_path / "no-extension",
    )
    assert result["stats"]["individuals"] == 0
    assert result["stats"]["skipped_concepts"] == 1


def test_extractor_accepts_only_supplied_approved_extensions():
    raw = json.dumps(_payload())
    assert ex.parse_extractor_response(raw, extensions=EXTENSIONS) == _payload()
    assert ex.parse_extractor_response(raw) == {"concepts": [], "relations": []}


async def test_extractor_prompt_and_call_include_approved_extensions():
    prompt = ex.build_extractor_prompt([{"content": "OSPF"}], extensions=EXTENSIONS)
    assert "已审批 T-Box 扩展" in prompt
    assert "RoutingProtocol" in prompt and "RoutesTo" in prompt

    class FakeLLM:
        def __init__(self):
            self.messages = []

        async def chat(self, messages, **_kwargs):
            self.messages = messages
            return json.dumps(_payload())

    llm = FakeLLM()
    parsed = await ex.extract_candidates_from_chunks(
        llm, [{"content": "OSPF"}], extensions=EXTENSIONS
    )
    assert parsed == _payload()
    assert "RoutingProtocol" in llm.messages[1]["content"]


async def test_service_exports_approved_but_not_pending_extensions(db_session, tmp_path):
    db_session.add_all(
        [
            ExpNetqaConcept(id="C_OSPF", name="OSPF", concept_type="RoutingProtocol"),
            ExpNetqaConcept(id="C_RIP", name="RIP", concept_type="RoutingProtocol"),
            ExpNetqaConcept(id="C_TCP", name="TCP", concept_type="CONCEPT"),
            ExpNetqaConcept(id="C_PENDING", name="未审批", concept_type="PendingType"),
            ExpNetqaRelation(
                id="r_ext", source_id="C_OSPF", target_id="C_RIP",
                relation_type="RoutesTo", status="active",
            ),
            ExpNetqaTboxExtension(
                kind="class", code_name="RoutingProtocol", display_name="路由协议",
                parent_class="Concept", status="approved",
            ),
            ExpNetqaTboxExtension(
                kind="relation", code_name="RoutesTo", display_name="路由到",
                domain_class="RoutingProtocol", range_class="RoutingProtocol",
                axioms={"axioms": ["TransitiveProperty"]}, status="approved",
            ),
            ExpNetqaRelation(
                id="r_pending", source_id="C_TCP", target_id="C_OSPF",
                relation_type="PendingRoutes", status="active",
            ),
            ExpNetqaTboxExtension(
                kind="class", code_name="PendingType", display_name="未审批",
                parent_class="Concept", status="pending",
            ),
        ]
    )
    await db_session.commit()

    result = await svc.export_ontology_files(db_session, tmp_path)
    assert result["ok"] is True
    assert result["stats"]["individuals"] == 3
    assert result["stats"]["relations"] == 1
    graph = Graph().parse(result["owl_path"], format="xml")
    assert (NETQA.PendingType, RDF.type, OWL.Class) not in graph


async def test_step_extract_reads_approved_extensions_and_forwards(monkeypatch, tmp_path):
    from scripts import netqa_ontology_v2_run as runner

    class FakeResult:
        def __init__(self, rows):
            self.rows = rows

        def mappings(self):
            return self

        def all(self):
            return self.rows

        def scalars(self):
            return self

    class FakeDB:
        def __init__(self):
            self.added = []

        async def execute(self, statement, *_args):
            if "FROM exp_netqa_chunks" in str(statement):
                return FakeResult([
                    {"id": "ch1", "unit_title": "路由", "section_path": "", "content": "OSPF"}
                ])
            return FakeResult([])

        async def get(self, *_args):
            return None

        def add(self, row):
            self.added.append(row)

        async def flush(self):
            pass

        async def commit(self):
            pass

    db = FakeDB()
    class FakeSession:
        async def __aenter__(self):
            return db

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr("app.db.database.AsyncSessionLocal", FakeSession)
    approved = AsyncMock(return_value=EXTENSIONS)
    monkeypatch.setattr("app.experimental.netqa.tbox_service.get_approved_extensions", approved)
    monkeypatch.setattr(runner, "_llm_for", AsyncMock(return_value=object()))

    captured = {}

    async def fake_extract(llm, chunks, known, *, extensions=None):
        captured["extensions"] = extensions
        return _payload()

    monkeypatch.setattr(ex, "extract_candidates_from_chunks", fake_extract)
    args = SimpleNamespace(
        mock=False, user="u", corpus_version="netqa_v2", limit=0, concurrency=1, retries=0
    )
    # 旧版仅按 chunk id 缓存的条目必须失效，不能绕过当前审批集合。
    (tmp_path / "extract_cache.jsonl").write_text(
        json.dumps({"key": runner.ov2.cache_key("ch1")}) + "\n", encoding="utf-8"
    )
    stats = await runner.step_extract(args, tmp_path)
    approved.assert_awaited_once_with(db)
    assert captured["extensions"] == EXTENSIONS
    assert stats["new_concepts"] == 2 and stats["relations"] == 1
    assert db.added[0].concept_type == "RoutingProtocol"
    assert db.added[2].relation_type == "RoutesTo"
