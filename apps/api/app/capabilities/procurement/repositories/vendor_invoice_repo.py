"""Vendor invoice repository.

Repository interface for VendorInvoice aggregate roots backed by an
in-memory store. Contains no business logic — only persistence and query
operations. A PostgreSQL implementation replaces the backing store in a
future sprint without changing this contract.
"""

from __future__ import annotations

from app.capabilities.procurement.domain.vendor_invoice import (
    VendorInvoice,
    VendorInvoiceStatus,
)
from app.core.repositories.base import InMemoryRepository, Repository


class VendorInvoiceRepository(Repository[VendorInvoice]):
    """Repository for VendorInvoice entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[VendorInvoice] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> VendorInvoice | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: VendorInvoice) -> VendorInvoice:
        return await self._repo.add(entity)

    async def update(self, entity: VendorInvoice) -> VendorInvoice:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_invoice_number(self, invoice_number: str) -> VendorInvoice | None:
        """Find a vendor invoice by its invoice number."""
        page = await self._repo.list()
        for invoice in page.items:
            if invoice.invoice_number == invoice_number:
                return invoice
        return None

    async def invoice_number_exists(self, invoice_number: str, exclude_id: str = "") -> bool:
        """Check if an invoice number already exists (optionally excluding an invoice)."""
        existing = await self.get_by_invoice_number(invoice_number)
        if existing is None:
            return False
        return existing.id != exclude_id

    async def by_po(self, po_id: str) -> list[VendorInvoice]:
        """Get all vendor invoices raised against a purchase order."""
        page = await self._repo.list()
        return [invoice for invoice in page.items if invoice.po_id == po_id]

    async def by_supplier(self, supplier_id: str) -> list[VendorInvoice]:
        """Get all vendor invoices billed by a supplier."""
        page = await self._repo.list()
        return [invoice for invoice in page.items if invoice.supplier_id == supplier_id]

    async def by_grn(self, grn_id: str) -> list[VendorInvoice]:
        """Get all vendor invoices referencing a goods receipt."""
        page = await self._repo.list()
        return [invoice for invoice in page.items if invoice.grn_id == grn_id]

    async def by_status(self, status: VendorInvoiceStatus) -> list[VendorInvoice]:
        """Get all vendor invoices with the given status."""
        page = await self._repo.list()
        return [invoice for invoice in page.items if invoice.status == status]

    async def search(self, query: str) -> list[VendorInvoice]:
        """Search vendor invoices by free-text query.

        Matches the invoice number, purchase order ID, supplier ID, goods
        receipt ID, currency, and line item descriptions (case-insensitive).
        """
        term = query.strip().lower()
        if not term:
            return await self.list_all()
        page = await self._repo.list()
        return [
            invoice
            for invoice in page.items
            if term in invoice.invoice_number.lower()
            or term in invoice.po_id.lower()
            or term in invoice.supplier_id.lower()
            or term in invoice.grn_id.lower()
            or term in invoice.currency.lower()
            or any(term in item.description.lower() for item in invoice.items)
        ]

    async def list_all(self) -> list[VendorInvoice]:
        """List all vendor invoices."""
        page = await self._repo.list()
        return list(page.items)
