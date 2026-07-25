from __future__ import annotations

from app.core.version.service import VersionService


class TestVersionService:
    def test_default_version(self) -> None:
        svc = VersionService()
        assert svc.get_version() == "0.1.0"

    def test_custom_version(self) -> None:
        svc = VersionService(version="2.0.0")
        assert svc.get_version() == "2.0.0"

    def test_get_build_info(self) -> None:
        svc = VersionService()
        info = svc.get_build_info()
        assert info.version == "0.1.0"
        assert info.build_date is not None
        assert info.git_commit is not None
        assert info.python_version is not None
        assert info.platform is not None

    def test_get_environment_info(self) -> None:
        svc = VersionService()
        env = svc.get_environment_info()
        assert "version" in env
        assert "build_date" in env
        assert "git_commit" in env
        assert "python_version" in env
        assert "platform" in env
