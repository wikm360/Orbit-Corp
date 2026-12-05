"""Endpoints of the management budget-vs-performance dashboard (Rahkaran financial DB).

Access follows the financial-permission model: only users with accounting access
(`can_use_accounting`) may read these dashboards — the same gate as the `ask_accounting_db` tool.
"""

import fastapi
from fastapi import APIRouter, Depends, Query

from app.core.dependencies import UserContext, get_current_user_context
from app.core.exceptions import ForbiddenError
from app.features.budget_dashboard import service
from app.features.budget_dashboard.schemas import BudgetDashboardResponse, FiscalYearOption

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
    to_month: int = Query(12, ge=1, le=12, description="Up to which fiscal month to include (1=مهر … 12=شهریور)"),
):
    """Management budget-vs-performance dashboard for fiscal year months 1..to_month."""
    _require_accounting_access(context)
    return await service.build_dashboard(fiscal_year=fiscal_year, to_month=to_month)
