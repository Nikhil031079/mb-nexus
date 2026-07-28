"""Approval chain registry for MB Nexus.

Maintains the set of registered ApprovalChains. Allows each capability
to define its own approval chain.
"""

from __future__ import annotations

import logging

from app.core.approval.chain import ApprovalChain
from app.core.approval.exceptions import (
    ApprovalChainNotRegisteredError,
    ApprovalConflictError,
)

logger = logging.getLogger(__name__)


class ApprovalRegistry:
    """Registry of ApprovalChains keyed by intent_type.

    Example usage::

        registry = ApprovalRegistry()
        registry.register(my_chain)
        chain = registry.resolve("inventory.stock_adjustment")
    """

    def __init__(self) -> None:
        self._chains: dict[str, ApprovalChain] = {}

    def register(self, chain: ApprovalChain) -> None:
        """Register an approval chain.

        Raises:
            ApprovalConflictError: If a chain for the same intent_type
                is already registered.
        """
        if chain.intent_type in self._chains:
            raise ApprovalConflictError(
                f"Chain for intent type '{chain.intent_type}' is already registered"
            )
        self._chains[chain.intent_type] = chain
        logger.debug(
            "Registered approval chain for intent type '%s' (%d levels)",
            chain.intent_type,
            chain.level_count,
        )

    def unregister(self, intent_type: str) -> None:
        """Remove an approval chain by intent_type.

        Raises:
            ApprovalChainNotRegisteredError: If no chain is registered.
        """
        if intent_type not in self._chains:
            raise ApprovalChainNotRegisteredError(
                f"No chain registered for intent type '{intent_type}'"
            )
        del self._chains[intent_type]
        logger.debug("Unregistered approval chain for intent type '%s'", intent_type)

    def resolve(self, intent_type: str) -> ApprovalChain | None:
        """Resolve the approval chain for a given intent_type.

        Returns None if no chain is registered — callers should treat
        this as "no approval required".
        """
        return self._chains.get(intent_type)

    def has(self, intent_type: str) -> bool:
        """Check if a chain is registered for the intent_type."""
        return intent_type in self._chains

    def list_chains(self) -> list[ApprovalChain]:
        """Return all registered approval chains."""
        return list(self._chains.values())

    def list_intent_types(self) -> list[str]:
        """Return all registered intent types."""
        return list(self._chains.keys())

    def count(self) -> int:
        """Number of registered chains."""
        return len(self._chains)

    def clear(self) -> None:
        """Remove all registered chains."""
        self._chains.clear()
