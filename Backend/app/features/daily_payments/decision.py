"""Voucher decision engine — pure functions, no DB/IO (testable against the full rules table).

Implements the confirmed rules R5–R7:
- level 5 = project mapping code; a project without mapping stays empty and only flags a warning,
- level 4 = the matched person's tafsili code; an unmatched person gets the default moein and an empty level 4,
- moein: first among the credit codes (211238, 211001, 211002) that carries a balance; when more than one
  has a balance the largest |balance| wins with a `multi_moein_balance` warning (no multi-row split in this
  version); when none does, the default (111904) is used.
Every decision records which rule fired plus the observed balances in `decision_trace` (audit pattern of
volume_report's `catalog_version`).
"""

from dataclasses import dataclass, field
from decimal import Decimal

RULES_VERSION = "dp-rules-1"

FLAG_PERSON_UNMATCHED = "person_unmatched"
FLAG_MULTI_MOEIN = "multi_moein_balance"
FLAG_PROJECT_NO_CODE = "project_no_code"


@dataclass
class DecisionInput:
    level4_code: str | None  # None = person not matched
    balances: dict[str, Decimal] = field(default_factory=dict)  # sl_code → net balance of the matched person
    project_code: str | None = None


@dataclass
class Decision:
    moein_code: str
    level4_code: str | None
    level5_code: str | None
    flags: list[str]
    trace: dict


def decide(data: DecisionInput, credit_codes: list[str], default_moein: str) -> Decision:
    flags: list[str] = []
    trace: dict = {"rules_version": RULES_VERSION, "credit_codes": list(credit_codes)}

    if not data.level4_code:
        # R6: unmatched person → default moein, empty level 4, everything else still filled.
        flags.append(FLAG_PERSON_UNMATCHED)
        trace["rule"] = "unmatched_person_default_moein"
        trace["selected_moein"] = default_moein
        return _finish(default_moein, None, data.project_code, flags, trace)

    observed = {code: data.balances.get(code, Decimal("0")) for code in credit_codes}
    trace["observed_balances"] = {code: str(balance) for code, balance in observed.items()}
    with_balance = {code: balance for code, balance in observed.items() if balance != 0}

    if len(with_balance) == 1:
        selected = next(iter(with_balance))
        trace["rule"] = "single_credit_code_with_balance"
    elif len(with_balance) > 1:
        # Exceptional case (confirmed default): largest balance wins + warning; no multi-row split here.
        selected = max(with_balance, key=lambda code: abs(with_balance[code]))
        flags.append(FLAG_MULTI_MOEIN)
        trace["rule"] = "largest_balance_of_multiple_credit_codes"
    else:
        selected = default_moein
        trace["rule"] = "no_credit_balance_default_moein"

    trace["selected_moein"] = selected
    return _finish(selected, data.level4_code, data.project_code, flags, trace)


def _finish(moein: str, level4: str | None, project_code: str | None, flags: list[str], trace: dict) -> Decision:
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
    )
