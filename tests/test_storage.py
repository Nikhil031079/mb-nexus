"""Tests for Storage abstraction."""

from __future__ import annotations

import pytest

from app.core.exceptions import StorageError
from app.core.storage.provider import (
    LocalStorageProvider,
    StorageManager,
)


class TestLocalStorageProvider:
    def test_put_and_get(self, tmp_path: object) -> None:
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        result = provider.put("test.txt", b"hello world")
        assert result.key == "test.txt"
        assert result.size_bytes == 11
        data = provider.get("test.txt")
        assert data == b"hello world"

    def test_exists(self, tmp_path: object) -> None:
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        assert not provider.exists("test.txt")
        provider.put("test.txt", b"data")
        assert provider.exists("test.txt")

    def test_delete(self, tmp_path: object) -> None:
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        provider.put("test.txt", b"data")
        provider.delete("test.txt")
        assert not provider.exists("test.txt")

    def test_delete_nonexistent_raises(self, tmp_path: object) -> None:
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        with pytest.raises(StorageError):
            provider.delete("nonexistent.txt")

    def test_get_nonexistent_raises(self, tmp_path: object) -> None:
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        with pytest.raises(StorageError):
            provider.get("nonexistent.txt")

    def test_list_keys(self, tmp_path: object) -> None:
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        provider.put("a/file1.txt", b"data1")
        provider.put("a/file2.txt", b"data2")
        provider.put("b/file3.txt", b"data3")
        all_keys = provider.list_keys()
        assert len(all_keys) == 3
        a_keys = provider.list_keys(prefix="a")
        assert len(a_keys) == 2

    def test_name(self, tmp_path: object) -> None:
        provider = LocalStorageProvider(base_path=str(tmp_path))
        assert provider.name == "local"

    def test_nested_paths(self, tmp_path: object) -> None:
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        provider.put("deep/nested/path/file.txt", b"data")
        assert provider.exists("deep/nested/path/file.txt")


class TestStorageManager:
    def test_register_provider(self, tmp_path: object) -> None:
        mgr = StorageManager()
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        mgr.register_provider(provider, default=True)
        assert "local" in mgr.list_providers()

    def test_register_duplicate_raises(self, tmp_path: object) -> None:
        mgr = StorageManager()
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        mgr.register_provider(provider)
        with pytest.raises(StorageError):
            mgr.register_provider(LocalStorageProvider(base_path=str(tmp_path) + "/other"))

    def test_get_provider_unregistered_raises(self) -> None:
        mgr = StorageManager()
        with pytest.raises(StorageError):
            mgr.get_provider("nonexistent")

    def test_put_get_delete(self, tmp_path: object) -> None:
        mgr = StorageManager()
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        mgr.register_provider(provider, default=True)
        mgr.put("test.bin", b"binary data")
        assert mgr.get("test.bin") == b"binary data"
        mgr.delete("test.bin")
        assert not mgr.exists("test.bin")

    def test_list_providers(self, tmp_path: object) -> None:
        mgr = StorageManager()
        provider = LocalStorageProvider(base_path=str(tmp_path) + "/storage")
        mgr.register_provider(provider, default=True)
        assert mgr.list_providers() == ["local"]
