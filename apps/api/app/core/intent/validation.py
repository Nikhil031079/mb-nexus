"""Intent validation models for MB Nexus.

Immutable models representing the outcome of Intent validation.
No business logic — only data structure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class IssueSeverity(Enum):
    """Severity level of a validation issue."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True)
class ValidationIssue:
    """A single validation issue found during Intent validation.

    Attributes:
        code: Machine-readable issue code (e.g. "MISSING_FIELD").
        message: Human-readable description of the issue.
        field: The Intent field that caused the issue, if applicable.
        severity: How severe the issue is.
    """

    code: str = ""
    message: str = ""
    field: str = ""
    severity: IssueSeverity = IssueSeverity.ERROR


@dataclass(frozen=True)
class ValidationResult:
    """Result of validating an Intent.

    Attributes:
        is_valid: Whether the Intent passed all validation checks.
        issues: List of issues found during validation.
        intent_id: The Intent that was validated.
        validator_name: Name of the validator that produced this result.
    """

    intent_id: str = ""
    is_valid: bool = True
    issues: tuple[ValidationIssue, ...] = ()
    validator_name: str = ""

    @classmethod
    def success(cls, intent_id: str = "", validator_name: str = "") -> ValidationResult:
        """Create a successful validation result."""
        return cls(
            intent_id=intent_id,
            is_valid=True,
            issues=(),
            validator_name=validator_name,
        )

    @classmethod
    def failure(
        cls,
        issues: list[ValidationIssue] | None = None,
        intent_id: str = "",
        validator_name: str = "",
    ) -> ValidationResult:
        """Create a failed validation result."""
        return cls(
            intent_id=intent_id,
            is_valid=False,
            issues=tuple(issues or []),
            validator_name=validator_name,
        )

    @property
    def error_count(self) -> int:
        """Count of ERROR-level issues."""
        return sum(1 for i in self.issues if i.severity == IssueSeverity.ERROR)

    @property
    def warning_count(self) -> int:
        """Count of WARNING-level issues."""
        return sum(1 for i in self.issues if i.severity == IssueSeverity.WARNING)

    @property
    def has_errors(self) -> bool:
        """Whether any ERROR-level issues exist."""
        return self.error_count > 0

    def merge(self, other: ValidationResult) -> ValidationResult:
        """Merge another result into this one."""
        combined_issues = list(self.issues) + list(other.issues)
        return ValidationResult(
            intent_id=self.intent_id or other.intent_id,
            is_valid=self.is_valid and other.is_valid,
            issues=tuple(combined_issues),
            validator_name=self.validator_name,
        )
