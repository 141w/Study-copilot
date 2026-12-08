"""ReAct Agent Package for Study Copilot."""

from __future__ import annotations

from typing import Any


def __getattr__(name: str) -> Any:
    """Load engines and tools on demand to keep core.rag_engine imports cycle-free."""

    if name in {"Tool", "ToolRegistry", "ToolResult"}:
        from app.agent.tools import base

        return getattr(base, name)
    if name == "AgentEngine":
        from app.agent.engine import AgentEngine

        return AgentEngine
    if name == "default_agent_engine":
        from app.agent.engine import AgentEngine

        value = AgentEngine()
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AgentEngine",
    "Tool",
    "ToolRegistry",
    "ToolResult",
    "default_agent_engine",
]
