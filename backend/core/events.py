from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    success: bool
    data: Any = None
    error: str = ""
    retryable: bool = True
    tool_name: str = ""


@dataclass
class AgentEvent:
    source: str        # "tool" / "graph" / "system"
    type: str          # "timeout" / "tool_unavailable" / "dead_loop" / "repair_success"
    data: dict = field(default_factory=dict)
    message: str = ""
