"""Purchase requisition management service.

Manages the PurchaseRequisition aggregate: drafting, submission,
review, approval, rejection, and cancellation. Lifecycle transitions
are driven by the generic Lifecycle StateMachine — the service performs
no approval or workflow orchestration.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.capabilities.procurement.domain.entities import (
    PurchaseRequisition,
    PurchaseRequisitionItem,
    PurchaseRequisitionPriority,
    PurchaseRequisitionStatus,
)
from app.capabilities.procurement.domain.exceptions import (
    InvalidPurchaseRequisitionStateError,
    PurchaseRequisitionNotFoundError,
)
from app.capabilities.procurement.repositories.department_repo import DepartmentRepository
from app.capabilities.procurement.repositories.purchase_requisition_repo import (
    PurchaseRequisitionRepository,
)
from app.capabilities.procurement.repositories.warehouse_repo import WarehouseRepository
from app.capabilities.procurement.validators.requisition_validators import (
    PurchaseRequisitionValidator,
    parse_required_date,
)
from app.capabilities.procurement.workflow.purchase_requisition_lifecycle import (
    build_purchase_requisition_lifecycle,
)


class PurchaseRequisitionService:
    """Manages purchase requisition drafting and lifecycle transitions."""

    def __init__(
        self,
        requisition_repo: PurchaseRequisitionRepository | None = None,
        department_repo: DepartmentRepository | None = None,
        warehouse_repo: WarehouseRepository | None = None,
    ) -> None:
        self._repo = requisition_repo or PurchaseRequisitionRepository()
        self._department_repo = department_repo or DepartmentRepository()
        self._warehouse_repo = warehouse_repo or WarehouseRepository()

    @property
    def repository(self) -> PurchaseRequisitionRepository:
        """Access the underlying purchase requisition repository."""
        return self._repo

    @property
    def department_repo(self) -> DepartmentRepository:
        """Access the department reference repository."""
        return self._department_repo

    @property
    def warehouse_repo(self) -> WarehouseRepository:
        """Access the warehouse reference repository."""
        return self._warehouse_repo

    @property
    def lifecycle(self):
        """Build a fresh purchase requisition lifecycle StateMachine."""
        return build_purchase_requisition_lifecycle()

    # ------------------------------------------------------------------
    # PR number generation
    # ------------------------------------------------------------------

    async def _next_pr_number(self) -> str:
        """Generate the next PR number in the form PR-YYYYMMDD-XXXX."""
        date_part = datetime.now(UTC).strftime("%Y%m%d")
        sequence = (await self._repo.count()) + 1
        candidate = f"PR-{date_part}-{sequence:04d}"
        while await self._repo.pr_number_exists(candidate):
            sequence += 1
            candidate = f"PR-{date_part}-{sequence:04d}"
        return candidate

    # ------------------------------------------------------------------
    # Lifecycle transitions
    # ------------------------------------------------------------------

    def _apply_transition(
        self,
        requisition: PurchaseRequisition,
        event: str,
        reason: str = "",
    ) -> PurchaseRequisitionStatus:
        """Apply a lifecycle transition using the generic StateMachine."""
        sm = build_purchase_requisition_lifecycle()
        sm.force_transition(requisition.status.value)
        try:
            result = sm.transition(event, payload={"reason": reason})
        except ValueError:
            raise InvalidPurchaseRequisitionStateError(
                f"Cannot apply event '{event}' from state '{requisition.status.value}'"
            ) from None
        if not result.success:
            reasons = "; ".join(result.guard_failures) or "transition denied"
            raise InvalidPurchaseRequisitionStateError(
                f"Cannot apply event '{event}' from state '{requisition.status.value}': {reasons}"
            )
        return PurchaseRequisitionStatus(result.new_state)

    def _set_status(
        self,
        requisition: PurchaseRequisition,
        status: PurchaseRequisitionStatus,
    ) -> None:
        requisition.status = status
        requisition.updated_at = datetime.now(UTC)

    def _transition_to(
        self,
        requisition: PurchaseRequisition,
        target: PurchaseRequisitionStatus,
        event: str,
        reason: str = "",
    ) -> PurchaseRequisition:
        self._set_status(requisition, self._apply_transition(requisition, event, reason))
        return requisition

    # ------------------------------------------------------------------
    # Creation & updates
    # ------------------------------------------------------------------

    async def create_draft(
        self,
        *,
        requestor_id: str,
        department_id: str,
        warehouse_id: str,
        items: list[PurchaseRequisitionItem],
        priority: PurchaseRequisitionPriority = PurchaseRequisitionPriority.MEDIUM,
        required_date=None,
        currency: str = "USD",
        remarks: str = "",
        metadata: dict[str, str] | None = None,
    ) -> PurchaseRequisition:
        """Create a new draft purchase requisition.

        Raises:
            PurchaseRequisitionValidationError: If the data is invalid.
        """
        PurchaseRequisitionValidator.validate_requisition_data(
            requestor_id=requestor_id,
            department_id=department_id,
            warehouse_id=warehouse_id,
            items=[item.to_dict() for item in items],
            required_date=required_date,
            priority=priority,
            currency=currency,
        )
        pr_number = await self._next_pr_number()
        requisition = PurchaseRequisition(
            pr_number=pr_number,
            requestor_id=requestor_id,
            department_id=department_id,
            warehouse_id=warehouse_id,
            priority=priority,
            required_date=parse_required_date(required_date) if isinstance(required_date, str) else required_date,
            currency=currency,
            remarks=remarks,
            status=PurchaseRequisitionStatus.DRAFT,
            items=items,
            metadata=metadata,
        )
        await self._repo.add(requisition)
        return requisition

    async def update_draft(
        self,
        requisition_id: str,
        *,
        department_id: str | None = None,
        warehouse_id: str | None = None,
        items: list[PurchaseRequisitionItem] | None = None,
        priority: PurchaseRequisitionPriority | None = None,
        required_date=None,
        currency: str | None = None,
        remarks: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> PurchaseRequisition:
        """Update a draft requisition. Only DRAFT requisitions may be edited.

        Raises:
            PurchaseRequisitionNotFoundError: If the requisition does not exist.
            InvalidPurchaseRequisitionStateError: If not in DRAFT state.
        """
        requisition = await self.get(requisition_id)
        if not requisition.is_draft:
            raise InvalidPurchaseRequisitionStateError(
                f"Cannot update requisition '{requisition_id}' in state '{requisition.status.value}'"
            )

        if department_id is not None:
            PurchaseRequisitionValidator.validate_department_id(department_id)
            requisition.department_id = department_id
        if warehouse_id is not None:
            PurchaseRequisitionValidator.validate_warehouse_id(warehouse_id)
            requisition.warehouse_id = warehouse_id
        if priority is not None:
            PurchaseRequisitionValidator.validate_priority(priority)
            requisition.priority = priority
        if required_date is not None:
            PurchaseRequisitionValidator.validate_required_date(required_date)
            requisition.required_date = (
                parse_required_date(required_date)
                if isinstance(required_date, str)
                else required_date
            )
        if currency is not None:
            PurchaseRequisitionValidator.validate_currency(currency)
            requisition.currency = currency
        if remarks is not None:
            requisition.remarks = remarks
        if items is not None:
            PurchaseRequisitionValidator.validate_items([i.to_dict() for i in items])
            requisition.set_items(items)
        if metadata is not None:
            requisition.metadata.update(metadata)

        requisition.updated_at = datetime.now(UTC)
        await self._repo.update(requisition)
        return requisition

    # ------------------------------------------------------------------
    # Lifecycle operations
    # ------------------------------------------------------------------

    async def submit(self, requisition_id: str) -> PurchaseRequisition:
        """Submit a draft requisition (DRAFT → SUBMITTED)."""
        requisition = await self.get(requisition_id)
        return self._transition_to(requisition, PurchaseRequisitionStatus.SUBMITTED, "submit")

    async def begin_review(self, requisition_id: str) -> PurchaseRequisition:
        """Move a submitted requisition into review (SUBMITTED → UNDER_REVIEW)."""
        requisition = await self.get(requisition_id)
        return self._transition_to(requisition, PurchaseRequisitionStatus.UNDER_REVIEW, "begin_review")

    async def approve(self, requisition_id: str) -> PurchaseRequisition:
        """Approve a requisition under review (UNDER_REVIEW → APPROVED)."""
        requisition = await self.get(requisition_id)
        return self._transition_to(requisition, PurchaseRequisitionStatus.APPROVED, "approve")

    async def approve_after_review(self, requisition_id: str) -> PurchaseRequisition:
        """Approve a requisition regardless of its active review stage.

        Handles DRAFT, SUBMITTED, and UNDER_REVIEW states so the submit
        pipeline can drive the requisition straight to APPROVED after the
        approval chain completes.
        """
        requisition = await self.get(requisition_id)
        if requisition.is_approved:
            return requisition
        if requisition.is_under_review:
            return await self.approve(requisition_id)
        if requisition.is_submitted:
            await self.begin_review(requisition_id)
            return await self.approve(requisition_id)
        if requisition.is_draft:
            await self.submit(requisition_id)
            await self.begin_review(requisition_id)
            return await self.approve(requisition_id)
        raise InvalidPurchaseRequisitionStateError(
            f"Cannot approve requisition '{requisition_id}' in state '{requisition.status.value}'"
        )

    async def reject(self, requisition_id: str, reason: str = "") -> PurchaseRequisition:
        """Reject a submitted or in-review requisition."""
        requisition = await self.get(requisition_id)
        if not (requisition.is_submitted or requisition.is_under_review):
            raise InvalidPurchaseRequisitionStateError(
                f"Cannot reject requisition '{requisition_id}' in state '{requisition.status.value}'"
            )
        return self._transition_to(requisition, PurchaseRequisitionStatus.REJECTED, "reject", reason)

    async def cancel(self, requisition_id: str, reason: str = "") -> PurchaseRequisition:
        """Cancel an active requisition (DRAFT/SUBMITTED/UNDER_REVIEW → CANCELLED)."""
        requisition = await self.get(requisition_id)
        return self._transition_to(requisition, PurchaseRequisitionStatus.CANCELLED, "cancel", reason)

    async def convert_to_rfq(self, requisition_id: str) -> PurchaseRequisition:
        """Convert an approved requisition into an RFQ (APPROVED → CONVERTED_TO_RFQ)."""
        requisition = await self.get(requisition_id)
        return self._transition_to(
            requisition, PurchaseRequisitionStatus.CONVERTED_TO_RFQ, "convert"
        )

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    async def get(self, requisition_id: str) -> PurchaseRequisition:
        """Get a requisition by ID.

        Raises:
            PurchaseRequisitionNotFoundError: If the requisition does not exist.
        """
        requisition = await self._repo.get_by_id(requisition_id)
        if requisition is None:
            raise PurchaseRequisitionNotFoundError(
                f"Purchase requisition '{requisition_id}' not found"
            )
        return requisition

    async def get_by_pr_number(self, pr_number: str) -> PurchaseRequisition | None:
        """Find a requisition by PR number."""
        return await self._repo.get_by_pr_number(pr_number)

    async def list_all(self) -> list[PurchaseRequisition]:
        """List all requisitions."""
        return await self._repo.list_all()

    async def list_by_status(self, status: PurchaseRequisitionStatus) -> list[PurchaseRequisition]:
        """List requisitions with the given status."""
        return await self._repo.get_by_status(status)

    async def list_by_requestor(self, requestor_id: str) -> list[PurchaseRequisition]:
        """List requisitions raised by a requestor."""
        return await self._repo.list_by_requestor(requestor_id)

    async def count(self) -> int:
        """Count all requisitions."""
        return await self._repo.count()

    @staticmethod
    def calculate_totals(items: list[PurchaseRequisitionItem]) -> dict[str, float]:
        """Calculate the totals for a list of line items."""
        total_amount = sum(item.line_total for item in items)
        total_tax = sum(item.tax_amount for item in items)
        return {
            "total_amount": total_amount,
            "total_tax": total_tax,
            "grand_total": total_amount + total_tax,
        }
