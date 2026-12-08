"""Object-level authorization rules shared by ontology write entrypoints."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    allowed: bool
    policy_id: str
    reason: str


class PolicyEngine:
    """Evaluate A1 without importing HTTP or database models.

    ``resource`` uses ``domain="netqa_exp"`` or ``domain="product_course"``;
    product resources also carry the ``course`` object.
    """

    @staticmethod
    def require(actor: Any, action_type: str, resource: Mapping[str, Any]) -> PolicyDecision:
        if action_type != "ReviewRelationAction":
            return PolicyDecision(False, "A1.unsupported_action", "不支持的审核动作")

        domain = resource.get("domain")
        is_teacher = getattr(actor, "role", None) == "teacher"

        if domain == "netqa_exp":
            if is_teacher:
                return PolicyDecision(True, "A1.netqa_exp.teacher", "教师可审核实验关系")
            return PolicyDecision(False, "A1.netqa_exp.teacher", "实验关系仅教师可审核")

        if domain == "product_course":
            course = resource.get("course")
            if course is None:
                return PolicyDecision(False, "A1.product_course.missing", "课程不存在")
            if getattr(course, "is_public_course", False):
                if is_teacher:
                    return PolicyDecision(True, "A1.public_course.teacher", "教师可审核公开课程关系")
                return PolicyDecision(False, "A1.public_course.teacher", "公开课程关系仅教师可审核")
            actor_id = getattr(actor, "id", None)
            if is_teacher or (actor_id is not None and actor_id == getattr(course, "user_id", None)):
                return PolicyDecision(
                    True,
                    "A1.private_course.owner_or_teacher",
                    "课程所有者或教师可审核私有课程关系",
                )
            return PolicyDecision(
                False,
                "A1.private_course.owner_or_teacher",
                "私有课程关系仅课程所有者或教师可审核",
            )

        return PolicyDecision(False, "A1.unsupported_domain", "不支持的审核资源域")
