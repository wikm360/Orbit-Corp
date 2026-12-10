"""Auto-generated weekly executive pack (فاز ۱: گزارش هفتگی خودکار).

Builds two files from the central indicator engine (`service.get_evm` + `metrics.decorate_evm` +
`causes.cause_board` + `service.export_rows`) so the PDF, Excel and dashboard always quote the exact same numbers:

1. A Persian RTL management PDF (Jinja2 → Playwright/Chromium with embedded Vazirmatn font):
   - Page 1: one-page holding executive summary (SPI/CPI/margin/red-projects KPIs, company comparison table,
     cause pareto, and the file receipt log with Jalali date & time of every source file).
   - Following pages: per-company project scorecards with traffic lights + holding operational volumes.
2. A 5-sheet RTL Excel summary workbook (holding & companies, projects EVM, volumes, causes/notes, file receipt log).

Files are stored atomically under `{upload_dir}/vr_packs/{report_id}/` and tracked in `vr_weekly_packs`.
Auto-triggered on `READY` / `PUBLISHED` via the `vr-worker` queue; any generation error stays on `vr_weekly_packs`
and never fails the report or publish flow.
"""

import asyncio
import base64
import io
import logging
import os
import shutil
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.core.exceptions import ConflictError
from app.features.volume_report import causes, export, jalali, metrics, service
from app.features.volume_report.extraction.normalize import normalize_text
from app.features.volume_report.models import Company, EvmRow, Report, ReportFile, ReportStatus, WeeklyPack

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).parent / "templates"
_FONT_DIRS = (
    Path(__file__).resolve().parent.parent / "technical_office" / "letter_template" / "fonts",
    Path(__file__).resolve().parents[3] / "eval" / "fonts",
)
_CHROMIUM_CANDIDATES = ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser")
_TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))
_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_BILLION = Decimal("1000000000")
_TWO_DP = Decimal("0.01")

_STATUS_LABELS_FA = {
    "draft": "پیش‌نویس",
    "processing": "در حال پردازش",
    "awaiting_user": "منتظر پاسخ",
    "needs_review": "نیازمند بازبینی",
    "ready": "آماده‌ی انتشار",
    "published": "منتشرشده",
    "failed": "ناموفق",
}
_LIGHT_LABELS_FA = {"red": "قرمز", "yellow": "زرد", "green": "سبز", None: "—"}
_FILE_KIND_LABELS_FA = {"period": "دوره", "monthly_plan": "برنامه ماهانه", "monthly_pv": "PV ماهانه"}
_DEFAULT_COLORS = (
    (("محورگستر", "محور گستر", "mehvar"), "#252850"),
    (("آبادگران", "abadgaran"), "#d97706"),
    (("فراگیر", "faragir"), "#059669"),
    (("گلومک", "golomak"), "#7c3aed"),
    (("سیستان", "sistan"), "#0284c7"),
    (("تژه", "tezhe"), "#e11d48"),
)


def _fa(text: Any) -> str:
    return str(text).translate(_FA_DIGITS)


def _fmt_ratio(value: Any) -> str:
    if value is None or value == "":
        return "—"
    return _fa(str(value).replace(".", "٫"))


def _fmt_billion(value: Any) -> str:
    """Exact Decimal conversion of rial string -> billion rial (2 dp, half-up, Persian digits); None stays «—»."""
    if value is None or value == "":
        return "—"
    try:
        amount = (Decimal(str(value)) / _BILLION).quantize(_TWO_DP, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        return "—"
    sign = "-" if amount < 0 else ""
    parts = f"{abs(amount):,.2f}".replace(",", "٬").replace(".", "٫")
    return _fa(f"{sign}{parts}")


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "—"
    return _fa(f"{value:.1f}".replace(".", "٫")) + "٪"


def _fmt_jalali_date(value: date | None) -> str:
    if value is None:
        return "—"
    jy, jm, jd = jalali.to_jalali(value)
    return _fa(f"{jy:04d}/{jm:02d}/{jd:02d}")


def _fmt_jalali_datetime(value: datetime | None) -> str:
    if value is None:
        return "—"
    local = value.astimezone(_TEHRAN_TZ) if value.tzinfo else value.replace(tzinfo=timezone.utc).astimezone(_TEHRAN_TZ)
    jy, jm, jd = jalali.to_jalali(local.date())
    return _fa(f"{jy:04d}/{jm:02d}/{jd:02d} — {local.hour:02d}:{local.minute:02d}")


def _company_color(name: str, configured: str | None) -> str:
    if configured:
        return configured
    lowered = name.lower()
    for tokens, color in _DEFAULT_COLORS:
        if any(token in lowered for token in tokens):
            return color
    return "#252850"


def _decorate_display(level: dict | None) -> dict:
    """Pre-formats one holding/company/project EVM dict for the Jinja2 template (template does zero math)."""
    src = level or {}
    return {
        **src,
        "pv_fa": _fmt_billion(src.get("pv")),
        "ev_fa": _fmt_billion(src.get("ev")),
        "ev_net_fa": _fmt_billion(src.get("ev_net")),
        "ac_fa": _fmt_billion(src.get("ac")),
        "margin_fa": _fmt_billion(src.get("margin")),
        "spi_fa": _fmt_ratio(src.get("spi")),
        "cpi_fa": _fmt_ratio(src.get("cpi")),
        "projects_fa": _fa(src.get("projects", 0)),
    }


def _file_snapshot_rows(files: list[tuple[ReportFile, str]]) -> list[dict[str, Any]]:
    out = []
    for rfile, company_name in files:
        received = rfile.created_at
        out.append({
            "file_id": str(rfile.id),
            "filename": rfile.filename,
            "company": company_name,
            "kind": rfile.kind,
            "kind_label": _FILE_KIND_LABELS_FA.get(rfile.kind, rfile.kind),
            "status": rfile.status.value,
            "content_hash": rfile.content_hash,
            "received_at": received.isoformat() if received else None,
            "received_at_fa": _fmt_jalali_datetime(received),
            "warning_count": len(rfile.warnings or []),
            "warning_count_fa": _fa(len(rfile.warnings or [])),
        })
    return out


async def _company_forecast_accuracy(
    db: AsyncSession, report: Report, thresholds: dict,
) -> dict[str, dict]:
    """Per-company forecast accuracy across this project's stable reports up to and including `report`."""
    history = (await db.execute(
        select(EvmRow, Report.period_end, ReportFile.company_id, Company.name)
        .join(ReportFile, ReportFile.id == EvmRow.report_file_id)
        .join(Report, Report.id == ReportFile.report_id)
        .join(Company, Company.id == ReportFile.company_id)
        .where(
            Report.project_id == report.project_id,
            Report.period_end <= report.period_end,
            (Report.id == report.id) | Report.status.in_(
                (ReportStatus.READY, ReportStatus.PUBLISHED, ReportStatus.NEEDS_REVIEW, ReportStatus.AWAITING_USER)
            ),
            EvmRow.is_total.is_(False),
            EvmRow.project_name.is_not(None),
        )
    )).all()
    actuals, forecasts = [], []
    for row, period_end, company_id, company_name in history:
        entry = {
            "company_id": company_id, "company": company_name, "project": row.project_name,
            "period_end_date": row.period_end or period_end, "ev": row.ev,
            "pv": row.pv, "ev_net": row.ev_net, "ac": row.ac,
        }
        (forecasts if row.basis == "planned" else actuals).append(entry)
    best: dict[tuple, dict] = {}
    for entry in actuals:
        key = (entry["company_id"], normalize_text(entry["project"]), entry["period_end_date"])
        score = sum(v is not None for v in (entry["pv"], entry["ev"], entry["ev_net"], entry["ac"]))
        if key not in best or score > sum(v is not None for v in (best[key]["pv"], best[key]["ev"], best[key]["ev_net"], best[key]["ac"])):
            best[key] = entry
    forecasts_by_key: dict[tuple, list[dict]] = defaultdict(list)
    for entry in forecasts:
        if entry["period_end_date"] is not None:
            forecasts_by_key[(entry["company_id"], normalize_text(entry["project"]))].append(entry)
    pairs = []
    for entry in best.values():
        if entry["ev"] is None or entry["period_end_date"] is None:
            continue
        best_match = None
        for f in forecasts_by_key.get((entry["company_id"], normalize_text(entry["project"])), ()):
            if f["ev"] is None:
                continue
            dist = abs((f["period_end_date"] - entry["period_end_date"]).days)
            if dist <= 2 and (best_match is None or dist < best_match[0]):
                best_match = (dist, f)
        if best_match is not None:
            pairs.append({
                "company_id": entry["company_id"], "company": entry["company"], "project": entry["project"],
                "period_end": str(entry["period_end_date"]), "forecast": best_match[1]["ev"], "actual": entry["ev"],
            })
    alert_pct = float(thresholds.get("bias_alert_pct", 15.0))
    streak_weeks = int(thresholds.get("bias_streak_weeks", 3))
    out: dict[str, dict] = {}
    for company_id in {p["company_id"] for p in pairs}:
        company_pairs = [p for p in pairs if p["company_id"] == company_id]
        out[str(company_id)] = metrics.forecast_accuracy(metrics.forecast_errors(company_pairs), alert_pct, streak_weeks)
    return out


async def collect_pack_bundle(db: AsyncSession, report: Report, generated_at: datetime) -> dict[str, Any]:
    """Fetches every number the PDF and Excel need from the central indicator engine and report tables."""
    thresholds = await service.get_thresholds(db)
    evm = metrics.decorate_evm(await service.get_evm(db, report), thresholds)
    accuracy_by_company = await _company_forecast_accuracy(db, report, thresholds)
    files = (await db.execute(
        select(ReportFile, Company.name)
        .join(Company, Company.id == ReportFile.company_id)
        .where(ReportFile.report_id == report.id)
        .order_by(Company.name, ReportFile.created_at)
    )).all()
    files_snapshot = _file_snapshot_rows(files)

    # Causes per company + holding aggregate from manager notes
    causes_by_company: dict[str, dict] = {}
    all_notes: list[dict] = []
    for key, entry in (report.narratives or {}).items():
        if not isinstance(entry, dict):
            continue
        raw_text = entry.get("raw_text")
        if not raw_text:
            continue
        cid = str(entry.get("company_id") or key)
        note = {"company": entry.get("company_name") or key, "text": raw_text}
        all_notes.append(note)
        prev = causes_by_company.get(cid, {}).get("notes", [])
        causes_by_company[cid] = causes.cause_board(prev + [note])
    holding_causes = causes.cause_board(all_notes)
    for item in holding_causes["pareto"]:
        item["count_fa"] = _fa(item["count"])

    companies_out = []
    red_projects = 0
    total_projects = 0
    for comp in evm["actual"]["companies"]:
        cid = str(comp["company_id"])
        acc = accuracy_by_company.get(cid) or metrics.forecast_accuracy([])
        streak_msg = None
        if acc.get("alert_streak_weeks"):
            direction = "خوش‌بینانه" if acc.get("alert_streak_kind") == "optimistic" else "بدبینانه"
            streak_msg = f"بایاس {direction} در {_fa(acc['alert_streak_weeks'])} هفته‌ی پیاپی از آستانه ({_fmt_pct(thresholds.get('bias_alert_pct'))}) گذشته است."
        projects_disp = [_decorate_display(p) for p in comp["projects"]]
        total_projects += len(projects_disp)
        red_projects += sum(1 for p in projects_disp if p.get("spi_status") == "red" or p.get("cpi_status") == "red")
        companies_out.append({
            "company_id": cid,
            "company": comp["company"],
            "color": _company_color(comp["company"], comp.get("color")),
            "total": _decorate_display(comp["total"]),
            "projects": projects_disp,
            "accuracy": {**acc, "bias_fa": _fmt_pct(acc.get("bias_pct")), "mae_fa": _fmt_pct(acc.get("mae_pct")), "streak_message": streak_msg},
            "causes": causes_by_company.get(cid) or causes.cause_board([]),
        })

    holding_disp = _decorate_display(evm["actual"]["holding"])
    holding_res = await service.get_results(db, report, "holding", set())
    holding_volumes = [
        {
            "item": row["item"], "unit": row["unit"],
            "qty": row["qty"], "qty_fa": _fa(str(row["qty"]).replace(".", "٫")),
            "n_lines_fa": _fa(row["n_lines"]),
        }
        for row in holding_res["rows"]
    ]
    volume_rows, _extra = await service.export_rows(db, report)

    return {
        "title": f"گزارش هفتگی — {report.title}",
        "report": {
            "id": str(report.id), "title": report.title, "period_label": report.period_label,
            "period_start": str(report.period_start), "period_end": str(report.period_end),
            "status": report.status.value,
        },
        "status_label": _STATUS_LABELS_FA.get(report.status.value, report.status.value),
        "period_start_fa": _fmt_jalali_date(report.period_start),
        "period_end_fa": _fmt_jalali_date(report.period_end),
        "generated_at_fa": _fmt_jalali_datetime(generated_at),
        "thresholds": {
            **thresholds,
            "spi_red_fa": _fmt_ratio(thresholds.get("spi_red_below")),
            "spi_yellow_fa": _fmt_ratio(thresholds.get("spi_yellow_below")),
        },
        "holding": holding_disp,
        "companies": companies_out,
        "red_projects_fa": _fa(red_projects),
        "total_projects_fa": _fa(total_projects),
        "companies_count_fa": _fa(len(companies_out)),
        "files_count_fa": _fa(len(files_snapshot)),
        "holding_causes": holding_causes,
        "files_snapshot": files_snapshot,
        "holding_volumes": holding_volumes,
        "volume_rows": volume_rows,
    }


def _style_sheet(ws, columns: list[str], data: list[list[Any]]) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill

    ws.sheet_view.rightToLeft = True
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="163B48")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in data:
        ws.append([export.safe_cell(v) for v in row])
    ws.freeze_panes = "A2"
    for idx, name in enumerate(columns, start=1):
        sample = [len(str(r[idx - 1])) for r in data[:200] if idx - 1 < len(r) and r[idx - 1] is not None]
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = min(max([len(name)] + sample) + 4, 55)


def build_weekly_xlsx(bundle: dict[str, Any]) -> bytes:
    """Multi-sheet RTL executive workbook: holding/companies, projects EVM, operational volumes, causes, file log."""
    from openpyxl import Workbook

    wb = Workbook()

    # Sheet 1: Holding & Companies summary
    summary_cols = [
        "سطح / شرکت", "تعداد پروژه", "PV (ریال)", "EV (ریال)", "ev خالص (ریال)", "AC (ریال)",
        "حاشیه EV−AC (ریال)", "SPI", "وضعیت SPI", "CPI", "وضعیت CPI", "وضعیت سود", "بایاس پیش‌بینی (%)", "MAE (%)",
    ]
    summary_rows: list[list[Any]] = []
    for c in bundle["companies"]:
        t, acc = c["total"], c["accuracy"]
        summary_rows.append([
            c["company"], t.get("projects", 0), t.get("pv"), t.get("ev"), t.get("ev_net"), t.get("ac"), t.get("margin"),
            t.get("spi"), _LIGHT_LABELS_FA.get(t.get("spi_status"), "—"),
            t.get("cpi"), _LIGHT_LABELS_FA.get(t.get("cpi_status"), "—"),
            _LIGHT_LABELS_FA.get(t.get("margin_state"), "—"),
            acc.get("bias_pct"), acc.get("mae_pct"),
        ])
    h = bundle["holding"]
    if h:
        summary_rows.append([
            "جمع هلدینگ", h.get("projects", 0), h.get("pv"), h.get("ev"), h.get("ev_net"), h.get("ac"), h.get("margin"),
            h.get("spi"), _LIGHT_LABELS_FA.get(h.get("spi_status"), "—"),
            h.get("cpi"), _LIGHT_LABELS_FA.get(h.get("cpi_status"), "—"),
            _LIGHT_LABELS_FA.get(h.get("margin_state"), "—"),
            None, None,
        ])
    ws1 = wb.active
    ws1.title = "خلاصه هلدینگ و شرکت‌ها"
    _style_sheet(ws1, summary_cols, summary_rows)

    # Sheet 2: Per-project EVM scorecard
    proj_cols = [
        "شرکت", "پروژه", "PV (ریال)", "EV (ریال)", "ev خالص (ریال)", "AC (ریال)", "حاشیه EV−AC (ریال)",
        "SPI", "چراغ پیشرفت", "CPI", "چراغ هزینه", "چراغ سود", "منبع PV", "فایل منبع",
    ]
    proj_rows = [
        [
            c["company"], p.get("project"), p.get("pv"), p.get("ev"), p.get("ev_net"), p.get("ac"), p.get("margin"),
            p.get("spi"), _LIGHT_LABELS_FA.get(p.get("spi_status"), "—"),
            p.get("cpi"), _LIGHT_LABELS_FA.get(p.get("cpi_status"), "—"),
            _LIGHT_LABELS_FA.get(p.get("margin_state"), "—"),
            p.get("pv_source_label"), p.get("filename"),
        ]
        for c in bundle["companies"] for p in c["projects"]
    ]
    _style_sheet(wb.create_sheet("پروژه‌ها (EVM)"), proj_cols, proj_rows)

    # Sheet 3: Operational volumes
    vol_cols = ["شرکت", "کارگاه", "آیتم", "مقدار", "واحد", "تعداد ردیف", "تأییدنشده"]
    _style_sheet(wb.create_sheet("احجام عملیات"), vol_cols, bundle["volume_rows"])

    # Sheet 4: Causes & manager notes
    cause_cols = ["شرکت", "دسته علت", "یادداشت"]
    cause_rows = [[n.get("company"), n.get("category"), n.get("text")] for n in bundle["holding_causes"]["notes"]]
    _style_sheet(wb.create_sheet("علل و یادداشت‌ها"), cause_cols, cause_rows)

    # Sheet 5: File receipt snapshot
    file_cols = ["شرکت", "نام فایل", "نوع", "وضعیت", "زمان دریافت (شمسی)", "زمان دریافت (ISO)", "هش محتوا", "تعداد هشدار"]
    file_rows = [
        [f["company"], f["filename"], f["kind_label"], f["status"], f["received_at_fa"], f["received_at"], f["content_hash"], f["warning_count"]]
        for f in bundle["files_snapshot"]
    ]
    _style_sheet(wb.create_sheet("شناسنامه فایل‌ها"), file_cols, file_rows)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@lru_cache(maxsize=4)
def _font_data_uri(filename: str) -> str | None:
    for directory in _FONT_DIRS:
        candidate = directory / filename
        if candidate.exists():
            return f"data:font/ttf;base64,{base64.b64encode(candidate.read_bytes()).decode()}"
    return None


def _chromium_executable() -> str | None:
    configured = get_settings().technical_office_chromium_path
    if configured and Path(configured).exists():
        return configured
    for candidate in _CHROMIUM_CANDIDATES:
        found = shutil.which(candidate)
        if found:
            return found
    return None


def render_weekly_html(bundle: dict[str, Any]) -> str:
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=True, enable_async=False)
    template = env.get_template("weekly_report.html")
    return template.render(
        **bundle,
        font_regular=_font_data_uri("Vazirmatn-Regular.ttf"),
        font_bold=_font_data_uri("Vazirmatn-Bold.ttf"),
    )


def render_weekly_pdf(bundle: dict[str, Any]) -> bytes:
    """Blocking: renders the weekly executive HTML to an A4-landscape PDF via Playwright/Chromium."""
    from playwright.sync_api import sync_playwright

    html = render_weekly_html(bundle)
    executable = _chromium_executable()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=executable) if executable else p.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            return page.pdf(format="A4", landscape=True, print_background=True, prefer_css_page_size=True)
        finally:
            browser.close()


def _pack_root() -> Path:
    return Path(get_settings().upload_dir).resolve()


def _atomic_write(rel_path: str, payload: bytes) -> str:
    root = _pack_root()
    target = (root / rel_path).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Pack path escapes upload_dir")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_bytes(payload)
    os.replace(tmp, target)
    return rel_path


def resolve_pack_path(rel_path: str | None) -> Path | None:
    if not rel_path:
        return None
    root = _pack_root()
    candidate = (root / rel_path).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


def _pack_is_stale(pack: WeeklyPack | None, report: Report, current_files: list[dict[str, Any]]) -> bool:
    if pack is None or pack.generated_at is None:
        return True
    if report.updated_at and report.updated_at > pack.generated_at:
        return True
    # Compare file roster (id + hash + status) so adding/re-running a file marks the cached pack stale.
    def sig(items: list[dict]) -> list[tuple]:
        return sorted((str(i.get("file_id")), i.get("content_hash"), i.get("status")) for i in items)
    return sig(pack.files_snapshot or []) != sig(current_files)


def serialize_pack(pack: WeeklyPack | None, report: Report, current_files: list[dict[str, Any]]) -> dict[str, Any]:
    if pack is None:
        return {
            "report_id": str(report.id),
            "status": "not_generated",
            "trigger": None,
            "generated_at": None,
            "generated_at_fa": None,
            "stale": True,
            "has_pdf": False,
            "has_xlsx": False,
            "files_snapshot": current_files,
            "error_message": None,
        }
    pdf_ok = resolve_pack_path(pack.pdf_path) is not None
    xlsx_ok = resolve_pack_path(pack.xlsx_path) is not None
    return {
        "report_id": str(report.id),
        "status": pack.status,
        "trigger": pack.trigger,
        "generated_at": pack.generated_at.isoformat() if pack.generated_at else None,
        "generated_at_fa": _fmt_jalali_datetime(pack.generated_at) if pack.generated_at else None,
        "stale": _pack_is_stale(pack, report, current_files) or not (pdf_ok and xlsx_ok),
        "has_pdf": pdf_ok,
        "has_xlsx": xlsx_ok,
        "files_snapshot": pack.files_snapshot or current_files,
        "error_message": pack.error_message,
    }


async def get_pack_status(db: AsyncSession, report: Report) -> dict[str, Any]:
    pack = (await db.execute(select(WeeklyPack).where(WeeklyPack.report_id == report.id))).scalar_one_or_none()
    files = (await db.execute(
        select(ReportFile, Company.name)
        .join(Company, Company.id == ReportFile.company_id)
        .where(ReportFile.report_id == report.id)
        .order_by(Company.name, ReportFile.created_at)
    )).all()
    return serialize_pack(pack, report, _file_snapshot_rows(files))


async def generate_weekly_pack(
    db: AsyncSession, report: Report, *, trigger: str = "manual", include_pdf: bool = True,
) -> dict[str, Any]:
    """Generates and persists both XLSX and PDF for one report, returning the serialized pack status."""
    if report.status in (ReportStatus.DRAFT, ReportStatus.PROCESSING):
        raise ConflictError("Run the report before generating the weekly executive pack")

    now = datetime.now(timezone.utc)
    bundle = await collect_pack_bundle(db, report, now)
    rel_xlsx = f"vr_packs/{report.id}/weekly-report.xlsx"
    rel_pdf = f"vr_packs/{report.id}/weekly-report.pdf"

    xlsx_bytes = await asyncio.to_thread(build_weekly_xlsx, bundle)
    saved_xlsx = await asyncio.to_thread(_atomic_write, rel_xlsx, xlsx_bytes)

    saved_pdf: str | None = None
    pdf_error: str | None = None
    if include_pdf:
        try:
            pdf_bytes = await asyncio.to_thread(render_weekly_pdf, bundle)
            saved_pdf = await asyncio.to_thread(_atomic_write, rel_pdf, pdf_bytes)
        except Exception as exc:  # noqa: BLE001 - Excel stays available even if Chromium is unavailable
            pdf_error = f"PDF rendering failed: {exc}"
            logger.exception("Weekly pack PDF rendering failed for report %s", report.id)

    pack = (await db.execute(select(WeeklyPack).where(WeeklyPack.report_id == report.id))).scalar_one_or_none()
    if pack is None:
        pack = WeeklyPack(report_id=report.id)
        db.add(pack)
    pack.trigger = trigger
    pack.xlsx_path = saved_xlsx
    pack.pdf_path = saved_pdf
    pack.files_snapshot = bundle["files_snapshot"]
    pack.generated_at = now
    pack.error_message = pdf_error
    pack.status = "ready" if (saved_pdf is not None or not include_pdf) else "failed"
    await db.commit()
    await db.refresh(pack)
    return serialize_pack(pack, report, bundle["files_snapshot"])


async def ensure_pack_file(db: AsyncSession, report: Report, fmt: str) -> tuple[bytes, str, str]:
    """Returns (bytes, media_type, filename) for `pdf` or `xlsx`, generating/refreshing automatically if needed."""
    pack = (await db.execute(select(WeeklyPack).where(WeeklyPack.report_id == report.id))).scalar_one_or_none()
    files = (await db.execute(
        select(ReportFile, Company.name)
        .join(Company, Company.id == ReportFile.company_id)
        .where(ReportFile.report_id == report.id)
        .order_by(Company.name, ReportFile.created_at)
    )).all()
    current_files = _file_snapshot_rows(files)
    path_attr = "pdf_path" if fmt == "pdf" else "xlsx_path"
    resolved = resolve_pack_path(getattr(pack, path_attr, None)) if pack else None
    if resolved is None or _pack_is_stale(pack, report, current_files):
        await generate_weekly_pack(db, report, trigger="manual", include_pdf=(fmt == "pdf"))
        pack = (await db.execute(select(WeeklyPack).where(WeeklyPack.report_id == report.id))).scalar_one_or_none()
        resolved = resolve_pack_path(getattr(pack, path_attr, None)) if pack else None
    if resolved is None:
        detail = (pack.error_message if pack and pack.error_message else None) or f"Weekly pack {fmt} could not be generated"
        raise ConflictError(detail)
    body = await asyncio.to_thread(resolved.read_bytes)
    media = "application/pdf" if fmt == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    filename = f"weekly-report-{str(report.id)[:8]}.{fmt}"
    return body, media, filename


def enqueue_weekly_pack(report_id: uuid.UUID, trigger: str = "auto") -> None:
    """Queues weekly-pack generation on `vr-worker`. Best-effort: queue failure never breaks report runs or publish."""
    try:
        from redis import Redis
        from rq import Queue

        s = get_settings()
        queue = Queue(s.vr_queue_name, connection=Redis.from_url(s.redis_url))
        queue.enqueue(
            "app.features.volume_report.weekly_pack.run_weekly_pack_sync",
            report_id,
            trigger,
            job_timeout=s.vr_job_timeout_seconds,
        )
    except Exception:  # noqa: BLE001
        logger.warning("Could not enqueue auto weekly pack for report %s", report_id, exc_info=True)


async def run_weekly_pack(report_id: uuid.UUID, trigger: str = "auto") -> None:
    async with async_session_factory() as db:
        report = await db.get(Report, report_id)
        if report is None or report.status in (ReportStatus.DRAFT, ReportStatus.PROCESSING):
            return
        try:
            await generate_weekly_pack(db, report, trigger=trigger, include_pdf=True)
        except Exception:  # noqa: BLE001
            logger.exception("Auto weekly pack job failed for report %s", report_id)


def run_weekly_pack_sync(report_id: uuid.UUID, trigger: str = "auto") -> None:
    """RQ entry point for `vr-worker`."""
    asyncio.run(run_weekly_pack(report_id, trigger))
