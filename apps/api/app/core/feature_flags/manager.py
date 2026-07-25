"""Feature Flag Manager for MB Nexus.

Provides runtime feature flag management with environment overrides,
typed values, and enable/disable control.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.core.exceptions import FeatureFlagError

logger = logging.getLogger(__name__)


@dataclass
class FeatureFlag:
    """A feature flag definition."""

    name: str
    display_name: str = ""
    description: str = ""
    enabled: bool = False
    default_value: str | int | float | bool = False
    env_override: str | None = None
    tags: tuple[str, ...] = ()


class FeatureFlagManager:
    """Manages feature flags at runtime.

    Supports:
    - Registering flags with defaults
    - Enable/disable at runtime
    - Environment variable overrides
    - Typed value lookup

    Example usage::

        flags = FeatureFlagManager()
        flags.register(FeatureFlag(name="new_dashboard", enabled=False))
        flags.enable("new_dashboard")
        assert flags.is_enabled("new_dashboard")
    """

    def __init__(self) -> None:
        self._flags: dict[str, FeatureFlag] = {}
        self._overrides: dict[str, bool] = {}

    def register(self, flag: FeatureFlag) -> None:
        """Register a feature flag.

        Args:
            flag: The feature flag to register.

        Raises:
            FeatureFlagError: If a flag with this name is already registered.
        """
        if flag.name in self._flags:
            raise FeatureFlagError(
                f"Feature flag '{flag.name}' is already registered"
            )
        self._flags[flag.name] = flag
        logger.debug("Registered feature flag: %s (enabled=%s)", flag.name, flag.enabled)

    def unregister(self, name: str) -> None:
        """Unregister a feature flag.

        Raises:
            FeatureFlagError: If the flag is not registered.
        """
        if name not in self._flags:
            raise FeatureFlagError(f"Feature flag '{name}' is not registered")
        del self._flags[name]
        self._overrides.pop(name, None)
        logger.debug("Unregistered feature flag: %s", name)

    def enable(self, name: str) -> None:
        """Enable a feature flag.

        Raises:
            FeatureFlagError: If the flag is not registered.
        """
        if name not in self._flags:
            raise FeatureFlagError(f"Feature flag '{name}' is not registered")
        self._overrides[name] = True
        logger.info("Feature flag '%s' enabled", name)

    def disable(self, name: str) -> None:
        """Disable a feature flag.

        Raises:
            FeatureFlagError: If the flag is not registered.
        """
        if name not in self._flags:
            raise FeatureFlagError(f"Feature flag '{name}' is not registered")
        self._overrides[name] = False
        logger.info("Feature flag '%s' disabled", name)

    def is_enabled(self, name: str) -> bool:
        """Check if a feature flag is enabled.

        Resolution order:
        1. Runtime override
        2. Environment variable override
        3. Flag default

        Raises:
            FeatureFlagError: If the flag is not registered.
        """
        if name not in self._flags:
            raise FeatureFlagError(f"Feature flag '{name}' is not registered")
        flag = self._flags[name]

        # Check runtime override
        if name in self._overrides:
            return self._overrides[name]

        # Check env override
        if flag.env_override:
            import os
            env_val = os.environ.get(flag.env_override)
            if env_val is not None:
                return env_val.lower() in ("true", "1", "yes")

        return flag.enabled

    def get_value(
        self, name: str, default: str | int | float | bool | None = None
    ) -> str | int | float | bool:
        """Get a typed flag value.

        If the flag is enabled, returns its default_value.
        If disabled, returns the provided default.

        Raises:
            FeatureFlagError: If the flag is not registered.
        """
        if name not in self._flags:
            raise FeatureFlagError(f"Feature flag '{name}' is not registered")
        flag = self._flags[name]
        if self.is_enabled(name):
            return flag.default_value
        if default is not None:
            return default
        return flag.default_value

    def list_flags(self) -> list[FeatureFlag]:
        """List all registered feature flags."""
        return list(self._flags.values())

    def get_flag(self, name: str) -> FeatureFlag:
        """Get a feature flag by name.

        Raises:
            FeatureFlagError: If the flag is not registered.
        """
        if name not in self._flags:
            raise FeatureFlagError(f"Feature flag '{name}' is not registered")
        return self._flags[name]

    def get_status(self) -> dict[str, bool]:
        """Get the enabled/disabled status of all flags."""
        return {name: self.is_enabled(name) for name in self._flags}
