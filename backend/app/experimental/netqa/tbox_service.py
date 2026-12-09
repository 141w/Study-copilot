"""T-Box 受控动态扩展服务（Palantir Object/Link Type 的受控演进，方案 B）。

设计红线：核心 5 类 + 5 关系（is_core）**禁止删改/重名**；教师只能以
「提议 -> 校验 -> 审批」的方式新增受控扩展，且扩展必须满足：

* class 扩展：code_name 为合法 OWL NCName；不与核心/既有扩展重名；
  parent_class 必须存在（TeachingEntity 顶层类，或核心 5 类，或已批准扩展类）。
* relation 扩展：domain_class / range_class 必须存在；axioms 只能是受支持的
  OWL 公理特征集合，且不得与既有 C1-C3 约束冲突。

审批通过（status=approved）后，扩展才会被 owl_exporter / llm_extractor 动态读取
（见 get_approved_extensions）。所有提议/审批动作由 actions.py 统一写审计日志。
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import ExpNetqaTboxExtension
from app.experimental.netqa.owl_exporter import (
    CONCEPT_CLASSES,
    OBJECT_PROPERTIES,
    TOP_CLASS,
)

#: 合法 OWL NCName（与 18 号计划 §2.2 一致）。
NCNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{1,40}$")

#: 核心 5 类（不可删改）。扩展类不得与它们重名。
CORE_CLASSES: tuple[str, ...] = CONCEPT_CLASSES  # Concept/Algorithm/Hardware/DataStructure/State

#: 核心 5 关系（DB 值形态用于查重）。
CORE_RELATION_CODES: tuple[str, ...] = (
    "PrerequisiteOf",
    "ContrastsWith",
    "PartOf",
    "ImplementedBy",
    "SolvesProblem",
)

#: 允许的 OWL 公理特征（relation 扩展 axioms 白名单）。
ALLOWED_AXIOMS: frozenset[str] = frozenset(
    {
        "SymmetricProperty",
        "AsymmetricProperty",
        "TransitiveProperty",
        "IrreflexiveProperty",
        "ReflexiveProperty",
        "FunctionalProperty",
        "InverseFunctionalProperty",
    }
)

#: 一个不受支持/自相矛盾的公理组合检查：对称与反对称互斥、自反与非自反互斥。
_CONFLICT_PAIRS: tuple[tuple[str, str], ...] = (
    ("SymmetricProperty", "AsymmetricProperty"),
    ("ReflexiveProperty", "IrreflexiveProperty"),
)


class TboxValidationError(ValueError):
    """T-Box 扩展校验失败（以 ValueError 语义传递给上层，映射 422）。"""


async def _existing_class_names(db: AsyncSession) -> set[str]:
    """返回所有「可用作父类/domain/range」的类名：核心 5 类 + TeachingEntity
    + 已批准的扩展类。"""
    names = {TOP_CLASS, *CORE_CLASSES}
    rows = (
        await db.execute(
            select(ExpNetqaTboxExtension.code_name).where(
                ExpNetqaTboxExtension.kind == "class",
                ExpNetqaTboxExtension.status == "approved",
            )
        )
    ).scalars().all()
    names.update(rows)
    return names


def _validate_axioms(axioms: list[str]) -> list[str]:
    cleaned: list[str] = []
    for a in axioms or []:
        if a not in ALLOWED_AXIOMS:
            raise TboxValidationError(f"不支持的 OWL 公理特征：{a}")
        if a not in cleaned:
            cleaned.append(a)
    for x, y in _CONFLICT_PAIRS:
        if x in cleaned and y in cleaned:
            raise TboxValidationError(f"公理冲突：{x} 与 {y} 不可同时声明")
    return cleaned


async def preview_impact(
    db: AsyncSession,
    *,
    kind: str,
    code_name: str,
    parent_class: str | None = None,
    domain_class: str | None = None,
    range_class: str | None = None,
    axioms: list[str] | None = None,
) -> dict[str, Any]:
    """Read-only T-Box change impact preview; never writes an extension row."""
    from app.ontology.ir.impact import analyze_impact

    return await analyze_impact(
        db,
        kind=kind,
        code_name=code_name,
        parent_class=parent_class,
        domain_class=domain_class,
        range_class=range_class,
        axioms=axioms,
    )


async def propose_extension(
    db: AsyncSession,
    *,
    kind: str,
    code_name: str,
    display_name: str,
    reason: str | None,
    parent_class: str | None = None,
    domain_class: str | None = None,
    range_class: str | None = None,
    axioms: list[str] | None = None,
    proposed_by: str | None = None,
) -> ExpNetqaTboxExtension:
    """提议一条 T-Box 扩展（默认 pending，须教师审批才生效）。"""
    if kind not in ("class", "relation"):
        raise TboxValidationError("kind 必须是 class 或 relation")
    if not NCNAME_RE.match(code_name or ""):
        raise TboxValidationError(
            "code_name 必须是合法 OWL NCName（字母开头，仅含字母数字下划线，长度 2-41）"
        )
    if not (display_name or "").strip():
        raise TboxValidationError("display_name 不能为空")

    # 与核心 5 类 / 5 关系重名保护
    if kind == "class" and code_name in CORE_CLASSES:
        raise TboxValidationError(f"与核心对象类重名：{code_name}（核心类不可覆盖）")
    if kind == "relation" and code_name in CORE_RELATION_CODES:
        raise TboxValidationError(f"与核心关系重名：{code_name}（核心关系不可覆盖）")
    if kind == "relation" and code_name in OBJECT_PROPERTIES:
        raise TboxValidationError(f"与既有对象属性重名：{code_name}")

    # 同 kind 下唯一性（未删除的 pending/approved/rejected 都不可重复提交同一 code）
    dup = (
        await db.execute(
            select(ExpNetqaTboxExtension).where(
                ExpNetqaTboxExtension.kind == kind,
                ExpNetqaTboxExtension.code_name == code_name,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise TboxValidationError(
            f"该扩展已存在（kind={kind}, code_name={code_name}, status={dup.status}）"
        )

    class_names = await _existing_class_names(db)

    if kind == "class":
        parent = parent_class or TOP_CLASS
        if parent not in class_names:
            raise TboxValidationError(f"父类不存在：{parent}（须为 {TOP_CLASS} 或已有对象类）")
        clean_axioms: dict[str, Any] = {}
        final_parent = parent
    else:
        if not domain_class or domain_class not in class_names:
            raise TboxValidationError(f"domain_class 不存在：{domain_class}")
        if not range_class or range_class not in class_names:
            raise TboxValidationError(f"range_class 不存在：{range_class}")
        clean_list = _validate_axioms(axioms or [])
        clean_axioms = {"axioms": clean_list}
        final_parent = None

    row = ExpNetqaTboxExtension(
        kind=kind,
        code_name=code_name,
        display_name=display_name.strip(),
        parent_class=final_parent,
        domain_class=domain_class,
        range_class=range_class,
        axioms=clean_axioms,
        reason=reason,
        status="pending",
        proposed_by=proposed_by,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def review_extension(
    db: AsyncSession,
    ext_id: str,
    *,
    action: str,
    reviewer_id: str,
) -> dict[str, Any]:
    """审批一条 T-Box 扩展：approve / reject。defer 维持 pending。"""
    if action not in ("approve", "reject", "defer"):
        raise TboxValidationError("非法审批动作（approve/reject/defer）")
    row = await db.get(ExpNetqaTboxExtension, ext_id)
    if row is None:
        return {"ok": False, "reason": "not_found"}
    row.status = {"approve": "approved", "reject": "rejected", "defer": "pending"}[action]
    row.reviewed_by = reviewer_id
    from datetime import UTC, datetime

    row.reviewed_at = datetime.now(UTC).replace(tzinfo=None)
    await db.commit()
    return {"ok": True, "id": ext_id, "status": row.status}


async def list_extensions(
    db: AsyncSession,
    *,
    status: str | None = None,
    kind: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    stmt = select(ExpNetqaTboxExtension)
    if status:
        stmt = stmt.where(ExpNetqaTboxExtension.status == status)
    if kind:
        stmt = stmt.where(ExpNetqaTboxExtension.kind == kind)
    stmt = stmt.order_by(ExpNetqaTboxExtension.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "ok": True,
        "items": [_serialize(r) for r in rows],
        "count": len(rows),
        "core_classes": list(CORE_CLASSES),
        "core_relations": list(CORE_RELATION_CODES),
        "top_class": TOP_CLASS,
    }


async def get_approved_extensions(db: AsyncSession) -> dict[str, Any]:
    """供 owl_exporter / llm_extractor 动态读取的已批准扩展。

    返回 {classes: [...], relations: [...]}，其中 class 含 parent_class，
    relation 含 domain_class/range_class/axioms。
    """
    rows = (
        await db.execute(
            select(ExpNetqaTboxExtension).where(ExpNetqaTboxExtension.status == "approved")
        )
    ).scalars().all()
    classes = [
        {"code_name": r.code_name, "display_name": r.display_name, "parent_class": r.parent_class}
        for r in rows
        if r.kind == "class"
    ]
    relations = [
        {
            "code_name": r.code_name,
            "display_name": r.display_name,
            "domain_class": r.domain_class,
            "range_class": r.range_class,
            "axioms": (r.axioms or {}).get("axioms", []),
        }
        for r in rows
        if r.kind == "relation"
    ]
    return {"classes": classes, "relations": relations}


def _serialize(r: ExpNetqaTboxExtension) -> dict[str, Any]:
    return {
        "id": r.id,
        "kind": r.kind,
        "code_name": r.code_name,
        "display_name": r.display_name,
        "parent_class": r.parent_class,
        "domain_class": r.domain_class,
        "range_class": r.range_class,
        "axioms": r.axioms or {},
        "reason": r.reason,
        "status": r.status,
        "proposed_by": r.proposed_by,
        "reviewed_by": r.reviewed_by,
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }
