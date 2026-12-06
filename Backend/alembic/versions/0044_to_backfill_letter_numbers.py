"""backfill auto letter numbers for incomes stored before the auto-identity feature

Incomes whose `letter_no` is NULL/empty get «{سال دوره}-د-{شماره درآمد}»: the year is the
statement's تا-تاریخ year (falling back to the letter date, then to the jalali year of
`created_at`), and the sequence is a 3-digit counter per (contractor company, year) that
continues from the highest number already stored for that pair. Rows are numbered oldest
first (`created_at`, `id`) so the paper-file order is preserved.
"""

from alembic import op
import re
import sqlalchemy as sa

revision = "0044_to_backfill_letter_numbers"
down_revision = "0043_to_first_period_contract"
branch_labels = None
depends_on = None

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def _valid_date(value) -> bool:
    if not value:
        return False
    match = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", str(value).strip())
    return bool(match) and 1300 <= int(match.group(1)) <= 1500


def _jalali_year_of(gregorian_date) -> str:
    """Gregorian date → jalali year string (33-year rule, same as `jalali.py`)."""
    from datetime import date, timedelta

    anchor_year, anchor = 1405, date(2026, 3, 21)

    def is_leap(jy: int) -> bool:
        return (25 * jy + 11) % 33 < 8

    def new_year(jy: int) -> date:
        current, day = anchor_year, anchor
        while current < jy:
            day += timedelta(days=366 if is_leap(current) else 365)
            current += 1
        while current > jy:
            current -= 1
            day -= timedelta(days=366 if is_leap(current) else 365)
        return day

    value = gregorian_date
    jy = anchor_year + (value - anchor).days // 366
    while new_year(jy + 1) <= value:
        jy += 1
    while new_year(jy) > value:
        jy -= 1
    return str(jy)


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT i.id, i.letter_date, i.created_at, s.period_to, c.contractor_company "
            "FROM to_income_registrations i "
            "JOIN to_statements s ON s.id = i.statement_id "
            "JOIN to_contracts c ON c.id = s.contract_id "
            "WHERE i.letter_no IS NULL OR i.letter_no = '' "
            "ORDER BY i.created_at, i.id"
        )
    ).fetchall()
    if not rows:
        return
    # Highest number already stored per (company, year) so new numbers continue the series.
    max_seq: dict[tuple[str, str], int] = {}
    for company, letter_no in bind.execute(
        sa.text(
            "SELECT c.contractor_company, i.letter_no FROM to_income_registrations i "
            "JOIN to_statements s ON s.id = i.statement_id JOIN to_contracts c ON c.id = s.contract_id "
            "WHERE i.letter_no IS NOT NULL AND i.letter_no <> ''"
        )
    ).fetchall():
        match = re.match(r"^(\d{4})-د-(\d+)$", str(letter_no).strip())
        if match:
            key = (str(company), match.group(1))
            max_seq[key] = max(max_seq.get(key, 0), int(match.group(2)))
    for row in rows:
        if _valid_date(row.period_to):
            year = str(row.period_to).strip()[:4]
        elif _valid_date(row.letter_date):
            year = str(row.letter_date).strip()[:4]
        else:
            year = _jalali_year_of(row.created_at.date() if hasattr(row.created_at, "date") else row.created_at)
        key = (str(row.contractor_company), year)
        next_seq = max_seq.get(key, 0) + 1
        max_seq[key] = next_seq
        bind.execute(
            sa.text("UPDATE to_income_registrations SET letter_no = :letter_no WHERE id = :id"),
            {"letter_no": f"{year}-د-{next_seq:03d}", "id": str(row.id)},
        )


def downgrade() -> None:
    # Numbered rows are indistinguishable from manually numbered ones — no data revert.
    pass
