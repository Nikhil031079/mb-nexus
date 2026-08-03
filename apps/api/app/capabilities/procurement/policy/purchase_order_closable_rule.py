"""Purchase order closable state policy rule for MB Nexus.

Ensures a purchase order close intent references a purchase order that
exists and is in a state that can be closed — ISSUED or ACKNOWLEDGED. The
purchase order repository is injected via the PolicyContext configuration
under the key ``po_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.purchase_order import PurchaseOrder
from app.capabilities.procurement.intents import INTENT_TYPE_PURCHASE_ORDER_CLOSE
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class PurchaseOrderClosableRule(PolicyRule):
    """Ensures a PO close intent targets a closable purchase order.

    Looks for ``po_id`` in the intent's ``action_payload``. If missing
    the rule issues a FAIL. If the PO repo is not in the configuration,
    only the presence check runs and the state check is SKIPPED.
    """

    INTENT_TYPES = (INTENT_TYPE_PURCHASE_ORDER_CLOSE,)

    @property
    def name(self) -> str:
        return "purchase_order_closable"

    @property
    def priority(self) -> int:
        return 68

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — purchase order closure check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a purchase order close intent (type={intent_type})",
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
                message="po_repo not available — closure check skipped",
            )

        purchase_order = self._get(po_repo, po_id)
        if purchase_order is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Purchase order '{po_id}' does not exist",
            )
        if not (purchase_order.is_issued or purchase_order.is_acknowledged):
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=(
                    f"Purchase order '{po_id}' cannot be closed "
                    f"(status={purchase_order.status.value})"
                ),
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Purchase order '{po_id}' is closable",
        )

    @staticmethod
    def _get(po_repo: object, po_id: str) -> PurchaseOrder | None:
        """Look up a purchase order synchronously via InMemoryRepository internals."""
        entities = po_repo._repo._entities  # type: ignore[attr-defined]
        return entities.get(po_id)
