"""Tests for Feature Flag Manager."""

from __future__ import annotations

import pytest

from app.core.exceptions import FeatureFlagError
from app.core.feature_flags.manager import FeatureFlag, FeatureFlagManager


class TestFeatureFlagManager:
    def test_register(self) -> None:
        mgr = FeatureFlagManager()
        flag = FeatureFlag(name="dark_mode", enabled=True)
        mgr.register(flag)
        assert len(mgr.list_flags()) == 1

    def test_register_duplicate_raises(self) -> None:
        mgr = FeatureFlagManager()
        mgr.register(FeatureFlag(name="dark_mode"))
        with pytest.raises(FeatureFlagError):
            mgr.register(FeatureFlag(name="dark_mode"))

    def test_unregister(self) -> None:
        mgr = FeatureFlagManager()
        mgr.register(FeatureFlag(name="dark_mode"))
        mgr.unregister("dark_mode")
        assert len(mgr.list_flags()) == 0

    def test_unregister_nonexistent_raises(self) -> None:
        mgr = FeatureFlagManager()
        with pytest.raises(FeatureFlagError):
            mgr.unregister("nonexistent")

    def test_enable(self) -> None:
        mgr = FeatureFlagManager()
        mgr.register(FeatureFlag(name="dark_mode", enabled=False))
        mgr.enable("dark_mode")
        assert mgr.is_enabled("dark_mode") is True

    def test_disable(self) -> None:
        mgr = FeatureFlagManager()
        mgr.register(FeatureFlag(name="dark_mode", enabled=True))
        mgr.disable("dark_mode")
        assert mgr.is_enabled("dark_mode") is False

    def test_enable_nonexistent_raises(self) -> None:
        mgr = FeatureFlagManager()
        with pytest.raises(FeatureFlagError):
            mgr.enable("nonexistent")

    def test_disable_nonexistent_raises(self) -> None:
        mgr = FeatureFlagManager()
        with pytest.raises(FeatureFlagError):
            mgr.disable("nonexistent")

    def test_is_enabled_default(self) -> None:
        mgr = FeatureFlagManager()
        mgr.register(FeatureFlag(name="flag1", enabled=True))
        assert mgr.is_enabled("flag1") is True
        mgr.register(FeatureFlag(name="flag2", enabled=False))
        assert mgr.is_enabled("flag2") is False

    def test_is_enabled_nonexistent_raises(self) -> None:
        mgr = FeatureFlagManager()
        with pytest.raises(FeatureFlagError):
            mgr.is_enabled("nonexistent")

    def test_get_value_enabled(self) -> None:
        mgr = FeatureFlagManager()
        mgr.register(FeatureFlag(name="limit", enabled=True, default_value=100))
        assert mgr.get_value("limit") == 100

    def test_get_value_disabled(self) -> None:
        mgr = FeatureFlagManager()
        mgr.register(FeatureFlag(name="limit", enabled=False, default_value=100))
        assert mgr.get_value("limit") == 100

    def test_get_value_disabled_with_default(self) -> None:
        mgr = FeatureFlagManager()
        mgr.register(FeatureFlag(name="limit", enabled=False, default_value=100))
        assert mgr.get_value("limit", default=50) == 50

    def test_get_value_nonexistent_raises(self) -> None:
        mgr = FeatureFlagManager()
        with pytest.raises(FeatureFlagError):
            mgr.get_value("nonexistent")

    def test_get_flag(self) -> None:
        mgr = FeatureFlagManager()
        flag = FeatureFlag(name="test_flag", display_name="Test Flag")
        mgr.register(flag)
        assert mgr.get_flag("test_flag") is flag

    def test_get_flag_nonexistent_raises(self) -> None:
        mgr = FeatureFlagManager()
        with pytest.raises(FeatureFlagError):
            mgr.get_flag("nonexistent")

    def test_get_status(self) -> None:
        mgr = FeatureFlagManager()
        mgr.register(FeatureFlag(name="a", enabled=True))
        mgr.register(FeatureFlag(name="b", enabled=False))
        status = mgr.get_status()
        assert status == {"a": True, "b": False}

    def test_env_override(self, monkeypatch: object) -> None:
        mgr = FeatureFlagManager()
        mgr.register(
            FeatureFlag(name="feature_x", enabled=False, env_override="FEATURE_X")
        )
        # Without env var, disabled
        assert mgr.is_enabled("feature_x") is False
        # Set env var
        import os
        assert isinstance(monkeypatch, object)
        monkeypatch_setattr = monkeypatch.setattr
        monkeypatch_setattr(os, "environ", {**os.environ, "FEATURE_X": "true"})
        assert mgr.is_enabled("feature_x") is True
