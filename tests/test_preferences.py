"""Tests for User Preferences."""

from __future__ import annotations

import pytest

from app.core.exceptions import NotFoundError, ValidationError
from app.core.preferences.service import (
    PreferenceDefinition,
    PreferenceService,
)


class TestPreferenceService:
    def test_set_and_get(self) -> None:
        ps = PreferenceService()
        ps.set_preference("user1", "theme", "dark")
        assert ps.get_preference("user1", "theme") == "dark"

    def test_get_default(self) -> None:
        ps = PreferenceService()
        assert ps.get_preference("user1", "theme") == "light"

    def test_set_nonexistent_key(self) -> None:
        ps = PreferenceService()
        with pytest.raises(NotFoundError):
            ps.set_preference("user1", "nonexistent", "value")

    def test_set_invalid_value(self) -> None:
        ps = PreferenceService()
        with pytest.raises(ValidationError, match="not in allowed"):
            ps.set_preference("user1", "theme", "rainbow")

    def test_delete_preference(self) -> None:
        ps = PreferenceService()
        ps.set_preference("user1", "theme", "dark")
        ps.delete_preference("user1", "theme")
        assert ps.get_preference("user1", "theme") == "light"

    def test_delete_nonexistent_key(self) -> None:
        ps = PreferenceService()
        with pytest.raises(NotFoundError):
            ps.delete_preference("user1", "nonexistent")

    def test_get_all_preferences(self) -> None:
        ps = PreferenceService()
        ps.set_preference("user1", "theme", "dark")
        ps.set_preference("user1", "timezone", "US/Eastern")
        all_prefs = ps.get_all_preferences("user1")
        assert all_prefs["theme"] == "dark"
        assert all_prefs["timezone"] == "US/Eastern"
        # Defaults for unset keys
        assert all_prefs["language"] == "en"

    def test_register_definition(self) -> None:
        ps = PreferenceService()
        defn = PreferenceDefinition(
            key="custom_key",
            display_name="Custom",
            default_value="default",
        )
        ps.register_definition(defn)
        assert ps.get_preference("user1", "custom_key") == "default"

    def test_register_duplicate_definition(self) -> None:
        ps = PreferenceService()
        defn = PreferenceDefinition(key="theme")
        with pytest.raises(ValidationError):
            ps.register_definition(defn)

    def test_list_definitions(self) -> None:
        ps = PreferenceService()
        defs = ps.list_definitions()
        assert len(defs) >= 6  # at least the builtins

    def test_list_user_preferences(self) -> None:
        ps = PreferenceService()
        ps.set_preference("user1", "theme", "dark")
        prefs = ps.list_user_preferences("user1")
        assert len(prefs) == 1
        assert prefs[0].value == "dark"

    def test_get_definitions_by_category(self) -> None:
        ps = PreferenceService()
        locale_defs = ps.get_definitions_by_category("locale")
        assert len(locale_defs) >= 2

    def test_get_preference_with_metadata(self) -> None:
        ps = PreferenceService()
        ps.set_preference("user1", "theme", "dark")
        pref = ps.get_preference_with_metadata("user1", "theme")
        assert pref.value == "dark"
        assert pref.user_id == "user1"

    def test_get_preference_with_metadata_default(self) -> None:
        ps = PreferenceService()
        pref = ps.get_preference_with_metadata("user1", "theme")
        assert pref.value == "light"  # default

    def test_multiple_users(self) -> None:
        ps = PreferenceService()
        ps.set_preference("user1", "theme", "dark")
        ps.set_preference("user2", "theme", "light")
        assert ps.get_preference("user1", "theme") == "dark"
        assert ps.get_preference("user2", "theme") == "light"

    def test_email_notifications_toggle(self) -> None:
        ps = PreferenceService()
        ps.set_preference("user1", "email_notifications", "false")
        assert ps.get_preference("user1", "email_notifications") == "false"
