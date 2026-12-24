"""Credit/debit decision rules (pure) — the accountant's rules, each verified against real Rahkaran vouchers."""

from decimal import Decimal as D

from app.features.daily_expenses.decision import EntryInput, PersonLedger, decide_voucher, is_balanced, select_payable_code

CREDIT = ["211238", "211001", "211002"]
KW = dict(prepayment_moein="111904", tanhoh_moein="111003", credit_codes=CREDIT, default_credit_moein="211238")


def entry(no=1, amount="100", moein="111751", payee="204611", project="661279", tanhoh=False, kind="person", **kw):
    return EntryInput(entry_no=no, amount=D(amount), expense_moein=moein, l5_kind=kind, project_code=project,
                      payee_code=payee, payee_key=payee or "x", is_tanhoh=tanhoh, description=f"d{no}", **kw)


def run(entries, ledgers=None, header="H"):
    return decide_voucher(entries, ledgers or {}, header, **KW)


def credits(lines):
    return [(l.moein_code, l.credit) for l in lines if l.side == "credit"]


def test_levels_are_swapped_between_debit_and_credit():
    lines = run([entry()])
    debit, credit = lines
    assert (debit.side, debit.moein_code, debit.level4_code, debit.level5_code) == ("debit", "111751", "661279", "204611")
    assert (credit.side, credit.level4_code, credit.level5_code) == ("credit", "204611", "661279")  # person ↔ project
    assert is_balanced(lines)


def test_no_balance_no_history_defaults_to_211238():
    assert credits(run([entry()])) == [("211238", D("100"))]


def test_prepayment_is_consumed_first_then_211():
    ledger = {"204611": PersonLedger(nets={"111904": D("40")})}
    assert credits(run([entry(amount="100")], ledger)) == [("111904", D("40")), ("211238", D("60"))]


def test_prepayment_larger_than_invoice_covers_all():
    ledger = {"204611": PersonLedger(nets={"111904": D("500")})}
    assert credits(run([entry(amount="100")], ledger)) == [("111904", D("100"))]


def test_credit_prepayment_balance_is_ignored():
    # a CREDIT balance on 111904 (negative net) is not a prepayment
    ledger = {"204611": PersonLedger(nets={"111904": D("-50")})}
    assert credits(run([entry()], ledger)) == [("211238", D("100"))]


def test_prepayment_is_never_spent_twice_across_invoices():
    ledger = {"204611": PersonLedger(nets={"111904": D("100")})}
    lines = run([entry(1, "60", project="A"), entry(2, "70", project="B")], ledger)
    assert credits(lines) == [("111904", D("60")), ("111904", D("40")), ("211238", D("30"))]
    assert is_balanced(lines)


def test_same_person_and_project_become_one_credit_line_group():
    ledger = {"204611": PersonLedger(nets={"111904": D("100")})}
    lines = run([entry(1, "60"), entry(2, "70")], ledger)
    assert credits(lines) == [("111904", D("100")), ("211238", D("30"))]
    assert sum(1 for l in lines if l.side == "debit") == 2  # one debit line per invoice


def test_payable_code_prefers_balance_then_history_then_default():
    own = PersonLedger(nets={"211001": D("-900")}, last_credit_code="211002")
    assert select_payable_code(own, CREDIT, "211238") == ("211001", "credit_balance_code", [])
    multi = PersonLedger(nets={"211001": D("-900"), "211002": D("-100")})
    code, rule, flags = select_payable_code(multi, CREDIT, "211238")
    assert code == "211001" and flags == ["multi_moein_balance"]
    assert select_payable_code(PersonLedger(last_credit_code="211002"), CREDIT, "211238")[0] == "211002"
    assert select_payable_code(PersonLedger(), CREDIT, "211238") == ("211238", "default_payable_code", [])
    # a DEBIT balance on a 211 code means they owe us — not a credit balance
    assert select_payable_code(PersonLedger(nets={"211001": D("500")}), CREDIT, "211238")[0] == "211238"


def test_tanhoh_holder_is_credited_on_111003_and_ignores_balances():
    ledger = {"204060": PersonLedger(nets={"111904": D("999"), "211238": D("-999")})}
    lines = run([entry(1, "30", payee="204060", tanhoh=True), entry(2, "70", payee="204060", tanhoh=True)], ledger)
    assert credits(lines) == [("111003", D("100"))]  # ONE credit line for the whole voucher, like the real tanhoh vouchers
    assert "tanhoh_moein" in lines[-1].flags
    assert [(l.level4_code, l.level5_code) for l in lines if l.side == "debit"] == [("661279", "204060")] * 2


def test_unmatched_person_gets_default_credit_without_level4():
    lines = run([entry(payee=None)])
    debit, credit = lines
    assert debit.level5_code is None and "person_unmatched" in debit.flags
    assert (credit.moein_code, credit.level4_code, credit.level5_code) == ("211238", None, "661279")
    assert "person_unmatched" in credit.flags


def test_equipment_moeins_leave_level5_empty_and_flagged():
    debit = run([entry(moein="111780", kind="equipment")])[0]
    assert debit.level5_code is None and "equipment_unresolved" in debit.flags


def test_vendor_account_takes_level5_of_the_debit_but_the_credit_stays_the_person():
    debit, credit = run([entry(vendor_code="208100")])
    assert debit.level5_code == "208100" and debit.trace["l5_source"] == "vendor" and "person_unmatched" not in debit.flags
    assert (credit.level4_code, credit.level5_code) == ("204611", "661279")
    assert run([entry()])[0].trace["l5_source"] == "payee"  # no vendor found → the previous behaviour


def test_vendor_without_a_matched_payee_still_fills_the_debit_level5():
    debit, credit = run([entry(payee=None, vendor_code="208100")])
    assert debit.level5_code == "208100" and "person_unmatched" not in debit.flags
    assert "person_unmatched" in credit.flags  # the creditor is still unknown


def test_equipment_ignores_the_vendor():
    debit = run([entry(moein="111780", kind="equipment", vendor_code="208100")])[0]
    assert debit.level5_code is None and "equipment_unresolved" in debit.flags


def test_missing_project_is_flagged_not_blocking():
    lines = run([entry(project=None)])
    assert all(l.level4_code != "None" for l in lines)
    assert "project_no_code" in lines[0].flags and "project_no_code" in lines[1].flags
    assert lines[0].level4_code is None and lines[1].level5_code is None


def test_two_payees_get_separate_credit_lines_and_stay_balanced():
    lines = run([entry(1, "100", payee="A1"), entry(2, "50", payee="B2")])
    assert credits(lines) == [("211238", D("100")), ("211238", D("50"))]
    assert is_balanced(lines)


def test_decision_trace_records_the_rule():
    lines = run([entry()], {"204611": PersonLedger(nets={"111904": D("10")})})
    rules = [l.trace["rule"] for l in lines if l.side == "credit"]
    assert rules == ["prepayment_first", "payable_remainder:default_payable_code"]
    assert lines[-1].trace["rules_version"].startswith("de-rules")
