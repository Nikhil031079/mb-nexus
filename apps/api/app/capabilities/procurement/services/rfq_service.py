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
    RFQValidationError,
    SupplierQuotationValidationError,
)
from app.capabilities.procurement.domain.rfq_entities import SupplierQuotation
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
