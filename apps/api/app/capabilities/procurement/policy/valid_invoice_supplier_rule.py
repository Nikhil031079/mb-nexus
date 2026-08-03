"""Valid vendor invoice supplier policy rule for MB Nexus.

Ensures a vendor invoice creation intent references a supplier that exists
and is active. The supplier repository is injected via the PolicyContext
configuration under the key ``supplier_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.entities import Supplier
from app.capabilities.procurement.intents import INTENT_TYPE_VENDOR_INVOICE_CREATE
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class ValidInvoiceSupplierRule(PolicyRule):
    """Ensures a vendor invoice create intent references an active supplier.

    Looks for ``supplier_id`` in the intent's ``action_payload``. If
    missing or empty the rule issues a FAIL. If the supplier repo is not
    in the configuration, only the presence check runs and the
    active-state check is SKIPPED.
    """

    INTENT_TYPES = (INTENT_TYPE_VENDOR_INVOICE_CREATE,)

    @property
    def name(self) -> str:
        return "valid_invoice_supplier"

    @property
    def priority(self) -> int:
        return 74

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — invoice supplier check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a vendor invoice create intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        supplier_id = payload.get("supplier_id", "")
        if not supplier_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No supplier_id in action_payload",
            )

        supplier_repo = context.configuration.get("supplier_repo")
        if supplier_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="supplier_repo not available — invoice supplier check skipped",
            )

        supplier = self._get(supplier_repo, supplier_id)
        if supplier is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Supplier '{supplier_id}' does not exist",
            )
        if not supplier.is_active:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=(
                    f"Supplier '{supplier_id}' is not active "
                    f"(status={supplier.status.value})"
                ),
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Supplier '{supplier_id}' is active",
        )

    @staticmethod
    def _get(supplier_repo: object, supplier_id: str) -> Supplier | None:
        """Look up a supplier synchronously via InMemoryRepository internals."""
        entities = supplier_repo._repo._entities  # type: ignore[attr-defined]
        return entities.get(supplier_id)
