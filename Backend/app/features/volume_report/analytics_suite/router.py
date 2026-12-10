"""API router for Orbit Analytics Suite (`/api/v1/volume-reports/suite/*`).

Mounted inside `volume_report/router.py` BEFORE `/{report_id}` dynamic paths so static `/suite/*` routes never
collide with UUID path parameters. Access control reuses `service.check_project_access` (project member only;
outsider 403, missing project 404).
"""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import UserContext, get_current_user_context
from app.features.volume_report import service
from app.features.volume_report.models import (
    EvmRow, ExpenseRow, Line, LinePrice, RawSheet, Report, ReportFile, ReportStatus,
)

suite_router = APIRouter(prefix="/suite", tags=["volume-reports-analytics-suite"])

_PROCESSED_STATUSES = (
    ReportStatus.PUBLISHED, ReportStatus.READY, ReportStatus.NEEDS_REVIEW, ReportStatus.AWAITING_USER,
)

SUITE_MODULES = [
    {
        "key": "audit", "phase": 2, "status": "planned",
        "title": "ممیزی سلامت و کشف تناقض‌ها",
        "subtitle": "۸ آزمون تطابق متقابل (EVM، درآمد، هزینه، فرمول، کپی‌کاری و ضریب آماده‌به‌کار)",
    },
    {
        "key": "evm-risk", "phase": 3, "status": "planned",
        "title": "EVM احتمالاتی و ریسک تکمیل",
        "subtitle": "EAC سه‌سناریویی، TCPI، شبیه‌سازی مونت‌کارلو (P10/P50/P90) و نمودار کنترل آماری SPC",
    },
    {
        "key": "revenue", "phase": 3, "status": "planned",
        "title": "ساختار درآمد، تعدیل و قیمت واحد",
        "subtitle": "تجزیه‌ی صورت‌وضعیت پایه، ضرایب و تعدیل، شاخص شکنندگی و کشف Outlier قیمت واحد (MAD)",
    },
    {
        "key": "fleet", "phase": 2, "status": "planned",
        "title": "آزمایشگاه ناوگان و نشت هزینه",
        "subtitle": "تجزیه‌ی ۵ وضعیت ماشین‌آلات، نشت ریالی بیکاری/خرابی، OEE و بنچ‌مارک نرخ ساعتی",
    },
    {
        "key": "costs", "phase": 4, "status": "planned",
        "title": "پیمانکاران جزء، مصالح و اقتصاد واحد",
        "subtitle": "پارتوی ۸۰/۲۰ هزینه، شاخص تمرکز HHI پیمانکاران، Burn Rate کارگاه متوقف و هزینه‌ی واحد کار",
    },
    {
        "key": "forecasting", "phase": 4, "status": "planned",
        "title": "آزمایشگاه پیش‌بینی و شبیه‌ساز What-If",
        "subtitle": "WAPE و Theil's U، Backtest مدل‌های آماری در برابر پیش‌بینی دستی و شبیه‌سازی سناریو",
    },
    {
        "key": "portfolio", "phase": 5, "status": "planned",
        "title": "همبستگی، بهینه‌سازی سبد و کاوشگر داده",
        "subtitle": "ماتریس همبستگی (r / p-value)، خوشه‌بندی، بهینه‌ساز تخصیص بودجه/ماشین و خروجی خام",
    },
]


@suite_router.get("/overview")
async def suite_overview(
    project_id: uuid.UUID,
    report_id: uuid.UUID | None = Query(default=None),
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Inventory and readiness overview for the 7-page Analytics Suite on one project."""
    await service.check_project_access(db, context, project_id)

    reports = (await db.execute(
        select(Report)
        .where(Report.project_id == project_id, Report.status.in_(_PROCESSED_STATUSES))
        .order_by(Report.period_start.desc(), Report.version.desc(), Report.created_at.desc())
    )).scalars().all()

    selected = next((r for r in reports if r.id == report_id), None) if report_id else (reports[0] if reports else None)

    coverage = {
        "reports_processed": len(reports),
        "files": 0, "evm_rows": 0, "volume_lines": 0,
        "expense_rows": 0, "line_prices": 0, "raw_sheets": 0,
    }
    if selected is not None:
        file_ids_q = select(ReportFile.id).where(ReportFile.report_id == selected.id)
        coverage["files"] = int(await db.scalar(select(func.count()).select_from(ReportFile).where(ReportFile.report_id == selected.id)) or 0)
        coverage["evm_rows"] = int(await db.scalar(select(func.count()).select_from(EvmRow).where(EvmRow.report_file_id.in_(file_ids_q))) or 0)
        coverage["volume_lines"] = int(await db.scalar(select(func.count()).select_from(Line).where(Line.report_file_id.in_(file_ids_q))) or 0)
        coverage["expense_rows"] = int(await db.scalar(select(func.count()).select_from(ExpenseRow).where(ExpenseRow.report_file_id.in_(file_ids_q))) or 0)
        coverage["line_prices"] = int(await db.scalar(select(func.count()).select_from(LinePrice).where(LinePrice.report_file_id.in_(file_ids_q))) or 0)
        coverage["raw_sheets"] = int(await db.scalar(select(func.count()).select_from(RawSheet).where(RawSheet.report_file_id.in_(file_ids_q))) or 0)

    return {
        "project_id": str(project_id),
        "selected_report": (
            {
                "id": str(selected.id), "title": selected.title, "period_label": selected.period_label,
                "period_start": str(selected.period_start), "period_end": str(selected.period_end),
                "status": selected.status.value,
            }
            if selected else None
        ),
        "reports": [
            {
                "id": str(r.id), "title": r.title, "period_label": r.period_label,
                "period_start": str(r.period_start), "period_end": str(r.period_end), "status": r.status.value,
            }
            for r in reports[:26]
        ],
        "coverage": coverage,
        "modules": SUITE_MODULES,
    }
