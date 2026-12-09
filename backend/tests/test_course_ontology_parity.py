"""课程图谱产品链路 vs 实验链路对拍（plan §7 验收 A1/A2）。

A1：同一份语料，产品侧「字段映射 → annotate」必须与实验脚本
    「exp_ chunk 原生字段 → annotate_chunks」产出完全一致的标注
    （键集合与权重零偏差）——2026-11-03 曾在本地 PG 上用 2,820 个
    真实 exp_ 切片手工验证过（11,550 条逐一相等），本文件把该性质
    固化为 CI 可跑的 fixture 对拍。

A2：产品构建只写 ontology_* 四表，exp_netqa_* 三表行数零变化
    （plan §2.2 铁律一：两侧不互写）。

两例都只用测试库 fixture，不依赖本地 PG 的 exp_ 语料，CI 可跑。
"""

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import CourseSpace, Document, DocumentChunk, User
from app.experimental.netqa.models import (
    ExpNetqaChunk,
    ExpNetqaConcept,
    ExpNetqaDocument,
    ExpNetqaRelation,
)
from app.experimental.netqa.ontology import ConceptIndex, annotate_chunks, load_seed_concepts
from app.services import course_ontology_service as svc

# 与 build 测试同源的网络课程文本；unit_title/section_path 携带章节语义
NETWORK_TEXTS = [
    ("第 3 章 > 传输层 > 3.2 TCP", "3.2", "TCP 协议通过三次握手建立连接，序号与确认号保证可靠传输。"),
    ("第 3 章 > 传输层 > 3.1 UDP", "3.1", "UDP 协议提供无连接传输服务，首部开销小。"),
    ("第 1 章 > 体系结构", "1.0", "计算机网络体系结构采用分层设计，OSI 模型分为七层。"),
    ("第 4 章 > 网络层 > 4.2 IP", "4.2", "IP 协议负责分组转发，IPv4 地址由网络号与主机号组成。"),
]


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    u = User(
        id="parity-user",
        username="parity_user",
        email="parity@t.com",
        password_hash="x" * 60,
    )
    db_session.add(u)
    await db_session.commit()
    return u


def _exp_chunks() -> list[ExpNetqaChunk]:
    """实验通道语料形态：unit_title / section_path / unit_ordinal 都是原生字段。"""
    doc_id = str(uuid.uuid4())
    out = []
    for i, (title, section, content) in enumerate(NETWORK_TEXTS):
        out.append(
            ExpNetqaChunk(
                id=f"exp-{i}",
                document_id=doc_id,
                unit_type="slide",
                unit_ordinal=i + 1,
                seq=0,
                unit_title=title.split(" > ")[-1],
                section_path=section,
                locator={"slide": i + 1},
                content=content,
                token_count=len(content) // 2,
                unit_char_start=0,
                unit_char_end=len(content),
                content_hash=f"hash-{i}",
                chunking_policy="page_aware",
                metadata_={},
            )
        )
    return out


def _product_chunks(doc_id: str) -> list[DocumentChunk]:
    """产品通道语料形态：同样的文本，章节语义走 context_header / heading_chain。"""
    out = []
    for i, (header, _section, content) in enumerate(NETWORK_TEXTS):
        out.append(
            DocumentChunk(
                id=str(uuid.uuid4()),
                document_id=doc_id,
                content=content,
                chunk_index=i,
                chunk_metadata={"heading_chain": header},
                context_header=header,
                is_parent=False,
                index_status="ready",
            )
        )
    return out


async def _count(db: AsyncSession, model) -> int:
    return (await db.execute(select(func.count()).select_from(model))).scalar_one()


@pytest.mark.asyncio
async def test_product_annotation_matches_experiment_pipeline(db_session: AsyncSession):
    """A1：同语料下产品链路标注 == 实验链路标注（键集合与权重零偏差）。"""
    index = ConceptIndex.from_concepts(load_seed_concepts())

    # 实验侧：netqa_ontology_build.py 写库前的同一函数、同一输入形态
    exp_chunks = _exp_chunks()
    exp_payloads = [
        {
            "id": c.id,
            "content": c.content,
            "unit_title": c.unit_title or "",
            "section_path": c.section_path or "",
            "unit_ordinal": c.unit_ordinal,
        }
        for c in exp_chunks
    ]
    experiment = {
        (a["chunk_id"], a["concept_id"]): a["weight"]
        for a in annotate_chunks(exp_payloads, index)
    }
    assert experiment, "fixture 语料应至少命中一个概念，否则对拍无意义"

    # 产品侧：字段映射后走同一个 annotate_chunks
    product_chunks = _product_chunks(str(uuid.uuid4()))
    payloads = [svc.chunk_payload(c) for c in product_chunks]
    annotations, hit_ids = svc.annotate(payloads)
    product = {(a["chunk_id"], a["concept_id"]): a["weight"] for a in annotations}

    # chunk id 不同（一边 exp-* 一边 UUID），按 (切片序号, 概念) 归一后比对
    def norm(mapping, ids):
        order = {cid: i for i, cid in enumerate(ids)}
        return {(order[k[0]], k[1]): v for k, v in mapping.items()}

    exp_norm = norm(experiment, [c.id for c in exp_chunks])
    product_norm = norm(product, [c.id for c in product_chunks])
    assert product_norm == exp_norm, "产品链路与实验链路标注不一致（映射或算法被改坏）"
    assert hit_ids == {k[1] for k in product_norm}, "命中概念集应与标注一致"


@pytest.mark.asyncio
async def test_build_does_not_touch_exp_tables(db_session: AsyncSession, user: User):
    """A2：完整构建只写 ontology_* 四表，exp_netqa_* 三表行数零变化。"""
    # 预置 exp_ 表数据（模拟实验通道已有语料与本体）
    exp_doc = ExpNetqaDocument(
        id=str(uuid.uuid4()),
        user_id="netqa_corpus",
        filename="谢希仁课件.pptx",
        source_type="slides",
        corpus_version="v1",
        file_sha256="sha-" + uuid.uuid4().hex[:8],
    )
    db_session.add(exp_doc)
    await db_session.commit()
    for c in _exp_chunks():
        c.document_id = exp_doc.id
        db_session.add(c)
    db_session.add(
        ExpNetqaConcept(id="NET_CON_Protocol", name="协议", concept_type="CONCEPT", aliases=["协议"], chunk_count=1)
    )
    db_session.add(
        ExpNetqaRelation(
            id="r1",
            source_id="NET_CON_Protocol",
            target_id="NET_CON_Architecture",
            relation_type="PrerequisiteOf",
            strength="strong",
            status="active",
            confidence=0.9,
            signal="curated_prerequisite",
        )
    )
    await db_session.commit()

    exp_tables = {
        "exp_netqa_chunks": ExpNetqaChunk,
        "exp_netqa_concepts": ExpNetqaConcept,
        "exp_netqa_relations": ExpNetqaRelation,
    }
    exp_before = {name: await _count(db_session, model) for name, model in exp_tables.items()}
    assert exp_before["exp_netqa_chunks"] == len(NETWORK_TEXTS), "fixture 预置失败"

    # 产品侧跑一次完整构建
    course = CourseSpace(id=str(uuid.uuid4()), user_id=user.id, name="计算机网络", description="desc")
    db_session.add(course)
    doc = Document(
        id=str(uuid.uuid4()),
        user_id=user.id,
        course_space_id=course.id,
        filename="课件.pptx",
        file_path="/tmp/x.pptx",
        status="ready",
        chunk_count=len(NETWORK_TEXTS),
    )
    db_session.add(doc)
    for c in _product_chunks(doc.id):
        db_session.add(c)
    await db_session.commit()

    build = await svc.create_build(db_session, user, course)
    stats = await svc.build_course_graph(db_session, user=user, course=course, build=build)

    # 产品表确有产出（否则 A2 的"零变化"可能是整条链路没跑）
    assert stats["concept_count"] > 0, "网络课程 fixture 应产出概念"
    assert stats["relation_count"] > 0, "网络课程 fixture 应产出关系"

    # exp_ 三表行数零变化（铁律一：两侧不互写）
    for name, model in exp_tables.items():
        after = await _count(db_session, model)
        assert after == exp_before[name], f"{name} 被产品构建改写：{exp_before[name]} → {after}"
