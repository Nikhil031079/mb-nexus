"""Department existence policy rule for MB Nexus.

Ensures the department referenced by a purchase requisition intent
exists. The department repository is injected via the PolicyContext
configuration under the key ``department_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.repositories.department_repo import DepartmentRepository
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class DepartmentExistsRule(PolicyRule):
    """Ensures a requisition intent references an existing department.

    Looks for ``department_id`` in the intent's ``action_payload``. If
    missing or empty the rule issues a FAIL. If the department repo is
    not in the configuration, only the presence check runs and the
    existence check is SKIPPED.
    """

    INTENT_TYPES = ("procurement.requisition.create", "procurement.requisition.update")

    @property
    def name(self) -> str:
        return "department_exists"

    @property
    def priority(self) -> int:
        return 60

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — department existence check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a requisition data intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        department_id = payload.get("department_id", "")
        if not department_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No department_id in action_payload",
            )

        department_repo: DepartmentRepository | None = context.configuration.get("department_repo")
        if department_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="department_repo not available — existence check skipped",
            )

        if self._check_exists(department_repo, department_id):
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.PASS,
                message=f"Department '{department_id}' exists",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.FAIL,
            message=f"Department '{department_id}' does not exist",
        )

    @staticmethod
    def _check_exists(department_repo: DepartmentRepository, department_id: str) -> bool:
        """Check department existence synchronously via InMemoryRepository internals."""
        entities = department_repo._repo._entities  # type: ignore[attr-defined]
        return department_id in entities
