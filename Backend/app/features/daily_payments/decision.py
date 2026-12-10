"""Voucher decision engine — pure functions, no DB/IO (testable against the full rules table).

Implements the confirmed rules R5–R7 plus the accountant's settlement-split rule:
- level 5 = project mapping code (or the auto-searched 66xxxx code); a project without one stays empty
  and only flags a warning,
- level 4 = the matched person's tafsili code; an unmatched person gets the default moein and an empty
  level 4,
- moein: first among the credit codes (211238, 211001, 211002) that carries a balance; when more than one
  has a balance the largest |balance| wins with a `multi_moein_balance` warning (no multi-code split here),
- **settlement split**: the person's بستانکار (credit-side) balance on the selected 211 code can only
  absorb that much of the payment; when the paid amount exceeds it the voucher is split — the balance
  portion stays on the 211 code and the remainder is booked as پیش‌پرداخت on the default (111904) code.
  A بدهکار (debit-side) 211 balance absorbs nothing (single line, unchanged R7 behaviour).
Every decision records which rule fired plus the observed balances in `decision_trace` (audit pattern of
volume_report's `catalog_version`).
"""

from dataclasses import dataclass, field
from decimal import Decimal

RULES_VERSION = "dp-rules-2"

FLAG_PERSON_UNMATCHED = "person_unmatched"
FLAG_MULTI_MOEIN = "multi_moein_balance"
FLAG_PROJECT_NO_CODE = "project_no_code"
FLAG_MOEIN_SPLIT = "moein_split"
FLAG_TANHOH_MOEIN = "tanhoh_moein"


@dataclass
class DecisionInput:
    level4_code: str | None  # None = person not matched
    balances: dict[str, Decimal] = field(default_factory=dict)  # sl_code → net balance of the matched person
    project_code: str | None = None
    amount: Decimal = Decimal("0")  # the row's payment amount (needed by the settlement-split rule)
    is_tanhoh: bool = False  # matched person is a petty-cash custodian → fixed tanhoh moein, no settlement flow


@dataclass
class Decision:
    moein_code: str  # primary moein (the first split's moein)
    level4_code: str | None
    level5_code: str | None
    flags: list[str]
    trace: dict
    # One entry per voucher line this row produces: (moein_code, debit_amount). No split → single entry
    # totalling exactly the row amount; with a settlement split → credit-balance line + prepayment line.
    splits: list[tuple[str, Decimal]] = field(default_factory=list)


def decide(data: DecisionInput, credit_codes: list[str], default_moein: str, tanhoh_moein: str = "111003") -> Decision:
    flags: list[str] = []
    trace: dict = {"rules_version": RULES_VERSION, "credit_codes": list(credit_codes)}

    if data.level4_code and data.is_tanhoh:
        # Petty-cash custodian: replenishing their tanhoh books on the tanhoh moein — never a 211
        # settlement or a 111904 prepayment, regardless of any balances the person also carries.
        flags.append(FLAG_TANHOH_MOEIN)
        trace["rule"] = "tanhoh_account_fixed_moein"
        trace["selected_moein"] = tanhoh_moein
        splits = [(tanhoh_moein, data.amount)]
        trace["splits"] = [[tanhoh_moein, str(data.amount)]]
        return _finish(tanhoh_moein, data.level4_code, data.project_code, flags, trace, splits)

    if not data.level4_code:
        # R6: unmatched person → default moein, empty level 4, everything else still filled.
        flags.append(FLAG_PERSON_UNMATCHED)
        trace["rule"] = "unmatched_person_default_moein"
        trace["selected_moein"] = default_moein
        splits = [(default_moein, data.amount)]
        trace["splits"] = [[default_moein, str(data.amount)]]
        return _finish(default_moein, None, data.project_code, flags, trace, splits)

    observed = {code: data.balances.get(code, Decimal("0")) for code in credit_codes}
    trace["observed_balances"] = {code: str(balance) for code, balance in observed.items()}
    with_balance = {code: balance for code, balance in observed.items() if balance != 0}

    if len(with_balance) == 1:
        selected = next(iter(with_balance))
        trace["rule"] = "single_credit_code_with_balance"
    elif len(with_balance) > 1:
        # Exceptional case (confirmed default): largest balance wins + warning; no multi-code split here.
        selected = max(with_balance, key=lambda code: abs(with_balance[code]))
        flags.append(FLAG_MULTI_MOEIN)
        trace["rule"] = "largest_balance_of_multiple_credit_codes"
    else:
        selected = None
        trace["rule"] = "no_credit_balance_default_moein"

    if selected is None:
        trace["selected_moein"] = default_moein
        splits = [(default_moein, data.amount)]
        trace["splits"] = [[default_moein, str(data.amount)]]
        return _finish(default_moein, data.level4_code, data.project_code, flags, trace, splits)

    trace["selected_moein"] = selected
    # Settlement split (accountant's rule): the person's بستانکار balance on the selected 211 code absorbs
    # at most that much of the payment; the remainder is پیش‌پرداخت on the default code. net_debit < 0 =
    # بستانکار (we owe them); net > 0 (بدهکار) absorbs nothing and R7 stays single-line.
    credit_balance = max(Decimal("0"), -observed[selected])
    if data.amount > credit_balance > 0:
        remainder = data.amount - credit_balance
        splits = [(selected, credit_balance), (default_moein, remainder)]
        flags.append(FLAG_MOEIN_SPLIT)
        trace["rule"] = "credit_settlement_split_with_prepayment_remainder"
        trace["credit_balance_absorbed"] = str(credit_balance)
        trace["prepayment_remainder"] = str(remainder)
    else:
        splits = [(selected, data.amount)]
    trace["splits"] = [[moein, str(amount)] for moein, amount in splits]
    return _finish(selected, data.level4_code, data.project_code, flags, trace, splits)


def _finish(
    moein: str,
    level4: str | None,
    project_code: str | None,
    flags: list[str],
    trace: dict,
    splits: list[tuple[str, Decimal]],
) -> Decision:
    if not project_code:
        # R5: missing project mapping never blocks the run; level 5 stays empty.
        flags.append(FLAG_PROJECT_NO_CODE)
        trace["project_code"] = None
    else:
        trace["project_code"] = project_code
    return Decision(
        moein_code=moein,
        level4_code=level4,
        level5_code=project_code,
        flags=flags,
        trace=trace,
        splits=splits,
    )
