"""Supplier company name policy rule for MB Nexus.

Ensures the supplier being created carries a valid, unique company name.
The supplier repository is injected via the PolicyContext configuration
under the key ``supplier_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class SupplierCompanyNameRule(PolicyRule):
    """Ensures a supplier creation intent has a valid, unique company name.

    Looks for ``company_name`` in the intent's ``action_payload``. If
    missing or empty the rule issues a FAIL. If the supplier repository
    is not in the configuration, only the presence check runs and the
    uniqueness check is SKIPPED.
    """

    INTENT_TYPE = "procurement.supplier.create"

    @property
    def name(self) -> str:
        return "supplier_company_name"

    @property
    def priority(self) -> int:
        return 60

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — supplier company name check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type != self.INTENT_TYPE:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a supplier.create intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        company_name = payload.get("company_name", "")
        if not company_name.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No company_name in action_payload",
            )

        supplier_repo: SupplierRepository | None = context.configuration.get("supplier_repo")
        if supplier_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="supplier_repo not available — uniqueness check skipped",
            )

        if self._check_duplicate(supplier_repo, company_name):
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Supplier '{company_name}' already exists",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Supplier company name '{company_name}' is available",
        )

    @staticmethod
    def _check_duplicate(
        supplier_repo: SupplierRepository, company_name: str
    ) -> bool:
        """Check company name uniqueness synchronously via InMemoryRepository internals."""
        entities = supplier_repo._repo._entities  # type: ignore[attr-defined]
        return any(
            sup.company_name.lower() == company_name.lower()
            for sup in entities.values()
        )
