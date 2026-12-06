"""period semantics: «دوره» of imports is تا تاریخ; seed the sample letterhead logo

Data migration over `to_statements`:
- Rows imported from the single-column «دوره» workbooks carry that value in `period_from`
  with `period_to` NULL. Office rule: the single value is the **تا تاریخ**, and «از تاریخ»
  is the تا-تاریخ of the previous same-type statement of the same contract. This migration
  moves each dated `period_from` → `period_to` and derives `period_from` from the previous
  dated statement in the same (contract, type) group ordered by that date (first one stays NULL).
  Rows whose stored value is not a valid date (e.g. «قطعی») are left untouched.

Also seeds `logo_path` of «شرکت محور گستر نصر» with the repo-stored letterhead logo
(extracted from the official sample letter) so the PDF worksheet shows it.
"""

from alembic import op
import re
import sqlalchemy as sa

revision = "0042_to_period_from_previous"
down_revision = "0041_to_date_columns_len"
branch_labels = None
depends_on = None

_LOGO_PATH = "logos/mohur-gostar-nasar-header.jpg"
_LOGO_COMPANY = "شرکت محور گستر نصر"


def _valid(value: str | None) -> bool:
    if not value:
        return False
    match = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", value.strip())
    return bool(match) and 1300 <= int(match.group(1)) <= 1500


def _sort_key(value: str | None):
    if not _valid(value):
        return "9999/99/99"
    year, month, day = [part for part in value.strip().split("/")]
    return f"{year.zfill(4)}/{month.zfill(2)}/{day.zfill(2)}"


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, contract_id, type, period_from, period_to FROM to_statements")).fetchall()
    groups: dict[tuple[str, str], list] = {}
    for row in rows:
        groups.setdefault((str(row.contract_id), str(row.type)), []).append(row)
    for statements in groups.values():
        # Only rows carrying a single «دوره» value (dated period_from, empty period_to) need the shift.
        dated = sorted(
            [row for row in statements if _valid(row.period_from) and not row.period_to],
            key=lambda row: _sort_key(row.period_from),
        )
        previous_to = None
        for row in dated:
            new_to = row.period_from
            bind.execute(
                sa.text("UPDATE to_statements SET period_from = :period_from, period_to = :period_to WHERE id = :id"),
                {"period_from": previous_to, "period_to": new_to, "id": str(row.id)},
            )
            previous_to = new_to
    bind.execute(
        sa.text("UPDATE to_company_profiles SET logo_path = :path WHERE name = :name AND logo_path IS NULL"),
        {"path": _LOGO_PATH, "name": _LOGO_COMPANY},
    )


def downgrade() -> None:
    bind = op.get_bind()
    # Best-effort: rows whose «از تاریخ» is empty go back to the single-value form; rows with a
    # derived (previous) from-date are indistinguishable from explicit ranges, so they keep both.
    rows = bind.execute(sa.text("SELECT id, period_from, period_to FROM to_statements")).fetchall()
    for row in rows:
        if _valid(row.period_to) and not row.period_from:
            bind.execute(
                sa.text("UPDATE to_statements SET period_from = :period_from, period_to = NULL WHERE id = :id"),
                {"period_from": row.period_to, "id": str(row.id)},
            )
    bind.execute(
        sa.text("UPDATE to_company_profiles SET logo_path = NULL WHERE name = :name AND logo_path = :path"),
        {"path": _LOGO_PATH, "name": _LOGO_COMPANY},
    )
