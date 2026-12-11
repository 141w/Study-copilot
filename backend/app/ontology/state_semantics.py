"""State semantics: time-bounded assertions and allowed transitions."""

from __future__ import annotations

from app.ontology.metamodel import StateAssertion

TRANSITIONS: dict[str, dict[str, set[str]]] = {
    "relation_status": {
        "pending": {"active", "deprecated"},
        "active": {"deprecated"},
        "deprecated": set(),
    },
    "quiz_status": {
        "draft": {"ready"},
        "ready": {"assigned", "closed"},
        "assigned": {"closed"},
        "closed": set(),
    },
    "course_version": {},
}


def state_is_active(assertion: StateAssertion, now: str | None = None) -> bool:
    return assertion.is_active(now)


def transition_allowed(state_type: str, current: str, target: str) -> bool:
    allowed = TRANSITIONS.get(state_type)
    if allowed is None:
        return False
    return target in allowed.get(current, set())
