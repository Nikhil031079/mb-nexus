from __future__ import annotations

from app.core.health.manager import HealthCheckResult, HealthManager, HealthStatus


class TestHealthManager:
    def test_get_health_healthy(self) -> None:
        mgr = HealthManager()
        result = mgr.get_health()
        assert result["status"] == "healthy"
        assert result["service"] == "mb-nexus"

    def test_get_health_with_version(self) -> None:
        mgr = HealthManager()
        mgr.set_version("2.0.0")
        mgr.set_environment("production")
        result = mgr.get_health()
        assert result["version"] == "2.0.0"
        assert result["environment"] == "production"

    def test_get_readiness(self) -> None:
        mgr = HealthManager()
        result = mgr.get_readiness()
        assert result["ready"] is True

    def test_get_liveness(self) -> None:
        mgr = HealthManager()
        result = mgr.get_liveness()
        assert result["alive"] is True
        assert "uptime_seconds" in result

    def test_get_diagnostics(self) -> None:
        mgr = HealthManager()
        result = mgr.get_diagnostics()
        assert "version" in result
        assert "environment" in result
        assert "uptime_seconds" in result
        assert "registered_checks" in result

    def test_register_check(self) -> None:
        mgr = HealthManager()
        mgr.register_check("test", lambda: HealthCheckResult(name="test", status=HealthStatus.HEALTHY))
        result = mgr.get_health()
        assert len(result["checks"]) == 1
        assert result["checks"][0]["name"] == "test"

    def test_unregister_check(self) -> None:
        mgr = HealthManager()
        mgr.register_check("test", lambda: HealthCheckResult(name="test", status=HealthStatus.HEALTHY))
        mgr.unregister_check("test")
        result = mgr.get_health()
        assert len(result["checks"]) == 0

    def test_failing_check(self) -> None:
        mgr = HealthManager()

        def failing_check() -> None:
            raise RuntimeError("check failed")

        mgr.register_check("failing", failing_check)
        result = mgr.get_health()
        assert result["status"] == "unhealthy"

    def test_degraded_check(self) -> None:
        mgr = HealthManager()
        mgr.register_check(
            "degraded",
            lambda: HealthCheckResult(name="degraded", status=HealthStatus.DEGRADED, message="slow"),
        )
        result = mgr.get_health()
        assert result["status"] == "degraded"

    def test_uptime_increases(self) -> None:
        mgr = HealthManager()
        result1 = mgr.get_liveness()
        result2 = mgr.get_liveness()
        assert result2["uptime_seconds"] >= result1["uptime_seconds"]
