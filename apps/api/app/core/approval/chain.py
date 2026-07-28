"""Approval chain definition for MB Nexus.

Defines the approval chain — an ordered list of approval levels.
Supports single approver, sequential approval, and is future-ready
for parallel approval.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ApprovalLevel:
    """A single level in an approval chain.

    Attributes:
        level: The level number (0-indexed). Lower = earlier in sequence.
        role: The role required for approval (e.g. "manager", "finance_admin").
        user_id: Optional specific user required. If set, overrides role matching.
        approval_required: Whether approval at this level is required.
            If False, this level is skipped.
    """

    level: int = 0
    role: str = ""
    user_id: str = ""
    approval_required: bool = True


@dataclass(frozen=True)
class ApprovalChain:
    """Defines the approval chain for a given intent type.

    An approval chain is an ordered sequence of levels. Each level
    specifies who must approve and whether approval is required.

    Attributes:
        intent_type: The intent type this chain applies to.
        levels: Ordered list of approval levels.
        description: Human-readable description of the chain.
    """

    intent_type: str = ""
    levels: tuple[ApprovalLevel, ...] = ()
    description: str = ""

    @property
    def level_count(self) -> int:
        """Number of levels in the chain."""
        return len(self.levels)

    @property
    def required_levels(self) -> tuple[ApprovalLevel, ...]:
        """Only the levels where approval is required."""
        return tuple(lv for lv in self.levels if lv.approval_required)

    @property
    def required_level_count(self) -> int:
        """Number of levels requiring approval."""
        return len(self.required_levels)

    def get_level(self, level: int) -> ApprovalLevel | None:
        """Get a level by its number. Returns None if not found."""
        for lv in self.levels:
            if lv.level == level:
                return lv
        return None
