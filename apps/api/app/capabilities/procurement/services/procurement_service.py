"""Procurement orchestrator service.

Coordinates the Procurement capability sub-services and exposes the
shared repositories needed by the policy engine.
"""

from __future__ import annotations

from app.capabilities.procurement.repositories.department_repo import DepartmentRepository
from app.capabilities.procurement.repositories.goods_receipt_repo import (
    GoodsReceiptRepository,
)
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.purchase_requisition_repo import (
    PurchaseRequisitionRepository,
)
from app.capabilities.procurement.repositories.rfq_repo import RFQRepository
from app.capabilities.procurement.repositories.supplier_quotation_repo import (
    SupplierQuotationRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.repositories.vendor_invoice_repo import (
    VendorInvoiceRepository,
)
from app.capabilities.procurement.repositories.warehouse_repo import WarehouseRepository
from app.capabilities.procurement.services.goods_receipt_service import (
    GoodsReceiptService,
)
from app.capabilities.procurement.services.purchase_order_service import (
    PurchaseOrderService,
)
from app.capabilities.procurement.services.purchase_requisition_service import (
    PurchaseRequisitionService,
)
from app.capabilities.procurement.services.rfq_service import RFQService
from app.capabilities.procurement.services.supplier_service import SupplierService
from app.capabilities.procurement.services.vendor_invoice_service import (
    VendorInvoiceService,
)


class ProcurementService:
    """Coordinates the Procurement capability sub-services."""

    def __init__(
        self,
        supplier_repo: SupplierRepository | None = None,
        requisition_repo: PurchaseRequisitionRepository | None = None,
        department_repo: DepartmentRepository | None = None,
        warehouse_repo: WarehouseRepository | None = None,
        rfq_repo: RFQRepository | None = None,
        quotation_repo: SupplierQuotationRepository | None = None,
        po_repo: PurchaseOrderRepository | None = None,
        grn_repo: GoodsReceiptRepository | None = None,
        invoice_repo: VendorInvoiceRepository | None = None,
    ) -> None:
        self._supplier_repo = supplier_repo or SupplierRepository()
        self._suppliers = SupplierService(supplier_repo=self._supplier_repo)

        self._requisition_repo = requisition_repo or PurchaseRequisitionRepository()
        self._department_repo = department_repo or DepartmentRepository()
        self._warehouse_repo = warehouse_repo or WarehouseRepository()
        self._requisitions = PurchaseRequisitionService(
            requisition_repo=self._requisition_repo,
            department_repo=self._department_repo,
            warehouse_repo=self._warehouse_repo,
        )

        self._rfq_repo = rfq_repo or RFQRepository()
        self._quotation_repo = quotation_repo or SupplierQuotationRepository()
        self._rfqs = RFQService(
            rfq_repo=self._rfq_repo,
            quotation_repo=self._quotation_repo,
        )

        self._po_repo = po_repo or PurchaseOrderRepository()
        self._purchase_orders = PurchaseOrderService(
            po_repo=self._po_repo,
            supplier_repo=self._supplier_repo,
            quotation_repo=self._quotation_repo,
        )

        self._grn_repo = grn_repo or GoodsReceiptRepository()
        self._goods_receipts = GoodsReceiptService(
            grn_repo=self._grn_repo,
            po_repo=self._po_repo,
            supplier_repo=self._supplier_repo,
            warehouse_repo=self._warehouse_repo,
        )

        self._invoice_repo = invoice_repo or VendorInvoiceRepository()
        self._vendor_invoices = VendorInvoiceService(
            invoice_repo=self._invoice_repo,
            po_repo=self._po_repo,
            supplier_repo=self._supplier_repo,
            grn_repo=self._grn_repo,
        )

    @property
    def suppliers(self) -> SupplierService:
        """Access supplier management."""
        return self._suppliers

    @property
    def supplier_repo(self) -> SupplierRepository:
        """Access the shared supplier repository."""
        return self._supplier_repo

    @property
    def requisitions(self) -> PurchaseRequisitionService:
        """Access purchase requisition management."""
        return self._requisitions

    @property
    def requisition_repo(self) -> PurchaseRequisitionRepository:
        """Access the shared purchase requisition repository."""
        return self._requisition_repo

    @property
    def department_repo(self) -> DepartmentRepository:
        """Access the shared department reference repository."""
        return self._department_repo

    @property
    def warehouse_repo(self) -> WarehouseRepository:
        """Access the shared warehouse reference repository."""
        return self._warehouse_repo

    @property
    def rfqs(self) -> RFQService:
        """Access RFQ and supplier quotation management."""
        return self._rfqs

    @property
    def rfq_repo(self) -> RFQRepository:
        """Access the shared RFQ repository."""
        return self._rfq_repo

    @property
    def quotation_repo(self) -> SupplierQuotationRepository:
        """Access the shared supplier quotation repository."""
        return self._quotation_repo

    @property
    def purchase_orders(self) -> PurchaseOrderService:
        """Access purchase order management."""
        return self._purchase_orders

    @property
    def po_repo(self) -> PurchaseOrderRepository:
        """Access the shared purchase order repository."""
        return self._po_repo

    @property
    def goods_receipts(self) -> GoodsReceiptService:
        """Access goods receipt management."""
        return self._goods_receipts

    @property
    def grn_repo(self) -> GoodsReceiptRepository:
        """Access the shared goods receipt repository."""
        return self._grn_repo

    @property
    def vendor_invoices(self) -> VendorInvoiceService:
        """Access vendor invoice management."""
        return self._vendor_invoices

    @property
    def invoice_repo(self) -> VendorInvoiceRepository:
        """Access the shared vendor invoice repository."""
        return self._invoice_repo
