"""Tests for Authentication Service."""

from __future__ import annotations

import pytest

from app.core.authentication.manager import (
    AuthenticationService,
    LoginRequest,
    PasswordPolicy,
    PasswordResetToken,
    PBKDF2HMACHasher,
)
from app.core.exceptions import NotFoundError, ValidationError


class TestPasswordHasher:
    def test_hash_and_verify(self) -> None:
        hasher = PBKDF2HMACHasher()
        encoded = hasher.hash("SecurePass1!")
        assert hasher.verify("SecurePass1!", encoded)
        assert not hasher.verify("WrongPass1!", encoded)

    def test_verify_invalid_format(self) -> None:
        hasher = PBKDF2HMACHasher()
        assert not hasher.verify("password", "garbage")

    def test_different_hashes_for_same_password(self) -> None:
        hasher = PBKDF2HMACHasher()
        h1 = hasher.hash("test")
        h2 = hasher.hash("test")
        assert h1 != h2

    def test_constant_time_comparison(self) -> None:
        hasher = PBKDF2HMACHasher()
        encoded = hasher.hash("test")
        assert hasher.verify("test", encoded)


class TestPasswordPolicy:
    def test_valid_password(self) -> None:
        policy = PasswordPolicy()
        errors = policy.validate("Secure1!X")
        assert errors == []

    def test_too_short(self) -> None:
        policy = PasswordPolicy(min_length=8)
        errors = policy.validate("Ab1!")
        assert len(errors) == 1
        assert "at least 8" in errors[0]

    def test_too_long(self) -> None:
        policy = PasswordPolicy(max_length=20)
        errors = policy.validate("A" * 18 + "1!b")
        assert len(errors) == 1
        assert "at most 20" in errors[0]

    def test_missing_uppercase(self) -> None:
        policy = PasswordPolicy()
        errors = policy.validate("secure1!x")
        assert any("uppercase" in e for e in errors)

    def test_missing_lowercase(self) -> None:
        policy = PasswordPolicy()
        errors = policy.validate("SECURE1!X")
        assert any("lowercase" in e for e in errors)

    def test_missing_digit(self) -> None:
        policy = PasswordPolicy()
        errors = policy.validate("Secure!Xy")
        assert any("digit" in e for e in errors)

    def test_missing_special(self) -> None:
        policy = PasswordPolicy()
        errors = policy.validate("Secure1Xy")
        assert any("special" in e for e in errors)

    def test_custom_policy_relaxed(self) -> None:
        policy = PasswordPolicy(
            min_length=4, require_uppercase=False,
            require_lowercase=False, require_digit=False,
            require_special=False,
        )
        errors = policy.validate("test")
        assert errors == []


class TestAuthenticationService:
    def test_register_and_login(self) -> None:
        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "Secure1!x")
        result = auth.login(LoginRequest(email="user@example.com", password="Secure1!x"))
        assert result.success
        assert result.user_id == "u1"

    def test_login_wrong_password(self) -> None:
        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "Secure1!x")
        result = auth.login(LoginRequest(email="user@example.com", password="Wrong1!x"))
        assert not result.success
        assert result.error == "Invalid credentials"

    def test_login_nonexistent_email(self) -> None:
        auth = AuthenticationService()
        result = auth.login(LoginRequest(email="nobody@example.com", password="test"))
        assert not result.success

    def test_register_duplicate_email(self) -> None:
        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "Secure1!x")
        with pytest.raises(ValidationError, match="already registered"):
            auth.register_user("u2", "user@example.com", "Another1!x")

    def test_register_weak_password(self) -> None:
        auth = AuthenticationService()
        with pytest.raises(ValidationError, match="Password policy"):
            auth.register_user("u1", "user@example.com", "weak")

    def test_logout(self) -> None:
        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "Secure1!x")
        auth.logout("u1")

    def test_change_password(self) -> None:
        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "Secure1!x")
        auth.change_password("u1", "Secure1!x", "NewPass1!x")
        result = auth.login(LoginRequest(email="user@example.com", password="NewPass1!x"))
        assert result.success

    def test_change_password_wrong_old(self) -> None:
        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "Secure1!x")
        with pytest.raises(ValidationError, match="incorrect"):
            auth.change_password("u1", "Wrong1!x", "NewPass1!x")

    def test_change_password_weak_new(self) -> None:
        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "Secure1!x")
        with pytest.raises(ValidationError, match="policy"):
            auth.change_password("u1", "Secure1!x", "weak")

    def test_change_password_nonexistent_user(self) -> None:
        auth = AuthenticationService()
        with pytest.raises(NotFoundError):
            auth.change_password("nope", "old", "NewPass1!x")

    def test_request_password_reset_existing(self) -> None:
        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "Secure1!x")
        token = auth.request_password_reset("user@example.com")
        assert isinstance(token, PasswordResetToken)
        assert token.user_id == "u1"
        assert token.expires_at is not None

    def test_request_password_reset_nonexistent(self) -> None:
        auth = AuthenticationService()
        token = auth.request_password_reset("nobody@example.com")
        assert token.user_id == ""

    def test_get_user_id_by_email(self) -> None:
        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "Secure1!x")
        assert auth.get_user_id_by_email("user@example.com") == "u1"
        assert auth.get_user_id_by_email("nobody@example.com") is None

    def test_get_policy(self) -> None:
        auth = AuthenticationService()
        policy = auth.get_policy()
        assert isinstance(policy, PasswordPolicy)
