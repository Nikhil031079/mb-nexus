"""Tests for Validation Framework."""

from __future__ import annotations

from app.core.validation.validator import (
    DictValidator,
    EmailRule,
    MaxLengthRule,
    MinLengthRule,
    OneOfRule,
    PatternRule,
    RangeRule,
    RequiredRule,
    ValidationResult,
)


class TestValidationResult:
    def test_is_valid(self) -> None:
        r = ValidationResult()
        assert r.is_valid

    def test_add_error(self) -> None:
        r = ValidationResult()
        r.add_error("name", "required")
        assert not r.is_valid
        assert len(r.errors) == 1

    def test_merge(self) -> None:
        r1 = ValidationResult()
        r1.add_error("a", "err1")
        r2 = ValidationResult()
        r2.add_error("b", "err2")
        r1.merge(r2)
        assert len(r1.errors) == 2

    def test_get_field_errors(self) -> None:
        r = ValidationResult()
        r.add_error("name", "too short")
        r.add_error("name", "required")
        r.add_error("email", "invalid")
        assert len(r.get_field_errors("name")) == 2

    def test_to_dict(self) -> None:
        r = ValidationResult()
        r.add_error("name", "required")
        r.add_error("email", "invalid")
        d = r.to_dict()
        assert "name" in d
        assert "email" in d


class TestRequiredRule:
    def test_none_fails(self) -> None:
        r = RequiredRule().validate(None, "name")
        assert not r.is_valid

    def test_empty_string_fails(self) -> None:
        r = RequiredRule().validate("", "name")
        assert not r.is_valid

    def test_whitespace_only_fails(self) -> None:
        r = RequiredRule().validate("   ", "name")
        assert not r.is_valid

    def test_valid(self) -> None:
        r = RequiredRule().validate("hello", "name")
        assert r.is_valid


class TestMinLengthRule:
    def test_too_short(self) -> None:
        r = MinLengthRule(5).validate("ab", "name")
        assert not r.is_valid

    def test_valid(self) -> None:
        r = MinLengthRule(5).validate("hello", "name")
        assert r.is_valid


class TestMaxLengthRule:
    def test_too_long(self) -> None:
        r = MaxLengthRule(3).validate("hello", "name")
        assert not r.is_valid

    def test_valid(self) -> None:
        r = MaxLengthRule(5).validate("hello", "name")
        assert r.is_valid


class TestEmailRule:
    def test_invalid(self) -> None:
        r = EmailRule().validate("not-email", "email")
        assert not r.is_valid

    def test_valid(self) -> None:
        r = EmailRule().validate("user@example.com", "email")
        assert r.is_valid

    def test_empty_is_valid(self) -> None:
        r = EmailRule().validate("", "email")
        assert r.is_valid


class TestPatternRule:
    def test_no_match(self) -> None:
        r = PatternRule(r"^\d+$", "must be digits").validate("abc", "code")
        assert not r.is_valid
        assert r.errors[0].code == "pattern"

    def test_match(self) -> None:
        r = PatternRule(r"^\d+$").validate("123", "code")
        assert r.is_valid


class TestRangeRule:
    def test_below_min(self) -> None:
        r = RangeRule(min_value=0).validate(-1, "score")
        assert not r.is_valid

    def test_above_max(self) -> None:
        r = RangeRule(max_value=100).validate(101, "score")
        assert not r.is_valid

    def test_valid(self) -> None:
        r = RangeRule(min_value=0, max_value=100).validate(50, "score")
        assert r.is_valid


class TestOneOfRule:
    def test_invalid(self) -> None:
        r = OneOfRule(("a", "b", "c")).validate("d", "choice")
        assert not r.is_valid

    def test_valid(self) -> None:
        r = OneOfRule(("a", "b", "c")).validate("b", "choice")
        assert r.is_valid


class TestDictValidator:
    def test_valid_data(self) -> None:
        v = DictValidator({
            "name": [RequiredRule(), MinLengthRule(2)],
            "email": [RequiredRule(), EmailRule()],
        })
        result = v.validate({"name": "Alice", "email": "alice@example.com"})
        assert result.is_valid

    def test_invalid_data(self) -> None:
        v = DictValidator({
            "name": [RequiredRule(), MinLengthRule(3)],
            "email": [RequiredRule(), EmailRule()],
        })
        result = v.validate({"name": "", "email": "bad"})
        assert not result.is_valid
        assert len(result.errors) >= 3

    def test_add_rule(self) -> None:
        v = DictValidator()
        v.add_rule("age", RangeRule(min_value=0, max_value=150))
        result = v.validate({"age": 200})
        assert not result.is_valid

    def test_missing_optional_field(self) -> None:
        v = DictValidator({"name": [RequiredRule()]})
        result = v.validate({})
        assert not result.is_valid
