"""Goods receipt domain service.

Pure business logic for the goods receipt aggregate: number generation,
purchase order, supplier and warehouse validation, line item validation,
and lifecycle operations (create, receive, complete, cancel). Lifecycle
transitions are driven by the generic Lifecycle StateMachine — the
service performs no API, workflow, approval, or intent orchestration;
those arrive in later phases.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.capabilities.procurement.domain.entities import SupplierStatus
from app.capabilities.procurement.domain.exceptions import (
    GoodsReceiptNotFoundError,
    GoodsReceiptValidationError,
    InvalidGoodsReceiptStateError,
    InvalidPurchaseOrderStateError,
    InvalidSupplierStateError,
    PurchaseOrderNotFoundError,
    SupplierNotFoundError,
)
from app.capabilities.procurement.domain.goods_receipt import (
    GoodsReceipt,
    GoodsReceiptItem,
    GoodsReceiptStatus,
)
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.repositories.goods_receipt_repo import (
    GoodsReceiptRepository,
)
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.repositories.warehouse_repo import WarehouseRepository
from app.core.lifecycle.state_machine import StateMachine

STATE_DRAFT = "draft"
STATE_RECEIVED = "received"
STATE_COMPLETED = "completed"
STATE_CANCELLED = "cancelled"

EVENT_RECEIVE = "receive"
EVENT_COMPLETE = "complete"
EVENT_CANCEL = "cancel"


def parse_grn_date(raw: date | str | None) -> date | None:
    """Parse an ISO date string into a ``datetime.date``."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, date):
        return raw
    return datetime.fromisoformat(raw).date() if "T" in raw else date.fromisoformat(raw)


def build_goods_receipt_lifecycle(name: str = "goods_receipt") -> StateMachine:
    """Build a StateMachine modelling the goods receipt lifecycle.

    Reuses the generic Lifecycle StateMachine from the core Lifecycle
    framework. States: draft → received → completed, or cancelled from
    draft or received.
    """
    sm = StateMachine(name=name)

    sm.add_state(STATE_DRAFT, is_initial=True)
    sm.add_state(STATE_RECEIVED)
    sm.add_state(STATE_COMPLETED, is_terminal=True)
    sm.add_state(STATE_CANCELLED, is_terminal=True)

    sm.add_transition(STATE_DRAFT, STATE_RECEIVED, event=EVENT_RECEIVE)
    sm.add_transition(STATE_RECEIVED, STATE_COMPLETED, event=EVENT_COMPLETE)
    sm.add_transition(STATE_DRAFT, STATE_CANCELLED, event=EVENT_CANCEL)
    sm.add_transition(STATE_RECEIVED, STATE_CANCELLED, event=EVENT_CANCEL)

    return sm


class GoodsReceiptService:
    """Domain service for goods receipt business rules."""

    def __init__(
        self,
        grn_repo: GoodsReceiptRepository | None = None,
        po_repo: PurchaseOrderRepository | None = None,
        supplier_repo: SupplierRepository | None = None,
        warehouse_repo: WarehouseRepository | None = None,
    ) -> None:
        self._grn_repo = grn_repo or GoodsReceiptRepository()
        self._po_repo = po_repo or PurchaseOrderRepository()
        self._supplier_repo = supplier_repo or SupplierRepository()
        self._warehouse_repo = warehouse_repo or WarehouseRepository()

    @property
    def grn_repo(self) -> GoodsReceiptRepository:
        """Access the goods receipt repository."""
        return self._grn_repo

    @property
    def po_repo(self) -> PurchaseOrderRepository:
        """Access the purchase order repository."""
        return self._po_repo

    @property
    def supplier_repo(self) -> SupplierRepository:
        """Access the supplier repository."""
        return self._supplier_repo

    @property
    def warehouse_repo(self) -> WarehouseRepository:
        """Access the warehouse reference repository."""
        return self._warehouse_repo

    @property
    def lifecycle(self) -> StateMachine:
        """Build a fresh goods receipt lifecycle StateMachine."""
        return build_goods_receipt_lifecycle()

    # ------------------------------------------------------------------
    # Number generation
    # ------------------------------------------------------------------

    async def generate_grn_number(self) -> str:
        """Generate the next GRN number in the form GRN-YYYYMMDD-XXXX."""
        date_part = datetime.now(UTC).strftime("%Y%m%d")
        sequence = (await self._grn_repo.count()) + 1
        candidate = f"GRN-{date_part}-{sequence:04d}"
        while await self._grn_repo.grn_number_exists(candidate):
            sequence += 1
            candidate = f"GRN-{date_part}-{sequence:04d}"
        return candidate

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate_grn_date(self, received_date: date | str | None) -> None:
        """Ensure the goods receipt date is present and well-formed.

        Raises:
            GoodsReceiptValidationError: If the date is missing or malformed.
        """
        if received_date is None or received_date == "":
            raise GoodsReceiptValidationError("received_date is required")
        try:
            parse_grn_date(received_date)
        except ValueError:
            raise GoodsReceiptValidationError(
                "received_date must be a valid ISO date"
            ) from None

    async def validate_po(self, po_id: str) -> PurchaseOrder:
        """Ensure a purchase order exists and can receive goods.

        Raises:
            GoodsReceiptValidationError: If the PO ID is missing.
            PurchaseOrderNotFoundError: If the purchase order does not exist.
            InvalidPurchaseOrderStateError: If the purchase order is not
                issued or acknowledged.
        """
        if not po_id or not po_id.strip():
            raise GoodsReceiptValidationError("po_id is required")
        po = await self._po_repo.get_by_id(po_id.strip())
        if po is None:
            raise PurchaseOrderNotFoundError(f"Purchase order '{po_id}' not found")
        if po.status not in (PurchaseOrderStatus.ISSUED, PurchaseOrderStatus.ACKNOWLEDGED):
            raise InvalidPurchaseOrderStateError(
                f"Cannot receive goods against purchase order '{po_id}' "
                f"in state '{po.status.value}'"
            )
        return po

    async def validate_supplier(self, supplier_id: str) -> None:
        """Ensure a supplier exists and is active before receiving from them.

        Raises:
            GoodsReceiptValidationError: If the supplier ID is missing.
            SupplierNotFoundError: If the supplier does not exist.
            InvalidSupplierStateError: If the supplier is not active.
        """
        if not supplier_id or not supplier_id.strip():
            raise GoodsReceiptValidationError("supplier_id is required")
        supplier = await self._supplier_repo.get_by_id(supplier_id.strip())
        if supplier is None:
            raise SupplierNotFoundError(f"Supplier '{supplier_id}' not found")
        if supplier.status != SupplierStatus.ACTIVE:
            raise InvalidSupplierStateError(
                f"Supplier '{supplier_id}' must be active to receive goods from"
            )

    async def validate_warehouse(self, warehouse_id: str) -> None:
        """Ensure a receiving warehouse exists and is active.

        Raises:
            GoodsReceiptValidationError: If the warehouse ID is missing,
                unknown, or inactive.
        """
        if not warehouse_id or not warehouse_id.strip():
            raise GoodsReceiptValidationError("warehouse_id is required")
        warehouse = await self._warehouse_repo.get_by_id(warehouse_id.strip())
        if warehouse is None:
            raise GoodsReceiptValidationError(f"Warehouse '{warehouse_id}' not found")
        if not warehouse.is_active:
            raise GoodsReceiptValidationError(
                f"Warehouse '{warehouse_id}' must be active to receive goods into"
            )

    def validate_items(
        self,
        items: list[GoodsReceiptItem],
        po: PurchaseOrder,
    ) -> None:
        """Ensure goods receipt line items are consistent with the purchase order.

        Each line must reference a purchase order item, carry a product
        reference, and have a positive received quantity. The accepted and
        rejected quantities must not exceed the received quantity, and the
        received quantity must not exceed the ordered quantity on the
        purchase order line.

        Raises:
            GoodsReceiptValidationError: If any line item rule is violated.
        """
        if not items:
            raise GoodsReceiptValidationError("At least one line item is required")
        po_items = {item.id: item for item in po.items}
        for index, item in enumerate(items):
            if not item.po_item_id or not item.po_item_id.strip():
                raise GoodsReceiptValidationError(
                    f"Item at index {index} is missing po_item_id"
                )
            if not item.product_id or not item.product_id.strip():
                raise GoodsReceiptValidationError(
                    f"Item at index {index} is missing product_id"
                )
            if item.quantity_received <= 0:
                raise GoodsReceiptValidationError(
                    f"Item at index {index} must have a positive quantity_received"
                )
            if item.quantity_accepted < 0 or item.quantity_rejected < 0:
                raise GoodsReceiptValidationError(
                    f"Item at index {index} cannot have negative accepted or rejected quantities"
                )
            if item.quantity_accepted + item.quantity_rejected > item.quantity_received:
                raise GoodsReceiptValidationError(
                    f"Item at index {index} accepted plus rejected cannot exceed received"
                )
            po_item = po_items.get(item.po_item_id)
            if po_item is None:
                raise GoodsReceiptValidationError(
                    f"Item at index {index} references unknown purchase order line "
                    f"'{item.po_item_id}'"
                )
            if item.quantity_received > po_item.quantity:
                raise GoodsReceiptValidationError(
                    f"Item at index {index} cannot receive more than the ordered "
                    f"quantity ({po_item.quantity})"
                )

    # ------------------------------------------------------------------
    # Lifecycle transitions
    # ------------------------------------------------------------------

    def _apply_transition(
        self,
        goods_receipt: GoodsReceipt,
        event: str,
    ) -> GoodsReceiptStatus:
        """Apply a lifecycle transition using the generic StateMachine."""
        sm = build_goods_receipt_lifecycle()
        sm.force_transition(goods_receipt.status.value)
        try:
            result = sm.transition(event)
        except ValueError:
            raise InvalidGoodsReceiptStateError(
                f"Cannot apply event '{event}' from state '{goods_receipt.status.value}'"
            ) from None
        if not result.success:
            reasons = "; ".join(result.guard_failures) or "transition denied"
            raise InvalidGoodsReceiptStateError(
                f"Cannot apply event '{event}' from state "
                f"'{goods_receipt.status.value}': {reasons}"
            )
        return GoodsReceiptStatus(result.new_state)

    def _transition_to(
        self,
        goods_receipt: GoodsReceipt,
        event: str,
    ) -> GoodsReceipt:
        goods_receipt.status = self._apply_transition(goods_receipt, event)
        goods_receipt.updated_at = datetime.now(UTC)
        return goods_receipt

    # ------------------------------------------------------------------
    # Goods receipt lifecycle operations
    # ------------------------------------------------------------------

    async def _get_grn(self, grn_id: str) -> GoodsReceipt:
        """Fetch a goods receipt by ID, raising GoodsReceiptNotFoundError."""
        grn = await self._grn_repo.get_by_id(grn_id)
        if grn is None:
            raise GoodsReceiptNotFoundError(f"Goods receipt '{grn_id}' not found")
        return grn

    async def create_goods_receipt(
        self,
        *,
        po_id: str,
        supplier_id: str,
        warehouse_id: str,
        received_date: date | str | None = None,
        remarks: str = "",
        items: list[GoodsReceiptItem] | None = None,
        metadata: dict[str, str] | None = None,
    ) -> GoodsReceipt:
        """Create a new draft goods receipt against an issued purchase order.

        Validates the purchase order (issued or acknowledged), supplier
        (active and matching the purchase order), warehouse, date, and
        line items, then persists the draft.

        Raises:
            GoodsReceiptValidationError: If any field is missing or invalid.
            PurchaseOrderNotFoundError: If the purchase order does not exist.
            InvalidPurchaseOrderStateError: If the purchase order cannot receive goods.
            SupplierNotFoundError: If the supplier does not exist.
            InvalidSupplierStateError: If the supplier is not active.
        """
        po = await self.validate_po(po_id)
        await self.validate_supplier(supplier_id)
        if po.supplier_id != supplier_id.strip():
            raise GoodsReceiptValidationError(
                f"Supplier '{supplier_id}' does not match purchase order supplier "
                f"'{po.supplier_id}'"
            )
        await self.validate_warehouse(warehouse_id)
        self.validate_grn_date(received_date)
        line_items = list(items) if items else []
        self.validate_items(line_items, po)
        grn_number = await self.generate_grn_number()
        grn = GoodsReceipt(
            grn_number=grn_number,
            po_id=po_id.strip(),
            supplier_id=supplier_id.strip(),
            warehouse_id=warehouse_id.strip(),
            received_date=parse_grn_date(received_date),
            status=GoodsReceiptStatus.DRAFT,
            remarks=remarks,
            items=line_items,
            metadata=metadata,
        )
        await self._grn_repo.add(grn)
        return grn

    async def receive_goods_receipt(self, grn_id: str) -> GoodsReceipt:
        """Receive a draft goods receipt into stock (DRAFT → RECEIVED).

        Raises:
            GoodsReceiptNotFoundError: If the goods receipt does not exist.
            InvalidGoodsReceiptStateError: If the goods receipt is not in DRAFT state.
        """
        grn = await self._get_grn(grn_id)
        self._transition_to(grn, EVENT_RECEIVE)
        await self._grn_repo.update(grn)
        return grn

    async def complete_goods_receipt(self, grn_id: str) -> GoodsReceipt:
        """Complete a received goods receipt (RECEIVED → COMPLETED).

        Raises:
            GoodsReceiptNotFoundError: If the goods receipt does not exist.
            InvalidGoodsReceiptStateError: If the goods receipt is not in RECEIVED state.
        """
        grn = await self._get_grn(grn_id)
        self._transition_to(grn, EVENT_COMPLETE)
        await self._grn_repo.update(grn)
        return grn

    async def cancel_goods_receipt(self, grn_id: str, *, reason: str = "") -> GoodsReceipt:
        """Cancel a draft or received goods receipt.

        Raises:
            GoodsReceiptNotFoundError: If the goods receipt does not exist.
            InvalidGoodsReceiptStateError: If the goods receipt is not in
                DRAFT or RECEIVED state.
        """
        grn = await self._get_grn(grn_id)
        self._transition_to(grn, EVENT_CANCEL)
        grn.remarks = f"{grn.remarks}\nCancelled: {reason}".strip()
        await self._grn_repo.update(grn)
        return grn
