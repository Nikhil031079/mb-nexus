"""Purchase requisition intent handlers for MB Nexus.

Implements the generic ExecutionHandler interface for purchase
requisition operations (create, update, submit, cancel). Each handler
receives a validated ExecutionContext, delegates to the
PurchaseRequisitionService, and returns a generic ExecutionResult.
"""

from __future__ import annotations

import logging
from typing import Any

from app.capabilities.procurement.domain.entities import (
    PurchaseRequisitionItem,
    PurchaseRequisitionPriority,
)
from app.capabilities.procurement.domain.exceptions import ProcurementError
from app.capabilities.procurement.events.domain_events import (
    ProcurementRequisitionApproved,
    ProcurementRequisitionCancelFailed,
    ProcurementRequisitionCancelled,
    ProcurementRequisitionCreated,
    ProcurementRequisitionCreateFailed,
    ProcurementRequisitionSubmitFailed,
    ProcurementRequisitionUpdated,
)
from app.capabilities.procurement.policy.requisition_payload import parse_items
from app.capabilities.procurement.services.purchase_requisition_service import (
    PurchaseRequisitionService,
)
from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.execution.context import ExecutionContext
from app.core.execution.handler import ExecutionHandler
from app.core.execution.result import ExecutionResult
from app.core.intent.models import Intent

logger = logging.getLogger(__name__)


class _RequisitionHandlerBase(ExecutionHandler):
    """Shared behaviour for purchase requisition execution handlers.

    Handlers never change Intent state or evaluate policy — they only
    execute against the PurchaseRequisitionService.
    """

    def __init__(
        self,
        requisition_service: PurchaseRequisitionService | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        super().__init__()
        self._service = requisition_service or PurchaseRequisitionService()
        self._publisher = publisher
        self._audit_service = audit_service or AuditService()

    @property
    def priority(self) -> int:
        return 100

    def _audit(
        self,
        action: str,
        *,
        user_id: str,
        resource_id: str,
        details: dict[str, str],
        success: bool = True,
        error_message: str = "",
    ) -> None:
        self._audit_service.record(
            action=action,
            user_id=user_id,
            resource_type="purchase_requisition",
            resource_id=resource_id,
            details=details,
            success=success,
            error_message=error_message,
        )

    def _publish(self, event: Any) -> None:
        if self._publisher is not None:
            self._publisher.publish(event)

    @staticmethod
    def _parse_priority(raw: str | None) -> PurchaseRequisitionPriority:
        try:
            return PurchaseRequisitionPriority(raw or "medium")
        except ValueError:
            return PurchaseRequisitionPriority.MEDIUM


class PurchaseRequisitionCreateHandler(_RequisitionHandlerBase):
    """Executes validated purchase requisition creation intents."""

    INTENT_TYPE = "procurement.requisition.create"

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        requestor_id = payload.get("requestor_id", "")

        self._audit(
            action="procurement.requisition.create.execution.started",
            user_id=user_id,
            resource_id=intent.intent_id,
            details={"requestor_id": requestor_id},
        )

        try:
            items = [PurchaseRequisitionItem.from_dict(i) for i in parse_items(payload.get("items"))]
            requisition = await self._service.create_draft(
                requestor_id=requestor_id,
                department_id=payload.get("department_id", ""),
                warehouse_id=payload.get("warehouse_id", ""),
                items=items,
                priority=self._parse_priority(payload.get("priority")),
                required_date=payload.get("required_date"),
                currency=payload.get("currency", "USD"),
                remarks=payload.get("remarks", ""),
                metadata={"create_intent_id": intent.intent_id},
            )

            self._publish(
                ProcurementRequisitionCreated(
                    intent_id=intent.intent_id,
                    requisition_id=requisition.id,
                    pr_number=requisition.pr_number,
                    requestor_id=requisition.requestor_id,
                    status=requisition.status.value,
                    total_amount=requisition.total_amount,
                    aggregate_type="procurement",
                    aggregate_id=requisition.id,
                )
            )

            self._audit(
                action="procurement.requisition.create.execution.completed",
                user_id=user_id,
                resource_id=requisition.id,
                details={
                    "pr_number": requisition.pr_number,
                    "status": requisition.status.value,
                    "total_amount": str(requisition.total_amount),
                },
            )

            logger.info(
                "Purchase requisition created: intent=%s requisition=%s pr=%s",
                intent.intent_id,
                requisition.id,
                requisition.pr_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "requisition_id": requisition.id,
                    "pr_number": requisition.pr_number,
                    "status": requisition.status.value,
                    "total_amount": requisition.total_amount,
                    "grand_total": requisition.grand_total,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                ProcurementRequisitionCreateFailed(
                    intent_id=intent.intent_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=requestor_id,
                )
            )
            self._audit(
                action="procurement.requisition.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={"requestor_id": requestor_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Purchase requisition creation failed: intent=%s error=%s",
                intent.intent_id,
                error_msg,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )

        except Exception as exc:
            error_msg = f"Unexpected error: {exc}"
            self._audit(
                action="procurement.requisition.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={"requestor_id": requestor_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Purchase requisition creation unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class PurchaseRequisitionUpdateHandler(_RequisitionHandlerBase):
    """Executes validated purchase requisition update intents."""

    INTENT_TYPE = "procurement.requisition.update"

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        requisition_id = payload.get("requisition_id", "")

        self._audit(
            action="procurement.requisition.update.execution.started",
            user_id=user_id,
            resource_id=requisition_id,
            details={},
        )

        try:
            items_raw = payload.get("items")
            requisition = await self._service.update_draft(
                requisition_id,
                department_id=payload.get("department_id"),
                warehouse_id=payload.get("warehouse_id"),
                items=(
                    [PurchaseRequisitionItem.from_dict(i) for i in parse_items(items_raw)]
                    if items_raw is not None
                    else None
                ),
                priority=(
                    self._parse_priority(payload.get("priority"))
                    if payload.get("priority")
                    else None
                ),
                required_date=payload.get("required_date"),
                currency=payload.get("currency"),
                remarks=payload.get("remarks"),
            )

            self._publish(
                ProcurementRequisitionUpdated(
                    intent_id=intent.intent_id,
                    requisition_id=requisition.id,
                    pr_number=requisition.pr_number,
                    status=requisition.status.value,
                    aggregate_type="procurement",
                    aggregate_id=requisition.id,
                )
            )

            self._audit(
                action="procurement.requisition.update.execution.completed",
                user_id=user_id,
                resource_id=requisition.id,
                details={
                    "pr_number": requisition.pr_number,
                    "status": requisition.status.value,
                },
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "requisition_id": requisition.id,
                    "pr_number": requisition.pr_number,
                    "status": requisition.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._audit(
                action="procurement.requisition.update.execution.failed",
                user_id=user_id,
                resource_id=requisition_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )

        except Exception as exc:
            error_msg = f"Unexpected error: {exc}"
            self._audit(
                action="procurement.requisition.update.execution.failed",
                user_id=user_id,
                resource_id=requisition_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Purchase requisition update unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class PurchaseRequisitionSubmitHandler(_RequisitionHandlerBase):
    """Executes validated purchase requisition submission intents.

    Drives the requisition through review into APPROVED after the
    approval chain completes.
    """

    INTENT_TYPE = "procurement.requisition.submit"

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        requisition_id = payload.get("requisition_id", "")

        self._audit(
            action="procurement.requisition.submit.execution.started",
            user_id=user_id,
            resource_id=requisition_id,
            details={},
        )

        try:
            requisition = await self._service.approve_after_review(requisition_id)

            self._publish(
                ProcurementRequisitionApproved(
                    intent_id=intent.intent_id,
                    requisition_id=requisition.id,
                    pr_number=requisition.pr_number,
                    status=requisition.status.value,
                    aggregate_type="procurement",
                    aggregate_id=requisition.id,
                )
            )

            self._audit(
                action="procurement.requisition.submit.execution.completed",
                user_id=user_id,
                resource_id=requisition.id,
                details={
                    "pr_number": requisition.pr_number,
                    "status": requisition.status.value,
                },
            )

            logger.info(
                "Purchase requisition approved: intent=%s requisition=%s pr=%s",
                intent.intent_id,
                requisition.id,
                requisition.pr_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "requisition_id": requisition.id,
                    "pr_number": requisition.pr_number,
                    "status": requisition.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                ProcurementRequisitionSubmitFailed(
                    intent_id=intent.intent_id,
                    requisition_id=requisition_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=requisition_id,
                )
            )
            self._audit(
                action="procurement.requisition.submit.execution.failed",
                user_id=user_id,
                resource_id=requisition_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Purchase requisition submission failed: intent=%s requisition=%s error=%s",
                intent.intent_id,
                requisition_id,
                error_msg,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )

        except Exception as exc:
            error_msg = f"Unexpected error: {exc}"
            self._audit(
                action="procurement.requisition.submit.execution.failed",
                user_id=user_id,
                resource_id=requisition_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Purchase requisition submission unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class PurchaseRequisitionCancelHandler(_RequisitionHandlerBase):
    """Executes validated purchase requisition cancellation intents."""

    INTENT_TYPE = "procurement.requisition.cancel"

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        requisition_id = payload.get("requisition_id", "")
        reason = payload.get("reason", "")

        self._audit(
            action="procurement.requisition.cancel.execution.started",
            user_id=user_id,
            resource_id=requisition_id,
            details={"reason": reason},
        )

        try:
            requisition = await self._service.cancel(requisition_id, reason=reason)

            self._publish(
                ProcurementRequisitionCancelled(
                    intent_id=intent.intent_id,
                    requisition_id=requisition.id,
                    reason=reason,
                    aggregate_type="procurement",
                    aggregate_id=requisition.id,
                )
            )

            self._audit(
                action="procurement.requisition.cancel.execution.completed",
                user_id=user_id,
                resource_id=requisition.id,
                details={
                    "pr_number": requisition.pr_number,
                    "status": requisition.status.value,
                    "reason": reason,
                },
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "requisition_id": requisition.id,
                    "pr_number": requisition.pr_number,
                    "status": requisition.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                ProcurementRequisitionCancelFailed(
                    intent_id=intent.intent_id,
                    requisition_id=requisition_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=requisition_id,
                )
            )
            self._audit(
                action="procurement.requisition.cancel.execution.failed",
                user_id=user_id,
                resource_id=requisition_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Purchase requisition cancellation failed: intent=%s requisition=%s error=%s",
                intent.intent_id,
                requisition_id,
                error_msg,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )

        except Exception as exc:
            error_msg = f"Unexpected error: {exc}"
            self._audit(
                action="procurement.requisition.cancel.execution.failed",
                user_id=user_id,
                resource_id=requisition_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Purchase requisition cancellation unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


# Backward-compatible handle() methods so tests and callers can invoke
# the handlers directly with (intent, decision) instead of building an
# ExecutionContext by hand.
async def _compat_handle(
    self: _RequisitionHandlerBase,
    intent: Intent,
    decision: Any,
) -> Any:
    """Backward-compatible handle() method."""
    ctx = ExecutionContext(
        intent=intent,
        decision=decision,
        user_id=intent.created_by,
        tenant_id=intent.tenant_id,
    )
    return await self.execute(ctx)


PurchaseRequisitionCreateHandler.handle = _compat_handle  # type: ignore[attr-defined]
PurchaseRequisitionUpdateHandler.handle = _compat_handle  # type: ignore[attr-defined]
PurchaseRequisitionSubmitHandler.handle = _compat_handle  # type: ignore[attr-defined]
PurchaseRequisitionCancelHandler.handle = _compat_handle  # type: ignore[attr-defined]
