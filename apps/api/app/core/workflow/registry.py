"""Workflow definition registry for MB Nexus.

Maintains the set of registered WorkflowDefinitions.
"""

from __future__ import annotations

import logging

from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.exceptions import (
    WorkflowDefinitionConflictError,
    WorkflowDefinitionNotFoundError,
)

logger = logging.getLogger(__name__)


class WorkflowRegistry:
    """Registry of WorkflowDefinitions keyed by definition ID.

    Example usage::

        registry = WorkflowRegistry()
        registry.register(my_def)
        definition = registry.resolve("inventory.restock")
    """

    def __init__(self) -> None:
        self._definitions: dict[str, WorkflowDefinition] = {}

    def register(self, definition: WorkflowDefinition) -> None:
        """Register a workflow definition.

        Raises:
            WorkflowDefinitionConflictError: If a definition with the same
                ID is already registered.
        """
        if definition.id in self._definitions:
            raise WorkflowDefinitionConflictError(
                f"Workflow definition '{definition.id}' is already registered"
            )
        self._definitions[definition.id] = definition
        logger.debug(
            "Registered workflow definition '%s' (%d steps)",
            definition.id,
            definition.step_count,
        )

    def unregister(self, definition_id: str) -> None:
        """Remove a workflow definition by ID.

        Raises:
            WorkflowDefinitionNotFoundError: If the definition does not exist.
        """
        if definition_id not in self._definitions:
            raise WorkflowDefinitionNotFoundError(
                f"Workflow definition '{definition_id}' not found"
            )
        del self._definitions[definition_id]
        logger.debug("Unregistered workflow definition '%s'", definition_id)

    def resolve(self, definition_id: str) -> WorkflowDefinition | None:
        """Resolve a definition by ID. Returns None if not found."""
        return self._definitions.get(definition_id)

    def has(self, definition_id: str) -> bool:
        """Check if a definition is registered."""
        return definition_id in self._definitions

    def list_definitions(self) -> list[WorkflowDefinition]:
        """Return all registered definitions."""
        return list(self._definitions.values())

    def list_ids(self) -> list[str]:
        """Return all registered definition IDs."""
        return list(self._definitions.keys())

    def count(self) -> int:
        """Number of registered definitions."""
        return len(self._definitions)

    def clear(self) -> None:
        """Remove all registered definitions."""
        self._definitions.clear()
