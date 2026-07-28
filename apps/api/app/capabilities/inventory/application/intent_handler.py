"""Inventory Intent Handler for MB Nexus.

Implements the generic ExecutionHandler interface for stock adjustments.
Receives a validated ExecutionContext, executes the stock adjustment
through the existing StockService, and returns a generic ExecutionResult.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from app.capabilities.inventory.domain.entities import AdjustmentReason
from app.capabilities.inventory.domain.exceptions import InventoryError
from app.capabilities.inventory.events.domain_events import (
    InventoryStockAdjusted,
    InventoryStockAdjustmentFailed,
)
from app.capabilities.inventory.services.stock_service import StockService
from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.execution.context import ExecutionContext
from app.core.execution.handler import ExecutionHandler
from app.core.execution.result import ExecutionResult
from app.core.intent.models import Intent
from app.core.policy.decision import PolicyDecision

logger = logging.getLogger(__name__)


class InventoryIntentHandler(ExecutionHandler):
    """Executes validated inventory intents against the StockService.

    Implements the generic ExecutionHandler interface.  Receives an
    ExecutionContext containing the Intent and PolicyDecision, calls
    the StockService, and returns a generic ExecutionResult.

    The handler never changes Intent state or evaluates policy.
    """

    INTENT_TYPE = "inventory.stock_adjustment"

    def __init__(
        self,
        stock_service: StockService | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        super().__init__()
        self._stock_service = stock_service
        self._publisher = publisher
        self._audit_service = audit_service

    @property
    def intent_type(self) -> str:
        return self.INTENT_TYPE

    @property
    def priority(self) -> int:
        return 100

    async def execute(self, context: ExecutionContext) -> ExecutionResult:
        """Execute a stock adjustment intent via the generic interface."""
        intent = context.intent
        payload: dict[str, Any] = intent.action_payload or {}
        product_id = payload.get("product_id", "")
        quantity = float(payload.get("quantity", 0))
        reason_raw = payload.get("reason", "correction")
        notes = payload.get("notes", "")
        user_id = intent.created_by

        try:
            reason = AdjustmentReason(reason_raw)
        except ValueError:
            reason = AdjustmentReason.CORRECTION

        self._audit_service.record(
            action="inventory.intent.execution.started",
            user_id=user_id,
            resource_type="intent",
            resource_id=intent.intent_id,
            details={
                "product_id": product_id,
                "quantity": str(quantity),
                "reason": reason_raw,
            },
        )

        try:
            item, adjustment = await self._stock_service.adjust_stock(
                product_id=product_id,
                new_quantity=quantity,
                reason=reason,
                notes=notes,
                user_id=user_id,
            )

            if self._publisher is not None:
                self._publisher.publish(
                    InventoryStockAdjusted(
                        intent_id=intent.intent_id,
                        product_id=product_id,
                        previous_quantity=adjustment.previous_quantity,
                        new_quantity=item.current_quantity,
                        adjustment_id=adjustment.id,
                        aggregate_type="inventory",
                        aggregate_id=product_id,
                    )
                )

            self._audit_service.record(
                action="inventory.intent.execution.completed",
                user_id=user_id,
                resource_type="intent",
                resource_id=intent.intent_id,
                details={
                    "product_id": product_id,
                    "previous_quantity": str(adjustment.previous_quantity),
                    "new_quantity": str(item.current_quantity),
                    "adjustment_id": adjustment.id,
                },
            )

            logger.info(
                "Stock adjustment executed: intent=%s product=%s %s->%s",
                intent.intent_id,
                product_id,
                adjustment.previous_quantity,
                item.current_quantity,
            )

            return ExecutionResult(
                success=True,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                output={
                    "product_id": product_id,
                    "previous_quantity": adjustment.previous_quantity,
                    "new_quantity": item.current_quantity,
                    "adjustment_id": adjustment.id,
                },
            )

        except InventoryError as exc:
            error_msg = str(exc)

            if self._publisher is not None:
                self._publisher.publish(
                    InventoryStockAdjustmentFailed(
                        intent_id=intent.intent_id,
                        product_id=product_id,
                        error=error_msg,
                        aggregate_type="inventory",
                        aggregate_id=product_id,
                    )
                )

            self._audit_service.record(
                action="inventory.intent.execution.failed",
                user_id=user_id,
                resource_type="intent",
                resource_id=intent.intent_id,
                details={
                    "product_id": product_id,
                    "error": error_msg,
                },
                success=False,
                error_message=error_msg,
            )

            logger.warning(
                "Stock adjustment failed: intent=%s product=%s error=%s",
                intent.intent_id,
                product_id,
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
                action="inventory.intent.execution.failed",
                user_id=user_id,
                resource_type="intent",
                resource_id=intent.intent_id,
                details={
                    "product_id": product_id,
                    "error": error_msg,
                },
                success=False,
                error_message=error_msg,
            )

            logger.exception(
                "Stock adjustment unexpected error: intent=%s product=%s",
                intent.intent_id,
                product_id,
            )

            return ExecutionResult(
                success=False,
                capability=self.INTENT_TYPE,
                handler=type(self).__name__,
                errors=(error_msg,),
            )


# Keep the old handle() method for backward compatibility with tests
# that use InventoryIntentHandler.handle(intent, decision) directly.
# Deprecated — use execute(ExecutionContext) via ExecutionEngine instead.
async def _compat_handle(
    self: InventoryIntentHandler,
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
    """Wraps generic ExecutionResult with old inventory-specific fields
    for backward compatibility with existing tests."""

    def __init__(self, result: ExecutionResult) -> None:
        self._result = result
        self._output = result.output

    @property
    def success(self) -> bool:
        return self._result.success

    @property
    def product_id(self) -> str:
        return self._output.get("product_id", "")

    @property
    def previous_quantity(self) -> float:
        return float(self._output.get("previous_quantity", 0))

    @property
    def new_quantity(self) -> float:
        return float(self._output.get("new_quantity", 0))

    @property
    def adjustment_id(self) -> str:
        return self._output.get("adjustment_id", "")

    @property
    def error(self) -> str:
        return "; ".join(self._result.errors)


# Patch the handle method onto InventoryIntentHandler for backward compatibility.
InventoryIntentHandler.handle = _compat_handle  # type: ignore[attr-defined]
