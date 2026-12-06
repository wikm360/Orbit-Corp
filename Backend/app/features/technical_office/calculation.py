from decimal import Decimal, ROUND_HALF_UP


def compute_income_amounts(
    gross: Decimal,
    insurance_rate: Decimal,
    goodwork_rate: Decimal,
    commitment_rate: Decimal,
    advance_amount: Decimal,
    vat_rate: Decimal,
) -> dict[str, Decimal]:
    """Compute income deductions using whole-rial ROUND_HALF_UP rounding."""
    def percent(rate: Decimal) -> Decimal:
        return (gross * rate / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    insurance = percent(insurance_rate)
    goodwork = percent(goodwork_rate)
    commitment = percent(commitment_rate)
    vat = percent(vat_rate)
    net_paid = gross - insurance - goodwork - commitment - advance_amount
    return {
        "insurance_amount": insurance,
        "goodwork_amount": goodwork,
        "commitment_amount": commitment,
        "net_paid_amount": net_paid,
        "vat_amount": vat,
        "net_receivable_amount": net_paid + vat,
    }
