"""Approved purchase requisition policy rule for MB Nexus.

Ensures an RFQ creation intent references a purchase requisition that
has been approved. The purchase requisition repository is injected via
the PolicyContext configuration under the key ``requisition_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.entities import (
    PurchaseRequisition,
    PurchaseRequisitionStatus,
)
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class ApprovedPurchaseRequisitionRule(PolicyRule):
    """Ensures an RFQ creation intent references an approved requisition.

    Looks for ``purchase_requisition_id`` in the intent's
    ``action_payload``. If missing or empty the rule issues a FAIL. If
    the requisition repo is not in the configuration, only the presence
    check runs and the approval check is SKIPPED.
    """

    INTENT_TYPES = ("procurement.rfq.create",)

    @property
    def name(self) -> str:
        return "approved_purchase_requisition"

    @property
    def priority(self) -> int:
        return 60

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — requisition approval check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not an RFQ create intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        requisition_id = payload.get("purchase_requisition_id", "")
        if not requisition_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No purchase_requisition_id in action_payload",
            )

        requisition_repo = context.configuration.get("requisition_repo")
        if requisition_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="requisition_repo not available — approval check skipped",
            )

        requisition = self._get(requisition_repo, requisition_id)
        if requisition is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Purchase requisition '{requisition_id}' does not exist",
            )
        if requisition.status != PurchaseRequisitionStatus.APPROVED:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=(
                    f"Purchase requisition '{requisition_id}' is not approved "
                    f"(status={requisition.status.value})"
                ),
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Purchase requisition '{requisition_id}' is approved",
        )

    @staticmethod
    def _get(requisition_repo: object, requisition_id: str) -> PurchaseRequisition | None:
        """Look up a requisition synchronously via InMemoryRepository internals."""
        entities = requisition_repo._repo._entities  # type: ignore[attr-defined]
        return entities.get(requisition_id)
