"""Version service for MB Nexus.

Central source of truth for application version, build metadata,
and environment information.
"""

from __future__ import annotations

import platform
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path


def _read_git_commit() -> str:
    """Read the current git commit hash if available."""
    try:
        git_dir = Path(__file__).resolve().parent.parent.parent.parent.parent / ".git"
        head_file = git_dir / "HEAD"
        if head_file.exists():
            ref = head_file.read_text().strip()
            if ref.startswith("ref: "):
                ref_path = git_dir / ref[5:]
                if ref_path.exists():
                    return ref_path.read_text().strip()[:8]
        return "unknown"
    except Exception:
        return "unknown"


@dataclass(frozen=True)
class BuildInfo:
    """Immutable build metadata."""

    version: str = "0.1.0"
    build_date: str = field(
        default_factory=lambda: datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    git_commit: str = field(default_factory=_read_git_commit)
    python_version: str = field(default_factory=platform.python_version)
    platform: str = field(default_factory=platform.system)


class VersionService:
    """Central version service for MB Nexus.

    Provides application version, build metadata, and environment info.

    Example usage::

        version = VersionService()
        info = version.get_build_info()
        print(info.version)  # "0.1.0"
    """

    def __init__(self, version: str = "0.1.0") -> None:
        self._build_info = BuildInfo(version=version)

    def get_build_info(self) -> BuildInfo:
        """Get the current build information.

        Returns:
            An immutable BuildInfo instance.
        """
        return self._build_info

    def get_version(self) -> str:
        """Get the application version string.

        Returns:
            Semantic version string (e.g., "0.1.0").
        """
        return self._build_info.version

    def get_environment_info(self) -> dict[str, str]:
        """Get environment information for diagnostics.

        Returns:
            Dictionary with version, python, platform, and git commit.
        """
        return {
            "version": self._build_info.version,
            "build_date": self._build_info.build_date,
            "git_commit": self._build_info.git_commit,
            "python_version": self._build_info.python_version,
            "platform": self._build_info.platform,
        }
