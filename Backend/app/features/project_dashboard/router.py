"""Endpoints of the per-project revenue & cost dashboard (Rahkaran financial DB).

Same gate as the budget dashboard: only users with accounting access (`can_use_accounting`).
"""

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import UserContext, get_current_user_context
from app.core.exceptions import BadRequestError, ForbiddenError
from app.features.project_dashboard import service
from app.features.project_dashboard.schemas import ProjectDetailResponse, ProjectDocumentsResponse, ProjectOverviewResponse

router = APIRouter(prefix="/project-dashboard", tags=["project-dashboard"])


def _require_accounting_access(context: UserContext) -> None:
    if not context.can_use_accounting:
        raise ForbiddenError("Accounting access is required for the project dashboard")


def _check_range(from_month: int, to_month: int) -> None:
    if from_month > to_month:
        raise BadRequestError("ماه شروع بازه باید قبل از ماه پایان باشد")


@router.get("", response_model=ProjectOverviewResponse)
async def get_project_overview(
    context: UserContext = Depends(get_current_user_context),
    fiscal_year: int = Query(..., ge=1370, le=1500, description="Fiscal year label, e.g. 1404 (starts in مهر)"),
    from_month: int = Query(1, ge=1, le=12, description="From fiscal month (1=مهر)"),
    to_month: int = Query(12, ge=1, le=12, description="Up to which fiscal month to include (1=مهر … 12=شهریور)"),
    db: AsyncSession = Depends(get_db),
):
    """Revenue, cost and gross profit of every project of the period, reconciled with the budget dashboard."""
    _require_accounting_access(context)
    _check_range(from_month, to_month)
    return await service.build_overview(fiscal_year=fiscal_year, from_month=from_month, to_month=to_month, db=db)


@router.get("/{code}", response_model=ProjectDetailResponse)
async def get_project_detail(
    code: str = Path(..., pattern=r"^66\d{4}$", description="Rahkaran contract cost-centre code, e.g. 661279"),
    context: UserContext = Depends(get_current_user_context),
    fiscal_year: int = Query(..., ge=1370, le=1500),
    from_month: int = Query(1, ge=1, le=12),
    to_month: int = Query(12, ge=1, le=12),
    db: AsyncSession = Depends(get_db),
):
    """One project: period figures, 12-month trend of the fiscal year, cost by nature and the multi-year history."""
    _require_accounting_access(context)
    _check_range(from_month, to_month)
    return await service.build_detail(code=code, fiscal_year=fiscal_year, from_month=from_month, to_month=to_month, db=db)


@router.get("/{code}/documents", response_model=ProjectDocumentsResponse)
async def get_project_documents(
    code: str = Path(..., pattern=r"^66\d{4}$", description="Rahkaran contract cost-centre code, e.g. 661279"),
    context: UserContext = Depends(get_current_user_context),
    fiscal_year: int = Query(..., ge=1370, le=1500),
    from_month: int = Query(1, ge=1, le=12),
    to_month: int = Query(12, ge=1, le=12),
    kind: str = Query("all", pattern="^(all|revenue|cost)$", description="Which side to list"),
    q: str = Query("", max_length=80, description="Free text over description, counterparty, account, equipment, registrant or voucher number"),
    sort: str = Query("date", pattern="^(date|amount)$", description="date = newest first (default), amount = largest first"),
    offset: int = Query(0, ge=0, le=1_000_000),
    limit: int = Query(50, ge=1, le=service.MAX_PAGE),
):
    """The project's revenue/cost documents of the period, newest first, with totals over the whole filtered set."""
    _require_accounting_access(context)
    _check_range(from_month, to_month)
    return await service.build_documents(
        code=code, fiscal_year=fiscal_year, from_month=from_month, to_month=to_month,
        kind=kind, query=q, sort=sort, offset=offset, limit=limit,
    )
