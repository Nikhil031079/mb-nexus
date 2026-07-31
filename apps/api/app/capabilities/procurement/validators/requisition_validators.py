"""Purchase requisition validation rules."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.capabilities.procurement.domain.entities import PurchaseRequisitionPriority
from app.capabilities.procurement.domain.exceptions import PurchaseRequisitionValidationError


class PurchaseRequisitionValidator:
    """Validates purchase requisition data before persistence."""

    _PRIORITIES = {p.value for p in PurchaseRequisitionPriority}
    _CURRENCIES = {"USD", "EUR", "GBP", "CAD", "AUD", "INR", "JPY", "CNY"}

    @staticmethod
    def validate_requestor_id(requestor_id: str) -> None:
        """Ensure the requestor is present."""
        if not requestor_id or not requestor_id.strip():
            raise PurchaseRequisitionValidationError("requestor_id is required")

    @staticmethod
    def validate_department_id(department_id: str) -> None:
        """Ensure the department is present."""
        if not department_id or not department_id.strip():
            raise PurchaseRequisitionValidationError("department_id is required")

    @staticmethod
    def validate_warehouse_id(warehouse_id: str) -> None:
        """Ensure the warehouse is present."""
        if not warehouse_id or not warehouse_id.strip():
            raise PurchaseRequisitionValidationError("warehouse_id is required")

    @staticmethod
    def validate_required_date(required_date: date | str | None) -> None:
        """Ensure a required date is provided and not in the past."""
        if required_date is None or required_date == "":
            raise PurchaseRequisitionValidationError("required_date is required")
        if isinstance(required_date, str):
            try:
                required_date = date.fromisoformat(required_date)
            except ValueError:
                raise PurchaseRequisitionValidationError(
                    f"required_date '{required_date}' is not a valid ISO date (YYYY-MM-DD)"
                ) from None
        if required_date < date.today():
            raise PurchaseRequisitionValidationError(
                f"required_date '{required_date.isoformat()}' is in the past"
            )

    @staticmethod
    def validate_priority(priority: PurchaseRequisitionPriority | str | None) -> None:
        """Ensure the priority is one of the supported values."""
        if priority is None:
            return
        raw = priority.value if isinstance(priority, PurchaseRequisitionPriority) else priority
        if raw not in PurchaseRequisitionValidator._PRIORITIES:
            raise PurchaseRequisitionValidationError(
                f"Invalid priority '{raw}'. Must be one of: "
                + ", ".join(sorted(PurchaseRequisitionValidator._PRIORITIES))
            )

    @staticmethod
    def validate_currency(currency: str) -> None:
        """Ensure the currency is one of the supported values (if provided)."""
        if currency and currency.upper() not in PurchaseRequisitionValidator._CURRENCIES:
            raise PurchaseRequisitionValidationError(
                f"Unsupported currency '{currency}'. Must be one of: "
                + ", ".join(sorted(PurchaseRequisitionValidator._CURRENCIES))
            )

    @staticmethod
    def validate_items(items: list[dict[str, Any]] | list[Any]) -> None:
        """Ensure the requisition carries at least one valid line item."""
        if not items:
            raise PurchaseRequisitionValidationError("At least one line item is required")
        for index, raw in enumerate(items):
            if not isinstance(raw, dict):
                raise PurchaseRequisitionValidationError(
                    f"Item at index {index} must be an object"
                )
            product_id = raw.get("product_id", "")
            if not product_id or not str(product_id).strip():
                raise PurchaseRequisitionValidationError(
                    f"Item at index {index} is missing product_id"
                )
            try:
                quantity = float(raw.get("quantity", 0) or 0)
            except (TypeError, ValueError):
                raise PurchaseRequisitionValidationError(
                    f"Item at index {index} has an invalid quantity"
                ) from None
            if quantity <= 0:
                raise PurchaseRequisitionValidationError(
                    f"Item at index {index} must have a positive quantity"
                )
            try:
                price = float(raw.get("estimated_price", 0) or 0)
            except (TypeError, ValueError):
                raise PurchaseRequisitionValidationError(
                    f"Item at index {index} has an invalid estimated_price"
                ) from None
            if price < 0:
                raise PurchaseRequisitionValidationError(
                    f"Item at index {index} cannot have a negative estimated_price"
                )

    @classmethod
    def validate_requisition_data(
        cls,
        *,
        requestor_id: str,
        department_id: str,
        warehouse_id: str,
        items: list[dict[str, Any]],
        required_date: date | str | None = None,
        priority: PurchaseRequisitionPriority | str | None = None,
        currency: str = "USD",
    ) -> None:
        """Run all purchase requisition validation rules."""
        cls.validate_requestor_id(requestor_id)
        cls.validate_department_id(department_id)
        cls.validate_warehouse_id(warehouse_id)
        cls.validate_required_date(required_date)
        cls.validate_priority(priority)
        cls.validate_currency(currency)
        cls.validate_items(items)


def parse_required_date(raw: str | None) -> date | None:
    """Parse an ISO date string into a ``datetime.date``."""
    if not raw:
        return None
    return datetime.fromisoformat(raw).date() if "T" in raw else date.fromisoformat(raw)
