"""Goods receipt intent handlers for MB Nexus (Sprint 4.1 M5 Phase 2).

Implements the generic ExecutionHandler interface for goods receipt
operations (create, receive, complete, cancel). Each handler receives a
validated ExecutionContext, delegates to the GoodsReceiptService, and
returns a generic ExecutionResult. Handlers contain no business logic —
the goods receipt domain rules live in GoodsReceiptService.
"""

from __future__ import annotations

import logging
from typing import Any

from app.capabilities.procurement.domain.exceptions import ProcurementError
from app.capabilities.procurement.domain.goods_receipt import GoodsReceiptItem
from app.capabilities.procurement.events.goods_receipt_events import (
    GoodsReceiptCancelFailed,
    GoodsReceiptCancelledEvent,
    GoodsReceiptCompletedEvent,
    GoodsReceiptCompleteFailed,
    GoodsReceiptCreatedEvent,
    GoodsReceiptCreateFailed,
    GoodsReceiptReceivedEvent,
    GoodsReceiptReceiveFailed,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_GOODS_RECEIPT_CANCEL,
    INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
    INTENT_TYPE_GOODS_RECEIPT_CREATE,
    INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
)
from app.capabilities.procurement.policy.grn_payload import parse_items
from app.capabilities.procurement.services.goods_receipt_service import (
    GoodsReceiptService,
)
from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.execution.context import ExecutionContext
from app.core.execution.handler import ExecutionHandler
from app.core.execution.result import ExecutionResult
from app.core.intent.models import Intent

logger = logging.getLogger(__name__)


class _GoodsReceiptHandlerBase(ExecutionHandler):
    """Shared behaviour for goods receipt execution handlers.

    Handlers never change Intent state or evaluate policy — they only
    execute against the GoodsReceiptService and publish the resulting
    domain events.
    """

    def __init__(
        self,
        grn_service: GoodsReceiptService | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        super().__init__()
        self._service = grn_service or GoodsReceiptService()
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
            resource_type="goods_receipt",
            resource_id=resource_id,
            details=details,
            success=success,
            error_message=error_message,
        )

    def _publish(self, event: Any) -> None:
        if self._publisher is not None:
            self._publisher.publish(event)


class GoodsReceiptCreateHandler(_GoodsReceiptHandlerBase):
    """Executes validated goods receipt creation intents."""

    INTENT_TYPE = INTENT_TYPE_GOODS_RECEIPT_CREATE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        po_id = payload.get("po_id", "")
        supplier_id = payload.get("supplier_id", "")

        self._audit(
            action="procurement.goods_receipt.create.execution.started",
            user_id=user_id,
            resource_id=intent.intent_id,
            details={"po_id": po_id, "supplier_id": supplier_id},
        )

        try:
            items = [
                GoodsReceiptItem.from_dict(i) for i in parse_items(payload.get("items"))
            ]
            grn = await self._service.create_goods_receipt(
                po_id=po_id,
                supplier_id=supplier_id,
                warehouse_id=payload.get("warehouse_id", ""),
                received_date=payload.get("received_date"),
                remarks=payload.get("remarks", ""),
                items=items,
                metadata={"create_intent_id": intent.intent_id},
            )

            self._publish(
                GoodsReceiptCreatedEvent(
                    grn_id=grn.id,
                    grn_number=grn.grn_number,
                    po_id=grn.po_id,
                    supplier_id=grn.supplier_id,
                    warehouse_id=grn.warehouse_id,
                    total_received=grn.total_received,
                    status=grn.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=grn.id,
                )
            )

            self._audit(
                action="procurement.goods_receipt.create.execution.completed",
                user_id=user_id,
                resource_id=grn.id,
                details={
                    "grn_number": grn.grn_number,
                    "po_id": grn.po_id,
                    "status": grn.status.value,
                },
            )

            logger.info(
                "Goods receipt created: intent=%s grn=%s number=%s",
                intent.intent_id,
                grn.id,
                grn.grn_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "grn_id": grn.id,
                    "grn_number": grn.grn_number,
                    "po_id": grn.po_id,
                    "status": grn.status.value,
                    "total_received": grn.total_received,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                GoodsReceiptCreateFailed(
                    intent_id=intent.intent_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=po_id,
                )
            )
            self._audit(
                action="procurement.goods_receipt.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={"po_id": po_id, "supplier_id": supplier_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Goods receipt creation failed: intent=%s error=%s",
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
                action="procurement.goods_receipt.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={"po_id": po_id, "supplier_id": supplier_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Goods receipt creation unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class GoodsReceiptReceiveHandler(_GoodsReceiptHandlerBase):
    """Executes validated goods receipt receiving intents."""

    INTENT_TYPE = INTENT_TYPE_GOODS_RECEIPT_RECEIVE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        grn_id = payload.get("grn_id", "")

        self._audit(
            action="procurement.goods_receipt.receive.execution.started",
            user_id=user_id,
            resource_id=grn_id,
            details={"grn_number": payload.get("grn_number", "")},
        )

        try:
            grn = await self._service.receive_goods_receipt(grn_id)

            self._publish(
                GoodsReceiptReceivedEvent(
                    grn_id=grn.id,
                    grn_number=grn.grn_number,
                    po_id=grn.po_id,
                    supplier_id=grn.supplier_id,
                    received_date=grn.received_date.isoformat()
                    if grn.received_date
                    else "",
                    total_accepted=grn.total_accepted,
                    total_rejected=grn.total_rejected,
                    status=grn.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=grn.id,
                )
            )

            self._audit(
                action="procurement.goods_receipt.receive.execution.completed",
                user_id=user_id,
                resource_id=grn.id,
                details={
                    "grn_number": grn.grn_number,
                    "status": grn.status.value,
                    "total_accepted": str(grn.total_accepted),
                    "total_rejected": str(grn.total_rejected),
                },
            )

            logger.info(
                "Goods receipt received: intent=%s grn=%s number=%s",
                intent.intent_id,
                grn.id,
                grn.grn_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "grn_id": grn.id,
                    "grn_number": grn.grn_number,
                    "status": grn.status.value,
                    "total_accepted": grn.total_accepted,
                    "total_rejected": grn.total_rejected,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                GoodsReceiptReceiveFailed(
                    intent_id=intent.intent_id,
                    grn_id=grn_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=grn_id,
                )
            )
            self._audit(
                action="procurement.goods_receipt.receive.execution.failed",
                user_id=user_id,
                resource_id=grn_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Goods receipt receiving failed: intent=%s grn=%s error=%s",
                intent.intent_id,
                grn_id,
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
                action="procurement.goods_receipt.receive.execution.failed",
                user_id=user_id,
                resource_id=grn_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Goods receipt receiving unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class GoodsReceiptCompleteHandler(_GoodsReceiptHandlerBase):
    """Executes validated goods receipt completion intents."""

    INTENT_TYPE = INTENT_TYPE_GOODS_RECEIPT_COMPLETE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        grn_id = payload.get("grn_id", "")

        self._audit(
            action="procurement.goods_receipt.complete.execution.started",
            user_id=user_id,
            resource_id=grn_id,
            details={"grn_number": payload.get("grn_number", "")},
        )

        try:
            grn = await self._service.complete_goods_receipt(grn_id)

            self._publish(
                GoodsReceiptCompletedEvent(
                    grn_id=grn.id,
                    grn_number=grn.grn_number,
                    po_id=grn.po_id,
                    status=grn.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=grn.id,
                )
            )

            self._audit(
                action="procurement.goods_receipt.complete.execution.completed",
                user_id=user_id,
                resource_id=grn.id,
                details={
                    "grn_number": grn.grn_number,
                    "status": grn.status.value,
                },
            )

            logger.info(
                "Goods receipt completed: intent=%s grn=%s number=%s",
                intent.intent_id,
                grn.id,
                grn.grn_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "grn_id": grn.id,
                    "grn_number": grn.grn_number,
                    "status": grn.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                GoodsReceiptCompleteFailed(
                    intent_id=intent.intent_id,
                    grn_id=grn_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=grn_id,
                )
            )
            self._audit(
                action="procurement.goods_receipt.complete.execution.failed",
                user_id=user_id,
                resource_id=grn_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Goods receipt completion failed: intent=%s grn=%s error=%s",
                intent.intent_id,
                grn_id,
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
                action="procurement.goods_receipt.complete.execution.failed",
                user_id=user_id,
                resource_id=grn_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Goods receipt completion unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class GoodsReceiptCancelHandler(_GoodsReceiptHandlerBase):
    """Executes validated goods receipt cancellation intents."""

    INTENT_TYPE = INTENT_TYPE_GOODS_RECEIPT_CANCEL

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        grn_id = payload.get("grn_id", "")

        self._audit(
            action="procurement.goods_receipt.cancel.execution.started",
            user_id=user_id,
            resource_id=grn_id,
            details={"grn_number": payload.get("grn_number", "")},
        )

        try:
            grn = await self._service.cancel_goods_receipt(
                grn_id,
                reason=payload.get("reason", ""),
            )

            self._publish(
                GoodsReceiptCancelledEvent(
                    grn_id=grn.id,
                    grn_number=grn.grn_number,
                    po_id=grn.po_id,
                    reason=payload.get("reason", ""),
                    status=grn.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=grn.id,
                )
            )

            self._audit(
                action="procurement.goods_receipt.cancel.execution.completed",
                user_id=user_id,
                resource_id=grn.id,
                details={
                    "grn_number": grn.grn_number,
                    "status": grn.status.value,
                    "reason": payload.get("reason", ""),
                },
            )

            logger.info(
                "Goods receipt cancelled: intent=%s grn=%s number=%s",
                intent.intent_id,
                grn.id,
                grn.grn_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "grn_id": grn.id,
                    "grn_number": grn.grn_number,
                    "status": grn.status.value,
                    "reason": payload.get("reason", ""),
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                GoodsReceiptCancelFailed(
                    intent_id=intent.intent_id,
                    grn_id=grn_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=grn_id,
                )
            )
            self._audit(
                action="procurement.goods_receipt.cancel.execution.failed",
                user_id=user_id,
                resource_id=grn_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Goods receipt cancellation failed: intent=%s grn=%s error=%s",
                intent.intent_id,
                grn_id,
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
                action="procurement.goods_receipt.cancel.execution.failed",
                user_id=user_id,
                resource_id=grn_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Goods receipt cancellation unexpected error: intent=%s",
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
    self: _GoodsReceiptHandlerBase,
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


GoodsReceiptCreateHandler.handle = _compat_handle  # type: ignore[attr-defined]
GoodsReceiptReceiveHandler.handle = _compat_handle  # type: ignore[attr-defined]
GoodsReceiptCompleteHandler.handle = _compat_handle  # type: ignore[attr-defined]
GoodsReceiptCancelHandler.handle = _compat_handle  # type: ignore[attr-defined]
