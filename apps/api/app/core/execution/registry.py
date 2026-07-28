"""Execution handler registry for MB Nexus."""

from __future__ import annotations

import logging

from app.core.execution.exceptions import (
    ExecutionHandlerConflictError,
    ExecutionHandlerNotFoundError,
)
from app.core.execution.handler import ExecutionHandler

logger = logging.getLogger(__name__)


class ExecutionRegistry:
    """Registry of ExecutionHandlers, keyed by intent_type.

    Example usage::

        registry = ExecutionRegistry()
        registry.register(my_handler)
        handler = registry.resolve("inventory.stock_adjustment")
    """

    def __init__(self) -> None:
        self._handlers: dict[str, ExecutionHandler] = {}

    def register(self, handler: ExecutionHandler) -> None:
        """Register an execution handler.

        Raises:
            ExecutionHandlerConflictError: If a handler for the same
                intent_type is already registered.
        """
        if handler.intent_type in self._handlers:
            raise ExecutionHandlerConflictError(
                f"Handler for intent type '{handler.intent_type}' is already registered"
            )
        self._handlers[handler.intent_type] = handler
        logger.debug(
            "Registered execution handler '%s' for intent type '%s'",
            type(handler).__name__,
            handler.intent_type,
        )

    def unregister(self, intent_type: str) -> None:
        """Remove a handler by intent_type.

        Raises:
            ExecutionHandlerNotFoundError: If no handler is registered.
        """
        if intent_type not in self._handlers:
            raise ExecutionHandlerNotFoundError(
                f"No handler registered for intent type '{intent_type}'"
            )
        del self._handlers[intent_type]
        logger.debug("Unregistered handler for intent type '%s'", intent_type)

    def resolve(self, intent_type: str) -> ExecutionHandler:
        """Resolve the handler for a given intent_type.

        Raises:
            ExecutionHandlerNotFoundError: If no handler is registered.
        """
        if intent_type not in self._handlers:
            raise ExecutionHandlerNotFoundError(
                f"No handler registered for intent type '{intent_type}'"
            )
        return self._handlers[intent_type]

    def enable(self, intent_type: str) -> None:
        """Enable a handler by intent_type."""
        handler = self._get(intent_type)
        handler.enabled = True

    def disable(self, intent_type: str) -> None:
        """Disable a handler by intent_type."""
        handler = self._get(intent_type)
        handler.enabled = False

    def has(self, intent_type: str) -> bool:
        """Check if a handler is registered for the intent_type."""
        return intent_type in self._handlers

    def list_handlers(self) -> list[ExecutionHandler]:
        """Return all registered handlers sorted by priority."""
        return sorted(self._handlers.values(), key=lambda h: h.priority)

    def count(self) -> int:
        """Number of registered handlers."""
        return len(self._handlers)

    def clear(self) -> None:
        """Remove all handlers."""
        self._handlers.clear()

    def list_intent_types(self) -> list[str]:
        """Return all registered intent types in priority order."""
        return [h.intent_type for h in self.list_handlers()]

    def _get(self, intent_type: str) -> ExecutionHandler:
        if intent_type not in self._handlers:
            raise ExecutionHandlerNotFoundError(
                f"No handler registered for intent type '{intent_type}'"
            )
        return self._handlers[intent_type]
