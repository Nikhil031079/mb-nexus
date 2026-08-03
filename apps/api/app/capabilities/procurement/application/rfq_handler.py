"""RFQ intent handlers for MB Nexus (Sprint 4.1 M3 Phase 2).

Implements the generic ExecutionHandler interface for RFQ operations
(create, issue, supplier quotation submit, award). Each handler receives
a validated ExecutionContext, delegates to the RFQService, and returns a
generic ExecutionResult. Handlers contain no business logic — the RFQ
domain rules live in RFQService.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.capabilities.procurement.domain.exceptions import ProcurementError
from app.capabilities.procurement.domain.rfq_entities import (
    RFQItem,
    SupplierQuotationItem,
)
from app.capabilities.procurement.events.rfq_events import (
    RFQAwardedEvent,
    RFQAwardFailed,
    RFQClosedEvent,
    RFQCloseFailed,
    RFQCreatedEvent,
    RFQCreateFailed,
    RFQIssuedEvent,
    RFQIssueFailed,
    RFQUpdatedEvent,
    RFQUpdateFailed,
    SupplierQuotationSubmitFailed,
    SupplierQuotationSubmittedEvent,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_RFQ_AWARD,
    INTENT_TYPE_RFQ_CLOSE,
    INTENT_TYPE_RFQ_CREATE,
    INTENT_TYPE_RFQ_ISSUE,
    INTENT_TYPE_RFQ_UPDATE,
    INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT,
)
from app.capabilities.procurement.policy.rfq_payload import parse_supplier_ids
from app.capabilities.procurement.services.rfq_service import RFQService
from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.execution.context import ExecutionContext
from app.core.execution.handler import ExecutionHandler
from app.core.execution.result import ExecutionResult
from app.core.intent.models import Intent

logger = logging.getLogger(__name__)


class _RFQHandlerBase(ExecutionHandler):
    """Shared behaviour for RFQ execution handlers.

    Handlers never change Intent state or evaluate policy — they only
    execute against the RFQService and publish the resulting domain
    events.
    """

    def __init__(
        self,
        rfq_service: RFQService | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        super().__init__()
        self._service = rfq_service or RFQService()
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
            resource_type="rfq",
            resource_id=resource_id,
            details=details,
            success=success,
            error_message=error_message,
        )

    def _publish(self, event: Any) -> None:
        if self._publisher is not None:
            self._publisher.publish(event)

    @staticmethod
    def _parse_items(raw: str | None) -> list[dict[str, Any]]:
        """Parse the serialized ``items`` payload into a list of dicts."""
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError):
            return []
        if not isinstance(parsed, list):
            return []
        return [item for item in parsed if isinstance(item, dict)]


class RFQCreateHandler(_RFQHandlerBase):
    """Executes validated RFQ creation intents."""

    INTENT_TYPE = INTENT_TYPE_RFQ_CREATE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        purchase_requisition_id = payload.get("purchase_requisition_id", "")

        self._audit(
            action="procurement.rfq.create.execution.started",
            user_id=user_id,
            resource_id=intent.intent_id,
            details={"purchase_requisition_id": purchase_requisition_id},
        )

        try:
            items = [
                RFQItem.from_dict(i) for i in self._parse_items(payload.get("items"))
            ]
            rfq = await self._service.create_rfq(
                purchase_requisition_id=purchase_requisition_id,
                title=payload.get("title", ""),
                description=payload.get("description", ""),
                issue_date=payload.get("issue_date"),
                closing_date=payload.get("closing_date"),
                currency=payload.get("currency", "USD"),
                remarks=payload.get("remarks", ""),
                items=items,
                metadata={"create_intent_id": intent.intent_id},
            )

            self._publish(
                RFQCreatedEvent(
                    rfq_id=rfq.id,
                    rfq_number=rfq.rfq_number,
                    title=rfq.title,
                    purchase_requisition_id=rfq.purchase_requisition_id,
                    status=rfq.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=rfq.id,
                )
            )

            self._audit(
                action="procurement.rfq.create.execution.completed",
                user_id=user_id,
                resource_id=rfq.id,
                details={
                    "rfq_number": rfq.rfq_number,
                    "status": rfq.status.value,
                    "total_estimated_amount": str(rfq.total_estimated_amount),
                },
            )

            logger.info(
                "RFQ created: intent=%s rfq=%s number=%s",
                intent.intent_id,
                rfq.id,
                rfq.rfq_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "rfq_id": rfq.id,
                    "rfq_number": rfq.rfq_number,
                    "purchase_requisition_id": rfq.purchase_requisition_id,
                    "status": rfq.status.value,
                    "total_estimated_amount": rfq.total_estimated_amount,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                RFQCreateFailed(
                    intent_id=intent.intent_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=purchase_requisition_id,
                )
            )
            self._audit(
                action="procurement.rfq.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={
                    "purchase_requisition_id": purchase_requisition_id,
                    "error": error_msg,
                },
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "RFQ creation failed: intent=%s error=%s",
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
                action="procurement.rfq.create.execution.failed",
                user_id=user_id,
                resource_id=intent.intent_id,
                details={
                    "purchase_requisition_id": purchase_requisition_id,
                    "error": error_msg,
                },
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "RFQ creation unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class RFQUpdateHandler(_RFQHandlerBase):
    """Executes validated RFQ update intents."""

    INTENT_TYPE = INTENT_TYPE_RFQ_UPDATE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        rfq_id = payload.get("rfq_id", "")

        self._audit(
            action="procurement.rfq.update.execution.started",
            user_id=user_id,
            resource_id=rfq_id,
            details={"rfq_number": payload.get("rfq_number", "")},
        )

        try:
            items = [
                RFQItem.from_dict(i) for i in self._parse_items(payload.get("items"))
            ]
            rfq = await self._service.update_rfq(
                rfq_id,
                title=payload.get("title"),
                description=payload.get("description"),
                issue_date=payload.get("issue_date"),
                closing_date=payload.get("closing_date"),
                currency=payload.get("currency"),
                remarks=payload.get("remarks"),
                items=items if items else None,
            )

            self._publish(
                RFQUpdatedEvent(
                    rfq_id=rfq.id,
                    rfq_number=rfq.rfq_number,
                    title=rfq.title,
                    issue_date=rfq.issue_date.isoformat() if rfq.issue_date else "",
                    closing_date=rfq.closing_date.isoformat() if rfq.closing_date else "",
                    currency=rfq.currency,
                    status=rfq.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=rfq.id,
                )
            )

            self._audit(
                action="procurement.rfq.update.execution.completed",
                user_id=user_id,
                resource_id=rfq.id,
                details={
                    "rfq_number": rfq.rfq_number,
                    "status": rfq.status.value,
                },
            )

            logger.info(
                "RFQ updated: intent=%s rfq=%s number=%s",
                intent.intent_id,
                rfq.id,
                rfq.rfq_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "rfq_id": rfq.id,
                    "rfq_number": rfq.rfq_number,
                    "status": rfq.status.value,
                    "title": rfq.title,
                    "issue_date": rfq.issue_date.isoformat() if rfq.issue_date else "",
                    "closing_date": rfq.closing_date.isoformat() if rfq.closing_date else "",
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                RFQUpdateFailed(
                    intent_id=intent.intent_id,
                    rfq_id=rfq_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=rfq_id,
                )
            )
            self._audit(
                action="procurement.rfq.update.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "RFQ update failed: intent=%s rfq=%s error=%s",
                intent.intent_id,
                rfq_id,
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
                action="procurement.rfq.update.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "RFQ update unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class RFQIssueHandler(_RFQHandlerBase):
    """Executes validated RFQ issuance intents."""

    INTENT_TYPE = INTENT_TYPE_RFQ_ISSUE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        rfq_id = payload.get("rfq_id", "")

        self._audit(
            action="procurement.rfq.issue.execution.started",
            user_id=user_id,
            resource_id=rfq_id,
            details={"rfq_number": payload.get("rfq_number", "")},
        )

        try:
            rfq = await self._service.issue_rfq(
                rfq_id,
                issue_date=payload.get("issue_date"),
                closing_date=payload.get("closing_date"),
            )

            self._publish(
                RFQIssuedEvent(
                    rfq_id=rfq.id,
                    rfq_number=rfq.rfq_number,
                    issue_date=rfq.issue_date.isoformat() if rfq.issue_date else "",
                    closing_date=rfq.closing_date.isoformat() if rfq.closing_date else "",
                    status=rfq.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=rfq.id,
                )
            )

            self._audit(
                action="procurement.rfq.issue.execution.completed",
                user_id=user_id,
                resource_id=rfq.id,
                details={
                    "rfq_number": rfq.rfq_number,
                    "status": rfq.status.value,
                },
            )

            logger.info(
                "RFQ issued: intent=%s rfq=%s number=%s",
                intent.intent_id,
                rfq.id,
                rfq.rfq_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "rfq_id": rfq.id,
                    "rfq_number": rfq.rfq_number,
                    "status": rfq.status.value,
                    "issue_date": rfq.issue_date.isoformat() if rfq.issue_date else "",
                    "closing_date": rfq.closing_date.isoformat() if rfq.closing_date else "",
                    "supplier_ids": parse_supplier_ids(payload.get("supplier_ids")),
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                RFQIssueFailed(
                    intent_id=intent.intent_id,
                    rfq_id=rfq_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=rfq_id,
                )
            )
            self._audit(
                action="procurement.rfq.issue.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "RFQ issuance failed: intent=%s rfq=%s error=%s",
                intent.intent_id,
                rfq_id,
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
                action="procurement.rfq.issue.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "RFQ issuance unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class SupplierQuotationSubmitHandler(_RFQHandlerBase):
    """Executes validated supplier quotation submission intents."""

    INTENT_TYPE = INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        rfq_id = payload.get("rfq_id", "")
        supplier_id = payload.get("supplier_id", "")

        self._audit(
            action="procurement.supplier_quotation.submit.execution.started",
            user_id=user_id,
            resource_id=rfq_id,
            details={
                "rfq_id": rfq_id,
                "supplier_id": supplier_id,
            },
        )

        try:
            items = [
                SupplierQuotationItem.from_dict(i)
                for i in self._parse_items(payload.get("items"))
            ]
            quotation = await self._service.submit_supplier_quotation(
                rfq_id=rfq_id,
                supplier_id=supplier_id,
                submission_date=payload.get("submission_date"),
                currency=payload.get("currency", "USD"),
                delivery_days=int(payload.get("delivery_days", "0") or 0),
                payment_terms=payload.get("payment_terms", ""),
                total_amount=float(payload.get("total_amount", "0") or 0),
                remarks=payload.get("remarks", ""),
                items=items,
            )

            self._publish(
                SupplierQuotationSubmittedEvent(
                    rfq_id=quotation.rfq_id,
                    quotation_id=quotation.id,
                    quotation_number=quotation.quotation_number,
                    supplier_id=quotation.supplier_id,
                    total_amount=quotation.total_amount,
                    status=quotation.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=quotation.id,
                )
            )

            self._audit(
                action="procurement.supplier_quotation.submit.execution.completed",
                user_id=user_id,
                resource_id=quotation.id,
                details={
                    "rfq_id": quotation.rfq_id,
                    "quotation_number": quotation.quotation_number,
                    "supplier_id": quotation.supplier_id,
                    "status": quotation.status.value,
                },
            )

            logger.info(
                "Supplier quotation submitted: intent=%s quotation=%s number=%s",
                intent.intent_id,
                quotation.id,
                quotation.quotation_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "quotation_id": quotation.id,
                    "quotation_number": quotation.quotation_number,
                    "rfq_id": quotation.rfq_id,
                    "supplier_id": quotation.supplier_id,
                    "total_amount": quotation.total_amount,
                    "status": quotation.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                SupplierQuotationSubmitFailed(
                    intent_id=intent.intent_id,
                    rfq_id=rfq_id,
                    supplier_id=supplier_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=rfq_id,
                )
            )
            self._audit(
                action="procurement.supplier_quotation.submit.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"rfq_id": rfq_id, "supplier_id": supplier_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "Supplier quotation submission failed: intent=%s rfq=%s error=%s",
                intent.intent_id,
                rfq_id,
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
                action="procurement.supplier_quotation.submit.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"rfq_id": rfq_id, "supplier_id": supplier_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "Supplier quotation submission unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class RFQCloseHandler(_RFQHandlerBase):
    """Executes validated RFQ close intents."""

    INTENT_TYPE = INTENT_TYPE_RFQ_CLOSE

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        rfq_id = payload.get("rfq_id", "")

        self._audit(
            action="procurement.rfq.close.execution.started",
            user_id=user_id,
            resource_id=rfq_id,
            details={"rfq_number": payload.get("rfq_number", "")},
        )

        try:
            rfq = await self._service.close_rfq(rfq_id)

            self._publish(
                RFQClosedEvent(
                    rfq_id=rfq.id,
                    rfq_number=rfq.rfq_number,
                    status=rfq.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=rfq.id,
                )
            )

            self._audit(
                action="procurement.rfq.close.execution.completed",
                user_id=user_id,
                resource_id=rfq.id,
                details={
                    "rfq_number": rfq.rfq_number,
                    "status": rfq.status.value,
                },
            )

            logger.info(
                "RFQ closed: intent=%s rfq=%s number=%s",
                intent.intent_id,
                rfq.id,
                rfq.rfq_number,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "rfq_id": rfq.id,
                    "rfq_number": rfq.rfq_number,
                    "status": rfq.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                RFQCloseFailed(
                    intent_id=intent.intent_id,
                    rfq_id=rfq_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=rfq_id,
                )
            )
            self._audit(
                action="procurement.rfq.close.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "RFQ close failed: intent=%s rfq=%s error=%s",
                intent.intent_id,
                rfq_id,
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
                action="procurement.rfq.close.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "RFQ close unexpected error: intent=%s",
                intent.intent_id,
            )
            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


class RFQAwardHandler(_RFQHandlerBase):
    """Executes validated RFQ award intents."""

    INTENT_TYPE = INTENT_TYPE_RFQ_AWARD

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        intent = context.intent
        payload: dict[str, str] = intent.action_payload or {}
        user_id = intent.created_by
        rfq_id = payload.get("rfq_id", "")
        quotation_id = payload.get("quotation_id", "")

        self._audit(
            action="procurement.rfq.award.execution.started",
            user_id=user_id,
            resource_id=rfq_id,
            details={"rfq_number": payload.get("rfq_number", ""), "quotation_id": quotation_id},
        )

        try:
            rfq, quotation = await self._service.award_rfq(rfq_id, quotation_id)

            self._publish(
                RFQAwardedEvent(
                    rfq_id=rfq.id,
                    rfq_number=rfq.rfq_number,
                    quotation_id=quotation.id,
                    supplier_id=quotation.supplier_id,
                    total_amount=quotation.total_amount,
                    status=rfq.status.value,
                    correlation_id=intent.intent_id,
                    aggregate_type="procurement",
                    aggregate_id=rfq.id,
                )
            )

            self._audit(
                action="procurement.rfq.award.execution.completed",
                user_id=user_id,
                resource_id=rfq.id,
                details={
                    "rfq_number": rfq.rfq_number,
                    "quotation_id": quotation.id,
                    "supplier_id": quotation.supplier_id,
                    "status": rfq.status.value,
                },
            )

            logger.info(
                "RFQ awarded: intent=%s rfq=%s number=%s quotation=%s",
                intent.intent_id,
                rfq.id,
                rfq.rfq_number,
                quotation.id,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "rfq_id": rfq.id,
                    "rfq_number": rfq.rfq_number,
                    "quotation_id": quotation.id,
                    "supplier_id": quotation.supplier_id,
                    "total_amount": quotation.total_amount,
                    "status": rfq.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)
            self._publish(
                RFQAwardFailed(
                    intent_id=intent.intent_id,
                    rfq_id=rfq_id,
                    quotation_id=quotation_id,
                    error=error_msg,
                    aggregate_type="procurement",
                    aggregate_id=rfq_id,
                )
            )
            self._audit(
                action="procurement.rfq.award.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"quotation_id": quotation_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.warning(
                "RFQ award failed: intent=%s rfq=%s error=%s",
                intent.intent_id,
                rfq_id,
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
                action="procurement.rfq.award.execution.failed",
                user_id=user_id,
                resource_id=rfq_id,
                details={"quotation_id": quotation_id, "error": error_msg},
                success=False,
                error_message=error_msg,
            )
            logger.exception(
                "RFQ award unexpected error: intent=%s",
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
    self: _RFQHandlerBase,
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


RFQCreateHandler.handle = _compat_handle  # type: ignore[attr-defined]
RFQUpdateHandler.handle = _compat_handle  # type: ignore[attr-defined]
RFQIssueHandler.handle = _compat_handle  # type: ignore[attr-defined]
SupplierQuotationSubmitHandler.handle = _compat_handle  # type: ignore[attr-defined]
RFQCloseHandler.handle = _compat_handle  # type: ignore[attr-defined]
RFQAwardHandler.handle = _compat_handle  # type: ignore[attr-defined]
