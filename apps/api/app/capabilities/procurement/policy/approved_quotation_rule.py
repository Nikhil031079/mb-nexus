"""Approved quotation policy rule for MB Nexus.

Ensures a purchase order creation intent references a supplier
quotation that exists and has been accepted. The supplier quotation
repository is injected via the PolicyContext configuration under the key
``quotation_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.rfq_entities import (
    SupplierQuotation,
    SupplierQuotationStatus,
)
from app.capabilities.procurement.intents import INTENT_TYPE_PURCHASE_ORDER_CREATE
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class ApprovedQuotationRule(PolicyRule):
    """Ensures a PO create intent references an accepted quotation.

    Looks for ``quotation_id`` in the intent's ``action_payload``. If
    missing or empty the rule issues a FAIL. If the quotation repo is not
    in the configuration, only the presence check runs and the approval
    check is SKIPPED.
    """

    INTENT_TYPES = (INTENT_TYPE_PURCHASE_ORDER_CREATE,)

    @property
    def name(self) -> str:
        return "approved_quotation"

    @property
    def priority(self) -> int:
        return 66

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — quotation approval check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a purchase order create intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        quotation_id = payload.get("quotation_id", "")
        if not quotation_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No quotation_id in action_payload",
            )

        quotation_repo = context.configuration.get("quotation_repo")
        if quotation_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="quotation_repo not available — approval check skipped",
            )

        quotation = self._get(quotation_repo, quotation_id)
        if quotation is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Supplier quotation '{quotation_id}' does not exist",
            )
        if quotation.status != SupplierQuotationStatus.ACCEPTED:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=(
                    f"Supplier quotation '{quotation_id}' is not accepted "
                    f"(status={quotation.status.value})"
                ),
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Supplier quotation '{quotation_id}' is accepted",
        )

    @staticmethod
    def _get(quotation_repo: object, quotation_id: str) -> SupplierQuotation | None:
        """Look up a quotation synchronously via InMemoryRepository internals."""
        entities = quotation_repo._repo._entities  # type: ignore[attr-defined]
        return entities.get(quotation_id)
