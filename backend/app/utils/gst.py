from dataclasses import dataclass
from decimal import Decimal
from typing import Optional


@dataclass
class GstLineBreakdown:
    taxable_amount: Decimal
    discount_amount: Decimal
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    line_total: Decimal


def resolve_supply_type(company_state_code: Optional[str], party_state_code: Optional[str]) -> str:
    """Return INTRA_STATE when both state codes match or party state is unspecified; else INTER_STATE."""
    if not company_state_code or not party_state_code:
        return "INTRA_STATE"
    return "INTRA_STATE" if company_state_code.strip() == party_state_code.strip() else "INTER_STATE"


def calculate_gst_line(
    *,
    quantity: Decimal,
    unit_price: Decimal,
    discount_percent: Decimal = Decimal("0.00"),
    gst_rate: Decimal = Decimal("18.00"),
    supply_type: str = "INTRA_STATE",
) -> GstLineBreakdown:
    gross = (Decimal(str(quantity)) * Decimal(str(unit_price))).quantize(Decimal("0.01"))
    discount_amt = (gross * Decimal(str(discount_percent)) / Decimal("100")).quantize(Decimal("0.01"))
    taxable = (gross - discount_amt).quantize(Decimal("0.01"))
    total_tax = (taxable * Decimal(str(gst_rate)) / Decimal("100")).quantize(Decimal("0.01"))

    if supply_type == "INTER_STATE":
        cgst = Decimal("0.00")
        sgst = Decimal("0.00")
        igst = total_tax
    else:
        cgst = (total_tax / Decimal("2")).quantize(Decimal("0.01"))
        sgst = (total_tax - cgst).quantize(Decimal("0.01"))
        igst = Decimal("0.00")

    line_total = (taxable + cgst + sgst + igst).quantize(Decimal("0.01"))
    return GstLineBreakdown(
        taxable_amount=taxable,
        discount_amount=discount_amt,
        cgst_amount=cgst,
        sgst_amount=sgst,
        igst_amount=igst,
        line_total=line_total,
    )
