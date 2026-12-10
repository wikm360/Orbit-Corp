"""Income worksheet («کاربرگ ثبت درآمد») PDF rendering: Jinja2 HTML → Chromium PDF.

The layout follows the company's fixed sample letter: gradient top bar, company
letterhead right / letter fields left, the administrative sentence, cumulative
cards, the deduction chain with rates, the green net-receivable card and the
three-signature block. Template text lives in the constants below so it can be
edited without touching the layout. Rendering is blocking — always call it via
`asyncio.to_thread` from async handlers.
"""

import base64
import shutil
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

from jinja2 import Environment, FileSystemLoader

from .models import ToCompanyProfile, ToContract, ToIncomeRegistration, ToStatement

TEMPLATE_DIR = Path(__file__).parent / "letter_template"
LETTER_TITLE = "کاربرگ ثبت درآمد"
# {project} / {statement_type} / {statement_no} / {period_from} / {period_to} / {contract_no} / {contract_date} / {employer}
LETTER_BODY = (
    "احتراماً صورت {statement_type} شماره {statement_no} مربوط به کارکرد {project} - دوره کارکرد از تاریخ "
    "{period_from} تا تاریخ {period_to} به شماره قرارداد {contract_no} مورخ {contract_date} با کارفرمایی "
    "{employer} به عنوان درآمد حضورتان ارسال می‌گردد."
)
NET_PAID_FORMULA = "ناخالص − ( بیمه + سپرده حسن انجام کار + سپرده حسن انجام تعهدات + کسر پیش‌دریافت )"
_WATERMARK = "م"

_CHROMIUM_CANDIDATES = ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser")


def fmt_rial(value: Decimal | int | None) -> str:
    """Latin digits with thousands separators + « ریال» (sample-letter convention)."""
    amount = Decimal(str(value or 0))
    return f"{amount:,.0f} ریال"


def fmt_rate(value: Decimal | None) -> str:
    rate = (value or Decimal("0")).normalize()
    text = f"{rate:f}".rstrip("0").rstrip(".") if "." in f"{rate:f}" else f"{rate:f}"
    return text


def build_letter_context(
    income: ToIncomeRegistration,
    statement: ToStatement,
    contract: ToContract,
    profile: ToCompanyProfile | None,
) -> dict:
    """Everything the template needs, pre-formatted (the template itself does no math)."""
    company = profile.display_name if profile else contract.contractor_company
    meta_parts = []
    if profile and profile.registration_no:
        meta_parts.append(f"شماره ثبت {profile.registration_no.translate(_FA_DIGITS)}")
    if profile and profile.national_id:
        meta_parts.append(f"شناسه ملی {profile.national_id.translate(_FA_DIGITS)}")
    return {
        "title": LETTER_TITLE,
        "font_regular": _font_data_uri("Vazirmatn-Regular.ttf"),
        "font_bold": _font_data_uri("Vazirmatn-Bold.ttf"),
        "logo_data_uri": _logo_data_uri(profile),
        "company_display_name": company,
        "company_meta": " | ".join(meta_parts),
        "letter_no": income.letter_no or "................",
        "letter_date": income.letter_date or "................",
        "statement_type_word": statement.type.value,
        "watermark": _WATERMARK,
        "watermark_logo": _mark_logo_data_uri(profile),
        "body": LETTER_BODY.format(
            statement_type=statement.type.value,
            statement_no=statement.statement_no,
            project=contract.project_name or contract.name or contract.display_name,
            # Sample-letter convention: a statement without «از تاریخ» starts at the contract date.
            period_from=statement.period_from or contract.contract_date or "................",
            period_to=statement.period_to or "................",
            contract_no=contract.contract_no,
            contract_date=contract.contract_date or "................",
            employer=contract.employer or "................",
        ),
        "cumulative_before": fmt_rial(income.cumulative_gross_before),
        "cumulative_to_date": fmt_rial(income.cumulative_gross_before + income.gross_amount),
        "gross": fmt_rial(income.gross_amount),
        "insurance_rate": fmt_rate(income.insurance_rate),
        "insurance": fmt_rial(income.insurance_amount),
        "goodwork_rate": fmt_rate(income.goodwork_rate),
        "goodwork": fmt_rial(income.goodwork_amount),
        "commitment_rate": fmt_rate(income.commitment_rate),
        "commitment": fmt_rial(income.commitment_amount),
        "advance": fmt_rial(income.advance_amount),
        "net_paid_formula": NET_PAID_FORMULA,
        "net_paid": fmt_rial(income.net_paid_amount),
        "vat_rate": fmt_rate(income.vat_rate),
        "vat": fmt_rial(income.vat_amount),
        "net_receivable": fmt_rial(income.net_receivable_amount),
        "final_badge": income.workflow_status.value == "final",
        "footer_note": profile.footer_note if profile else None,
    }


def render_income_letter(context: dict) -> bytes:
    """Blocking: Jinja render + Chromium print-to-PDF. Wrap with `asyncio.to_thread`."""
    html = _jinja().get_template("letter.html").render(**context)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = _launch_chromium(playwright)
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            pdf = page.pdf(format="A4", print_background=True, margin={"top": "8mm", "bottom": "8mm", "left": "6mm", "right": "6mm"})
        finally:
            browser.close()
    return pdf


def render_income_letters_pdf(triples: list[tuple]) -> bytes:
    """Blocking: render every letter and merge into one PDF (the «خروجی PDF نامه‌ها» export)."""
    from io import BytesIO

    from pypdf import PdfWriter

    writer = PdfWriter()
    for income, statement, contract in triples:
        context = build_letter_context(income, statement, contract, None)
        writer.append(BytesIO(render_income_letter(context)))
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _resolve_logo_path(path: str | None) -> Path | None:
    """`logo_path` may be absolute or relative to the template dir (migration seeds use the relative form)."""
    if not path:
        return None
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    relative = TEMPLATE_DIR / path
    return relative if relative.exists() else candidate


def _launch_chromium(playwright):
    """Prefer an explicit executable (setting/env/system Chrome); fall back to Playwright's bundled Chromium."""
    executable = _chromium_executable()
    if executable:
        return playwright.chromium.launch(executable_path=executable)
    return playwright.chromium.launch()


def _chromium_executable() -> str | None:
    from app.core.config import get_settings

    configured = get_settings().technical_office_chromium_path
    if configured and Path(configured).exists():
        return configured
    for candidate in _CHROMIUM_CANDIDATES:
        found = shutil.which(candidate)
        if found:
            return found
    return None  # bundled Playwright Chromium


@lru_cache(maxsize=4)
def _font_data_uri(filename: str) -> str:
    payload = (TEMPLATE_DIR / "fonts" / filename).read_bytes()
    return f"data:font/ttf;base64,{base64.b64encode(payload).decode()}"


@lru_cache(maxsize=8)
def _logo_data_uri_cached(logo_path: str) -> str | None:
    path = Path(logo_path)
    if not path.exists():
        return None
    suffix = path.suffix.lower().lstrip(".") or "png"
    mime = "image/jpeg" if suffix in ("jpg", "jpeg") else "image/png" if suffix == "png" else "image/svg+xml" if suffix == "svg" else "application/octet-stream"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def _logo_data_uri(profile: ToCompanyProfile | None) -> str | None:
    """Company logo from its profile `logo_path`; a missing file simply means name-only letterhead."""
    if not profile or not profile.logo_path:
        return None
    resolved = _resolve_logo_path(profile.logo_path)
    if resolved is None:
        return None
    return _logo_data_uri_cached(str(resolved))


def _mark_logo_data_uri(profile: ToCompanyProfile | None) -> str | None:
    """Watermark variant: prefer a sibling mark asset, else fall back to the header logo."""
    if not profile or not profile.logo_path:
        return None
    resolved = _resolve_logo_path(profile.logo_path)
    if resolved is None:
        return None
    stem = resolved.stem
    base_stem = stem.removesuffix("-header")
    marks = (
        resolved.with_name(f"{stem}-mark.png"),
        resolved.with_name(f"{base_stem}-mark.png"),
        resolved.with_name(f"{stem}-mark{resolved.suffix}"),
        resolved.with_name(f"{base_stem}-mark{resolved.suffix}"),
    )
    for mark in marks:
        if mark.exists():
            return _logo_data_uri_cached(str(mark))
    return _logo_data_uri(profile)


def _jinja() -> Environment:
    return Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=True, enable_async=False)
