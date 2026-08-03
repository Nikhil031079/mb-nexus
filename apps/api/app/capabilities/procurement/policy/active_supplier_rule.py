"""Active supplier policy rule for MB Nexus.

Ensures the suppliers referenced by an RFQ issue or supplier quotation
submission intent are active. The supplier repository is injected via
the PolicyContext configuration under the key ``supplier_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.entities import Supplier
from app.capabilities.procurement.policy.rfq_payload import parse_supplier_ids
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)

INTENT_TYPE_RFQ_ISSUE = "procurement.rfq.issue"
INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT = "procurement.supplier_quotation.submit"


class ActiveSupplierRule(PolicyRule):
    """Ensures referenced suppliers are active.

    For ``procurement.rfq.issue`` intents, ``supplier_ids`` (a list or
    JSON string) is checked. For ``procurement.supplier_quotation.submit``
    intents, the single ``supplier_id`` is checked. If the supplier repo
    is not in the configuration, only the presence check runs and the
    active-state check is SKIPPED.
    """

    INTENT_TYPES = (INTENT_TYPE_RFQ_ISSUE, INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT)

    @property
    def name(self) -> str:
        return "active_supplier"

    @property
    def priority(self) -> int:
        return 61

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — active supplier check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not an RFQ supplier intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        supplier_ids = self._supplier_ids(intent_type, payload)
        if not supplier_ids:
            field = "supplier_ids" if intent_type == INTENT_TYPE_RFQ_ISSUE else "supplier_id"
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"No {field} in action_payload",
            )

        supplier_repo = context.configuration.get("supplier_repo")
        if supplier_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="supplier_repo not available — active check skipped",
            )

        for supplier_id in supplier_ids:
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
            message=f"All {len(supplier_ids)} supplier(s) are active",
        )

    @staticmethod
    def _supplier_ids(intent_type: str, payload: dict) -> list[str]:
        """Extract the supplier identifiers relevant to the intent type."""
        if intent_type == INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT:
            supplier_id = str(payload.get("supplier_id", "") or "").strip()
            return [supplier_id] if supplier_id else []
        return parse_supplier_ids(payload.get("supplier_ids"))

    @staticmethod
    def _get(supplier_repo: object, supplier_id: str) -> Supplier | None:
        """Look up a supplier synchronously via InMemoryRepository internals."""
        entities = supplier_repo._repo._entities  # type: ignore[attr-defined]
        return entities.get(supplier_id)
