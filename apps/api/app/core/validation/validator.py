"""Validation Framework for MB Nexus.

Reusable validators, validation rules, and result aggregation.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ValidationError:
    """A single validation error."""

    field: str = ""
    message: str = ""
    code: str = ""


@dataclass
class ValidationResult:
    """Aggregated validation result with error collection."""

    errors: list[ValidationError] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0

    def add_error(self, field: str, message: str, code: str = "") -> None:
        """Add an error to the result."""
        self.errors.append(ValidationError(field=field, message=message, code=code))

    def merge(self, other: ValidationResult) -> None:
        """Merge another result's errors into this one."""
        self.errors.extend(other.errors)

    def get_field_errors(self, field_name: str) -> list[ValidationError]:
        """Get errors for a specific field."""
        return [e for e in self.errors if e.field == field_name]

    def to_dict(self) -> dict[str, list[str]]:
        """Convert to a field -> messages dictionary."""
        result: dict[str, list[str]] = {}
        for error in self.errors:
            if error.field not in result:
                result[error.field] = []
            result[error.field].append(error.message)
        return result


class ValidationRule(ABC):
    """Abstract validation rule."""

    @abstractmethod
    def validate(self, value: object, field_name: str) -> ValidationResult:
        """Validate a value and return the result."""


class RequiredRule(ValidationRule):
    """Validates that a value is not None or empty."""

    def validate(self, value: object, field_name: str) -> ValidationResult:
        result = ValidationResult()
        if value is None or (isinstance(value, str) and not value.strip()):
            result.add_error(field_name, f"{field_name} is required", "required")
        return result


class MinLengthRule(ValidationRule):
    """Validates minimum string length."""

    def __init__(self, min_length: int) -> None:
        self._min = min_length

    def validate(self, value: object, field_name: str) -> ValidationResult:
        result = ValidationResult()
        if isinstance(value, str) and len(value) < self._min:
            result.add_error(
                field_name,
                f"{field_name} must be at least {self._min} characters",
                "min_length",
            )
        return result


class MaxLengthRule(ValidationRule):
    """Validates maximum string length."""

    def __init__(self, max_length: int) -> None:
        self._max = max_length

    def validate(self, value: object, field_name: str) -> ValidationResult:
        result = ValidationResult()
        if isinstance(value, str) and len(value) > self._max:
            result.add_error(
                field_name,
                f"{field_name} must be at most {self._max} characters",
                "max_length",
            )
        return result


class EmailRule(ValidationRule):
    """Validates email format."""

    _PATTERN = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")

    def validate(self, value: object, field_name: str) -> ValidationResult:
        result = ValidationResult()
        if isinstance(value, str) and value and not self._PATTERN.match(value):
            result.add_error(field_name, f"{field_name} must be a valid email", "email")
        return result


class PatternRule(ValidationRule):
    """Validates against a regex pattern."""

    def __init__(self, pattern: str, message: str = "") -> None:
        self._pattern = re.compile(pattern)
        self._message = message

    def validate(self, value: object, field_name: str) -> ValidationResult:
        result = ValidationResult()
        if isinstance(value, str) and value and not self._pattern.match(value):
            msg = self._message or f"{field_name} does not match the required pattern"
            result.add_error(field_name, msg, "pattern")
        return result


class RangeRule(ValidationRule):
    """Validates numeric range (min/max)."""

    def __init__(self, min_value: float | None = None, max_value: float | None = None) -> None:
        self._min = min_value
        self._max = max_value

    def validate(self, value: object, field_name: str) -> ValidationResult:
        result = ValidationResult()
        if not isinstance(value, (int, float)):
            return result
        if self._min is not None and value < self._min:
            result.add_error(
                field_name,
                f"{field_name} must be at least {self._min}",
                "min_value",
            )
        if self._max is not None and value > self._max:
            result.add_error(
                field_name,
                f"{field_name} must be at most {self._max}",
                "max_value",
            )
        return result


class OneOfRule(ValidationRule):
    """Validates that a value is one of the allowed values."""

    def __init__(self, allowed: tuple[str, ...]) -> None:
        self._allowed = allowed

    def validate(self, value: object, field_name: str) -> ValidationResult:
        result = ValidationResult()
        if isinstance(value, str) and value not in self._allowed:
            result.add_error(
                field_name,
                f"{field_name} must be one of: {', '.join(self._allowed)}",
                "one_of",
            )
        return result


class Validator(ABC):
    """Abstract validator for complex objects."""

    @abstractmethod
    def validate(self, data: dict[str, object]) -> ValidationResult:
        """Validate a data dictionary and return aggregated results."""


class DictValidator(Validator):
    """Validates a dictionary against a set of rules per field.

    Example usage::

        validator = DictValidator({
            "name": [RequiredRule(), MinLengthRule(2)],
            "email": [RequiredRule(), EmailRule()],
        })
        result = validator.validate({"name": "", "email": "bad"})
        assert not result.is_valid
    """

    def __init__(self, rules: dict[str, list[ValidationRule]] | None = None) -> None:
        self._rules: dict[str, list[ValidationRule]] = rules or {}

    def add_rule(self, field_name: str, rule: ValidationRule) -> None:
        """Add a rule for a field."""
        if field_name not in self._rules:
            self._rules[field_name] = []
        self._rules[field_name].append(rule)

    def validate(self, data: dict[str, object]) -> ValidationResult:
        result = ValidationResult()
        for field_name, rules in self._rules.items():
            value = data.get(field_name)
            for rule in rules:
                rule_result = rule.validate(value, field_name)
                result.merge(rule_result)
        return result
