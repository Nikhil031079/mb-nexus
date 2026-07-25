"""AI Insights interface for Inventory.

Stub implementation that returns NotImplemented.
Will be implemented with real ML models in the AI capability sprint.
"""

from __future__ import annotations

from typing import Any

from app.capabilities.inventory.domain.entities import InventoryItem
from app.capabilities.inventory.domain.future import InventoryInsights


class DefaultInventoryInsights(InventoryInsights):
    """Stub AI insights implementation.

    All methods return basic heuristics or NotImplemented.
    Real ML models will replace these in future sprints.
    """

    def find_low_stock(self, items: list[InventoryItem]) -> list[InventoryItem]:
        """Find items below their low stock level."""
        return [item for item in items if item.is_low_stock]

    def find_dead_stock(self, items: list[InventoryItem], days: int = 90) -> list[InventoryItem]:
        """Find items with no recent movement.

        Stub: returns items where last_movement_at is None (never moved).
        Real implementation will check movement history.
        """
        from datetime import UTC, datetime, timedelta

        cutoff = datetime.now(UTC) - timedelta(days=days)
        dead: list[InventoryItem] = []
        for item in items:
            if item.last_movement_at is None or item.last_movement_at < cutoff:
                dead.append(item)
        return dead

    def predict_reorder(self, item: InventoryItem) -> dict[str, Any]:
        """Predict when reordering is needed.

        Stub: returns basic heuristic.
        Real implementation will use demand forecasting.
        """
        return {
            "product_id": item.product_id,
            "needs_reorder": item.needs_reorder,
            "current_quantity": item.current_quantity,
            "reorder_level": item.reorder_level,
            "recommendation": "reorder_now" if item.needs_reorder else "no_action",
            "confidence": 0.0,
            "model": "stub",
        }

    def recommend_purchase(self, items: list[InventoryItem]) -> dict[str, Any]:
        """Recommend purchase quantities.

        Stub: returns basic heuristic.
        Real implementation will use demand patterns and lead times.
        """
        recommendations: list[dict[str, Any]] = []
        for item in items:
            if item.needs_reorder:
                gap = item.reorder_level - item.current_quantity + item.reorder_level
                recommendations.append({
                    "product_id": item.product_id,
                    "suggested_quantity": max(0, gap),
                    "urgency": "high" if item.is_low_stock else "medium",
                })
        return {
            "recommendations": recommendations,
            "total_items": len(recommendations),
            "model": "stub",
        }
