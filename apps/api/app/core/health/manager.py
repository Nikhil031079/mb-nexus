"""Health service for MB Nexus.

Provides health, readiness, liveness, and diagnostic checks.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class HealthStatus(Enum):
    """Health check status values."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


@dataclass
class HealthCheckResult:
    """Result of a single health check."""

    name: str
    status: HealthStatus
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)


class HealthManager:
    """Manages health, readiness, liveness, and diagnostic checks.

    The health manager provides four levels of health information:
    - Health: overall system health
    - Readiness: whether the system can accept requests
    - Liveness: whether the system is alive and responding
    - Diagnostics: detailed system information

    Example usage::

        health = HealthManager()
        health.register_check("database", check_database)
        result = health.get_health()
    """

    def __init__(self) -> None:
        self._start_time = datetime.now(UTC)
        self._checks: dict[str, Any] = {}
        self._version: str = "0.1.0"
        self._environment: str = "development"

    def set_version(self, version: str) -> None:
        """Set the application version for health responses."""
        self._version = version

    def set_environment(self, environment: str) -> None:
        """Set the environment for health responses."""
        self._environment = environment

    def register_check(self, name: str, check_func: Any) -> None:
        """Register a health check function.

        Args:
            name: Unique check name.
            check_func: Callable that returns a HealthCheckResult.
        """
        self._checks[name] = check_func
        logger.debug("Registered health check: %s", name)

    def unregister_check(self, name: str) -> None:
        """Unregister a health check."""
        self._checks.pop(name, None)

    def get_health(self) -> dict[str, Any]:
        """Get overall health status.

        Returns:
            Dictionary with status, version, uptime, and check results.
        """
        checks = self._run_checks()
        overall = self._aggregate_status(checks)
        uptime = self._get_uptime_seconds()

        return {
            "status": overall.value,
            "service": "mb-nexus",
            "version": self._version,
            "environment": self._environment,
            "uptime_seconds": uptime,
            "checks": [
                {
                    "name": c.name,
                    "status": c.status.value,
                    "message": c.message,
                    "data": c.data,
                }
                for c in checks
            ],
        }

    def get_readiness(self) -> dict[str, Any]:
        """Get readiness status.

        Returns:
            Dictionary with ready status and check results.
        """
        checks = self._run_checks()
        overall = self._aggregate_status(checks)
        ready = overall in (HealthStatus.HEALTHY, HealthStatus.DEGRADED)

        return {
            "ready": ready,
            "status": overall.value,
            "checks": [
                {"name": c.name, "status": c.status.value, "message": c.message}
                for c in checks
            ],
        }

    def get_liveness(self) -> dict[str, Any]:
        """Get liveness status.

        Liveness is a simple ping - if the system can respond,
        it is alive.
        """
        return {
            "alive": True,
            "uptime_seconds": self._get_uptime_seconds(),
        }

    def get_diagnostics(self) -> dict[str, Any]:
        """Get detailed diagnostic information.

        Returns:
            Dictionary with version, environment, uptime, and detailed checks.
        """
        checks = self._run_checks()
        return {
            "version": self._version,
            "environment": self._environment,
            "uptime_seconds": self._get_uptime_seconds(),
            "start_time": self._start_time.isoformat(),
            "registered_checks": list(self._checks.keys()),
            "check_results": [
                {
                    "name": c.name,
                    "status": c.status.value,
                    "message": c.message,
                    "data": c.data,
                }
                for c in checks
            ],
        }

    def _run_checks(self) -> list[HealthCheckResult]:
        """Execute all registered health checks."""
        results: list[HealthCheckResult] = []
        for name, check_func in self._checks.items():
            try:
                result = check_func()
                if isinstance(result, HealthCheckResult):
                    results.append(result)
                else:
                    results.append(
                        HealthCheckResult(
                            name=name,
                            status=HealthStatus.HEALTHY,
                            message=str(result),
                        )
                    )
            except Exception as e:
                results.append(
                    HealthCheckResult(
                        name=name,
                        status=HealthStatus.UNHEALTHY,
                        message=f"Check failed: {e}",
                    )
                )
        return results

    def _aggregate_status(self, checks: list[HealthCheckResult]) -> HealthStatus:
        """Aggregate individual check results into overall status."""
        if not checks:
            return HealthStatus.HEALTHY
        statuses = [c.status for c in checks]
        if HealthStatus.UNHEALTHY in statuses:
            return HealthStatus.UNHEALTHY
        if HealthStatus.DEGRADED in statuses:
            return HealthStatus.DEGRADED
        return HealthStatus.HEALTHY

    def _get_uptime_seconds(self) -> float:
        """Get system uptime in seconds."""
        delta = datetime.now(UTC) - self._start_time
        return delta.total_seconds()
