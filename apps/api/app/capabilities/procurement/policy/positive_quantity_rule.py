"""Positive quantity policy rule for purchase requisitions.

Ensures every requisition line item carries a positive requested
quantity. Purely deterministic — requires no external repositories.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.policy.requisition_payload import parse_items
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class PositiveQuantityRule(PolicyRule):
    """Ensures every line item on a requisition intent has quantity > 0.

    Parses the serialized ``items`` payload and fails if any item has a
    missing, invalid, or non-positive quantity.
    """

    INTENT_TYPES = ("procurement.requisition.create", "procurement.requisition.update")

    @property
    def name(self) -> str:
        return "positive_quantity"

    @property
    def priority(self) -> int:
        return 63

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — quantity check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a requisition data intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        items = parse_items(payload.get("items"))
        if not items:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No line items in action_payload",
            )

        for index, item in enumerate(items):
            try:
                quantity = float(item.get("quantity", 0) or 0)
            except (TypeError, ValueError):
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.FAIL,
                    message=f"Item at index {index} has an invalid quantity",
                )
            if quantity <= 0:
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.FAIL,
                    message=f"Item at index {index} must have a positive quantity",
                )

        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"All {len(items)} line items have positive quantities",
        )
