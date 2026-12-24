"""Voucher decision engine for daily expenses — pure functions, no DB/IO (tested against the full rule table).

Shape of a real expense voucher (measured on the Rahkaran ledger, see `.agents/flows/daily-expenses.md`):

    DEBIT  one line per invoice : moein = expense moein (1117xx) · level 4 = PROJECT (66xxxx) · level 5 = the VENDOR
                                  (shop / invoice stamp) when one was spoken and found, else the person
    CREDIT one line per person   : level 4 = the PERSON · level 5 = PROJECT  — (level 4/5 are swapped vs the debit side)

Credit-side rule (accountant's instruction, confirmed on 3 897 real vouchers — 98% prepayment rule, 99.9% code rule):
  1. the person is a petty-cash (تنخواه) holder        → the whole amount on 111003
  2. else the person's PREPAYMENT (debit balance on 111904) is consumed first, up to the amount
  3. the remainder goes to a 211 payable code: the one carrying a credit balance (largest if several, flagged);
     else the code the person was last credited on; else the default (211238 — 97% of persons with no history)
It is the mirror of the daily-payments settlement split. The prepayment balance is CONSUMED across the invoices of one
voucher in order, so one prepayment can never be spent twice.
"""

from dataclasses import dataclass, field
from decimal import Decimal

RULES_VERSION = "de-rules-1"

FLAG_PERSON_UNMATCHED = "person_unmatched"
FLAG_PROJECT_NO_CODE = "project_no_code"
FLAG_EQUIPMENT_UNRESOLVED = "equipment_unresolved"
FLAG_TANHOH = "tanhoh_moein"
FLAG_PREPAYMENT = "prepayment_applied"
FLAG_MULTI_MOEIN = "multi_moein_balance"
FLAG_NO_EXPENSE_MOEIN = "expense_unclassified"


@dataclass
class EntryInput:
    entry_no: int
    amount: Decimal
    expense_moein: str | None
    l5_kind: str = "person"  # person | equipment
    project_code: str | None = None
    payee_code: str | None = None  # level-4 code of the matched person; None = unmatched
    vendor_code: str | None = None  # the spoken shop's account: level 5 of the debit line when found (beats the payee)
    payee_key: str = ""  # grouping key for the credit side (the code, or the normalized name when unmatched)
    is_tanhoh: bool = False
    description: str = ""
    flags: list[str] = field(default_factory=list)


@dataclass
class PersonLedger:
    """What Rahkaran says about one person right now."""

    nets: dict[str, Decimal] = field(default_factory=dict)  # sl_code → net debit (debit − credit); <0 = we owe them
    last_credit_code: str | None = None  # the 211 code of their most recent credit line


@dataclass
class Line:
    side: str  # debit | credit
    moein_code: str
    level4_code: str | None
    level5_code: str | None
    amount: Decimal
    description: str
    flags: list[str]
    trace: dict
    entry_no: int | None = None  # debit lines only

    @property
    def debit(self) -> Decimal:
        return self.amount if self.side == "debit" else Decimal("0")

    @property
    def credit(self) -> Decimal:
        return self.amount if self.side == "credit" else Decimal("0")


def select_payable_code(
    ledger: PersonLedger, credit_codes: list[str], default_code: str
) -> tuple[str, str, list[str]]:
    """The 211 code to credit: code with a credit balance → last used code → default. Returns (code, rule, flags)."""
    owed = {c: -ledger.nets.get(c, Decimal("0")) for c in credit_codes if ledger.nets.get(c, Decimal("0")) < 0}
    if len(owed) == 1:
        return next(iter(owed)), "credit_balance_code", []
    if len(owed) > 1:
        return max(owed, key=lambda c: owed[c]), "largest_credit_balance_code", [FLAG_MULTI_MOEIN]
    if ledger.last_credit_code:
        return ledger.last_credit_code, "last_used_payable_code", []
    return default_code, "default_payable_code", []


def decide_voucher(
    entries: list[EntryInput],
    ledgers: dict[str, PersonLedger],
    header_description: str,
    *,
    prepayment_moein: str,
    tanhoh_moein: str,
    credit_codes: list[str],
    default_credit_moein: str,
) -> list[Line]:
    """Debit lines in entry order, then the credit lines (grouped by person × project, first-appearance order)."""
    lines: list[Line] = []
    for e in entries:
        flags = list(e.flags)
        level5: str | None = None
        l5_source = e.l5_kind
        if e.l5_kind == "equipment":
            flags.append(FLAG_EQUIPMENT_UNRESOLVED)  # v1: the machine cost-center is chosen by the user in Rahkaran
        elif e.vendor_code:
            level5, l5_source = e.vendor_code, "vendor"  # accountants' rule: the shop/stamp first
        elif e.payee_code:
            level5, l5_source = e.payee_code, "payee"
        else:
            flags.append(FLAG_PERSON_UNMATCHED)
        if not e.project_code:
            flags.append(FLAG_PROJECT_NO_CODE)
        moein = e.expense_moein or ""
        if not moein:
            flags.append(FLAG_NO_EXPENSE_MOEIN)
        lines.append(
            Line(
                side="debit",
                moein_code=moein,
                level4_code=e.project_code,
                level5_code=level5,
                amount=e.amount,
                description=e.description,
                flags=sorted(set(flags)),
                trace={"rules_version": RULES_VERSION, "rule": "expense_debit", "l5_kind": e.l5_kind, "l5_source": l5_source},
                entry_no=e.entry_no,
            )
        )

    # Prepayment left per person, consumed in voucher order.
    prepaid_left = {
        key: max(Decimal("0"), ledger.nets.get(prepayment_moein, Decimal("0"))) for key, ledger in ledgers.items()
    }
    groups: dict[tuple[str, str | None], list[EntryInput]] = {}
    for e in entries:
        groups.setdefault((e.payee_key, e.project_code), []).append(e)

    for (payee_key, project_code), members in groups.items():
        total = sum((m.amount for m in members), Decimal("0"))
        first = members[0]
        base_trace = {"rules_version": RULES_VERSION, "entries": [m.entry_no for m in members], "total": str(total)}
        project_flags = [] if project_code else [FLAG_PROJECT_NO_CODE]
        if not first.payee_code:
            # Unknown person: no balances to consult → the default payable moein, empty level 4, flagged.
            lines.append(
                Line("credit", default_credit_moein, None, project_code, total, header_description,
                     sorted({FLAG_PERSON_UNMATCHED, *project_flags}),
                     {**base_trace, "rule": "unmatched_person_default_credit"})
            )
            continue
        ledger = ledgers.get(first.payee_code, PersonLedger())
        if first.is_tanhoh:
            lines.append(
                Line("credit", tanhoh_moein, first.payee_code, project_code, total, header_description,
                     sorted({FLAG_TANHOH, *project_flags}), {**base_trace, "rule": "tanhoh_holder_fixed_moein"})
            )
            continue
        prepaid = prepaid_left.get(first.payee_code, Decimal("0"))
        used = min(total, prepaid) if prepaid > 0 else Decimal("0")
        remainder = total - used
        if used > 0:
            prepaid_left[first.payee_code] = prepaid - used
            lines.append(
                Line("credit", prepayment_moein, first.payee_code, project_code, used, header_description,
                     sorted({FLAG_PREPAYMENT, *project_flags}),
                     {**base_trace, "rule": "prepayment_first", "prepayment_before": str(prepaid),
                      "prepayment_used": str(used)})
            )
        if remainder > 0:
            code, rule, extra = select_payable_code(ledger, credit_codes, default_credit_moein)
            lines.append(
                Line("credit", code, first.payee_code, project_code, remainder, header_description,
                     sorted({*extra, *project_flags}),
                     {**base_trace, "rule": f"payable_remainder:{rule}",
                      "observed_nets": {c: str(ledger.nets.get(c, Decimal("0"))) for c in credit_codes},
                      "last_credit_code": ledger.last_credit_code})
            )
    return lines


def is_balanced(lines: list[Line]) -> bool:
    return sum((l.debit for l in lines), Decimal("0")) == sum((l.credit for l in lines), Decimal("0"))
