"""Valid closing date policy rule for MB Nexus.

Ensures an RFQ create or issue intent carries a closing date that is a
valid ISO date, not in the past, and not before the issue date. For RFQ
update intents the rule validates the closing date only when one is
provided (partial updates are allowed). Purely deterministic — requires
no external repositories.
"""

from __future__ import annotations

import logging
from datetime import date

from app.capabilities.procurement.intents import (
    INTENT_TYPE_RFQ_CREATE,
    INTENT_TYPE_RFQ_ISSUE,
    INTENT_TYPE_RFQ_UPDATE,
)
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class ValidClosingDateRule(PolicyRule):
    """Ensures an RFQ closing date is present, valid, and in the future.

    Looks for ``closing_date`` (ISO format ``YYYY-MM-DD``) in the
    intent's ``action_payload``. When an ``issue_date`` is also present,
    the closing date must not fall before it.
    """

    INTENT_TYPES = (
        INTENT_TYPE_RFQ_CREATE,
        INTENT_TYPE_RFQ_UPDATE,
        INTENT_TYPE_RFQ_ISSUE,
    )

    @property
    def name(self) -> str:
        return "valid_closing_date"

    @property
    def priority(self) -> int:
        return 63

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — closing date check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not an RFQ date intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        closing_raw = payload.get("closing_date", "")
        if not closing_raw:
            if intent_type == INTENT_TYPE_RFQ_UPDATE:
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.PASS,
                    message="Closing date unchanged — check skipped",
                )
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No closing_date in action_payload",
            )

        try:
            closing = date.fromisoformat(closing_raw)
        except ValueError:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"closing_date '{closing_raw}' is not a valid ISO date (YYYY-MM-DD)",
            )

        if closing < date.today():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"closing_date '{closing_raw}' is in the past",
            )

        issue_raw = payload.get("issue_date", "")
        if issue_raw:
            try:
                issue = date.fromisoformat(issue_raw)
            except ValueError:
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.FAIL,
                    message=f"issue_date '{issue_raw}' is not a valid ISO date (YYYY-MM-DD)",
                )
            if closing < issue:
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.FAIL,
                    message=(
                        f"closing_date '{closing_raw}' cannot be before "
                        f"issue_date '{issue_raw}'"
                    ),
                )

        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"closing_date '{closing_raw}' is valid",
        )
