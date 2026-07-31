"""Product existence policy rule for purchase requisitions.

Ensures every product referenced by a requisition line item exists.
The product repository is injected via the PolicyContext configuration
under the key ``product_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.policy.requisition_payload import (
    item_product_ids,
    parse_items,
)
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class ProductExistsRule(PolicyRule):
    """Ensures all line-item products on a requisition intent exist.

    Parses the serialized ``items`` payload. If the product repo is not
    in the configuration, only the presence check runs and the existence
    check is SKIPPED.
    """

    INTENT_TYPES = ("procurement.requisition.create", "procurement.requisition.update")

    @property
    def name(self) -> str:
        return "product_exists"

    @property
    def priority(self) -> int:
        return 62

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — product existence check skipped",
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
        product_ids = item_product_ids(items)
        if not product_ids:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No line items with product_id in action_payload",
            )

        product_repo = context.configuration.get("product_repo")
        if product_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="product_repo not available — existence check skipped",
            )

        missing = [pid for pid in product_ids if not self._check_exists(product_repo, pid)]
        if missing:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Products do not exist: {', '.join(missing)}",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"All {len(product_ids)} referenced products exist",
        )

    @staticmethod
    def _check_exists(product_repo: object, product_id: str) -> bool:
        """Check product existence synchronously via InMemoryRepository internals."""
        entities = product_repo._repo._entities  # type: ignore[attr-defined]
        return product_id in entities
