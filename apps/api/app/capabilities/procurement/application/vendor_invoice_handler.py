"""Vendor invoice intent handlers for MB Nexus (Sprint 4.1 M6 Phase 2).

Implements the generic ExecutionHandler interface for vendor invoice
operations (create, approve, pay, cancel). Each handler receives a
validated ExecutionContext, delegates to the VendorInvoiceService, and
returns a generic ExecutionResult. Handlers contain no business logic —
the vendor invoice domain rules live in VendorInvoiceService.
"""

from __future__ import annotations

import logging
from typing import Any

from app.capabilities.procurement.domain.exceptions import ProcurementError
from app.capabilities.procurement.domain.vendor_invoice import VendorInvoiceItem
from app.capabilities.procurement.events.vendor_invoice_events import (
    VendorInvoiceApprovedEvent,
    VendorInvoiceApproveFailed,
    VendorInvoiceCancelFailed,
    VendorInvoiceCancelledEvent,
    VendorInvoiceCreatedEvent,
    VendorInvoiceCreateFailed,
    VendorInvoicePaidEvent,
    VendorInvoicePayFailed,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_VENDOR_INVOICE_APPROVE,
    INTENT_TYPE_VENDOR_INVOICE_CANCEL,
    INTENT_TYPE_VENDOR_INVOICE_CREATE,
    INTENT_TYPE_VENDOR_INVOICE_PAY,
)
from app.capabilities.procurement.policy.vendor_invoice_payload import parse_items
from app.capabilities.procurement.services.vendor_invoice_service import (
    VendorInvoiceService,
)
from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.execution.context import ExecutionContext
from app.core.execution.handler import ExecutionHandler
from app.core.execution.result import ExecutionResult
from app.core.intent.models import Intent

logger = logging.getLogger(__name__)


class _VendorInvoiceHandlerBase(ExecutionHandler):
    """Shared behaviour for vendor invoice execution handlers.

    Handlers never change Intent state or evaluate policy — they only
    execute against the VendorInvoiceService and publish the resulting
    domain events.
    """

    def __init__(
        self,
        invoice_service: VendorInvoiceService | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        super().__init__()
        self._service = invoice_service or VendorInvoiceService()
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
            resource_type="vendor_invoice",
            resource_id=resource_id,
            details=details,
            success=success,
            error_message=error_message,
        )

    def _publish(self, event: Any) -> None:
        if self._publisher is not None:
            self._publisher.publish(event)


class VendorInvoiceCreateHandler(_VendorInvoiceHandlerBase):
    """Executes validated vendor invoice creation intents."""

    INTENT_TYPE = INTENT_TYPE_VENDOR_INVOICE_CREATE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        po_id = payload.get("po_id", "")
        supplier_id = payload.get("supplier_id", "")
        grn_id = payload.get("grn_id", "")

        self._audit(
            action="procurement.vendor_invoice.create.execution.started",
            user_id=user_id,
            resource_id=intent.intent_id,
            details={"po_id": po_id, "supplier_id": supplier_id, "grn_id": grn_id},
        )

        try:
            items = [
                VendorInvoiceItem.from_dict(i)
                for i in parse_items(payload.get("items"))
            ]
            invoice = await self._service.create_vendor_invoice(
                supplier_id=supplier_id,
                po_id=po_id,
                grn_id=grn_id,
                invoice_date=payload.get("invoice_date"),
                due_date=payload.get("due_date"),
                currency=payload.get("currency", "USD"),
                discounts=float(payload.get("discounts") or 0),
                remarks=payload.get("remarks", ""),
                items=items,
                metadata={"create_intent_id": intent.intent_id},
            )

            self._publish(
                VendorInvoiceCreatedEvent(
                    invoice_id=invoice.id,
                    invoice_number=invoice.invoice_number,
                    po_id=invoice.po_id,
                    supplier_id=invoice.supplier_id,
                    grn_id=invoice.grn_id,
                    currency=invoice.currency,
                    total=invoice.total,
                    status=invoice.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=invoice.id,
                )
            )

            self._audit(
                action="procurement.vendor_invoice.create.execution.completed",
                user_id=user_id,
                resource_id=invoice.id,
                details={
                    "invoice_number": invoice.invoice_number,
                    "po_id": invoice.po_id,
                    "status": invoice.status.value,
                    "total": str(invoice.total),
                },
            )

            logger.info(
                "Vendor invoice created: intent=%s invoice=%s number=%s",
                intent.intent_id,
                invoice.id,
                invoice.invoice_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "invoice_id": invoice.id,
                    "invoice_number": invoice.invoice_number,
                    "po_id": invoice.po_id,
                    "supplier_id": invoice.supplier_id,
                    "status": invoice.status.value,
                    "total": invoice.total,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                VendorInvoiceCreateFailed(
                    intent_id=intent.intent_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=po_id,
                )
            )
            self._audit(
                action="procurement.vendor_invoice.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={"po_id": po_id, "supplier_id": supplier_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Vendor invoice creation failed: intent=%s error=%s",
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
                action="procurement.vendor_invoice.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={"po_id": po_id, "supplier_id": supplier_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Vendor invoice creation unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class VendorInvoiceApproveHandler(_VendorInvoiceHandlerBase):
    """Executes validated vendor invoice approval intents."""

    INTENT_TYPE = INTENT_TYPE_VENDOR_INVOICE_APPROVE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        invoice_id = payload.get("invoice_id", "")

        self._audit(
            action="procurement.vendor_invoice.approve.execution.started",
            user_id=user_id,
            resource_id=invoice_id,
            details={"invoice_number": payload.get("invoice_number", "")},
        )

        try:
            invoice = await self._service.approve_vendor_invoice(invoice_id)

            self._publish(
                VendorInvoiceApprovedEvent(
                    invoice_id=invoice.id,
                    invoice_number=invoice.invoice_number,
                    po_id=invoice.po_id,
                    supplier_id=invoice.supplier_id,
                    total=invoice.total,
                    status=invoice.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=invoice.id,
                )
            )

            self._audit(
                action="procurement.vendor_invoice.approve.execution.completed",
                user_id=user_id,
                resource_id=invoice.id,
                details={
                    "invoice_number": invoice.invoice_number,
                    "status": invoice.status.value,
                },
            )

            logger.info(
                "Vendor invoice approved: intent=%s invoice=%s number=%s",
                intent.intent_id,
                invoice.id,
                invoice.invoice_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "invoice_id": invoice.id,
                    "invoice_number": invoice.invoice_number,
                    "status": invoice.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                VendorInvoiceApproveFailed(
                    intent_id=intent.intent_id,
                    invoice_id=invoice_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=invoice_id,
                )
            )
            self._audit(
                action="procurement.vendor_invoice.approve.execution.failed",
                user_id=user_id,
                resource_id=invoice_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Vendor invoice approval failed: intent=%s invoice=%s error=%s",
                intent.intent_id,
                invoice_id,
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
                action="procurement.vendor_invoice.approve.execution.failed",
                user_id=user_id,
                resource_id=invoice_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Vendor invoice approval unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class VendorInvoicePayHandler(_VendorInvoiceHandlerBase):
    """Executes validated vendor invoice payment intents."""

    INTENT_TYPE = INTENT_TYPE_VENDOR_INVOICE_PAY

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        invoice_id = payload.get("invoice_id", "")

        self._audit(
            action="procurement.vendor_invoice.pay.execution.started",
            user_id=user_id,
            resource_id=invoice_id,
            details={"invoice_number": payload.get("invoice_number", "")},
        )

        try:
            invoice = await self._service.pay_vendor_invoice(invoice_id)

            self._publish(
                VendorInvoicePaidEvent(
                    invoice_id=invoice.id,
                    invoice_number=invoice.invoice_number,
                    po_id=invoice.po_id,
                    supplier_id=invoice.supplier_id,
                    total=invoice.total,
                    status=invoice.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=invoice.id,
                )
            )

            self._audit(
                action="procurement.vendor_invoice.pay.execution.completed",
                user_id=user_id,
                resource_id=invoice.id,
                details={
                    "invoice_number": invoice.invoice_number,
                    "status": invoice.status.value,
                    "total": str(invoice.total),
                },
            )

            logger.info(
                "Vendor invoice paid: intent=%s invoice=%s number=%s",
                intent.intent_id,
                invoice.id,
                invoice.invoice_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "invoice_id": invoice.id,
                    "invoice_number": invoice.invoice_number,
                    "status": invoice.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                VendorInvoicePayFailed(
                    intent_id=intent.intent_id,
                    invoice_id=invoice_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=invoice_id,
                )
            )
            self._audit(
                action="procurement.vendor_invoice.pay.execution.failed",
                user_id=user_id,
                resource_id=invoice_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Vendor invoice payment failed: intent=%s invoice=%s error=%s",
                intent.intent_id,
                invoice_id,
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
                action="procurement.vendor_invoice.pay.execution.failed",
                user_id=user_id,
                resource_id=invoice_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Vendor invoice payment unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class VendorInvoiceCancelHandler(_VendorInvoiceHandlerBase):
    """Executes validated vendor invoice cancellation intents."""

    INTENT_TYPE = INTENT_TYPE_VENDOR_INVOICE_CANCEL

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        invoice_id = payload.get("invoice_id", "")

        self._audit(
            action="procurement.vendor_invoice.cancel.execution.started",
            user_id=user_id,
            resource_id=invoice_id,
            details={"invoice_number": payload.get("invoice_number", "")},
        )

        try:
            invoice = await self._service.cancel_vendor_invoice(
                invoice_id,
                reason=payload.get("reason", ""),
            )

            self._publish(
                VendorInvoiceCancelledEvent(
                    invoice_id=invoice.id,
                    invoice_number=invoice.invoice_number,
                    po_id=invoice.po_id,
                    reason=payload.get("reason", ""),
                    status=invoice.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=invoice.id,
                )
            )

            self._audit(
                action="procurement.vendor_invoice.cancel.execution.completed",
                user_id=user_id,
                resource_id=invoice.id,
                details={
                    "invoice_number": invoice.invoice_number,
                    "status": invoice.status.value,
                    "reason": payload.get("reason", ""),
                },
            )

            logger.info(
                "Vendor invoice cancelled: intent=%s invoice=%s number=%s",
                intent.intent_id,
                invoice.id,
                invoice.invoice_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "invoice_id": invoice.id,
                    "invoice_number": invoice.invoice_number,
                    "status": invoice.status.value,
                    "reason": payload.get("reason", ""),
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                VendorInvoiceCancelFailed(
                    intent_id=intent.intent_id,
                    invoice_id=invoice_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=invoice_id,
                )
            )
            self._audit(
                action="procurement.vendor_invoice.cancel.execution.failed",
                user_id=user_id,
                resource_id=invoice_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Vendor invoice cancellation failed: intent=%s invoice=%s error=%s",
                intent.intent_id,
                invoice_id,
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
                action="procurement.vendor_invoice.cancel.execution.failed",
                user_id=user_id,
                resource_id=invoice_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Vendor invoice cancellation unexpected error: intent=%s",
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
    self: _VendorInvoiceHandlerBase,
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


VendorInvoiceCreateHandler.handle = _compat_handle  # type: ignore[attr-defined]
VendorInvoiceApproveHandler.handle = _compat_handle  # type: ignore[attr-defined]
VendorInvoicePayHandler.handle = _compat_handle  # type: ignore[attr-defined]
VendorInvoiceCancelHandler.handle = _compat_handle  # type: ignore[attr-defined]
