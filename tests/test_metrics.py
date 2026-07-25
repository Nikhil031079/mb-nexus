"""Tests for Metrics Service."""

from __future__ import annotations

from app.core.metrics.service import MetricsService


class TestMetricsService:
    def test_increment(self) -> None:
        svc = MetricsService()
        svc.increment("requests.total")
        assert svc.get_counter("requests.total") == 1.0
        svc.increment("requests.total")
        assert svc.get_counter("requests.total") == 2.0

    def test_increment_custom_amount(self) -> None:
        svc = MetricsService()
        svc.increment("bytes", 1024)
        assert svc.get_counter("bytes") == 1024.0

    def test_decrement(self) -> None:
        svc = MetricsService()
        svc.increment("connections", 5)
        svc.decrement("connections", 2)
        assert svc.get_counter("connections") == 3.0

    def test_set_gauge(self) -> None:
        svc = MetricsService()
        svc.set("workers.active", 3)
        assert svc.get_gauge("workers.active") == 3.0

    def test_get_counter_default(self) -> None:
        svc = MetricsService()
        assert svc.get_counter("nonexistent") == 0.0

    def test_get_gauge_default(self) -> None:
        svc = MetricsService()
        assert svc.get_gauge("nonexistent") is None

    def test_record_time(self) -> None:
        svc = MetricsService()
        svc.record_time("request.duration_ms", 42.5)
        svc.record_time("request.duration_ms", 18.3)
        stats = svc.get_timer_stats("request.duration_ms")
        assert stats["count"] == 2.0
        assert stats["min"] == 18.3
        assert stats["max"] == 42.5
        assert stats["avg"] == 30.4

    def test_get_timer_stats_empty(self) -> None:
        svc = MetricsService()
        stats = svc.get_timer_stats("nonexistent")
        assert stats["count"] == 0.0

    def test_get_metrics(self) -> None:
        svc = MetricsService()
        svc.increment("requests.total")
        svc.set("workers.active", 2)
        svc.record_time("latency", 100.0)
        metrics = svc.get_metrics()
        assert "uptime_seconds" in metrics
        assert metrics["counters"]["requests.total"] == 1.0
        assert metrics["gauges"]["workers.active"] == 2.0
        assert "latency" in metrics["timers"]

    def test_reset(self) -> None:
        svc = MetricsService()
        svc.increment("counter1")
        svc.set("gauge1", 42)
        svc.record_time("timer1", 100.0)
        svc.reset()
        assert svc.get_counter("counter1") == 0.0
        assert svc.get_gauge("gauge1") is None
        assert svc.get_timer_stats("timer1")["count"] == 0.0

    def test_multiple_timers(self) -> None:
        svc = MetricsService()
        svc.record_time("t1", 10.0)
        svc.record_time("t2", 20.0)
        metrics = svc.get_metrics()
        assert "t1" in metrics["timers"]
        assert "t2" in metrics["timers"]
