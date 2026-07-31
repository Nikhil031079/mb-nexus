"""Requisition approval-required policy rule for MB Nexus.

Flags purchase requisition submission intents so they are routed through
the human approval chain (Employee → Department Manager → Purchase
Manager) before execution. A WARNING result triggers REQUIRES_APPROVAL
in the PolicyEngine.
"""

from __future__ import annotations

import logging

from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class RequisitionApprovalRequiredRule(PolicyRule):
    """Requires manager approval for every purchase requisition submission.

    Thresholds are configurable via ``context.configuration``:
      - ``always_require_approval`` (default True)
      - ``approval_threshold`` (default 5000.0) — used when
        ``always_require_approval`` is False and the intent carries a
        total amount.
    """

    INTENT_TYPES = ("procurement.requisition.submit",)

    @property
    def name(self) -> str:
        return "requisition_approval_required"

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
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a requisition submit intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        requisition_id = payload.get("requisition_id", "")
        if not requisition_id:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No requisition_id in action_payload",
            )

        config = context.configuration or {}
        always = config.get("always_require_approval", True)
        if always:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message=f"Purchase requisition '{requisition_id}' requires approval",
            )

        try:
            threshold = float(config.get("approval_threshold", 5000.0))
        except (TypeError, ValueError):
            threshold = 5000.0
        try:
            total = float(payload.get("total_amount", 0.0) or 0.0)
        except (TypeError, ValueError):
            total = 0.0

        if total >= threshold:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message=f"Requisition total {total} >= {threshold} requires approval",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message="No approval required",
        )
