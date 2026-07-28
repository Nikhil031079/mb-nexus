"""Workflow instance repository for MB Nexus.

In-memory persistence for workflow instances. No business logic.
"""

from __future__ import annotations

import logging

from app.core.workflow.instance import WorkflowInstance, WorkflowStatus

logger = logging.getLogger(__name__)


class WorkflowRepository:
    """In-memory repository for WorkflowInstances.

    Provides save, load, list, and delete operations.
    """

    def __init__(self) -> None:
        self._instances: dict[str, WorkflowInstance] = {}

    def save(self, instance: WorkflowInstance) -> WorkflowInstance:
        """Create or update a workflow instance."""
        self._instances[instance.id] = instance
        logger.debug("Saved workflow instance '%s' (status=%s)", instance.id, instance.status.value)
        return instance

    def get(self, instance_id: str) -> WorkflowInstance | None:
        """Load a workflow instance by ID."""
        return self._instances.get(instance_id)

    def get_by_intent_id(self, intent_id: str) -> WorkflowInstance | None:
        """Load a workflow instance by its associated intent ID."""
        for inst in self._instances.values():
            if inst.intent_id == intent_id:
                return inst
        return None

    def delete(self, instance_id: str) -> bool:
        """Delete a workflow instance. Returns True if deleted."""
        if instance_id in self._instances:
            del self._instances[instance_id]
            logger.debug("Deleted workflow instance '%s'", instance_id)
            return True
        return False

    def list_instances(
        self,
        status: WorkflowStatus | None = None,
        definition_id: str | None = None,
        created_by: str | None = None,
        limit: int = 100,
    ) -> list[WorkflowInstance]:
        """Query workflow instances with optional filters."""
        results: list[WorkflowInstance] = []
        for inst in self._instances.values():
            if status is not None and inst.status != status:
                continue
            if definition_id is not None and inst.definition_id != definition_id:
                continue
            if created_by is not None and inst.created_by != created_by:
                continue
            results.append(inst)
            if len(results) >= limit:
                break
        return results

    def list_active(self) -> list[WorkflowInstance]:
        """Return all active (non-terminal) workflow instances."""
        return [i for i in self._instances.values() if i.is_active]

    def count(self, status: WorkflowStatus | None = None) -> int:
        """Count workflow instances matching filters."""
        if status is None:
            return len(self._instances)
        return sum(1 for i in self._instances.values() if i.status == status)

    def clear(self) -> None:
        """Remove all workflow instances."""
        self._instances.clear()
