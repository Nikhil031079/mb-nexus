"""Supplier approval-required policy rule for MB Nexus.

Flags supplier creation intents that carry elevated commercial risk so
they are routed through the human approval chain before execution.
A WARNING result triggers REQUIRES_APPROVAL in the PolicyEngine.
"""

from __future__ import annotations

import logging

from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class SupplierApprovalRequiredRule(PolicyRule):
    """Flags high-value or long-payment-term supplier creation intents.

    Thresholds are configurable via ``context.configuration``:
      - ``credit_limit_threshold`` (default 100000.0)
      - ``risky_payment_terms`` (default ("net_90", "advance"))
    """

    INTENT_TYPE = "procurement.supplier.create"

    @property
    def name(self) -> str:
        return "supplier_approval_required"

    @property
    def priority(self) -> int:
        return 70

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="No intent provided — approval check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type != self.INTENT_TYPE:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a supplier.create intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        try:
            credit_limit = float(payload.get("credit_limit", 0.0) or 0.0)
        except (TypeError, ValueError):
            credit_limit = 0.0
        payment_terms = payload.get("payment_terms", "net_30")

        config = context.configuration or {}
        try:
            threshold = float(config.get("credit_limit_threshold", 100000.0))
        except (TypeError, ValueError):
            threshold = 100000.0
        risky_terms = set(config.get("risky_payment_terms", ("net_90", "advance")))

        reasons: list[str] = []
        if credit_limit >= threshold:
            reasons.append(f"credit_limit {credit_limit} >= {threshold}")
        if payment_terms in risky_terms:
            reasons.append(f"payment_terms '{payment_terms}'")

        if reasons:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="Requires approval: " + "; ".join(reasons),
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message="No approval required",
        )
