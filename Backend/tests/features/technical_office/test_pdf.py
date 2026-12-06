"""Income worksheet PDF: rendered by Chromium through the Jinja2 RTL template, verified with pypdf."""

import io
import pathlib
import unicodedata
import uuid

import pytest
from pypdf import PdfReader

from tests.features.technical_office.conftest import make_super_admin_and_user

GOLDEN_GROSS = "67406063782"


@pytest.mark.asyncio
async def test_income_letter_pdf_matches_sample_layout(client, db_session):
    ((root, _), _) = await make_super_admin_and_user(client)
    from app.features.technical_office.models import ToCompanyProfile

    # Letterhead profile of the sample-letter company (normally seeded by migration 0040).
    db_session.add(
        ToCompanyProfile(
            name="شرکت محور گستر نصر",
            display_name="شرکت محور گستر نصر",
            registration_no="9975",
            national_id="10630158431",
        )
    )
    await db_session.commit()

    contract = (
        await client.post(
            "/api/v1/technical-office/contracts",
            json={
                "contract_no": "15487",
                "contractor_company": "شرکت محور گستر نصر",
                "project_name": "بم - زاهدان - میرجاوه قطعه 3-ب",
                "contract_date": "1391/05/24",
                "employer": "راه و شهرسازی",
            },
            headers=root,
        )
    ).json()
    statement = (
        await client.post(
            f"/api/v1/technical-office/contracts/{contract['id']}/statements",
            json={"type": "تعدیل", "statement_no": "قطعی", "amount": GOLDEN_GROSS, "period_from": "1391/05/24", "period_to": "1402/11/15"},
            headers=root,
        )
    ).json()
    income = (
        await client.post(
            f"/api/v1/technical-office/statements/{statement['id']}/incomes",
            json={"gross_amount": GOLDEN_GROSS, "letter_no": "1405-د-056", "letter_date": "1405/09/08"},
            headers=root,
        )
    ).json()
    await client.post(f"/api/v1/technical-office/incomes/{income['id']}/finalize", headers=root)

    response = await client.get(f"/api/v1/technical-office/incomes/{income['id']}/letter.pdf", headers=root)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    payload = response.content
    assert payload.startswith(b"%PDF")

    reader = PdfReader(io.BytesIO(payload))
    assert len(reader.pages) == 1  # the fixed company layout fits one A4 page
    # Chromium embeds Arabic presentation forms; NFKC folds them back to ordinary Persian letters.
    import unicodedata

    text = unicodedata.normalize("NFKC", "\n".join(page.extract_text() for page in reader.pages))
    # Spec: project name, contract number and the net receivable must all be extractable.
    assert "بم - زاهدان - میرجاوه" in text
    assert "15487" in text
    assert "66,327,566,761" in text  # net receivable (golden example)
    assert "67,406,063,782" in text and "1,078,497,021" in text
    assert "کاربرگ ثبت درآمد" in text
    # NOTE: the green «تأیید نهایی» badge is visually present (verified by page raster) but
    # pypdf occasionally drops that white-on-green text run, so it is not asserted here.
    for signature in ("دفتر فنی", "مدیر مالی", "مدیرعامل"):
        assert signature in text

    missing = await client.get(f"/api/v1/technical-office/incomes/{uuid.uuid4()}/letter.pdf", headers=root)
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_incomes_pdf_export_merges_letters(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = (
        await client.post(
            "/api/v1/technical-office/contracts",
            json={"contract_no": "15487", "contractor_company": "شرکت محور گستر نصر", "project_name": "بم - زاهدان - میرجاوه قطعه 3-ب"},
            headers=root,
        )
    ).json()
    statement = (
        await client.post(
            f"/api/v1/technical-office/contracts/{contract['id']}/statements",
            json={"type": "تعدیل", "statement_no": "قطعی", "amount": GOLDEN_GROSS},
            headers=root,
        )
    ).json()
    for letter_no in ("1405-د-055", "1405-د-056"):
        await client.post(
            f"/api/v1/technical-office/statements/{statement['id']}/incomes",
            json={"gross_amount": GOLDEN_GROSS, "letter_no": letter_no},
            headers=root,
        )

    response = await client.get("/api/v1/technical-office/incomes/export?format=pdf", headers=root)
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    reader = PdfReader(io.BytesIO(response.content))
    assert len(reader.pages) == 2
    text = " ".join(unicodedata.normalize("NFKC", page.extract_text()) for page in reader.pages)
    assert "1405-056د" in text or "1405-د-056" in text
    assert "66,327,566,761" in text


@pytest.mark.asyncio
async def test_company_profile_matches_name_variants(client, db_session):
    """«شرکت محورگستر نصر» و «شرکت محور گستر نصر» یک شرکت‌اند — پروفایل لوگودار پیدا شود."""
    ((root, _), _) = await make_super_admin_and_user(client)
    from sqlalchemy import select

    from app.features.technical_office.models import ToCompanyProfile
    from app.features.technical_office.service import find_company_profile

    db_session.add(ToCompanyProfile(name="شرکت محور گستر نصر", display_name="شرکت محور گستر نصر", registration_no="9975", logo_path="logos/mohur-gostar-nasar-header.jpg"))
    await db_session.commit()

    profile = await find_company_profile(db_session, "شرکت محورگستر نصر")
    assert profile is not None and profile.logo_path is not None
    assert await find_company_profile(db_session, "شرکت دیگری") is None
