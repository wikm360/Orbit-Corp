"""Move legacy Khorrame-Neyriz sheet statements to the قطعه ۲ contract.

Revision ID: 0072_khorame_relink
Revises: 0071_statement_section_nullable
"""

from alembic import op
import sqlalchemy as sa

revision = "0072_khorame_relink"
down_revision = "0071_statement_section_nullable"
branch_labels = None
depends_on = None


SOURCE_CONTRACT_NO = "393/3120"
SOURCE_PROJECT = "احداث باند دوم محور خرامه نیریز"
TARGET_CONTRACT_NO = "7911"
TARGET_PROJECT = "طراحی و بهسازی قطعه 2 محور خرامه-نیریز در استان فارس"
EXPECTED_TYPES = {"وضعیت": 13, "تعدیل": 14, "مابه‌التفاوت": 1}


def upgrade() -> None:
    bind = op.get_bind()
    contracts = bind.execute(
        sa.text(
            "SELECT id, contract_no, project_name FROM to_contracts "
            "WHERE (contract_no = :source_no AND project_name = :source_project) "
            "OR (contract_no = :target_no AND project_name = :target_project)"
        ),
        {
            "source_no": SOURCE_CONTRACT_NO,
            "source_project": SOURCE_PROJECT,
            "target_no": TARGET_CONTRACT_NO,
            "target_project": TARGET_PROJECT,
        },
    ).mappings().all()
    source = [c for c in contracts if c["contract_no"] == SOURCE_CONTRACT_NO]
    target = [c for c in contracts if c["contract_no"] == TARGET_CONTRACT_NO]
    if not source or not target:
        # Some deployments have not imported this workbook; there is nothing to repair.
        return
    if len(source) != 1 or len(target) != 1:
        raise RuntimeError("Khorrame statement repair found ambiguous source or target contracts")

    source_id, target_id = source[0]["id"], target[0]["id"]
    source_count = bind.execute(
        sa.text("SELECT count(*) FROM to_statements WHERE contract_id = :contract_id"),
        {"contract_id": source_id},
    ).scalar_one()
    target_count = bind.execute(
        sa.text("SELECT count(*) FROM to_statements WHERE contract_id = :contract_id"),
        {"contract_id": target_id},
    ).scalar_one()
    if source_count == 0:
        return  # already repaired
    if source_count != 28 or target_count != 0:
        raise RuntimeError(
            "Khorrame statement repair expected 28 source statements and an empty target; "
            f"found source={source_count}, target={target_count}"
        )

    distribution = dict(bind.execute(
        sa.text(
            "SELECT type::text, count(*) FROM to_statements "
            "WHERE contract_id = :contract_id GROUP BY type::text"
        ),
        {"contract_id": source_id},
    ).all())
    if distribution != EXPECTED_TYPES:
        raise RuntimeError(f"Khorrame source statement types differ from expected: {distribution}")
    non_null_sections = bind.execute(
        sa.text("SELECT count(*) FROM to_statements WHERE contract_id = :contract_id AND section IS NOT NULL"),
        {"contract_id": source_id},
    ).scalar_one()
    if non_null_sections:
        raise RuntimeError("Khorrame source statements unexpectedly have sections")

    bind.execute(
        sa.text("UPDATE to_statements SET contract_id = :target_id WHERE contract_id = :source_id"),
        {"source_id": source_id, "target_id": target_id},
    )

    # Preserve correct cumulative letter snapshots if any incomes were attached to these rows.
    previous_to = "(lpad(split_part(previous.period_to, '/', 1), 4, '0') || '/' || lpad(split_part(previous.period_to, '/', 2), 2, '0') || '/' || lpad(split_part(previous.period_to, '/', 3), 2, '0'))"
    current_from = "(lpad(split_part(current.period_from, '/', 1), 4, '0') || '/' || lpad(split_part(current.period_from, '/', 2), 2, '0') || '/' || lpad(split_part(current.period_from, '/', 3), 2, '0'))"
    current_to = "(lpad(split_part(current.period_to, '/', 1), 4, '0') || '/' || lpad(split_part(current.period_to, '/', 2), 2, '0') || '/' || lpad(split_part(current.period_to, '/', 3), 2, '0'))"
    bind.execute(sa.text(
        f"UPDATE to_income_registrations AS income SET cumulative_gross_before = COALESCE(("
        f"SELECT SUM(previous.amount) FROM to_statements AS current "
        f"JOIN to_statements AS previous ON previous.contract_id = current.contract_id "
        f"AND previous.type = current.type AND previous.section IS NOT DISTINCT FROM current.section "
        f"AND previous.id <> current.id WHERE current.id = income.statement_id AND CASE "
        f"WHEN current.period_from ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
        f"AND previous.period_to ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
        f"THEN {previous_to} <= {current_from} "
        f"WHEN current.period_to ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
        f"AND previous.period_to ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
        f"THEN {previous_to} < {current_to} OR ({previous_to} = {current_to} "
        f"AND (previous.created_at, previous.id) < (current.created_at, current.id)) "
        f"ELSE FALSE END), 0) WHERE income.statement_id IN ("
        f"SELECT id FROM to_statements WHERE contract_id = :target_id)"
    ), {"target_id": target_id})


def downgrade() -> None:
    # Reversing the correction would put these statements back under the wrong contract.
    pass
