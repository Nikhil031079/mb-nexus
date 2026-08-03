"""Unique supplier quotation policy rule for MB Nexus.

Ensures a supplier submits only one quotation for a given RFQ. The
supplier quotation repository is injected via the PolicyContext
configuration under the key ``quotation_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.rfq_entities import SupplierQuotation
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class UniqueSupplierQuotationRule(PolicyRule):
    """Ensures a supplier has no existing quotation for the RFQ.

    Looks for ``rfq_id`` and ``supplier_id`` in the intent's
    ``action_payload``. If either is missing the rule issues a FAIL. If
    the quotation repo is not in the configuration, only the presence
    check runs and the uniqueness check is SKIPPED.
    """

    INTENT_TYPES = ("procurement.supplier_quotation.submit",)

    @property
    def name(self) -> str:
        return "unique_supplier_quotation"

    @property
    def priority(self) -> int:
        return 64

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — quotation uniqueness check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a supplier quotation submit intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        rfq_id = payload.get("rfq_id", "")
        supplier_id = payload.get("supplier_id", "")
        if not rfq_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No rfq_id in action_payload",
            )
        if not supplier_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No supplier_id in action_payload",
            )

        quotation_repo = context.configuration.get("quotation_repo")
        if quotation_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="quotation_repo not available — uniqueness check skipped",
            )

        if self._has_existing(quotation_repo, rfq_id, supplier_id):
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Supplier '{supplier_id}' already has a quotation for RFQ '{rfq_id}'",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Supplier '{supplier_id}' has no quotation for RFQ '{rfq_id}'",
        )

    @staticmethod
    def _has_existing(quotation_repo: object, rfq_id: str, supplier_id: str) -> bool:
        """Check for an existing quotation synchronously via InMemoryRepository internals."""
        entities = quotation_repo._repo._entities  # type: ignore[attr-defined]
        return any(
            isinstance(q, SupplierQuotation)
            and q.rfq_id == rfq_id
            and q.supplier_id == supplier_id
            for q in entities.values()
        )
