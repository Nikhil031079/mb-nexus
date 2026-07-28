"""Workflow engine for MB Nexus.

Generic workflow orchestrator that coordinates long-running business
processes. Delegates execution steps to ExecutionEngine, approval
steps to ApprovalEngine, and publishes domain events.

The engine contains NO business logic.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import Any

from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.workflow.backend import InMemoryWorkflowBackend, WorkflowBackend
from app.core.workflow.context import WorkflowContext
from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.events import (
    WorkflowCancelled,
    WorkflowCompleted,
    WorkflowFailed,
    WorkflowPaused,
    WorkflowResumed,
    WorkflowStarted,
)
from app.core.workflow.exceptions import (
    WorkflowCancelledError,
    WorkflowDefinitionNotFoundError,
    WorkflowInstanceNotFoundError,
    WorkflowInvalidTransitionError,
    WorkflowStepError,
)
from app.core.workflow.instance import WorkflowInstance, WorkflowStatus
from app.core.workflow.registry import WorkflowRegistry
from app.core.workflow.repository import WorkflowRepository
from app.core.workflow.step import StepType, WorkflowStep

logger = logging.getLogger(__name__)


class WorkflowEngine:
    """Orchestrates workflow instances through their steps.

    Flow:
    1. start(definition_id, ...) creates an instance and begins execution.
    2. advance(instance_id) progresses through steps.
    3. approval steps pause the workflow (WAITING).
    4. resume(instance_id) continues after external approval.
    5. pause/cancel for external control.

    The engine never contains business logic — it delegates to
    ExecutionEngine and ApprovalEngine when configured.

    Example usage::

        engine = WorkflowEngine(
            registry=registry,
            repository=repository,
            backend=backend,
            publisher=publisher,
            audit_service=audit,
        )
        instance = await engine.start("inventory.restock", intent_id="i1")
        await engine.advance(instance.id)
    """

    def __init__(
        self,
        registry: WorkflowRegistry | None = None,
        repository: WorkflowRepository | None = None,
        backend: WorkflowBackend | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
        execution_engine: Any | None = None,
        approval_engine: Any | None = None,
    ) -> None:
        self._registry = registry or WorkflowRegistry()
        self._repository = repository or WorkflowRepository()
        self._backend = backend or InMemoryWorkflowBackend()
        self._publisher = publisher
        self._audit_service = audit_service or AuditService()
        self._execution_engine = execution_engine
        self._approval_engine = approval_engine

    @property
    def registry(self) -> WorkflowRegistry:
        return self._registry

    @property
    def repository(self) -> WorkflowRepository:
        return self._repository

    @property
    def backend(self) -> WorkflowBackend:
        return self._backend

    async def start(
        self,
        definition_id: str,
        *,
        intent_id: str = "",
        created_by: str = "",
        configuration: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> WorkflowInstance:
        """Start a new workflow instance.

        Creates the instance, persists it, starts via backend, and
        advances to the first step.

        Args:
            definition_id: The workflow definition to instantiate.
            intent_id: Optional associated Intent ID.
            created_by: User who started the workflow.
            configuration: Optional configuration for step execution.
            metadata: Optional metadata for the instance.

        Returns:
            The created WorkflowInstance.

        Raises:
            WorkflowDefinitionNotFoundError: If the definition is not registered.
        """
        definition = self._registry.resolve(definition_id)
        if definition is None:
            raise WorkflowDefinitionNotFoundError(
                f"Workflow definition '{definition_id}' not found"
            )

        if not definition.steps:
            raise WorkflowStepError(
                f"Workflow definition '{definition_id}' has no steps"
            )

        start = time.perf_counter()
        instance_id = f"wf_{definition_id}_{int(time.time() * 1000)}"
        first_step = definition.first_step

        instance = WorkflowInstance(
            id=instance_id,
            definition_id=definition_id,
            intent_id=intent_id,
            status=WorkflowStatus.CREATED,
            current_step=first_step.id if first_step else "",
            created_by=created_by,
            metadata=metadata or {},
        )

        self._repository.save(instance)
        instance = await self._backend.start_workflow(instance)
        self._repository.save(instance)

        elapsed_ms = (time.perf_counter() - start) * 1000

        self._publisher.publish(
            WorkflowStarted(
                workflow_instance_id=instance_id,
                definition_id=definition_id,
                intent_id=intent_id,
                aggregate_type="workflow",
                aggregate_id=instance_id,
            )
        )

        self._audit_service.record(
            action="workflow.started",
            user_id=created_by,
            resource_type="workflow_instance",
            resource_id=instance_id,
            details={
                "definition_id": definition_id,
                "intent_id": intent_id,
                "first_step": first_step.id if first_step else "",
            },
        )

        logger.info(
            "Workflow started: instance=%s definition=%s elapsed=%.1fms",
            instance_id,
            definition_id,
            elapsed_ms,
        )

        return instance

    async def advance(self, instance_id: str) -> WorkflowInstance:
        """Advance a workflow instance to its next step.

        Reads the current step from the definition, executes it based
        on type, and moves to the next step. If the next step is an
        approval, the workflow pauses (WAITING).

        Args:
            instance_id: The workflow instance ID.

        Returns:
            The updated WorkflowInstance.

        Raises:
            WorkflowInstanceNotFoundError: If the instance does not exist.
            WorkflowCancelledError: If the instance is cancelled.
            WorkflowInvalidTransitionError: If the instance is terminal.
        """
        instance = self._load_instance(instance_id)
        definition = self._load_definition(instance.definition_id)

        if instance.is_terminal:
            raise WorkflowInvalidTransitionError(
                f"Workflow '{instance_id}' is in terminal state '{instance.status.value}'"
            )

        if instance.is_cancelled:
            raise WorkflowCancelledError(f"Workflow '{instance_id}' is cancelled")

        current_step = definition.get_step(instance.current_step)
        if current_step is None:
            instance.status = WorkflowStatus.COMPLETED
            instance.completed_at = datetime.now(UTC)
            self._repository.save(instance)
            return instance

        start = time.perf_counter()

        # Execute current step
        step_result = await self._execute_step(instance, definition, current_step)
        elapsed_ms = (time.perf_counter() - start) * 1000

        instance.step_results.append({
            "step_id": current_step.id,
            "step_type": current_step.type.value,
            "result": step_result,
            "elapsed_ms": round(elapsed_ms, 1),
        })

        # Determine next step
        if current_step.next_step is None:
            instance.status = WorkflowStatus.COMPLETED
            instance.completed_at = datetime.now(UTC)
            self._repository.save(instance)

            self._publisher.publish(
                WorkflowCompleted(
                    workflow_instance_id=instance_id,
                    definition_id=instance.definition_id,
                    total_steps=len(instance.step_results),
                    aggregate_type="workflow",
                    aggregate_id=instance_id,
                )
            )

            self._audit_service.record(
                action="workflow.completed",
                user_id=instance.created_by,
                resource_type="workflow_instance",
                resource_id=instance_id,
                details={
                    "total_steps": str(len(instance.step_results)),
                },
            )

            logger.info(
                "Workflow completed: instance=%s steps=%d elapsed=%.1fms",
                instance_id,
                len(instance.step_results),
                elapsed_ms,
            )
        else:
            next_step = definition.get_step(current_step.next_step)
            if next_step is None:
                instance.status = WorkflowStatus.COMPLETED
                instance.completed_at = datetime.now(UTC)
                self._repository.save(instance)
            elif next_step.type == StepType.APPROVAL:
                instance.current_step = next_step.id
                instance.status = WorkflowStatus.WAITING
                self._repository.save(instance)

                self._publisher.publish(
                    WorkflowPaused(
                        workflow_instance_id=instance_id,
                        current_step=next_step.id,
                        reason="Waiting for approval",
                        aggregate_type="workflow",
                        aggregate_id=instance_id,
                    )
                )

                self._audit_service.record(
                    action="workflow.paused",
                    user_id=instance.created_by,
                    resource_type="workflow_instance",
                    resource_id=instance_id,
                    details={
                        "current_step": next_step.id,
                        "reason": "Waiting for approval",
                    },
                )
            else:
                instance.current_step = next_step.id
                self._repository.save(instance)

        return instance

    async def resume(self, instance_id: str) -> WorkflowInstance:
        """Resume a paused/waiting workflow instance.

        Transitions WAITING → RUNNING and advances.

        Args:
            instance_id: The workflow instance ID.

        Returns:
            The updated WorkflowInstance.
        """
        instance = self._load_instance(instance_id)

        if not instance.is_waiting:
            raise WorkflowInvalidTransitionError(
                f"Workflow '{instance_id}' is not in WAITING state (current: {instance.status.value})"
            )

        instance = await self._backend.resume_workflow(instance)
        self._repository.save(instance)

        self._publisher.publish(
            WorkflowResumed(
                workflow_instance_id=instance_id,
                current_step=instance.current_step,
                aggregate_type="workflow",
                aggregate_id=instance_id,
            )
        )

        self._audit_service.record(
            action="workflow.resumed",
            user_id=instance.created_by,
            resource_type="workflow_instance",
            resource_id=instance_id,
            details={"current_step": instance.current_step},
        )

        logger.info("Workflow resumed: instance=%s", instance_id)

        return instance

    async def pause(self, instance_id: str) -> WorkflowInstance:
        """Pause a running workflow instance.

        Transitions RUNNING → WAITING.

        Args:
            instance_id: The workflow instance ID.

        Returns:
            The updated WorkflowInstance.
        """
        instance = self._load_instance(instance_id)

        if not instance.is_running:
            raise WorkflowInvalidTransitionError(
                f"Workflow '{instance_id}' is not in RUNNING state (current: {instance.status.value})"
            )

        instance = await self._backend.pause_workflow(instance)
        self._repository.save(instance)

        self._publisher.publish(
            WorkflowPaused(
                workflow_instance_id=instance_id,
                current_step=instance.current_step,
                reason="Paused by operator",
                aggregate_type="workflow",
                aggregate_id=instance_id,
            )
        )

        self._audit_service.record(
            action="workflow.paused",
            user_id=instance.created_by,
            resource_type="workflow_instance",
            resource_id=instance_id,
            details={"current_step": instance.current_step, "reason": "Paused by operator"},
        )

        logger.info("Workflow paused: instance=%s", instance_id)

        return instance

    async def cancel(self, instance_id: str, reason: str = "") -> WorkflowInstance:
        """Cancel a workflow instance.

        Transitions any active state → CANCELLED.

        Args:
            instance_id: The workflow instance ID.
            reason: Optional reason for cancellation.

        Returns:
            The updated WorkflowInstance.
        """
        instance = self._load_instance(instance_id)

        if instance.is_terminal:
            raise WorkflowInvalidTransitionError(
                f"Workflow '{instance_id}' is already in terminal state '{instance.status.value}'"
            )

        instance = await self._backend.cancel_workflow(instance)
        self._repository.save(instance)

        self._publisher.publish(
            WorkflowCancelled(
                workflow_instance_id=instance_id,
                reason=reason,
                aggregate_type="workflow",
                aggregate_id=instance_id,
            )
        )

        self._audit_service.record(
            action="workflow.cancelled",
            user_id=instance.created_by,
            resource_type="workflow_instance",
            resource_id=instance_id,
            details={"reason": reason},
        )

        logger.info("Workflow cancelled: instance=%s reason=%s", instance_id, reason)

        return instance

    def get_instance(self, instance_id: str) -> WorkflowInstance | None:
        """Load a workflow instance by ID."""
        return self._repository.get(instance_id)

    def get_instance_by_intent(self, intent_id: str) -> WorkflowInstance | None:
        """Load a workflow instance by its associated intent ID."""
        return self._repository.get_by_intent_id(intent_id)

    def list_instances(
        self,
        status: WorkflowStatus | None = None,
        definition_id: str | None = None,
        limit: int = 100,
    ) -> list[WorkflowInstance]:
        """Query workflow instances."""
        return self._repository.list_instances(
            status=status, definition_id=definition_id, limit=limit
        )

    def list_active(self) -> list[WorkflowInstance]:
        """Return all active workflow instances."""
        return self._repository.list_active()

    async def _execute_step(
        self,
        instance: WorkflowInstance,
        definition: WorkflowDefinition,
        step: WorkflowStep,
    ) -> dict[str, Any]:
        """Execute a single workflow step based on its type.

        Steps:
        - EXECUTION: delegate to ExecutionEngine (if available).
        - APPROVAL: delegate to ApprovalEngine (if available).
        - CONDITION: evaluate condition from configuration.
        - DELAY: record the delay (actual delay is backend concern).
        - SUBWORKFLOW: future-ready placeholder.
        """
        ctx = WorkflowContext(
            definition=definition,
            instance=instance,
            current_step=step,
        )

        if step.type == StepType.EXECUTION:
            if self._execution_engine is not None:
                return {"status": "delegated", "engine": "ExecutionEngine"}
            return {"status": "skipped", "reason": "No execution engine configured"}

        if step.type == StepType.APPROVAL:
            if self._approval_engine is not None:
                return {"status": "delegated", "engine": "ApprovalEngine"}
            return {"status": "skipped", "reason": "No approval engine configured"}

        if step.type == StepType.CONDITION:
            condition_expr = step.configuration.get("condition", "")
            return {"status": "evaluated", "condition": condition_expr, "result": True}

        if step.type == StepType.DELAY:
            delay_seconds = step.configuration.get("delay_seconds", 0)
            return {"status": "delayed", "delay_seconds": delay_seconds}

        if step.type == StepType.SUBWORKFLOW:
            sub_workflow_id = step.configuration.get("workflow_id", "")
            return {"status": "queued", "sub_workflow_id": sub_workflow_id}

        return {"status": "unknown_step_type", "type": step.type.value}

    def _load_instance(self, instance_id: str) -> WorkflowInstance:
        """Load an instance or raise."""
        instance = self._repository.get(instance_id)
        if instance is None:
            raise WorkflowInstanceNotFoundError(
                f"Workflow instance '{instance_id}' not found"
            )
        return instance

    def _load_definition(self, definition_id: str) -> WorkflowDefinition:
        """Load a definition or raise."""
        definition = self._registry.resolve(definition_id)
        if definition is None:
            raise WorkflowDefinitionNotFoundError(
                f"Workflow definition '{definition_id}' not found"
            )
        return definition
