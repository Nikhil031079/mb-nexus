"""Authentication for MB Nexus.

Password hashing, verification, login/logout, and password policy.
Supports pluggable hashers (PBKDF2 default, Argon2 swappable).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.core.exceptions import NotFoundError, ValidationError

logger = logging.getLogger(__name__)


class PasswordHasher(ABC):
    """Abstract base for password hashers.

    PBKDF2HMACHasher is the default implementation.
    Argon2 can be added by implementing this interface.
    """

    @abstractmethod
    def hash(self, password: str) -> str:
        """Hash a password and return the encoded result."""

    @abstractmethod
    def verify(self, password: str, encoded: str) -> bool:
        """Verify a password against an encoded hash using constant-time comparison."""


class PBKDF2HMACHasher(PasswordHasher):
    """PBKDF2-HMAC-SHA256 password hasher (stdlib, no external deps).

    Format: $pbkdf2-sha256$<iterations>$<salt_hex>$<hash_hex>
    """

    def __init__(self, iterations: int = 260_000) -> None:
        self._iterations = iterations

    def hash(self, password: str) -> str:
        salt = os.urandom(16)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, self._iterations)
        return f"$pbkdf2-sha256${self._iterations}${salt.hex()}${dk.hex()}"

    def verify(self, password: str, encoded: str) -> bool:
        try:
            parts = encoded.split("$")
            _, _, iterations_str, salt_hex, hash_hex = parts
            iterations = int(iterations_str)
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(hash_hex)
            dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
            return hmac.compare_digest(dk, expected)
        except (ValueError, IndexError):
            return False


@dataclass(frozen=True)
class PasswordPolicy:
    """Password strength requirements."""

    min_length: int = 8
    max_length: int = 128
    require_uppercase: bool = True
    require_lowercase: bool = True
    require_digit: bool = True
    require_special: bool = True
    special_chars: str = "!@#$%^&*()_+-=[]{}|;':\",./<>?"

    def validate(self, password: str) -> list[str]:
        """Validate a password against the policy.

        Returns:
            List of validation error messages. Empty if valid.
        """
        errors: list[str] = []
        if len(password) < self.min_length:
            errors.append(f"Password must be at least {self.min_length} characters")
        if len(password) > self.max_length:
            errors.append(f"Password must be at most {self.max_length} characters")
        if self.require_uppercase and not re.search(r"[A-Z]", password):
            errors.append("Password must contain an uppercase letter")
        if self.require_lowercase and not re.search(r"[a-z]", password):
            errors.append("Password must contain a lowercase letter")
        if self.require_digit and not re.search(r"\d", password):
            errors.append("Password must contain a digit")
        if self.require_special and not any(c in self.special_chars for c in password):
            errors.append("Password must contain a special character")
        return errors


@dataclass(frozen=True)
class PasswordResetToken:
    """A password reset token (architecture only, not persisted)."""

    token_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    user_id: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None
    used: bool = False


@dataclass(frozen=True)
class AuthResult:
    """Result of an authentication attempt."""

    success: bool
    user_id: str = ""
    error: str = ""
    requires_password_change: bool = False


@dataclass(frozen=True)
class LoginRequest:
    """Login credentials (in-memory only, never persisted)."""

    email: str
    password: str


class AuthenticationService:
    """Manages authentication: password hashing, login, logout.

    Stores users in-memory. Database persistence is NOT implemented
    in this sprint.

    Example usage::

        auth = AuthenticationService()
        auth.register_user("u1", "user@example.com", "SecurePass1!")
        result = auth.login(LoginRequest(email="user@example.com", password="SecurePass1!"))
        assert result.success
    """

    def __init__(
        self,
        hasher: PasswordHasher | None = None,
        policy: PasswordPolicy | None = None,
    ) -> None:
        self._hasher = hasher or PBKDF2HMACHasher()
        self._policy = policy or PasswordPolicy()
        self._users: dict[str, dict[str, str]] = {}  # user_id -> {email, password_hash}
        self._email_index: dict[str, str] = {}  # email -> user_id
        self._failed_attempts: dict[str, list[datetime]] = {}  # user_id -> [timestamps]
        self._locked_until: dict[str, datetime] = {}  # user_id -> unlock time
        self._max_attempts = 5
        self._lockout_minutes = 15

    def register_user(self, user_id: str, email: str, password: str) -> None:
        """Register a new user with email/password credentials.

        Args:
            user_id: Unique user identifier.
            email: User email address.
            password: Plaintext password (hashed immediately).

        Raises:
            ValidationError: If email is already registered or password is invalid.
        """
        if email in self._email_index:
            raise ValidationError(f"Email '{email}' is already registered")
        errors = self._policy.validate(password)
        if errors:
            raise ValidationError(f"Password policy violated: {'; '.join(errors)}")
        self._users[user_id] = {
            "email": email,
            "password_hash": self._hasher.hash(password),
        }
        self._email_index[email] = user_id
        logger.info("Registered user credentials for %s", user_id)

    def login(self, request: LoginRequest) -> AuthResult:
        """Authenticate a user by email and password.

        Uses constant-time comparison for password verification.
        Implements account lockout after failed attempts.

        Args:
            request: Login credentials.

        Returns:
            AuthResult with success status and user_id or error message.
        """
        user_id = self._email_index.get(request.email)
        if user_id is None:
            return AuthResult(success=False, error="Invalid credentials")

        if self._is_locked(user_id):
            return AuthResult(success=False, error="Account is locked")

        stored = self._users[user_id]
        if not self._hasher.verify(request.password, stored["password_hash"]):
            self._record_failed_attempt(user_id)
            return AuthResult(success=False, error="Invalid credentials")

        self._clear_failed_attempts(user_id)
        logger.info("User %s logged in", user_id)
        return AuthResult(success=True, user_id=user_id)

    def logout(self, user_id: str) -> None:
        """Record a logout event.

        Args:
            user_id: The user logging out.
        """
        logger.info("User %s logged out", user_id)

    def change_password(
        self, user_id: str, old_password: str, new_password: str
    ) -> None:
        """Change a user's password.

        Args:
            user_id: The user changing their password.
            old_password: Current password for verification.
            new_password: New password to set.

        Raises:
            NotFoundError: If user does not exist.
            ValidationError: If old password is wrong or new password violates policy.
        """
        if user_id not in self._users:
            raise NotFoundError(f"User '{user_id}' not found")
        stored = self._users[user_id]
        if not self._hasher.verify(old_password, stored["password_hash"]):
            raise ValidationError("Current password is incorrect")
        errors = self._policy.validate(new_password)
        if errors:
            raise ValidationError(f"Password policy violated: {'; '.join(errors)}")
        stored["password_hash"] = self._hasher.hash(new_password)
        logger.info("Password changed for user %s", user_id)

    def request_password_reset(self, email: str) -> PasswordResetToken:
        """Generate a password reset token (architecture only).

        In production this would send an email with the token.
        The token is returned for testing purposes.

        Args:
            email: The email address to reset.

        Returns:
            PasswordResetToken with expiration.
        """
        user_id = self._email_index.get(email)
        if user_id is None:
            return PasswordResetToken()
        from datetime import timedelta
        token = PasswordResetToken(
            user_id=user_id,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        logger.info("Password reset requested for user %s", user_id)
        return token

    def get_user_id_by_email(self, email: str) -> str | None:
        """Look up a user_id by email."""
        return self._email_index.get(email)

    def get_policy(self) -> PasswordPolicy:
        """Get the current password policy."""
        return self._policy

    def _is_locked(self, user_id: str) -> bool:
        if user_id not in self._locked_until:
            return False
        if datetime.now(UTC) > self._locked_until[user_id]:
            del self._locked_until[user_id]
            self._failed_attempts.pop(user_id, None)
            return False
        return True

    def _record_failed_attempt(self, user_id: str) -> None:
        if user_id not in self._failed_attempts:
            self._failed_attempts[user_id] = []
        self._failed_attempts[user_id].append(datetime.now(UTC))
        # Prune old attempts (outside lockout window)
        now = datetime.now(UTC)
        cutoff = now - timedelta(minutes=self._lockout_minutes)
        self._failed_attempts[user_id] = [
            t for t in self._failed_attempts[user_id] if t > cutoff
        ]
        if len(self._failed_attempts[user_id]) >= self._max_attempts:
            self._locked_until[user_id] = now + timedelta(minutes=self._lockout_minutes)
            logger.warning("User %s locked out after %d failed attempts", user_id, self._max_attempts)

    def _clear_failed_attempts(self, user_id: str) -> None:
        self._failed_attempts.pop(user_id, None)
        self._locked_until.pop(user_id, None)
