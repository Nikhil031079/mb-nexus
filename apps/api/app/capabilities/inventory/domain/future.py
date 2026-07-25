"""Future entity interfaces.

Stub interfaces for capabilities not yet implemented.
These define the contracts that will be fulfilled in future sprints.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass
class FutureEntity:
    """Base for stub entities that are not yet implemented."""

    id: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class PurchaseOrder(FutureEntity):
    """Stub: Purchase orders from suppliers.

    Will be implemented in the Purchasing capability.
    """

    supplier_id: str = ""
    status: str = "draft"
    total_amount: float = 0.0


@dataclass
class SalesOrder(FutureEntity):
    """Stub: Sales orders to customers.

    Will be implemented in the Sales capability.
    """

    customer_id: str = ""
    status: str = "draft"
    total_amount: float = 0.0


@dataclass
class PriceList(FutureEntity):
    """Stub: Price lists and pricing rules.

    Will be implemented in the Pricing capability.
    """

    name: str = ""
    currency: str = "USD"
    is_default: bool = False


@dataclass
class Customer(FutureEntity):
    """Stub: Customer profiles.

    Will be implemented in the Customers capability.
    """

    name: str = ""
    email: str = ""
    phone: str = ""
    is_active: bool = True


class InventoryInsights(ABC):
    """Stub: AI-powered inventory insights.

    Will be implemented with real ML models in the AI capability.
    All methods return NotImplemented for now.
    """

    @abstractmethod
    def find_low_stock(self, items: list[Any]) -> list[Any]:
        """Find products with stock below reorder level."""

    @abstractmethod
    def find_dead_stock(self, items: list[Any], days: int = 90) -> list[Any]:
        """Find products with no movement in the given period."""

    @abstractmethod
    def predict_reorder(self, item: Any) -> dict[str, Any]:
        """Predict when a product needs reordering."""

    @abstractmethod
    def recommend_purchase(self, items: list[Any]) -> dict[str, Any]:
        """Recommend purchase quantities based on demand patterns."""
