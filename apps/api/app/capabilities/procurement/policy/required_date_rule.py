"""Required date policy rule for purchase requisitions.

Ensures a requisition intent carries a required delivery date that is
not in the past. Purely deterministic — requires no external
repositories.
"""

from __future__ import annotations

import logging
from datetime import date

from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class RequiredDateRule(PolicyRule):
    """Ensures a requisition intent has a valid future required date.

    Looks for ``required_date`` (ISO format ``YYYY-MM-DD``) in the
    intent's ``action_payload``.
    """

    INTENT_TYPES = ("procurement.requisition.create", "procurement.requisition.update")

    @property
    def name(self) -> str:
        return "required_date"

    @property
    def priority(self) -> int:
        return 64

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — required date check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a requisition data intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        required_date = payload.get("required_date", "")
        if not required_date:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No required_date in action_payload",
            )

        try:
            parsed = date.fromisoformat(required_date)
        except ValueError:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"required_date '{required_date}' is not a valid ISO date (YYYY-MM-DD)",
            )

        if parsed < date.today():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"required_date '{required_date}' is in the past",
            )

        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Required date '{required_date}' is valid",
        )
