"""Purchase order editable state policy rule for MB Nexus.

Ensures a purchase order issue or cancel intent references a purchase
order that exists and is in a state that still permits the operation —
DRAFT for issue, DRAFT or ISSUED for cancel. The purchase order
repository is injected via the PolicyContext configuration under the key
``po_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.purchase_order import PurchaseOrder
from app.capabilities.procurement.intents import (
    INTENT_TYPE_PURCHASE_ORDER_CANCEL,
    INTENT_TYPE_PURCHASE_ORDER_ISSUE,
)
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class PurchaseOrderEditableRule(PolicyRule):
    """Ensures a PO issue or cancel intent targets an editable purchase order.

    Looks for ``po_id`` in the intent's ``action_payload``. If missing
    the rule issues a FAIL. If the PO repo is not in the configuration,
    only the presence check runs and the state check is SKIPPED.
    """

    INTENT_TYPES = (INTENT_TYPE_PURCHASE_ORDER_ISSUE, INTENT_TYPE_PURCHASE_ORDER_CANCEL)

    @property
    def name(self) -> str:
        return "purchase_order_editable"

    @property
    def priority(self) -> int:
        return 67

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — purchase order state check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a purchase order state intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        po_id = payload.get("po_id", "")
        if not po_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No po_id in action_payload",
            )

        po_repo = context.configuration.get("po_repo")
        if po_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="po_repo not available — state check skipped",
            )

        purchase_order = self._get(po_repo, po_id)
        if purchase_order is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Purchase order '{po_id}' does not exist",
            )
        if intent_type == INTENT_TYPE_PURCHASE_ORDER_CANCEL:
            editable = purchase_order.is_draft or purchase_order.is_issued
        else:
            editable = purchase_order.is_draft
        if not editable:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=(
                    f"Purchase order '{po_id}' cannot be modified "
                    f"(status={purchase_order.status.value})"
                ),
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Purchase order '{po_id}' is editable",
        )

    @staticmethod
    def _get(po_repo: object, po_id: str) -> PurchaseOrder | None:
        """Look up a purchase order synchronously via InMemoryRepository internals."""
        entities = po_repo._repo._entities  # type: ignore[attr-defined]
        return entities.get(po_id)
