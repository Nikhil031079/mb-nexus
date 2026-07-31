"""Procurement supplier validation rules."""

from __future__ import annotations

import re

from app.capabilities.procurement.domain.exceptions import SupplierValidationError


class SupplierValidator:
    """Validates supplier data before persistence."""

    _PAYMENT_TERMS = {"net_30", "net_60", "net_90", "advance", "cod"}
    _EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    @staticmethod
    def validate_company_name(company_name: str) -> None:
        """Ensure a company name is present."""
        if not company_name or not company_name.strip():
            raise SupplierValidationError("company_name is required")

    @staticmethod
    def validate_email(email: str) -> None:
        """Ensure an email address is well-formed (if provided)."""
        if email and not SupplierValidator._EMAIL_RE.match(email):
            raise SupplierValidationError(f"Invalid email: '{email}'")

    @staticmethod
    def validate_payment_terms(payment_terms: str) -> None:
        """Ensure payment terms are one of the supported values."""
        if payment_terms and payment_terms not in SupplierValidator._PAYMENT_TERMS:
            raise SupplierValidationError(
                f"Invalid payment_terms '{payment_terms}'. Must be one of: "
                + ", ".join(sorted(SupplierValidator._PAYMENT_TERMS))
            )

    @staticmethod
    def validate_credit_limit(credit_limit: float) -> None:
        """Ensure a credit limit is not negative."""
        if credit_limit < 0:
            raise SupplierValidationError(
                f"credit_limit cannot be negative: {credit_limit}"
            )

    @staticmethod
    def validate_lead_time_days(lead_time_days: int) -> None:
        """Ensure a lead time is not negative."""
        if lead_time_days < 0:
            raise SupplierValidationError(
                f"lead_time_days cannot be negative: {lead_time_days}"
            )

    @classmethod
    def validate_supplier_data(
        cls,
        *,
        company_name: str,
        email: str = "",
        payment_terms: str = "",
        credit_limit: float = 0.0,
        lead_time_days: int = 0,
    ) -> None:
        """Run all supplier validation rules."""
        cls.validate_company_name(company_name)
        cls.validate_email(email)
        cls.validate_payment_terms(payment_terms)
        cls.validate_credit_limit(credit_limit)
        cls.validate_lead_time_days(lead_time_days)
