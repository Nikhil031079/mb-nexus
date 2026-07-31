"""Warehouse existence policy rule for MB Nexus.

Ensures the warehouse referenced by a purchase requisition intent
exists. The warehouse repository is injected via the PolicyContext
configuration under the key ``warehouse_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.repositories.warehouse_repo import WarehouseRepository
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class WarehouseExistsRule(PolicyRule):
    """Ensures a requisition intent references an existing warehouse.

    Looks for ``warehouse_id`` in the intent's ``action_payload``. If
    missing or empty the rule issues a FAIL. If the warehouse repo is
    not in the configuration, only the presence check runs and the
    existence check is SKIPPED.
    """

    INTENT_TYPES = ("procurement.requisition.create", "procurement.requisition.update")

    @property
    def name(self) -> str:
        return "warehouse_exists"

    @property
    def priority(self) -> int:
        return 61

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — warehouse existence check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a requisition data intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        warehouse_id = payload.get("warehouse_id", "")
        if not warehouse_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No warehouse_id in action_payload",
            )

        warehouse_repo: WarehouseRepository | None = context.configuration.get("warehouse_repo")
        if warehouse_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="warehouse_repo not available — existence check skipped",
            )

        if self._check_exists(warehouse_repo, warehouse_id):
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.PASS,
                message=f"Warehouse '{warehouse_id}' exists",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.FAIL,
            message=f"Warehouse '{warehouse_id}' does not exist",
        )

    @staticmethod
    def _check_exists(warehouse_repo: WarehouseRepository, warehouse_id: str) -> bool:
        """Check warehouse existence synchronously via InMemoryRepository internals."""
        entities = warehouse_repo._repo._entities  # type: ignore[attr-defined]
        return warehouse_id in entities
