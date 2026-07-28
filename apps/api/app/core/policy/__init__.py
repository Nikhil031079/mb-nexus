"""Policy Framework for MB Nexus.

A deterministic, reusable policy evaluation framework that evaluates
Intents against registered PolicyRules and produces PolicyDecisions.
"""

from __future__ import annotations

from app.core.policy.context import PolicyContext
from app.core.policy.decision import DecisionValue, PolicyDecision
from app.core.policy.engine import PolicyEngine
from app.core.policy.events import (
    PolicyDenied,
    PolicyEvaluationCompleted,
    PolicyEvaluationStarted,
    PolicyRequiresApproval,
)
from app.core.policy.exceptions import (
    PolicyError,
    PolicyEvaluationError,
    PolicyRuleConflictError,
    PolicyRuleNotFoundError,
)
from app.core.policy.registry import PolicyRegistry
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule, get_builtin_rules

__all__ = [
    "DecisionValue",
    "PolicyContext",
    "PolicyDecision",
    "PolicyDenied",
    "PolicyEngine",
    "PolicyError",
    "PolicyEvaluationCompleted",
    "PolicyEvaluationError",
    "PolicyEvaluationStarted",
    "PolicyRegistry",
    "PolicyRequiresApproval",
    "PolicyRule",
    "PolicyRuleConflictError",
    "PolicyRuleNotFoundError",
    "RuleResult",
    "RuleStatus",
    "get_builtin_rules",
]
