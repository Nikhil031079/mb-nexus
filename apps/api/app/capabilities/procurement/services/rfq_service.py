"""RFQ domain service.

Pure business logic for the RFQ and supplier quotation aggregates:
number generation, date and supplier uniqueness validation, quotation
totals, comparison, and best-quotation selection. No API, workflow,
approval, or intent orchestration lives here — those arrive in later
phases.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.capabilities.procurement.domain.exceptions import (
    DuplicateSupplierQuotationError,
    InvalidRFQStateError,
    RFQNotFoundError,
    RFQValidationError,
    SupplierQuotationNotFoundError,
    SupplierQuotationValidationError,
)
from app.capabilities.procurement.domain.rfq_entities import (
    RFQ,
    RFQItem,
    RFQStatus,
    SupplierQuotation,
    SupplierQuotationItem,
    SupplierQuotationStatus,
)
from app.capabilities.procurement.repositories.rfq_repo import RFQRepository
from app.capabilities.procurement.repositories.supplier_quotation_repo import (
    SupplierQuotationRepository,
)


def parse_rfq_date(raw: date | str | None) -> date | None:
    """Parse an ISO date string into a ``datetime.date``."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, date):
        return raw
    return datetime.fromisoformat(raw).date() if "T" in raw else date.fromisoformat(raw)


class RFQService:
    """Domain service for RFQ and supplier quotation business rules."""

    def __init__(
        self,
        rfq_repo: RFQRepository | None = None,
        quotation_repo: SupplierQuotationRepository | None = None,
    ) -> None:
        self._rfq_repo = rfq_repo or RFQRepository()
        self._quotation_repo = quotation_repo or SupplierQuotationRepository()

    @property
    def rfq_repo(self) -> RFQRepository:
        """Access the RFQ repository."""
        return self._rfq_repo

    @property
    def quotation_repo(self) -> SupplierQuotationRepository:
        """Access the supplier quotation repository."""
        return self._quotation_repo

    # ------------------------------------------------------------------
    # Number generation
    # ------------------------------------------------------------------

    async def generate_rfq_number(self) -> str:
        """Generate the next RFQ number in the form RFQ-YYYYMMDD-XXXX."""
        date_part = datetime.now(UTC).strftime("%Y%m%d")
        sequence = (await self._rfq_repo.count()) + 1
        candidate = f"RFQ-{date_part}-{sequence:04d}"
        while await self._rfq_repo.rfq_number_exists(candidate):
            sequence += 1
            candidate = f"RFQ-{date_part}-{sequence:04d}"
        return candidate

    async def generate_quotation_number(self) -> str:
        """Generate the next quotation number in the form QTN-YYYYMMDD-XXXX."""
        date_part = datetime.now(UTC).strftime("%Y%m%d")
        sequence = (await self._quotation_repo.count()) + 1
        candidate = f"QTN-{date_part}-{sequence:04d}"
        while await self._quotation_repo.quotation_number_exists(candidate):
            sequence += 1
            candidate = f"QTN-{date_part}-{sequence:04d}"
        return candidate

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate_rfq_dates(self, issue_date: date | str | None, closing_date: date | str | None) -> None:
        """Ensure RFQ dates are present and consistent.

        Raises:
            RFQValidationError: If either date is missing, malformed, or
                the closing date is before the issue date.
        """
        if issue_date is None or issue_date == "":
            raise RFQValidationError("issue_date is required")
        if closing_date is None or closing_date == "":
            raise RFQValidationError("closing_date is required")
        try:
            issue = parse_rfq_date(issue_date)
            closing = parse_rfq_date(closing_date)
        except ValueError:
            raise RFQValidationError("issue_date and closing_date must be valid ISO dates") from None
        assert issue is not None and closing is not None
        if closing < issue:
            raise RFQValidationError(
                f"closing_date '{closing.isoformat()}' cannot be before "
                f"issue_date '{issue.isoformat()}'"
            )

    async def validate_supplier_uniqueness(self, rfq_id: str, supplier_id: str) -> None:
        """Ensure a supplier submits only one quotation per RFQ.

        Raises:
            SupplierQuotationValidationError: If either identifier is missing.
            DuplicateSupplierQuotationError: If the supplier already has a
                quotation for the RFQ.
        """
        if not rfq_id or not rfq_id.strip():
            raise SupplierQuotationValidationError("rfq_id is required")
        if not supplier_id or not supplier_id.strip():
            raise SupplierQuotationValidationError("supplier_id is required")
        existing = await self._quotation_repo.get_by_rfq_and_supplier(rfq_id, supplier_id)
        if existing is not None:
            raise DuplicateSupplierQuotationError(
                f"Supplier '{supplier_id}' already has a quotation "
                f"('{existing.quotation_number}') for RFQ '{rfq_id}'"
            )

    # ------------------------------------------------------------------
    # Quotation calculations
    # ------------------------------------------------------------------

    @staticmethod
    def calculate_quotation_totals(quotation: SupplierQuotation) -> dict[str, float]:
        """Compute the totals for a supplier quotation from its line items.

        Returns subtotal, total discount, total tax, and the net total
        amount payable (subtotal - discount + tax).
        """
        subtotal = sum(item.line_total for item in quotation.items)
        total_discount = sum(item.discount_amount for item in quotation.items)
        total_tax = sum(item.tax_amount for item in quotation.items)
        return {
            "subtotal": subtotal,
            "total_discount": total_discount,
            "total_tax": total_tax,
            "total_amount": subtotal - total_discount + total_tax,
        }

    def compare_quotations(self, quotations: list[SupplierQuotation]) -> list[dict[str, object]]:
        """Compare quotations by net total amount.

        Returns rows sorted ascending by total amount, each carrying the
        quotation, supplier, quotation number, delivery days, and a rank
        (1 = lowest).
        """
        rows: list[dict[str, object]] = []
        for quotation in quotations:
            totals = self.calculate_quotation_totals(quotation)
            rows.append(
                {
                    "quotation": quotation,
                    "supplier_id": quotation.supplier_id,
                    "quotation_number": quotation.quotation_number,
                    "total_amount": totals["total_amount"],
                    "delivery_days": quotation.delivery_days,
                }
            )
        rows.sort(key=lambda row: row["total_amount"])
        for rank, row in enumerate(rows, start=1):
            row["rank"] = rank
        return rows

    def select_best_quotation(self, quotations: list[SupplierQuotation]) -> SupplierQuotation | None:
        """Select the best quotation: lowest net total, ties broken by delivery days."""
        if not quotations:
            return None
        return min(
            quotations,
            key=lambda q: (
                self.calculate_quotation_totals(q)["total_amount"],
                q.delivery_days,
            ),
        )

    # ------------------------------------------------------------------
    # RFQ lifecycle operations
    # ------------------------------------------------------------------

    async def _get_rfq(self, rfq_id: str) -> RFQ:
        """Fetch an RFQ by ID, raising RFQNotFoundError when missing."""
        rfq = await self._rfq_repo.get_by_id(rfq_id)
        if rfq is None:
            raise RFQNotFoundError(f"RFQ '{rfq_id}' not found")
        return rfq

    async def _get_quotation(self, quotation_id: str) -> SupplierQuotation:
        """Fetch a supplier quotation by ID, raising SupplierQuotationNotFoundError."""
        quotation = await self._quotation_repo.get_by_id(quotation_id)
        if quotation is None:
            raise SupplierQuotationNotFoundError(
                f"Supplier quotation '{quotation_id}' not found"
            )
        return quotation

    async def create_rfq(
        self,
        *,
        purchase_requisition_id: str,
        title: str,
        description: str = "",
        issue_date: date | str | None = None,
        closing_date: date | str | None = None,
        currency: str = "USD",
        remarks: str = "",
        items: list[RFQItem] | None = None,
        metadata: dict[str, str] | None = None,
    ) -> RFQ:
        """Create a new draft RFQ.

        Generates the RFQ number, validates the dates, persists the draft,
        and returns the created aggregate.

        Raises:
            RFQValidationError: If the dates are missing or inconsistent.
        """
        self.validate_rfq_dates(issue_date, closing_date)
        rfq_number = await self.generate_rfq_number()
        rfq = RFQ(
            rfq_number=rfq_number,
            purchase_requisition_id=purchase_requisition_id,
            title=title,
            description=description,
            issue_date=parse_rfq_date(issue_date),
            closing_date=parse_rfq_date(closing_date),
            status=RFQStatus.DRAFT,
            currency=currency,
            remarks=remarks,
            items=items,
            metadata=metadata,
        )
        await self._rfq_repo.add(rfq)
        return rfq

    async def issue_rfq(
        self,
        rfq_id: str,
        *,
        issue_date: date | str | None = None,
        closing_date: date | str | None = None,
    ) -> RFQ:
        """Issue a draft RFQ to suppliers (DRAFT → ISSUED).

        Validates the dates, applies the issued dates, and transitions the
        RFQ into the issued state.

        Raises:
            RFQNotFoundError: If the RFQ does not exist.
            RFQValidationError: If the dates are missing or inconsistent.
            InvalidRFQStateError: If the RFQ is not in DRAFT state.
        """
        self.validate_rfq_dates(issue_date, closing_date)
        rfq = await self._get_rfq(rfq_id)
        if not rfq.is_draft:
            raise InvalidRFQStateError(
                f"Cannot issue RFQ '{rfq_id}' in state '{rfq.status.value}'"
            )
        rfq.issue_date = parse_rfq_date(issue_date)
        rfq.closing_date = parse_rfq_date(closing_date)
        rfq.status = RFQStatus.ISSUED
        rfq.updated_at = datetime.now(UTC)
        await self._rfq_repo.update(rfq)
        return rfq

    async def update_rfq(
        self,
        rfq_id: str,
        *,
        title: str | None = None,
        description: str | None = None,
        issue_date: date | str | None = None,
        closing_date: date | str | None = None,
        currency: str | None = None,
        remarks: str | None = None,
        items: list[RFQItem] | None = None,
    ) -> RFQ:
        """Update the mutable fields of an existing draft RFQ.

        Only draft RFQs can be updated. Provided fields are applied
        individually, so partial updates are supported; ``items``, when
        provided, replaces the full item list.

        Raises:
            RFQNotFoundError: If the RFQ does not exist.
            RFQValidationError: If the dates are missing or inconsistent.
            InvalidRFQStateError: If the RFQ is not in DRAFT state.
        """
        rfq = await self._get_rfq(rfq_id)
        if not rfq.is_draft:
            raise InvalidRFQStateError(
                f"Cannot update RFQ '{rfq_id}' in state '{rfq.status.value}'"
            )
        if issue_date is not None or closing_date is not None:
            self.validate_rfq_dates(
                issue_date if issue_date is not None else rfq.issue_date,
                closing_date if closing_date is not None else rfq.closing_date,
            )
        if title is not None:
            rfq.title = title
        if description is not None:
            rfq.description = description
        if issue_date is not None:
            rfq.issue_date = parse_rfq_date(issue_date)
        if closing_date is not None:
            rfq.closing_date = parse_rfq_date(closing_date)
        if currency is not None:
            rfq.currency = currency
        if remarks is not None:
            rfq.remarks = remarks
        if items is not None:
            rfq.set_items(items)
        rfq.updated_at = datetime.now(UTC)
        await self._rfq_repo.update(rfq)
        return rfq

    async def close_rfq(self, rfq_id: str) -> RFQ:
        """Close an issued or open RFQ to further quotations.

        Raises:
            RFQNotFoundError: If the RFQ does not exist.
            InvalidRFQStateError: If the RFQ is not in ISSUED or OPEN state.
        """
        rfq = await self._get_rfq(rfq_id)
        if not (rfq.is_issued or rfq.is_open):
            raise InvalidRFQStateError(
                f"Cannot close RFQ '{rfq_id}' in state '{rfq.status.value}'"
            )
        rfq.status = RFQStatus.CLOSED
        rfq.updated_at = datetime.now(UTC)
        await self._rfq_repo.update(rfq)
        return rfq

    async def submit_supplier_quotation(
        self,
        *,
        rfq_id: str,
        supplier_id: str,
        submission_date: date | str | None = None,
        currency: str = "USD",
        delivery_days: int = 0,
        payment_terms: str = "",
        total_amount: float = 0.0,
        remarks: str = "",
        items: list[SupplierQuotationItem] | None = None,
    ) -> SupplierQuotation:
        """Submit a supplier quotation for an RFQ.

        Ensures the RFQ exists, validates supplier uniqueness, generates the
        quotation number, and persists the quotation in SUBMITTED state.

        Raises:
            RFQNotFoundError: If the RFQ does not exist.
            SupplierQuotationValidationError: If either identifier is missing.
            DuplicateSupplierQuotationError: If the supplier already quoted.
        """
        await self._get_rfq(rfq_id)
        await self.validate_supplier_uniqueness(rfq_id, supplier_id)
        quotation_number = await self.generate_quotation_number()
        quotation = SupplierQuotation(
            rfq_id=rfq_id,
            supplier_id=supplier_id,
            quotation_number=quotation_number,
            submission_date=parse_rfq_date(submission_date),
            currency=currency,
            total_amount=total_amount,
            delivery_days=delivery_days,
            payment_terms=payment_terms,
            status=SupplierQuotationStatus.SUBMITTED,
            remarks=remarks,
            items=items,
        )
        await self._quotation_repo.add(quotation)
        return quotation

    async def award_rfq(
        self,
        rfq_id: str,
        quotation_id: str,
    ) -> tuple[RFQ, SupplierQuotation]:
        """Award an RFQ to the winning supplier quotation.

        Marks the selected quotation ACCEPTED and transitions the RFQ into
        AWARDED state.

        Raises:
            RFQNotFoundError: If the RFQ does not exist.
            SupplierQuotationNotFoundError: If the quotation does not exist.
            InvalidRFQStateError: If the RFQ is in a terminal state.
        """
        rfq = await self._get_rfq(rfq_id)
        if rfq.is_terminal:
            raise InvalidRFQStateError(
                f"Cannot award RFQ '{rfq_id}' in terminal state '{rfq.status.value}'"
            )
        quotation = await self._get_quotation(quotation_id)
        if quotation.rfq_id != rfq_id:
            raise SupplierQuotationValidationError(
                f"Quotation '{quotation_id}' does not belong to RFQ '{rfq_id}'"
            )
        quotation.status = SupplierQuotationStatus.ACCEPTED
        quotation.updated_at = datetime.now(UTC)
        rfq.status = RFQStatus.AWARDED
        rfq.updated_at = datetime.now(UTC)
        await self._quotation_repo.update(quotation)
        await self._rfq_repo.update(rfq)
        return rfq, quotation
