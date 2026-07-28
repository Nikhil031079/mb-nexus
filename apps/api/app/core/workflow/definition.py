"""Workflow definition for MB Nexus.

Defines reusable workflow templates composed of steps.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.workflow.step import WorkflowStep


@dataclass(frozen=True)
class WorkflowDefinition:
    """A reusable workflow template.

    Contains an ordered list of steps. Each step has a unique ID,
    a type, configuration, and a pointer to the next step.

    Attributes:
        id: Unique workflow definition identifier.
        name: Human-readable workflow name.
        version: Schema version (for evolution).
        description: What this workflow does.
        steps: Ordered tuple of WorkflowStep objects.
        metadata: Arbitrary key-value metadata.
    """

    id: str = ""
    name: str = ""
    version: int = 1
    description: str = ""
    steps: tuple[WorkflowStep, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def step_count(self) -> int:
        """Number of steps in the workflow."""
        return len(self.steps)

    def get_step(self, step_id: str) -> WorkflowStep | None:
        """Get a step by its ID."""
        for step in self.steps:
            if step.id == step_id:
                return step
        return None

    @property
    def first_step(self) -> WorkflowStep | None:
        """Return the first step (lowest index)."""
        return self.steps[0] if self.steps else None
