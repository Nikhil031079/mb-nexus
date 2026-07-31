"""Procurement future stubs.

Forward-looking interfaces for procurement milestones after M1.
Only interfaces and stubs are defined — no implementations yet.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


class PurchaseOrder:
    """Purchase order stub — M2+ milestone.

    Will model the procurement purchase order lifecycle:
    RFQ → PO creation → approval → fulfillment → receiving → invoicing.
    """

    def __init__(
        self,
        supplier_id: str,
        po_number: str = "",
        items: list[dict[str, Any]] | None = None,
        status: str = "draft",
        expected_delivery: str = "",
    ) -> None:
        self.supplier_id = supplier_id
        self.po_number = po_number
        self.items = list(items) if items else []
        self.status = status
        self.expected_delivery = expected_delivery
        self.created_at = datetime.now(UTC)


class ProcurementInsights:
    """AI insights interface stub for the Procurement capability.

    Will be implemented with real ML models in the AI capability sprint.
    """

    def predict_supplier_risk(self, supplier: Any) -> dict[str, Any]:
        """Predict supplier delivery risk.

        Stub: returns NotImplemented.
        Real implementation will use delivery history and market data.
        """
        raise NotImplementedError
