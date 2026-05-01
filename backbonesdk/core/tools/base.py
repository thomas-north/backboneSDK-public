from dataclasses import dataclass, field


class ToolError(Exception):
    """Raised when a tool operation fails and cannot produce a usable result."""


@dataclass
class ToolResult:
    """Outcome of any tool execution."""

    output: str
    exit_code: int = 0
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.exit_code == 0
