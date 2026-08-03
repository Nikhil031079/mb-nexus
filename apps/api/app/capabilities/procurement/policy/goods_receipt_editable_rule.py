"""Goods receipt editable state policy rule for MB Nexus.

Ensures a goods receipt receive, complete, or cancel intent references a
goods receipt that exists and is in a state that still permits the
operation — DRAFT for receive, RECEIVED for complete, DRAFT or RECEIVED
for cancel. The goods receipt repository is injected via the PolicyContext
configuration under the key ``grn_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.goods_receipt import GoodsReceipt
from app.capabilities.procurement.intents import (
    INTENT_TYPE_GOODS_RECEIPT_CANCEL,
    INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
    INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
)
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class GoodsReceiptEditableRule(PolicyRule):
    """Ensures a GRN receive/complete/cancel intent targets an editable goods receipt.

    Looks for ``grn_id`` in the intent's ``action_payload``. If missing
    the rule issues a FAIL. If the GRN repo is not in the configuration,
    only the presence check runs and the state check is SKIPPED.
    """

    INTENT_TYPES = (
        INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
        INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
        INTENT_TYPE_GOODS_RECEIPT_CANCEL,
    )

    @property
    def name(self) -> str:
        return "goods_receipt_editable"

    @property
    def priority(self) -> int:
        return 71

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — goods receipt state check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a goods receipt state intent (type={intent_type})",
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
                message="grn_repo not available — state check skipped",
            )

        goods_receipt = self._get(grn_repo, grn_id)
        if goods_receipt is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Goods receipt '{grn_id}' does not exist",
            )
        if intent_type == INTENT_TYPE_GOODS_RECEIPT_COMPLETE:
            editable = goods_receipt.is_received
        elif intent_type == INTENT_TYPE_GOODS_RECEIPT_CANCEL:
            editable = goods_receipt.is_draft or goods_receipt.is_received
        else:
            editable = goods_receipt.is_draft
        if not editable:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=(
                    f"Goods receipt '{grn_id}' cannot be modified "
                    f"(status={goods_receipt.status.value})"
                ),
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Goods receipt '{grn_id}' is editable",
        )

    @staticmethod
    def _get(grn_repo: object, grn_id: str) -> GoodsReceipt | None:
        """Look up a goods receipt synchronously via InMemoryRepository internals."""
        entities = grn_repo._repo._entities  # type: ignore[attr-defined]
        return entities.get(grn_id)
