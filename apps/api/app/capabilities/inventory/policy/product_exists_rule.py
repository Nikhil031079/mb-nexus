"""Product existence check policy rule for MB Nexus.

Ensures the product referenced in a stock adjustment intent actually
exists. The product repository is injected via the PolicyContext
configuration dict under the key ``product_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.inventory.repositories.product_repo import ProductRepository
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class ProductExistsRule(PolicyRule):
    """Ensures the product referenced in a stock adjustment intent exists.

    Looks for ``product_id`` in the intent's ``action_payload``. If not
    found or empty the rule issues a FAIL. If the product repo is not in
    the configuration, the rule is SKIPPED.

    The product repository must be provided in
    ``context.configuration["product_repo"]``.
    """

    @property
    def name(self) -> str:
        return "product_exists"

    @property
    def priority(self) -> int:
        return 60

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — product existence check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type != "inventory.stock_adjustment":
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a stock adjustment intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        product_id = payload.get("product_id", "")
        if not product_id:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No product_id in action_payload",
            )

        product_repo: ProductRepository | None = context.configuration.get("product_repo")
        if product_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="product_repo not available — existence check skipped",
            )

        exists = self._check_exists(product_repo, product_id)
        if exists:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.PASS,
                message=f"Product '{product_id}' exists",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.FAIL,
            message=f"Product '{product_id}' does not exist",
        )

    @staticmethod
    def _check_exists(product_repo: ProductRepository, product_id: str) -> bool:
        """Check product existence synchronously via InMemoryRepository internals."""
        entities = product_repo._repo._entities  # type: ignore[attr-defined]
        return product_id in entities
