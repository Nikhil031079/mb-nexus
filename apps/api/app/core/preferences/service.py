"""User Preferences for MB Nexus.

Key/value preference store per user with typed getters.
Extensible — modules can register custom preference keys.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.core.exceptions import NotFoundError, ValidationError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PreferenceDefinition:
    """Schema for a registered preference key."""

    key: str
    display_name: str = ""
    description: str = ""
    default_value: str = ""
    allowed_values: tuple[str, ...] = ()  # empty = any string allowed
    category: str = "general"


@dataclass
class UserPreference:
    """A stored preference value for a user."""

    user_id: str
    key: str
    value: str
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class PreferenceService:
    """Manages user preferences.

    Provides a key/value store with schema validation.
    Built-in keys: theme, language, timezone, date_format, notification Preferences
    are registered at construction time.

    Example usage::

        prefs = PreferenceService()
        prefs.set_preference("user1", "theme", "dark")
        assert prefs.get_preference("user1", "theme") == "dark"
    """

    def __init__(self) -> None:
        self._definitions: dict[str, PreferenceDefinition] = {}
        self._values: dict[str, UserPreference] = {}  # "user_id:key" -> UserPreference
        self._register_builtins()

    def _register_builtins(self) -> None:
        """Register built-in preference keys."""
        builtins = [
            PreferenceDefinition(
                key="theme", display_name="Theme", description="UI theme",
                default_value="light", allowed_values=("light", "dark", "system"),
                category="appearance",
            ),
            PreferenceDefinition(
                key="language", display_name="Language", description="Display language",
                default_value="en", category="locale",
            ),
            PreferenceDefinition(
                key="timezone", display_name="Timezone", description="User timezone",
                default_value="UTC", category="locale",
            ),
            PreferenceDefinition(
                key="date_format", display_name="Date Format", description="Date display format",
                default_value="YYYY-MM-DD", category="locale",
            ),
            PreferenceDefinition(
                key="email_notifications", display_name="Email Notifications",
                description="Receive email notifications", default_value="true",
                allowed_values=("true", "false"), category="notifications",
            ),
            PreferenceDefinition(
                key="push_notifications", display_name="Push Notifications",
                description="Receive push notifications", default_value="true",
                allowed_values=("true", "false"), category="notifications",
            ),
        ]
        for defn in builtins:
            self._definitions[defn.key] = defn

    def register_definition(self, definition: PreferenceDefinition) -> None:
        """Register a new preference key definition.

        Raises:
            ValidationError: If the key is already registered.
        """
        if definition.key in self._definitions:
            raise ValidationError(f"Preference key '{definition.key}' is already registered")
        self._definitions[definition.key] = definition
        logger.debug("Registered preference definition: %s", definition.key)

    def set_preference(self, user_id: str, key: str, value: str) -> UserPreference:
        """Set a preference value for a user.

        Args:
            user_id: The user ID.
            key: The preference key.
            value: The value to set.

        Raises:
            NotFoundError: If the preference key is not registered.
            ValidationError: If the value is not in the allowed values.
        """
        if key not in self._definitions:
            raise NotFoundError(f"Preference key '{key}' not registered")
        defn = self._definitions[key]
        if defn.allowed_values and value not in defn.allowed_values:
            raise ValidationError(
                f"Value '{value}' not in allowed values: {', '.join(defn.allowed_values)}"
            )
        pref_key = f"{user_id}:{key}"
        pref = UserPreference(user_id=user_id, key=key, value=value)
        self._values[pref_key] = pref
        logger.debug("Set preference %s=%s for user %s", key, value, user_id)
        return pref

    def get_preference(self, user_id: str, key: str) -> str:
        """Get a preference value for a user.

        Returns the stored value, or the default if not set.

        Raises:
            NotFoundError: If the preference key is not registered.
        """
        if key not in self._definitions:
            raise NotFoundError(f"Preference key '{key}' not registered")
        pref_key = f"{user_id}:{key}"
        if pref_key in self._values:
            return self._values[pref_key].value
        return self._definitions[key].default_value

    def get_preference_with_metadata(self, user_id: str, key: str) -> UserPreference:
        """Get a preference with full metadata.

        Raises:
            NotFoundError: If the preference key is not registered.
        """
        if key not in self._definitions:
            raise NotFoundError(f"Preference key '{key}' not registered")
        pref_key = f"{user_id}:{key}"
        if pref_key in self._values:
            return self._values[pref_key]
        defn = self._definitions[key]
        return UserPreference(
            user_id=user_id,
            key=key,
            value=defn.default_value,
        )

    def get_all_preferences(self, user_id: str) -> dict[str, str]:
        """Get all preferences for a user (with defaults)."""
        result: dict[str, str] = {}
        for key, defn in self._definitions.items():
            pref_key = f"{user_id}:{key}"
            if pref_key in self._values:
                result[key] = self._values[pref_key].value
            else:
                result[key] = defn.default_value
        return result

    def delete_preference(self, user_id: str, key: str) -> None:
        """Delete a user's preference (reverts to default).

        Raises:
            NotFoundError: If the preference key is not registered.
        """
        if key not in self._definitions:
            raise NotFoundError(f"Preference key '{key}' not registered")
        pref_key = f"{user_id}:{key}"
        self._values.pop(pref_key, None)
        logger.debug("Deleted preference %s for user %s", key, user_id)

    def list_definitions(self) -> list[PreferenceDefinition]:
        """List all registered preference definitions."""
        return list(self._definitions.values())

    def list_user_preferences(self, user_id: str) -> list[UserPreference]:
        """List all stored preferences for a user."""
        return [
            pref for pref in self._values.values()
            if pref.user_id == user_id
        ]

    def get_definitions_by_category(self, category: str) -> list[PreferenceDefinition]:
        """Get preference definitions by category."""
        return [d for d in self._definitions.values() if d.category == category]
