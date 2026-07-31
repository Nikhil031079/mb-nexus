"""Procurement domain exceptions.

Exception hierarchy for the Procurement capability.
All procurement exceptions inherit from ProcurementError.
"""

from __future__ import annotations

from app.core.exceptions import MBNexusError


class ProcurementError(MBNexusError):
    """Base exception for all procurement domain errors."""


class SupplierError(ProcurementError):
    """Supplier-related errors (CRUD, validation, lifecycle)."""


class PurchaseOrderError(ProcurementError):
    """Purchase order errors (reserved for M2+ milestones)."""


class DuplicateSupplierError(SupplierError):
    """A supplier with this company name already exists."""


class SupplierNotFoundError(SupplierError):
    """Supplier does not exist."""


class InvalidSupplierStateError(SupplierError):
    """Supplier is not in a valid state for the requested operation."""


class SupplierValidationError(SupplierError):
    """Supplier data failed validation."""


class PurchaseRequisitionError(ProcurementError):
    """Purchase requisition errors (Sprint 4.1 M2)."""


class PurchaseRequisitionNotFoundError(PurchaseRequisitionError):
    """Purchase requisition does not exist."""


class PurchaseRequisitionValidationError(PurchaseRequisitionError):
    """Purchase requisition data failed validation."""


class InvalidPurchaseRequisitionStateError(PurchaseRequisitionError):
    """Purchase requisition is not in a valid state for the requested operation."""


class DuplicatePurchaseRequisitionNumberError(PurchaseRequisitionError):
    """A purchase requisition with this PR number already exists."""
