"""RFQ line items policy rule for MB Nexus.

Ensures an RFQ create intent carries at least one line item and an RFQ
update intent, when it replaces the items, does so with at least one
line item. Purely deterministic — requires no external repositories.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.intents import (
    INTENT_TYPE_RFQ_CREATE,
    INTENT_TYPE_RFQ_UPDATE,
)
from app.capabilities.procurement.policy.rfq_payload import parse_items
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class RFQHasItemsRule(PolicyRule):
    """Ensures an RFQ intent carries at least one line item.

    Parses the serialized ``items`` payload and fails if the RFQ has no
    items. For update intents the rule only runs when ``items`` is
    provided (partial updates are allowed).
    """

    INTENT_TYPES = (INTENT_TYPE_RFQ_CREATE, INTENT_TYPE_RFQ_UPDATE)

    @property
    def name(self) -> str:
        return "rfq_has_items"

    @property
    def priority(self) -> int:
        return 62

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — line items check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not an RFQ create/update intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        if intent_type == INTENT_TYPE_RFQ_UPDATE and "items" not in payload:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.PASS,
                message="Line items unchanged — check skipped",
            )
        items = parse_items(payload.get("items"))
        if not items:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No line items in action_payload",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"RFQ has {len(items)} line item(s)",
        )
