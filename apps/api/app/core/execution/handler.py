"""Execution handler interface for MB Nexus."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.core.execution.context import ExecutionContext
from app.core.execution.result import ExecutionResult


class ExecutionHandler(ABC):
    """Abstract base class for capability execution handlers.

    Handlers are stateless and idempotent where possible.  The execution
    framework dispatches an approved Intent to the correct handler based
    on ``intent_type``.

    Properties:
        intent_type: The intent type this handler processes.
        priority: Execution order (lower = first). Default 100.
        enabled: Whether this handler is active.
    """

    def __init__(self) -> None:
        self._enabled = True

    @property
    @abstractmethod
    def intent_type(self) -> str:
        """The intent type this handler processes (e.g. ``inventory.stock_adjustment``)."""

    @property
    def priority(self) -> int:
        """Execution order — lower values run first. Default 100."""
        return 100

    @property
    def enabled(self) -> bool:
        """Whether this handler is active. Default True."""
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = value

    @abstractmethod
    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        """Execute the business action described by the Intent.

        Args:
            context: The immutable execution context.

        Returns:
            An ExecutionResult describing the outcome.
        """
