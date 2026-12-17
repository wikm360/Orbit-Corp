"""Endpoints of the management budget-vs-performance dashboard (Rahkaran financial DB).

Access follows the financial-permission model: only users with accounting access
(`can_use_accounting`) may read these dashboards — the same gate as the `ask_accounting_db` tool.
"""

import uuid
from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import UserContext, get_current_user_context, require_budget_management_access
from app.core.exceptions import BadRequestError, ForbiddenError
from app.features.budget_dashboard import service
from app.features.budget_dashboard.schemas import BudgetDashboardResponse, BudgetImportRead, FiscalYearOption, PeriodInputRow
from app.features.auth.models import User

router = APIRouter(prefix="/budget-dashboard", tags=["budget-dashboard"])


def _require_accounting_access(context: UserContext) -> None:
    if not context.can_use_accounting:
        raise ForbiddenError("Accounting access is required for the budget dashboard")


@router.get("/fiscal-years", response_model=list[FiscalYearOption])
async def get_fiscal_years(context: UserContext = Depends(get_current_user_context)):
    """Fiscal years available in Rahkaran for the dashboard selectors (newest first)."""
    _require_accounting_access(context)
    return await service.list_fiscal_years()


@router.get("", response_model=BudgetDashboardResponse)
async def get_budget_dashboard(
    context: UserContext = Depends(get_current_user_context),
    fiscal_year: int = Query(..., ge=1370, le=1500, description="Fiscal year label, e.g. 1404 (starts in مهر)"),
    from_month: int = Query(1, ge=1, le=12, description="From fiscal month (1=مهر)"),
    to_month: int = Query(12, ge=1, le=12, description="Up to which fiscal month to include (1=مهر … 12=شهریور)"),
    db: AsyncSession = Depends(get_db),
):
    """Actuals for the selected fiscal-month range compared with revenue-scaled approved budget."""
    _require_accounting_access(context)
    if from_month > to_month:
        raise BadRequestError("ماه شروع بازه باید قبل از ماه پایان باشد")
    return await service.build_dashboard(fiscal_year=fiscal_year, from_month=from_month, to_month=to_month, db=db)


@router.get("/budgets", response_model=list[BudgetImportRead])
async def list_budget_versions(
    fiscal_year: int | None = Query(None, ge=1370, le=1500),
    _: User = Depends(require_budget_management_access),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_budget_versions(db, fiscal_year)


@router.post("/budgets/import", response_model=BudgetImportRead, status_code=201)
async def import_budget(
    fiscal_year: int = Query(..., ge=1370, le=1500),
    approval_date: str | None = Query(None),
    file: UploadFile = File(...),
    context: User = Depends(require_budget_management_access),
    db: AsyncSession = Depends(get_db),
):
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise BadRequestError("فقط فایل xlsx پشتیبانی می‌شود")
    data = await file.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        raise BadRequestError("حداکثر حجم فایل بودجه ۲۰ مگابایت است")
    return await service.import_budget_version(
        db, data=data, filename=file.filename or "budget.xlsx", fiscal_year=fiscal_year,
        approval_date=approval_date, uploaded_by=context.id,
    )


@router.delete("/budgets/{version_id}", status_code=204)
async def delete_budget(
    version_id: uuid.UUID,
    _: User = Depends(require_budget_management_access),
    db: AsyncSession = Depends(get_db),
):
    await service.delete_budget_version(db, version_id)


@router.post("/budgets/{version_id}/approve", response_model=BudgetImportRead)
async def approve_budget(
    version_id: uuid.UUID,
    context: User = Depends(require_budget_management_access),
    db: AsyncSession = Depends(get_db),
):
    return await service.approve_budget_version(db, version_id, approved_by=context.id)


@router.get("/period-inputs", response_model=list[PeriodInputRow])
async def get_period_inputs(
    fiscal_year: int = Query(..., ge=1370, le=1500),
    _: User = Depends(require_budget_management_access),
    db: AsyncSession = Depends(get_db),
):
    """The 12 fiscal months of manual inputs (headcount, unrecorded operating revenue/expense) of a year."""
    return await service.list_period_inputs(db, fiscal_year)


@router.put("/period-inputs", response_model=list[PeriodInputRow])
async def save_period_inputs(
    payload: list[PeriodInputRow],
    fiscal_year: int = Query(..., ge=1370, le=1500),
    context: User = Depends(require_budget_management_access),
    db: AsyncSession = Depends(get_db),
):
    """Upserts the given months (an all-empty month is removed); amounts in Rial."""
    return await service.save_period_inputs(db, fiscal_year, payload, updated_by=context.id)
