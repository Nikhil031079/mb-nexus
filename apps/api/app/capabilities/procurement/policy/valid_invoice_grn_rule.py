"""Valid vendor invoice goods receipt policy rule for MB Nexus.

Ensures a vendor invoice creation intent references a goods receipt that
exists, is in a billable state (RECEIVED or COMPLETED), and belongs to the
same purchase order being invoiced. The goods receipt repository is
injected via the PolicyContext configuration under the key ``grn_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.goods_receipt import (
    GoodsReceipt,
    GoodsReceiptStatus,
)
from app.capabilities.procurement.intents import INTENT_TYPE_VENDOR_INVOICE_CREATE
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class ValidInvoiceGrnRule(PolicyRule):
    """Ensures a vendor invoice create intent targets a billable goods receipt.

    Looks for ``grn_id`` in the intent's ``action_payload``. If missing
    the rule issues a FAIL. If the GRN repo is not in the configuration,
    only the presence check runs and the state/PO check is SKIPPED.
    """

    INTENT_TYPES = (INTENT_TYPE_VENDOR_INVOICE_CREATE,)

    @property
    def name(self) -> str:
        return "valid_invoice_grn"

    @property
    def priority(self) -> int:
        return 75

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — invoice goods receipt check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a vendor invoice create intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        grn_id = payload.get("grn_id", "")
        if not grn_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No grn_id in action_payload",
            )

        grn_repo = context.configuration.get("grn_repo")
        if grn_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="grn_repo not available — invoice goods receipt check skipped",
            )

        goods_receipt = self._get(grn_repo, grn_id)
        if goods_receipt is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Goods receipt '{grn_id}' does not exist",
            )
        if goods_receipt.status not in (
            GoodsReceiptStatus.RECEIVED,
            GoodsReceiptStatus.COMPLETED,
        ):
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=(
                    f"Goods receipt '{grn_id}' must be received or completed "
                    f"to be invoiced (status={goods_receipt.status.value})"
                ),
            )
        po_id = payload.get("po_id", "").strip()
        if po_id and goods_receipt.po_id != po_id:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=(
                    f"Goods receipt '{grn_id}' does not reference "
                    f"purchase order '{po_id}'"
                ),
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Goods receipt '{grn_id}' can be invoiced",
        )

    @staticmethod
    def _get(grn_repo: object, grn_id: str) -> GoodsReceipt | None:
        """Look up a goods receipt synchronously via InMemoryRepository internals."""
        entities = grn_repo._repo._entities  # type: ignore[attr-defined]
        return entities.get(grn_id)
