from __future__ import annotations

import os

from app.core.config.manager import ConfigManager, EnvironmentConfig


class TestEnvironmentConfig:
    def test_default_values(self) -> None:
        config = EnvironmentConfig()
        assert config.environment == "development"
        assert config.debug is False
        assert config.log_level == "info"
        assert config.api_host == "0.0.0.0"
        assert config.api_port == 8000
        assert config.app_name == "mb-nexus"

    def test_is_development(self) -> None:
        config = EnvironmentConfig(environment="development")
        assert config.is_development is True
        assert config.is_testing is False
        assert config.is_production is False

    def test_is_testing(self) -> None:
        config = EnvironmentConfig(environment="testing")
        assert config.is_testing is True

    def test_is_production(self) -> None:
        config = EnvironmentConfig(environment="production")
        assert config.is_production is True

    def test_frozen(self) -> None:
        config = EnvironmentConfig()
        try:
            config.environment = "production"  # type: ignore[misc]
            raise AssertionError("Should have raised")
        except AttributeError:
            pass


class TestConfigManager:
    def test_load_from_env(self, monkeypatch: object) -> None:
        monkeypatchsetattr = monkeypatch.setattr
        monkeypatchsetattr(os, "environ", {**os.environ, "ENVIRONMENT": "testing"})
        config = ConfigManager()
        config.load()
        assert config.get("ENVIRONMENT") == "testing"

    def test_get_default(self) -> None:
        config = ConfigManager()
        config.load()
        assert config.get("NONEXISTENT_KEY", "fallback") == "fallback"

    def test_set_override(self) -> None:
        config = ConfigManager()
        config.load()
        config.set("CUSTOM_KEY", "custom_value")
        assert config.get("CUSTOM_KEY") == "custom_value"

    def test_override_takes_precedence(self, monkeypatch: object) -> None:
        monkeypatchsetattr = monkeypatch.setattr
        monkeypatchsetattr(os, "environ", {**os.environ, "MY_KEY": "env_value"})
        config = ConfigManager()
        config.load()
        config.set("MY_KEY", "override_value")
        assert config.get("MY_KEY") == "override_value"

    def test_get_int(self) -> None:
        config = ConfigManager()
        config.load()
        config.set("PORT", "8080")
        assert config.get_int("PORT") == 8080

    def test_get_int_default(self) -> None:
        config = ConfigManager()
        config.load()
        assert config.get_int("NONEXISTENT", 42) == 42

    def test_get_bool_true(self) -> None:
        config = ConfigManager()
        config.load()
        config.set("FLAG", "true")
        assert config.get_bool("FLAG") is True

    def test_get_bool_false(self) -> None:
        config = ConfigManager()
        config.load()
        config.set("FLAG", "false")
        assert config.get_bool("FLAG") is False

    def test_get_list(self) -> None:
        config = ConfigManager()
        config.load()
        config.set("ITEMS", "a,b,c")
        assert config.get_list("ITEMS") == ["a", "b", "c"]

    def test_get_list_empty(self) -> None:
        config = ConfigManager()
        config.load()
        assert config.get_list("NONEXISTENT") == []

    def test_get_environment(self) -> None:
        config = ConfigManager()
        config.load()
        env = config.get_environment()
        assert isinstance(env, EnvironmentConfig)

    def test_is_loaded(self) -> None:
        config = ConfigManager()
        assert config.is_loaded() is False
        config.load()
        assert config.is_loaded() is True

    def test_load_env_file(self, tmp_path: object) -> None:
        import pathlib
        p = pathlib.Path(str(tmp_path)) / ".env"
        p.write_text("TEST_KEY=test_value\n# comment\nEMPTY=\n")
        config = ConfigManager(env_file=str(p))
        config.load()
        assert config.get("TEST_KEY") == "test_value"

    def test_load_nonexistent_env_file(self) -> None:
        config = ConfigManager(env_file="/nonexistent/.env")
        config.load()
        assert config.is_loaded() is True
