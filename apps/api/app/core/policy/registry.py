"""Policy rule registry for MB Nexus.

Maintains the set of registered PolicyRules. Provides registration,
retrieval, enable/disable, and deterministic priority-ordered resolution.
"""

from __future__ import annotations

import logging

from app.core.policy.exceptions import PolicyRuleConflictError, PolicyRuleNotFoundError
from app.core.policy.rules import PolicyRule, get_builtin_rules

logger = logging.getLogger(__name__)


class PolicyRegistry:
    """Registry of PolicyRules.

    Rules are stored by name and resolved in deterministic priority
    order (lower priority value = earlier execution). Built-in rules
    are auto-registered on construction.

    Example usage::

        registry = PolicyRegistry()
        registry.register(my_rule)
        ordered = registry.resolve()
    """

    def __init__(self, *, load_builtins: bool = True) -> None:
        self._rules: dict[str, PolicyRule] = {}
        if load_builtins:
            for rule in get_builtin_rules():
                self._rules[rule.name] = rule

    def register(self, rule: PolicyRule) -> None:
        """Register a policy rule.

        Args:
            rule: The PolicyRule instance.

        Raises:
            PolicyRuleConflictError: If a rule with the same name
                is already registered.
        """
        if rule.name in self._rules:
            raise PolicyRuleConflictError(
                f"Rule '{rule.name}' is already registered"
            )
        self._rules[rule.name] = rule
        logger.debug("Registered policy rule '%s' (priority=%d)", rule.name, rule.priority)

    def unregister(self, name: str) -> None:
        """Remove a policy rule by name.

        Raises:
            PolicyRuleNotFoundError: If the rule does not exist.
        """
        if name not in self._rules:
            raise PolicyRuleNotFoundError(f"Rule '{name}' not found")
        del self._rules[name]
        logger.debug("Unregistered policy rule '%s'", name)

    def enable(self, name: str) -> None:
        """Enable a rule by name.

        Raises:
            PolicyRuleNotFoundError: If the rule does not exist.
        """
        rule = self._get(name)
        rule.enabled = True

    def disable(self, name: str) -> None:
        """Disable a rule by name.

        Raises:
            PolicyRuleNotFoundError: If the rule does not exist.
        """
        rule = self._get(name)
        rule.enabled = False

    def get(self, name: str) -> PolicyRule:
        """Get a rule by name.

        Raises:
            PolicyRuleNotFoundError: If the rule does not exist.
        """
        return self._get(name)

    def has(self, name: str) -> bool:
        """Check if a rule is registered."""
        return name in self._rules

    def resolve(self) -> list[PolicyRule]:
        """Return all registered rules sorted by priority (ascending).

        Disabled rules are included in the list — the engine handles
        skip logic via the ``enabled`` property.
        """
        return sorted(self._rules.values(), key=lambda r: r.priority)

    def count(self) -> int:
        """Number of registered rules."""
        return len(self._rules)

    def clear(self) -> None:
        """Remove all registered rules."""
        self._rules.clear()

    def list_names(self) -> list[str]:
        """Return all registered rule names in priority order."""
        return [r.name for r in self.resolve()]

    def _get(self, name: str) -> PolicyRule:
        if name not in self._rules:
            raise PolicyRuleNotFoundError(f"Rule '{name}' not found")
        return self._rules[name]
