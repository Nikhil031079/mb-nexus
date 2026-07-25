"""Metrics Service for MB Nexus.

Tracks runtime metrics: startup time, request count, event count,
capability count, worker count, health status.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime

logger = logging.getLogger(__name__)


@dataclass
class MetricEntry:
    """A single metric value."""

    name: str
    value: float
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class MetricsService:
    """Collects and exposes application metrics.

    Tracks counters, gauges, and timing information for platform monitoring.

    Example usage::

        metrics = MetricsService()
        metrics.increment("requests.total")
        metrics.set("workers.active", 3)
        all_metrics = metrics.get_metrics()
    """

    def __init__(self) -> None:
        self._counters: dict[str, float] = {}
        self._gauges: dict[str, float] = {}
        self._timers: dict[str, list[float]] = {}
        self._start_time = datetime.now(UTC)

    def increment(self, name: str, amount: float = 1.0) -> None:
        """Increment a counter metric.

        Args:
            name: Metric name (e.g., "requests.total").
            amount: Amount to increment by.
        """
        self._counters[name] = self._counters.get(name, 0.0) + amount
        logger.debug("Metric %s incremented by %.1f (total: %.1f)", name, amount, self._counters[name])

    def decrement(self, name: str, amount: float = 1.0) -> None:
        """Decrement a counter metric.

        Args:
            name: Metric name.
            amount: Amount to decrement by.
        """
        self._counters[name] = self._counters.get(name, 0.0) - amount
        logger.debug("Metric %s decremented by %.1f (total: %.1f)", name, amount, self._counters[name])

    def set(self, name: str, value: float) -> None:
        """Set a gauge metric.

        Args:
            name: Metric name (e.g., "workers.active").
            value: The gauge value.
        """
        self._gauges[name] = value
        logger.debug("Metric %s set to %.1f", name, value)

    def record_time(self, name: str, duration_ms: float) -> None:
        """Record a timing measurement.

        Args:
            name: Timer name (e.g., "request.duration_ms").
            duration_ms: Duration in milliseconds.
        """
        if name not in self._timers:
            self._timers[name] = []
        self._timers[name].append(duration_ms)
        logger.debug("Recorded timing %s: %.1fms", name, duration_ms)

    def get_counter(self, name: str) -> float:
        """Get a counter value."""
        return self._counters.get(name, 0.0)

    def get_gauge(self, name: str) -> float | None:
        """Get a gauge value."""
        return self._gauges.get(name)

    def get_timer_stats(self, name: str) -> dict[str, float]:
        """Get statistics for a timer metric.

        Returns:
            Dictionary with count, min, max, avg, total.
        """
        values = self._timers.get(name, [])
        if not values:
            return {"count": 0, "min": 0.0, "max": 0.0, "avg": 0.0, "total": 0.0}
        return {
            "count": float(len(values)),
            "min": min(values),
            "max": max(values),
            "avg": sum(values) / len(values),
            "total": sum(values),
        }

    def get_metrics(self) -> dict[str, object]:
        """Get all metrics.

        Returns:
            Dictionary with counters, gauges, timers, and uptime.
        """
        uptime = (datetime.now(UTC) - self._start_time).total_seconds()
        return {
            "uptime_seconds": uptime,
            "counters": dict(self._counters),
            "gauges": dict(self._gauges),
            "timers": {
                name: self.get_timer_stats(name)
                for name in self._timers
            },
        }

    def reset(self) -> None:
        """Reset all metrics."""
        self._counters.clear()
        self._gauges.clear()
        self._timers.clear()
        logger.debug("All metrics reset")
