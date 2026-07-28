"""Execution result for MB Nexus."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ExecutionResult:
    """Outcome returned by an ExecutionHandler.

    Attributes:
        success: Whether execution succeeded.
        execution_time_ms: Wall-clock time in milliseconds.
        capability: Name of the capability that handled execution.
        handler: Name of the handler that executed.
        metadata: Arbitrary key-value metadata.
        output: Structured output payload.
        errors: List of error messages (empty on success).
    """

    success: bool = False
    execution_time_ms: float = 0.0
    capability: str = ""
    handler: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    output: dict[str, Any] = field(default_factory=dict)
    errors: tuple[str, ...] = ()
