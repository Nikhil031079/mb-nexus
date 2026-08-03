"""Purchase order intent handlers for MB Nexus (Sprint 4.1 M4 Phase 2).

Implements the generic ExecutionHandler interface for purchase order
operations (create, issue, cancel, close). Each handler receives a
validated ExecutionContext, delegates to the PurchaseOrderService, and
returns a generic ExecutionResult. Handlers contain no business logic —
the purchase order domain rules live in PurchaseOrderService.
"""

from __future__ import annotations

import logging
from typing import Any

from app.capabilities.procurement.domain.exceptions import ProcurementError
from app.capabilities.procurement.domain.purchase_order import PurchaseOrderItem
from app.capabilities.procurement.events.purchase_order_events import (
    PurchaseOrderCancelFailed,
    PurchaseOrderCancelledEvent,
    PurchaseOrderClosedEvent,
    PurchaseOrderCloseFailed,
    PurchaseOrderCreatedEvent,
    PurchaseOrderCreateFailed,
    PurchaseOrderIssuedEvent,
    PurchaseOrderIssueFailed,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_PURCHASE_ORDER_CANCEL,
    INTENT_TYPE_PURCHASE_ORDER_CLOSE,
    INTENT_TYPE_PURCHASE_ORDER_CREATE,
    INTENT_TYPE_PURCHASE_ORDER_ISSUE,
)
from app.capabilities.procurement.policy.po_payload import parse_items
from app.capabilities.procurement.services.purchase_order_service import (
    PurchaseOrderService,
)
from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.execution.context import ExecutionContext
from app.core.execution.handler import ExecutionHandler
from app.core.execution.result import ExecutionResult
from app.core.intent.models import Intent

logger = logging.getLogger(__name__)


class _PurchaseOrderHandlerBase(ExecutionHandler):
    """Shared behaviour for purchase order execution handlers.

    Handlers never change Intent state or evaluate policy — they only
    execute against the PurchaseOrderService and publish the resulting
    domain events.
    """

    def __init__(
        self,
        po_service: PurchaseOrderService | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        super().__init__()
        self._service = po_service or PurchaseOrderService()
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
            resource_type="purchase_order",
            resource_id=resource_id,
            details=details,
            success=success,
            error_message=error_message,
        )

    def _publish(self, event: Any) -> None:
        if self._publisher is not None:
            self._publisher.publish(event)


class PurchaseOrderCreateHandler(_PurchaseOrderHandlerBase):
    """Executes validated purchase order creation intents."""

    INTENT_TYPE = INTENT_TYPE_PURCHASE_ORDER_CREATE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        supplier_id = payload.get("supplier_id", "")

        self._audit(
            action="procurement.purchase_order.create.execution.started",
            user_id=user_id,
            resource_id=intent.intent_id,
            details={"supplier_id": supplier_id},
        )

        try:
            items = [
                PurchaseOrderItem.from_dict(i) for i in parse_items(payload.get("items"))
            ]
            po = await self._service.create_purchase_order(
                supplier_id=supplier_id,
                purchase_requisition_id=payload.get("purchase_requisition_id", ""),
                rfq_id=payload.get("rfq_id", ""),
                quotation_id=payload.get("quotation_id", ""),
                order_date=payload.get("order_date"),
                expected_delivery=payload.get("expected_delivery"),
                currency=payload.get("currency", "USD"),
                remarks=payload.get("remarks", ""),
                items=items,
                metadata={"create_intent_id": intent.intent_id},
            )

            self._publish(
                PurchaseOrderCreatedEvent(
                    po_id=po.id,
                    po_number=po.po_number,
                    supplier_id=po.supplier_id,
                    purchase_requisition_id=po.purchase_requisition_id,
                    quotation_id=po.quotation_id,
                    total_amount=po.total_amount,
                    status=po.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=po.id,
                )
            )

            self._audit(
                action="procurement.purchase_order.create.execution.completed",
                user_id=user_id,
                resource_id=po.id,
                details={
                    "po_number": po.po_number,
                    "status": po.status.value,
                    "total_amount": str(po.total_amount),
                },
            )

            logger.info(
                "Purchase order created: intent=%s po=%s number=%s",
                intent.intent_id,
                po.id,
                po.po_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "po_id": po.id,
                    "po_number": po.po_number,
                    "supplier_id": po.supplier_id,
                    "status": po.status.value,
                    "total_amount": po.total_amount,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                PurchaseOrderCreateFailed(
                    intent_id=intent.intent_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=supplier_id,
                )
            )
            self._audit(
                action="procurement.purchase_order.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={"supplier_id": supplier_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Purchase order creation failed: intent=%s error=%s",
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
                action="procurement.purchase_order.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={"supplier_id": supplier_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Purchase order creation unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class PurchaseOrderIssueHandler(_PurchaseOrderHandlerBase):
    """Executes validated purchase order issuance intents."""

    INTENT_TYPE = INTENT_TYPE_PURCHASE_ORDER_ISSUE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        po_id = payload.get("po_id", "")

        self._audit(
            action="procurement.purchase_order.issue.execution.started",
            user_id=user_id,
            resource_id=po_id,
            details={"po_number": payload.get("po_number", "")},
        )

        try:
            po = await self._service.issue_purchase_order(
                po_id,
                order_date=payload.get("order_date"),
                expected_delivery=payload.get("expected_delivery"),
            )

            self._publish(
                PurchaseOrderIssuedEvent(
                    po_id=po.id,
                    po_number=po.po_number,
                    supplier_id=po.supplier_id,
                    order_date=po.order_date.isoformat() if po.order_date else "",
                    expected_delivery=po.expected_delivery.isoformat()
                    if po.expected_delivery
                    else "",
                    status=po.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=po.id,
                )
            )

            self._audit(
                action="procurement.purchase_order.issue.execution.completed",
                user_id=user_id,
                resource_id=po.id,
                details={
                    "po_number": po.po_number,
                    "status": po.status.value,
                },
            )

            logger.info(
                "Purchase order issued: intent=%s po=%s number=%s",
                intent.intent_id,
                po.id,
                po.po_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "po_id": po.id,
                    "po_number": po.po_number,
                    "status": po.status.value,
                    "order_date": po.order_date.isoformat() if po.order_date else "",
                    "expected_delivery": po.expected_delivery.isoformat()
                    if po.expected_delivery
                    else "",
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                PurchaseOrderIssueFailed(
                    intent_id=intent.intent_id,
                    po_id=po_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=po_id,
                )
            )
            self._audit(
                action="procurement.purchase_order.issue.execution.failed",
                user_id=user_id,
                resource_id=po_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Purchase order issuance failed: intent=%s po=%s error=%s",
                intent.intent_id,
                po_id,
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
                action="procurement.purchase_order.issue.execution.failed",
                user_id=user_id,
                resource_id=po_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Purchase order issuance unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class PurchaseOrderCancelHandler(_PurchaseOrderHandlerBase):
    """Executes validated purchase order cancellation intents."""

    INTENT_TYPE = INTENT_TYPE_PURCHASE_ORDER_CANCEL

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        po_id = payload.get("po_id", "")

        self._audit(
            action="procurement.purchase_order.cancel.execution.started",
            user_id=user_id,
            resource_id=po_id,
            details={"po_number": payload.get("po_number", "")},
        )

        try:
            po = await self._service.cancel_purchase_order(
                po_id,
                reason=payload.get("reason", ""),
            )

            self._publish(
                PurchaseOrderCancelledEvent(
                    po_id=po.id,
                    po_number=po.po_number,
                    supplier_id=po.supplier_id,
                    reason=payload.get("reason", ""),
                    status=po.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=po.id,
                )
            )

            self._audit(
                action="procurement.purchase_order.cancel.execution.completed",
                user_id=user_id,
                resource_id=po.id,
                details={
                    "po_number": po.po_number,
                    "status": po.status.value,
                    "reason": payload.get("reason", ""),
                },
            )

            logger.info(
                "Purchase order cancelled: intent=%s po=%s number=%s",
                intent.intent_id,
                po.id,
                po.po_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "po_id": po.id,
                    "po_number": po.po_number,
                    "status": po.status.value,
                    "reason": payload.get("reason", ""),
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                PurchaseOrderCancelFailed(
                    intent_id=intent.intent_id,
                    po_id=po_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=po_id,
                )
            )
            self._audit(
                action="procurement.purchase_order.cancel.execution.failed",
                user_id=user_id,
                resource_id=po_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Purchase order cancellation failed: intent=%s po=%s error=%s",
                intent.intent_id,
                po_id,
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
                action="procurement.purchase_order.cancel.execution.failed",
                user_id=user_id,
                resource_id=po_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Purchase order cancellation unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class PurchaseOrderCloseHandler(_PurchaseOrderHandlerBase):
    """Executes validated purchase order closure intents."""

    INTENT_TYPE = INTENT_TYPE_PURCHASE_ORDER_CLOSE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        po_id = payload.get("po_id", "")

        self._audit(
            action="procurement.purchase_order.close.execution.started",
            user_id=user_id,
            resource_id=po_id,
            details={"po_number": payload.get("po_number", "")},
        )

        try:
            po = await self._service.close_purchase_order(po_id)

            self._publish(
                PurchaseOrderClosedEvent(
                    po_id=po.id,
                    po_number=po.po_number,
                    supplier_id=po.supplier_id,
                    status=po.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=po.id,
                )
            )

            self._audit(
                action="procurement.purchase_order.close.execution.completed",
                user_id=user_id,
                resource_id=po.id,
                details={
                    "po_number": po.po_number,
                    "status": po.status.value,
                },
            )

            logger.info(
                "Purchase order closed: intent=%s po=%s number=%s",
                intent.intent_id,
                po.id,
                po.po_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "po_id": po.id,
                    "po_number": po.po_number,
                    "status": po.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                PurchaseOrderCloseFailed(
                    intent_id=intent.intent_id,
                    po_id=po_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=po_id,
                )
            )
            self._audit(
                action="procurement.purchase_order.close.execution.failed",
                user_id=user_id,
                resource_id=po_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Purchase order closure failed: intent=%s po=%s error=%s",
                intent.intent_id,
                po_id,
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
                action="procurement.purchase_order.close.execution.failed",
                user_id=user_id,
                resource_id=po_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Purchase order closure unexpected error: intent=%s",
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
    self: _PurchaseOrderHandlerBase,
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


PurchaseOrderCreateHandler.handle = _compat_handle  # type: ignore[attr-defined]
PurchaseOrderIssueHandler.handle = _compat_handle  # type: ignore[attr-defined]
PurchaseOrderCancelHandler.handle = _compat_handle  # type: ignore[attr-defined]
PurchaseOrderCloseHandler.handle = _compat_handle  # type: ignore[attr-defined]
