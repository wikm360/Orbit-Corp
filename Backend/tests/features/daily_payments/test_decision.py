"""Pure decision engine against the confirmed rules table (R5–R7)."""

from decimal import Decimal

from app.features.daily_payments import decision
from app.features.daily_payments.decision import DecisionInput, decide

CREDIT = ["211238", "211001", "211002"]
DEFAULT = "111904"


def test_single_credit_code_with_balance_wins():
    result = decide(DecisionInput("251001", {"211238": Decimal("0"), "211001": Decimal("5000000")}, "661279"), CREDIT, DEFAULT)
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
