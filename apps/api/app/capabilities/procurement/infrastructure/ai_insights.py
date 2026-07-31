"""AI Insights interface for Procurement.

Stub implementation that returns NotImplemented.
Will be implemented with real ML models in the AI capability sprint.
"""

from __future__ import annotations

from typing import Any

from app.capabilities.procurement.domain.entities import Supplier
from app.capabilities.procurement.domain.future import ProcurementInsights


class DefaultProcurementInsights(ProcurementInsights):
    """Stub AI insights implementation.

    All methods return basic heuristics or NotImplemented.
    Real ML models will replace these in future sprints.
    """

    def predict_supplier_risk(self, supplier: Supplier) -> dict[str, Any]:
        """Predict supplier delivery risk.

        Stub: returns a deterministic heuristic based on supplier status
        and credit exposure.
        Real implementation will use delivery history and market data.
        """
        risk = "low"
        if supplier.status.value == "blacklisted":
            risk = "critical"
        elif supplier.credit_limit >= 100000.0:
            risk = "high"
        return {
            "supplier_id": supplier.id,
            "company_name": supplier.company_name,
            "risk": risk,
            "confidence": 0.0,
            "model": "stub",
        }
