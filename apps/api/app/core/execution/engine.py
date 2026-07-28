"""Execution engine for MB Nexus.

Generic execution layer that dispatches approved Intents to the
correct capability handler.  Knows nothing about business logic —
only handlers do.
"""

from __future__ import annotations

import logging
import time

from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.execution.context import ExecutionContext
from app.core.execution.events import (
    ExecutionCompleted,
    ExecutionFailed,
    ExecutionHandlerResolved,
    ExecutionStarted,
)
from app.core.execution.exceptions import ExecutionDeniedError, ExecutionHandlerNotFoundError
from app.core.execution.handler import ExecutionHandler
from app.core.execution.registry import ExecutionRegistry
from app.core.execution.result import ExecutionResult
from app.core.intent.models import Intent
from app.core.policy.decision import PolicyDecision

logger = logging.getLogger(__name__)


class ExecutionEngine:
    """Dispatches approved Intents to capability handlers.

    The engine receives a validated PolicyDecision, resolves the
    handler, builds an ExecutionContext, and executes.  It publishes
    typed DomainEvents, records audit entries, and returns an
    ExecutionResult.

    The engine never knows about Inventory, Finance, or HR — only
    registered handlers do.

    Example usage::

        engine = ExecutionEngine(
            registry=registry,
            publisher=publisher,
            audit_service=audit,
        )
        result = await engine.execute(intent, decision)
    """

    def __init__(
        self,
        registry: ExecutionRegistry | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self._registry = registry or ExecutionRegistry()
        self._publisher = publisher
        self._audit_service = audit_service or AuditService()

    @property
    def registry(self) -> ExecutionRegistry:
        """Access the underlying registry."""
        return self._registry

    async def execute(
        self,
        intent: Intent,
        decision: PolicyDecision,
        *,
        configuration: dict | None = None,
    ) -> ExecutionResult:
        """Execute an approved Intent.

        Steps:
        1. Reject if decision is DENY.
        2. Resolve handler from registry.
        3. Build ExecutionContext.
        4. Execute handler.
        5. Publish events and audit.
        6. Return result.

        Args:
            intent: The validated Intent.
            decision: The PolicyDecision (must be ALLOW or REQUIRES_APPROVAL).
            configuration: Optional extra configuration for the handler.

        Returns:
            The ExecutionResult.

        Raises:
            ExecutionDeniedError: If the decision is DENY.
            ExecutionHandlerNotFoundError: If no handler is registered.
        """
        if decision.is_denied:
            raise ExecutionDeniedError(
                f"Cannot execute intent '{intent.intent_id}': {decision.explanation}"
            )

        handler = self._registry.resolve(intent.intent_type)

        if not handler.enabled:
            return ExecutionResult(
                success=False,
                capability=intent.intent_type,
                handler=type(handler).__name__,
                errors=(f"Handler '{type(handler).__name__}' is disabled",),
            )

        ctx = ExecutionContext(
            intent=intent,
            decision=decision,
            user_id=intent.created_by,
            tenant_id=intent.tenant_id,
            correlation_id=intent.intent_id,
            configuration=configuration or {},
        )

        self._publisher.publish(
            ExecutionHandlerResolved(
                intent_id=intent.intent_id,
                intent_type=intent.intent_type,
                handler_name=type(handler).__name__,
                aggregate_type="intent",
                aggregate_id=intent.intent_id,
            )
        )

        self._publisher.publish(
            ExecutionStarted(
                intent_id=intent.intent_id,
                intent_type=intent.intent_type,
                handler_name=type(handler).__name__,
                aggregate_type="intent",
                aggregate_id=intent.intent_id,
            )
        )

        self._audit_service.record(
            action="execution.started",
            user_id=intent.created_by,
            resource_type="intent",
            resource_id=intent.intent_id,
            details={
                "intent_type": intent.intent_type,
                "handler": type(handler).__name__,
            },
        )

        start = time.perf_counter()

        try:
            handler_result = await handler.execute(ctx)
            elapsed_ms = (time.perf_counter() - start) * 1000

            result = ExecutionResult(
                success=handler_result.success,
                execution_time_ms=elapsed_ms,
                capability=intent.intent_type,
                handler=type(handler).__name__,
                metadata=handler_result.metadata,
                output=handler_result.output,
                errors=handler_result.errors,
            )

            if result.success:
                self._publisher.publish(
                    ExecutionCompleted(
                        intent_id=intent.intent_id,
                        intent_type=intent.intent_type,
                        handler_name=type(handler).__name__,
                        execution_time_ms=elapsed_ms,
                        aggregate_type="intent",
                        aggregate_id=intent.intent_id,
                    )
                )
                self._audit_service.record(
                    action="execution.completed",
                    user_id=intent.created_by,
                    resource_type="intent",
                    resource_id=intent.intent_id,
                    details={
                        "intent_type": intent.intent_type,
                        "handler": type(handler).__name__,
                        "execution_time_ms": str(round(elapsed_ms, 1)),
                    },
                )
            else:
                self._publisher.publish(
                    ExecutionFailed(
                        intent_id=intent.intent_id,
                        intent_type=intent.intent_type,
                        handler_name=type(handler).__name__,
                        error="; ".join(result.errors),
                        aggregate_type="intent",
                        aggregate_id=intent.intent_id,
                    )
                )
                self._audit_service.record(
                    action="execution.failed",
                    user_id=intent.created_by,
                    resource_type="intent",
                    resource_id=intent.intent_id,
                    details={
                        "intent_type": intent.intent_type,
                        "handler": type(handler).__name__,
                        "error": "; ".join(result.errors),
                    },
                    success=False,
                    error_message="; ".join(result.errors),
                )

            logger.info(
                "Execution %s: intent=%s handler=%s elapsed=%.1fms",
                "completed" if result.success else "failed",
                intent.intent_id,
                type(handler).__name__,
                elapsed_ms,
            )

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            error_msg = f"Handler error: {exc}"

            self._publisher.publish(
                ExecutionFailed(
                    intent_id=intent.intent_id,
                    intent_type=intent.intent_type,
                    handler_name=type(handler).__name__,
                    error=error_msg,
                    aggregate_type="intent",
                    aggregate_id=intent.intent_id,
                )
            )
            self._audit_service.record(
                action="execution.failed",
                user_id=intent.created_by,
                resource_type="intent",
                resource_id=intent.intent_id,
                details={
                    "intent_type": intent.intent_type,
                    "handler": type(handler).__name__,
                    "error": error_msg,
                },
                success=False,
                error_message=error_msg,
            )
            result = ExecutionResult(
                success=False,
                execution_time_ms=elapsed_ms,
                capability=intent.intent_type,
                handler=type(handler).__name__,
                errors=(error_msg,),
            )
            logger.exception(
                "Execution failed: intent=%s handler=%s",
                intent.intent_id,
                type(handler).__name__,
            )

        return result
