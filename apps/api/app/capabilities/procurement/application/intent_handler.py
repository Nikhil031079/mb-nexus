"""Procurement intent handler for MB Nexus.

Implements the generic ExecutionHandler interface for supplier creation.
Receives a validated ExecutionContext, executes the supplier creation
through the SupplierService, and returns a generic ExecutionResult.
"""

from __future__ import annotations

import logging
from typing import Any

from app.capabilities.procurement.domain.entities import (
    SupplierCategory,
    SupplierStatus,
)
from app.capabilities.procurement.domain.exceptions import ProcurementError
from app.capabilities.procurement.events.domain_events import (
    ProcurementSupplierCreated,
    ProcurementSupplierCreateFailed,
)
from app.capabilities.procurement.services.supplier_service import SupplierService
from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.execution.context import ExecutionContext
from app.core.execution.handler import ExecutionHandler
from app.core.execution.result import ExecutionResult
from app.core.intent.models import Intent
from app.core.policy.decision import PolicyDecision

logger = logging.getLogger(__name__)


class SupplierCreateHandler(ExecutionHandler):
    """Executes validated supplier creation intents against the SupplierService.

    Implements the generic ExecutionHandler interface.  Receives an
    ExecutionContext containing the Intent and PolicyDecision, calls
    the SupplierService, and returns a generic ExecutionResult.

    The handler never changes Intent state or evaluates policy.
    """

    INTENT_TYPE = "procurement.supplier.create"

    def __init__(
        self,
        supplier_service: SupplierService | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        super().__init__()
        self._supplier_service = supplier_service or SupplierService()
        self._publisher = publisher
        self._audit_service = audit_service or AuditService()

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    @property
    def priority(self) -> int:
        return 100

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        """Execute a supplier creation intent via the generic interface."""
        intent = context.intent
        payload: dict[str, Any] = intent.action_payload or {}
        company_name = payload.get("company_name", "")
        user_id = intent.created_by

        self._audit_service.record(
            action="procurement.supplier.create.execution.started",
            user_id=user_id,
            resource_type="intent",
            resource_id=intent.intent_id,
            details={"company_name": company_name},
        )

        try:
            supplier = await self._supplier_service.create(
                company_name=company_name,
                legal_name=payload.get("legal_name", ""),
                contact_name=payload.get("contact_name", ""),
                email=payload.get("email", ""),
                phone=payload.get("phone", ""),
                website=payload.get("website", ""),
                gst_number=payload.get("gst_number", ""),
                tax_id=payload.get("tax_id", ""),
                address=payload.get("address", ""),
                city=payload.get("city", ""),
                state=payload.get("state", ""),
                country=payload.get("country", ""),
                postal_code=payload.get("postal_code", ""),
                currency=payload.get("currency", "USD"),
                payment_terms=payload.get("payment_terms", "net_30"),
                credit_limit=float(payload.get("credit_limit", 0.0) or 0.0),
                lead_time_days=int(payload.get("lead_time_days", 0) or 0),
                category=self._parse_category(payload.get("category", "product")),
                status=SupplierStatus.ACTIVE,
                is_certified=self._as_bool(payload.get("is_certified", False)),
                notes=payload.get("notes", ""),
                tags=self._as_list(payload.get("tags")),
                metadata={},
            )

            if self._publisher is not None:
                self._publisher.publish(
                    ProcurementSupplierCreated(
                        intent_id=intent.intent_id,
                        supplier_id=supplier.id,
                        company_name=supplier.company_name,
                        status=supplier.status.value,
                        aggregate_type="procurement",
                        aggregate_id=supplier.id,
                    )
                )

            self._audit_service.record(
                action="procurement.supplier.create.execution.completed",
                user_id=user_id,
                resource_type="supplier",
                resource_id=supplier.id,
                details={
                    "company_name": supplier.company_name,
                    "status": supplier.status.value,
                },
            )

            logger.info(
                "Supplier created via intent: intent=%s supplier=%s company=%s",
                intent.intent_id,
                supplier.id,
                supplier.company_name,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "supplier_id": supplier.id,
                    "company_name": supplier.company_name,
                    "status": supplier.status.value,
                },
            )

        except ProcurementError as exc:
            error_msg = str(exc)

            if self._publisher is not None:
                self._publisher.publish(
                    ProcurementSupplierCreateFailed(
                        intent_id=intent.intent_id,
                        company_name=company_name,
                        error=error_msg,
                        aggregate_type="procurement",
                        aggregate_id=company_name,
                    )
                )

            self._audit_service.record(
                action="procurement.supplier.create.execution.failed",
                user_id=user_id,
                resource_type="intent",
                resource_id=intent.intent_id,
                details={
                    "company_name": company_name,
                    "error": error_msg,
                },
                success=False,
                error_message=error_msg,
            )

            logger.warning(
                "Supplier creation failed: intent=%s company=%s error=%s",
                intent.intent_id,
                company_name,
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

            self._audit_service.record(
                action="procurement.supplier.create.execution.failed",
                user_id=user_id,
                resource_type="intent",
                resource_id=intent.intent_id,
                details={
                    "company_name": company_name,
                    "error": error_msg,
                },
                success=False,
                error_message=error_msg,
            )

            logger.exception(
                "Supplier creation unexpected error: intent=%s company=%s",
                intent.intent_id,
                company_name,
            )

            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )

    @staticmethod
    def _parse_category(raw: str) -> SupplierCategory:
        """Parse a category string into a SupplierCategory."""
        try:
            return SupplierCategory(raw)
        except ValueError:
            return SupplierCategory.PRODUCT

    @staticmethod
    def _as_bool(value: Any) -> bool:
        """Coerce a payload value to a boolean."""
        if isinstance(value, bool):
            return value
        return str(value).lower() in {"1", "true", "yes", "on"}

    @staticmethod
    def _as_list(value: Any) -> list[str]:
        """Coerce a payload value to a list of strings."""
        if value is None:
            return []
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, (list, tuple)):
            return [str(item) for item in value]
        return [str(value)]


# Keep the old handle() method for backward compatibility with tests
# that use SupplierCreateHandler.handle(intent, decision) directly.
# Deprecated — use execute(ExecutionContext) via ExecutionEngine instead.
async def _compat_handle(
    self: SupplierCreateHandler,
    intent: Intent,
    decision: PolicyDecision,
) -> Any:
    """Backward-compatible handle() method."""
    ctx = ExecutionContext(
        intent=intent,
        decision=decision,
        user_id=intent.created_by,
        tenant_id=intent.tenant_id,
    )
    result = await self.execute(ctx)
    return _CompatResult(result)


class _CompatResult:
    """Wraps generic ExecutionResult with old procurement-specific fields
    for backward compatibility with existing tests."""

    def __init__(self, result: ExecutionResult) -> None:
        self._result = result
        self._output = result.output

    @property
    def success(self) -> bool:
        return self._result.success

    @property
    def supplier_id(self) -> str:
        return self._output.get("supplier_id", "")

    @property
    def company_name(self) -> str:
        return self._output.get("company_name", "")

    @property
    def status(self) -> str:
        return self._output.get("status", "")

    @property
    def error(self) -> str:
        return "; ".join(self._result.errors)


# Patch the handle method onto SupplierCreateHandler for backward compatibility.
SupplierCreateHandler.handle = _compat_handle  # type: ignore[attr-defined]
