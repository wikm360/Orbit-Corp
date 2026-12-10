"""Pure decision engine against the confirmed rules table (R5–R7)."""

from decimal import Decimal

from app.features.daily_payments import decision
from app.features.daily_payments.decision import DecisionInput, decide

CREDIT = ["211238", "211001", "211002"]
DEFAULT = "111904"


def test_single_credit_code_with_balance_wins():
    result = decide(DecisionInput("251001", {"211238": Decimal("0"), "211001": Decimal("5000000")}, "661279"), CREDIT, DEFAULT)
    assert result.splits == [("211001", Decimal("0"))]
    assert result.moein_code == "211001"
    assert result.level4_code == "251001"
    assert result.level5_code == "661279"
    assert result.flags == []
    assert result.trace["rule"] == "single_credit_code_with_balance"
    assert result.trace["rules_version"] == decision.RULES_VERSION


def test_each_of_the_three_credit_codes_is_selected_when_it_holds_the_balance():
    for code in CREDIT:
        result = decide(DecisionInput("251001", {code: Decimal("-1000")}, None), CREDIT, DEFAULT)
        assert result.moein_code == code
        assert result.level5_code is None and "project_no_code" in result.flags  # R5: empty level 5, no blocker


def test_multiple_balances_largest_wins_with_warning_no_split():
    balances = {"211238": Decimal("1000"), "211001": Decimal("-9000000"), "211002": Decimal("50")}
    result = decide(DecisionInput("251001", balances, None), CREDIT, DEFAULT)
    assert result.moein_code == "211001"  # largest |balance|
    assert "multi_moein_balance" in result.flags
    assert result.trace["rule"] == "largest_balance_of_multiple_credit_codes"


def test_no_credit_balance_falls_back_to_default():
    result = decide(DecisionInput("251001", {c: Decimal("0") for c in CREDIT}, "661070"), CREDIT, DEFAULT)
    assert result.moein_code == DEFAULT
    assert result.level4_code == "251001"  # known person keeps its level 4
    assert result.trace["rule"] == "no_credit_balance_default_moein"
    assert result.trace["observed_balances"] == {c: "0" for c in CREDIT}


def test_missing_balance_entries_count_as_zero():
    result = decide(DecisionInput("251001", {}, None), CREDIT, DEFAULT)
    assert result.moein_code == DEFAULT
    assert result.trace["observed_balances"] == {c: "0" for c in CREDIT}


def test_unmatched_person_default_moein_and_empty_level4():
    result = decide(DecisionInput(None, {}, "661279"), CREDIT, DEFAULT)
    assert result.moein_code == DEFAULT
    assert result.level4_code is None  # R6: no level 4, everything else still filled
    assert result.level5_code == "661279"
    assert "person_unmatched" in result.flags
    assert result.trace["rule"] == "unmatched_person_default_moein"


def test_project_without_code_flags_but_does_not_block():
    result = decide(DecisionInput("251001", {"211238": Decimal("5")}, None), CREDIT, DEFAULT)
    assert result.level5_code is None
    assert "project_no_code" in result.flags
    assert result.moein_code == "211238"  # execution never blocked by a missing project (R5)


def test_trace_carries_balances_and_version():
    balances = {"211238": Decimal("12.5"), "211001": Decimal("0"), "211002": Decimal("0")}
    result = decide(DecisionInput("251001", balances, "661285"), CREDIT, DEFAULT)
    assert result.trace["observed_balances"] == {"211238": "12.5", "211001": "0", "211002": "0"}
    assert result.trace["selected_moein"] == "211238"
    assert result.trace["project_code"] == "661285"


# ---------------------------------------------------------------- settlement split (accountant rule)

def test_amount_within_credit_balance_stays_single():
    """Payment ≤ بستانکار balance → whole amount on the 211 code (partial settlement)."""
    result = decide(
        DecisionInput("251001", {"211238": Decimal("-8000000")}, "661279", amount=Decimal("5000000")),
        CREDIT,
        DEFAULT,
    )
    assert result.moein_code == "211238"
    assert result.splits == [("211238", Decimal("5000000"))]
    assert "moein_split" not in result.flags


def test_amount_exceeding_credit_balance_splits_into_prepayment():
    """Payment > بستانکار balance → balance portion on 211 + remainder as پیش‌پرداخت on 111904.
    Real case: جهاندار has 2,110,000,000 بستانکار on 211238; paying 21,100,000,000 splits."""
    balance = Decimal("-2110000000")
    amount = Decimal("21100000000")
    result = decide(DecisionInput("251001", {"211238": balance}, "661279", amount=amount), CREDIT, DEFAULT)
    assert result.splits == [
        ("211238", Decimal("2110000000")),
        ("111904", Decimal("18990000000")),
    ]
    assert sum(amount for _m, amount in result.splits) == amount  # split conserves the payment exactly
    assert "moein_split" in result.flags
    assert result.trace["credit_balance_absorbed"] == "2110000000"
    assert result.trace["prepayment_remainder"] == "18990000000"


def test_debit_side_credit_balance_absorbs_nothing():
    """A بدهکار balance (net > 0) on the 211 code absorbs nothing — R7 single line stays."""
    result = decide(
        DecisionInput("251001", {"211238": Decimal("5000000")}, None, amount=Decimal("7000000")),
        CREDIT,
        DEFAULT,
    )
    assert result.moein_code == "211238"
    assert result.splits == [("211238", Decimal("7000000"))]
    assert "moein_split" not in result.flags


def test_split_sums_always_equal_amount():
    from decimal import Decimal as D
    result = decide(
        DecisionInput("251001", {"211001": D("-1")}, None, amount=D("999999999999")),
        CREDIT,
        DEFAULT,
    )
    assert sum(a for _m, a in result.splits) == D("999999999999")


# ---------------------------------------------------------------- tanhoh (petty-cash custodian)

def test_tanhoh_holder_gets_fixed_moein_and_skips_settlement_flow():
    """A matched petty-cash custodian books on 111003 regardless of any 211 balances."""
    result = decide(
        DecisionInput("200153", {"211238": Decimal("-2110000000")}, "661265", amount=Decimal("5000000"), is_tanhoh=True),
        CREDIT,
        DEFAULT,
        tanhoh_moein="111003",
    )
    assert result.moein_code == "111003"
    assert result.splits == [("111003", Decimal("5000000"))]
    assert "tanhoh_moein" in result.flags and "moein_split" not in result.flags
    assert result.trace["rule"] == "tanhoh_account_fixed_moein"
    assert result.level4_code == "200153" and result.level5_code == "661265"


def test_non_tanhoh_person_ignores_tanhoh_moein():
    result = decide(
        DecisionInput("251001", {"211238": Decimal("-2110000000")}, None, amount=Decimal("21100000000"), is_tanhoh=False),
        CREDIT,
        DEFAULT,
        tanhoh_moein="111003",
    )
    assert result.moein_code == "211238"  # regular settlement flow unchanged
    assert [m for m, _a in result.splits] == ["211238", "111904"]
