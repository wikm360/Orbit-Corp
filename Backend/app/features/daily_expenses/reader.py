"""Rahkaran reads that only the expenses flow needs, on top of the shared `RahkaranReader` (same read-only
connection, same hard rules: SELECT-only on `ai.*`, bulk queries with bound parameters, person names never inside
SQL, never written to logs). Every method is one query for the whole batch and is cached per run."""

import re
from collections import Counter

from app.features.daily_payments import rahkaran
from app.features.daily_payments.rahkaran import RahkaranReader, _in_placeholders, _query
from app.features.technical_office.jalali import to_jalali

# The expense moeins a person's own history used on the DEBIT side (level 5 = the person, counterparty = the person).
SQL_PERSON_EXPENSE_MOEINS = """
SELECT counterparty_dl_code, sl_code, COUNT_BIG(*) AS hits
FROM ai.ledger_lines
WHERE counterparty_dl_code IN ({code_ph}) AND is_valid_for_reports = 1 AND debit > 0 AND sl_code LIKE '1117%'
GROUP BY counterparty_dl_code, sl_code
"""
# The payable (211…) code of the person's most recent credit line — used when they carry no balance on any 211 code.
SQL_LAST_PAYABLE_CODE = """
SELECT counterparty_dl_code, sl_code
FROM (
    SELECT counterparty_dl_code, sl_code,
           ROW_NUMBER() OVER (PARTITION BY counterparty_dl_code
                              ORDER BY voucher_date DESC, voucher_sequence DESC, line_id DESC) AS rn
    FROM ai.ledger_lines
    WHERE counterparty_dl_code IN ({code_ph}) AND is_valid_for_reports = 1 AND credit > 0 AND sl_code IN ({sl_ph})
) ranked
WHERE rn = 1
"""
# Where the person has been working lately (last 6 months): contract cost-centers by voucher count.
SQL_RECENT_PROJECTS = """
SELECT counterparty_dl_code, contract_dl_code, MAX(contract_name) AS contract_name, COUNT_BIG(*) AS hits
FROM ai.ledger_lines
WHERE counterparty_dl_code IN ({code_ph}) AND is_valid_for_reports = 1 AND contract_dl_code IS NOT NULL
  AND voucher_date >= DATEADD(month, -6, GETDATE())
GROUP BY counterparty_dl_code, contract_dl_code
"""
# How the accountants themselves wrote each petty-cash holder after « = » in their descriptions (last 18 months).
SQL_TANHOH_DISPLAY = """
SELECT counterparty_dl_code, line_description
FROM ai.ledger_lines
WHERE counterparty_dl_code IN ({code_ph}) AND is_valid_for_reports = 1 AND credit > 0 AND sl_code = '111003'
  AND CHARINDEX(N'= ', line_description) > 0 AND voucher_date >= DATEADD(month, -18, GETDATE())
"""
# Date of the LAST «سند عطف» (accountant's rule): the voucher with the highest permanent serial (voucher_sequence = the
# «عطف» number descriptions quote, e.g. «عطف 11529/1405») of the latest fiscal year — NOT the newest calendar date
# (measured: the highest serial can carry an older date than the newest-dated voucher).
SQL_LAST_VOUCHER_DATE = """
SELECT TOP 1 voucher_date AS last_date
FROM ai.ledger_lines
WHERE is_valid_for_reports = 1
ORDER BY fiscal_year DESC, voucher_sequence DESC
"""
# Who was PAID with a description that quotes the shop's words («پرداخت … به نام X ( نمایندگی زمزم و بهنوش )»): a debit on a
# payable (211…) or the prepayment account is a payment TO that counterparty. Patterns are bound parameters.
SQL_VENDOR_PAYMENTS = """
SELECT TOP 15 l.counterparty_dl_code, COUNT_BIG(*) AS hits
FROM ai.ledger_lines l
WHERE l.is_valid_for_reports = 1 AND l.counterparty_dl_code IS NOT NULL AND l.debit > 0
  AND (l.sl_code LIKE '211%' OR l.sl_code = '111904') AND {conditions}
GROUP BY l.counterparty_dl_code
ORDER BY COUNT_BIG(*) DESC
"""
_SHORT_STYLE = re.compile(r"^[^\s\-]+ ?- ?[^\s\-]+$")  # «کریمی-شهابی» — one word either side of the dash


def pick_display_name(suffixes: Counter) -> str | None:
    """The accountants' own short form for a holder: the most used «A-B» style suffix, else the most used suffix."""
    if not suffixes:
        return None
    short = [(s, n) for s, n in suffixes.most_common() if _SHORT_STYLE.match(s)]
    return (short or suffixes.most_common())[0][0]


class ExpenseReader(RahkaranReader):
    def __init__(self) -> None:
        super().__init__()
        self._expense_moeins: dict[str, Counter] = {}
        self._last_payable: dict[str, str | None] = {}
        self._recent_projects: dict[str, list[tuple[str, str, int]]] = {}
        self._display: dict[str, str | None] = {}
        self._last_date: str | None = None
        self._last_date_read = False

    async def vendor_payment_evidence(self, tokens: list[str]) -> list[tuple[str, int]]:
        """[(account code, payments quoting ALL tokens)] — the slow description scan, run only for shops no title explains."""
        if not tokens:
            return []
        conditions = " AND ".join(["CHARINDEX(%s, l.line_description + ' ' + l.voucher_description) > 0"] * len(tokens))
        rows = await _query(SQL_VENDOR_PAYMENTS.format(conditions=conditions), tuple(tokens), 15)
        return [(str(r["counterparty_dl_code"]).strip(), int(r.get("hits") or 0)) for r in rows]

    async def last_voucher_date(self) -> str | None:
        """Jalali yyyy/mm/dd of the last «سند عطف» (highest serial of the latest fiscal year) — the new voucher's date."""
        if not self._last_date_read:
            rows = await _query(SQL_LAST_VOUCHER_DATE, (), 1)
            value = rows[0].get("last_date") if rows else None
            if value is not None:
                jy, jm, jd = to_jalali(value.date() if hasattr(value, "date") else value)
                self._last_date = f"{jy:04d}/{jm:02d}/{jd:02d}"
            self._last_date_read = True
        return self._last_date

    async def tanhoh_display_names(self, dl_codes: list[str]) -> dict[str, str]:
        """code → the short name accountants write after « = » for this petty-cash holder (one bulk query, cached)."""
        missing = [c for c in dl_codes if c not in self._display]
        if missing:
            rows = await _query(SQL_TANHOH_DISPLAY.format(code_ph=_in_placeholders(missing)), tuple(missing), 20000)
            per: dict[str, Counter] = {c: Counter() for c in missing}
            for r in rows:
                suffix = str(r.get("line_description") or "").rsplit("= ", 1)[-1].strip()
                if 3 <= len(suffix) <= 60:
                    per[str(r["counterparty_dl_code"]).strip()][suffix] += 1
            for c in missing:
                self._display[c] = pick_display_name(per[c])
        return {c: self._display[c] for c in dl_codes if self._display.get(c)}

    async def person_expense_moeins(self, dl_codes: list[str]) -> dict[str, Counter]:
        missing = [c for c in dl_codes if c not in self._expense_moeins]
        if missing:
            rows = await _query(
                SQL_PERSON_EXPENSE_MOEINS.format(code_ph=_in_placeholders(missing)), tuple(missing), len(missing) * 60
            )
            grouped: dict[str, Counter] = {c: Counter() for c in missing}
            for r in rows:
                grouped[str(r["counterparty_dl_code"]).strip()][str(r["sl_code"]).strip()] += int(r.get("hits") or 0)
            self._expense_moeins.update(grouped)
        return {c: self._expense_moeins.get(c, Counter()) for c in dl_codes}

    async def last_payable_codes(self, dl_codes: list[str], payable_codes: list[str]) -> dict[str, str | None]:
        missing = [c for c in dl_codes if c not in self._last_payable]
        if missing:
            rows = await _query(
                SQL_LAST_PAYABLE_CODE.format(code_ph=_in_placeholders(missing), sl_ph=_in_placeholders(payable_codes)),
                (*missing, *payable_codes),
                len(missing),
            )
            found = {str(r["counterparty_dl_code"]).strip(): str(r["sl_code"]).strip() for r in rows}
            for c in missing:
                self._last_payable[c] = found.get(c)
        return {c: self._last_payable.get(c) for c in dl_codes}

    async def recent_projects(self, dl_codes: list[str]) -> dict[str, list[tuple[str, str, int]]]:
        """person → [(contract code, title, hits)] most-used first."""
        missing = [c for c in dl_codes if c not in self._recent_projects]
        if missing:
            rows = await _query(
                SQL_RECENT_PROJECTS.format(code_ph=_in_placeholders(missing)), tuple(missing), len(missing) * 40
            )
            grouped: dict[str, list[tuple[str, str, int]]] = {c: [] for c in missing}
            for r in rows:
                grouped[str(r["counterparty_dl_code"]).strip()].append(
                    (str(r["contract_dl_code"]).strip(), str(r.get("contract_name") or "").strip(), int(r.get("hits") or 0))
                )
            for c in missing:
                self._recent_projects[c] = sorted(grouped[c], key=lambda item: -item[2])
        return {c: self._recent_projects.get(c, []) for c in dl_codes}


__all__ = ["ExpenseReader", "rahkaran"]
