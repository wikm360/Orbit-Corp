"""Golden calculation example (spec section 7) plus edge cases of `compute_income_amounts`."""

from decimal import Decimal

from app.features.technical_office.calculation import compute_income_amounts


def _compute(gross, ir="1.6", gw="10", cm="0", adv="0", vat="10"):
    return compute_income_amounts(*(Decimal(str(v)) for v in (gross, ir, gw, cm, adv, vat)))


def test_golden_example_from_sample_letter():
    # gross = 67,406,063,782 — the exact numbers of the sample income letter (بم - زاهدان - میرجاوه).
    amounts = _compute("67406063782")
    assert amounts["insurance_amount"] == Decimal("1078497021")
    assert amounts["goodwork_amount"] == Decimal("6740606378")
    assert amounts["commitment_amount"] == Decimal("0")
    assert amounts["net_paid_amount"] == Decimal("59586960383")
    assert amounts["vat_amount"] == Decimal("6740606378")
    assert amounts["net_receivable_amount"] == Decimal("66327566761")


def test_rounding_is_half_up_to_whole_rials():
    # 0.5 rial rounds up (ROUND_HALF_UP), not to even.
    amounts = _compute("100", ir="0.5")  # 0.5 rial
    assert amounts["insurance_amount"] == Decimal("1")
    amounts = _compute("25", ir="6")  # 1.5 rial
    assert amounts["insurance_amount"] == Decimal("2")


def test_zero_gross_yields_zero_amounts():
    amounts = _compute("0")
    assert all(amounts[key] == Decimal("0") for key in amounts)


def test_zero_rates_and_fixed_advance():
    amounts = _compute("1000", ir="0", gw="0", cm="0", adv="120", vat="0")
    assert amounts["net_paid_amount"] == Decimal("880")
    assert amounts["net_receivable_amount"] == Decimal("880")


def test_advance_is_not_derived_from_gross():
    # advance is a fixed deduction: it subtracts from net paid but never scales with gross.
    amounts = _compute("1000", adv="300", vat="0", ir="0", gw="0", cm="0")
    assert amounts["net_paid_amount"] == Decimal("700")
    amounts = _compute("2000", adv="300", vat="0", ir="0", gw="0", cm="0")
    assert amounts["net_paid_amount"] == Decimal("1700")
