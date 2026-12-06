"""seed to_company_profiles (letterhead profiles of the six known contractor companies)

Data-only migration: adds the `to_company_profiles` rows the PDF worksheet needs.
`0039_technical_office` created the table but shipped without the seed, and had
already been applied locally, so per the repo rule ("never edit an applied
migration") the seed lands here instead.
"""

from alembic import op
import sqlalchemy as sa

revision = "0040_technical_office_seed"
down_revision = "0039_technical_office"
branch_labels = None
depends_on = None

# Exact `contractor_company` strings used across contracts/imports; `name` must match them verbatim.
_COMPANIES = [
    {"name": "شرکت محورگستر شرق", "display_name": "شرکت محورگستر شرق"},
    {"name": "شرکت جهاد نصر کرمان", "display_name": "شرکت جهاد نصر کرمان"},
    {"name": "شرکت محور گستر نصر", "display_name": "شرکت محور گستر نصر", "registration_no": "9975", "national_id": "10630158431"},
    {"name": "شرکت محورگستر نصر", "display_name": "شرکت محورگستر نصر"},
    {"name": "شرکت جهاد نصر سیرجان", "display_name": "شرکت جهاد نصر سیرجان"},
    {"name": "شرکت محور گستر نصر (نصر سیستان)", "display_name": "شرکت محور گستر نصر (نصر سیستان)"},
]


def upgrade() -> None:
    # Idempotent: profiles edited after the seed are never overwritten.
    bind = op.get_bind()
    for company in _COMPANIES:
        bind.execute(
            sa.text(
                "INSERT INTO to_company_profiles (id, name, display_name, registration_no, national_id) "
                "VALUES (gen_random_uuid(), :name, :display_name, :registration_no, :national_id) "
                "ON CONFLICT (name) DO NOTHING"
            ),
            {
                "name": company["name"],
                "display_name": company["display_name"],
                "registration_no": company.get("registration_no"),
                "national_id": company.get("national_id"),
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    params = {f"n{i}": company["name"] for i, company in enumerate(_COMPANIES)}
    placeholders = ", ".join(f":n{i}" for i in range(len(_COMPANIES)))
    bind.execute(sa.text(f"DELETE FROM to_company_profiles WHERE name IN ({placeholders})"), params)
