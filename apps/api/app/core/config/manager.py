"""Configuration manager for MB Nexus.

Loads configuration from environment variables and .env files.
Provides typed access to configuration values.
Validates required configuration on startup.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.exceptions import ConfigurationError


@dataclass(frozen=True)
class EnvironmentConfig:
    """Immutable environment configuration."""

    environment: str = "development"
    debug: bool = False
    log_level: str = "info"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    app_name: str = "mb-nexus"

    @property
    def is_development(self) -> bool:
        return self.environment == "development"

    @property
    def is_testing(self) -> bool:
        return self.environment == "testing"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


class ConfigManager:
    """Manages application configuration from environment and .env files.

    The ConfigManager loads configuration in the following priority order:
    1. Explicit overrides passed to the constructor
    2. Environment variables
    3. Defaults

    Example usage::

        config = ConfigManager()
        config.load()
        env = config.get_environment()
        print(env.api_port)  # 8000
    """

    REQUIRED_KEYS: set[str] = set()

    def __init__(self, env_file: str | Path | None = None) -> None:
        self._env_file = env_file
        self._overrides: dict[str, Any] = {}
        self._loaded = False
        self._env_cache: dict[str, str] = {}

    def load(self) -> None:
        """Load configuration from .env file and environment variables."""
        if self._env_file:
            self._load_env_file(Path(self._env_file))
        self._env_cache = dict(os.environ)
        self._loaded = True
        self._validate_required()

    def get(self, key: str, default: Any = None) -> Any:
        """Get a configuration value.

        Args:
            key: The configuration key (uppercase).
            default: Value to return if key is not set.

        Returns:
            The configuration value, or default if not set.
        """
        if key in self._overrides:
            return self._overrides[key]
        return self._env_cache.get(key, os.environ.get(key, default))

    def set(self, key: str, value: Any) -> None:
        """Set a configuration override.

        Args:
            key: The configuration key (uppercase).
            value: The value to set.
        """
        self._overrides[key] = value

    def get_environment(self) -> EnvironmentConfig:
        """Get the typed environment configuration.

        Returns:
            An immutable EnvironmentConfig instance.
        """
        return EnvironmentConfig(
            environment=self.get("ENVIRONMENT", "development"),
            debug=self.get("DEBUG", "false").lower() in ("true", "1", "yes"),
            log_level=self.get("LOG_LEVEL", "info"),
            api_host=self.get("API_HOST", "0.0.0.0"),
            api_port=int(self.get("API_PORT", "8000")),
            app_name=self.get("APP_NAME", "mb-nexus"),
        )

    def get_int(self, key: str, default: int = 0) -> int:
        """Get a configuration value as integer."""
        value = self.get(key, default)
        return int(value)

    def get_bool(self, key: str, default: bool = False) -> bool:
        """Get a configuration value as boolean."""
        value = self.get(key, default)
        if isinstance(value, bool):
            return value
        return str(value).lower() in ("true", "1", "yes")

    def get_list(self, key: str, separator: str = ",", default: list[str] | None = None) -> list[str]:
        """Get a configuration value as a list of strings."""
        value = self.get(key)
        if value is None:
            return default or []
        if isinstance(value, list):
            return value
        return [item.strip() for item in str(value).split(separator) if item.strip()]

    def is_loaded(self) -> bool:
        """Check if configuration has been loaded."""
        return self._loaded

    def _validate_required(self) -> None:
        """Validate that all required configuration keys are present."""
        missing = self.REQUIRED_KEYS - set(self._env_cache.keys()) - set(self._overrides.keys())
        if missing:
            raise ConfigurationError(
                f"Missing required configuration: {', '.join(sorted(missing))}"
            )

    def _load_env_file(self, path: Path) -> None:
        """Load environment variables from a .env file."""
        if not path.exists():
            return

        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip()
                if (value.startswith('"') and value.endswith('"')) or (
                    value.startswith("'") and value.endswith("'")
                ):
                    value = value[1:-1]
                os.environ.setdefault(key, value)



