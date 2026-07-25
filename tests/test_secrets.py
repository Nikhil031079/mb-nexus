"""Tests for Secrets Manager."""

from __future__ import annotations

import pytest

from app.core.exceptions import SecretsError
from app.core.secrets.manager import (
    EnvironmentSecretsProvider,
    SecretEntry,
    SecretsManager,
)


class TestEnvironmentSecretsProvider:
    def test_get_secret(self, monkeypatch: object) -> None:
        import os
        assert isinstance(monkeypatch, object)
        monkeypatch_setattr = monkeypatch.setattr
        monkeypatch_setattr(os, "environ", {**os.environ, "TEST_SECRET": "value123"})
        provider = EnvironmentSecretsProvider()
        assert provider.get_secret("TEST_SECRET") == "value123"

    def test_get_secret_missing(self) -> None:
        provider = EnvironmentSecretsProvider()
        assert provider.get_secret("NONEXISTENT_KEY_12345") is None

    def test_has_secret(self, monkeypatch: object) -> None:
        import os
        assert isinstance(monkeypatch, object)
        monkeypatch_setattr = monkeypatch.setattr
        monkeypatch_setattr(os, "environ", {**os.environ, "MY_SECRET": "yes"})
        provider = EnvironmentSecretsProvider()
        assert provider.has_secret("MY_SECRET") is True
        assert provider.has_secret("NOPE_12345") is False

    def test_name(self) -> None:
        provider = EnvironmentSecretsProvider()
        assert provider.name == "environment"


class TestSecretsManager:
    def test_register_provider(self) -> None:
        mgr = SecretsManager()
        provider = EnvironmentSecretsProvider()
        mgr.register_provider(provider, default=True)
        assert "environment" in mgr.list_providers()

    def test_register_duplicate_raises(self) -> None:
        mgr = SecretsManager()
        mgr.register_provider(EnvironmentSecretsProvider())
        with pytest.raises(SecretsError):
            mgr.register_provider(EnvironmentSecretsProvider())

    def test_register_secret(self) -> None:
        mgr = SecretsManager()
        entry = SecretEntry(key="API_KEY", description="API key", required=True)
        mgr.register_secret(entry)
        assert len(mgr.get_registered_secrets()) == 1

    def test_register_secret_duplicate_raises(self) -> None:
        mgr = SecretsManager()
        mgr.register_secret(SecretEntry(key="API_KEY"))
        with pytest.raises(SecretsError):
            mgr.register_secret(SecretEntry(key="API_KEY"))

    def test_get_secret(self, monkeypatch: object) -> None:
        import os
        assert isinstance(monkeypatch, object)
        monkeypatch_setattr = monkeypatch.setattr
        monkeypatch_setattr(os, "environ", {**os.environ, "MY_KEY": "secret_val"})
        mgr = SecretsManager()
        mgr.register_provider(EnvironmentSecretsProvider(), default=True)
        assert mgr.get("MY_KEY") == "secret_val"

    def test_get_secret_missing(self) -> None:
        mgr = SecretsManager()
        mgr.register_provider(EnvironmentSecretsProvider(), default=True)
        assert mgr.get("NONEXISTENT_12345") is None

    def test_has_secret(self, monkeypatch: object) -> None:
        import os
        assert isinstance(monkeypatch, object)
        monkeypatch_setattr = monkeypatch.setattr
        monkeypatch_setattr(os, "environ", {**os.environ, "HAS_KEY": "val"})
        mgr = SecretsManager()
        mgr.register_provider(EnvironmentSecretsProvider(), default=True)
        assert mgr.has("HAS_KEY") is True
        assert mgr.has("NOPE_12345") is False

    def test_validate_required_pass(self, monkeypatch: object) -> None:
        import os
        assert isinstance(monkeypatch, object)
        monkeypatch_setattr = monkeypatch.setattr
        monkeypatch_setattr(os, "environ", {**os.environ, "REQ_KEY": "val"})
        mgr = SecretsManager()
        mgr.register_provider(EnvironmentSecretsProvider(), default=True)
        mgr.register_secret(SecretEntry(key="REQ_KEY", required=True))
        missing = mgr.validate_required()
        assert missing == []

    def test_validate_required_fail(self) -> None:
        mgr = SecretsManager()
        mgr.register_provider(EnvironmentSecretsProvider(), default=True)
        mgr.register_secret(SecretEntry(key="MISSING_KEY", required=True))
        missing = mgr.validate_required()
        assert missing == ["MISSING_KEY"]

    def test_get_providers_unregistered(self) -> None:
        mgr = SecretsManager()
        assert mgr.list_providers() == []
