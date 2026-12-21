"""Per-project (contract) revenue & cost, computed with the SAME definitions as the budget dashboard.

The definitions (4-digit GL codes, valid/regular voucher filter, fiscal-month periods, expense natures) are
imported from `budget_dashboard.service`, never copied, so a project figure can never drift from the company
figure. Every statement is fixed T-SQL on the read-only `ai.ledger_lines`; the only parameters are validated
integers and a contract code that matches `^66\\d{4}$`.

Per project (tafsili level 4 = contract cost centre, `contract_dl_code`):
- revenue = operating revenue (4110); cost = operating cost (1117 + 5111 + 5112 + 6113 + 6112); gross profit = revenue − cost.
- The overview reconciles to the budget dashboard: Σ projects + lines with no contract tafsili («بدون پروژه»)
  + the manual «unrecorded» amounts of the budget panel = the dashboard's operating revenue / cost.
- Head-office overhead (6213) is booked on a «دفتر مرکزی» cost centre; it is shown as one number, not allocated.
"""

import asyncio
import re
from collections import defaultdict

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.features.budget_dashboard.service import (
    _ADMIN_CODE,
    _BASE_FILTER,
    _GL4,
    _LEVEL6_NATURE_CASE,
    _NATURE_KEYS,
    _OPERATING_COST_CODES,
    REVENUE_CLASS,
    _codes,
    _load_period_inputs,
    _num,
    _period_filter,
    _rows_to_dicts,
    period_label,
)
from app.features.db_connector.executor import DbExecutionError, data_freshness, execute_query
from app.features.project_dashboard.schemas import (
    ProjectDetailResponse,
    ProjectDocumentLine,
    ProjectDocumentsResponse,
    ProjectFigures,
    ProjectMonth,
    ProjectNature,
    ProjectOverviewResponse,
    ProjectSummary,
    ProjectTotals,
    ProjectYear,
    ReconciliationLine,
)

CONTRACT_CODE_RE = re.compile(r"^66\d{4}$")
_REVENUE_CODE = "4110"
_MAX_ROWS = 5000  # contracts × months of a year stay far below this; truncation is treated as an error
_REVENUE_SQL = f"SUM(CASE WHEN {_GL4} = '{_REVENUE_CODE}' THEN -net_debit ELSE 0 END)"
_COST_SQL = f"SUM(CASE WHEN {_GL4} IN {_codes(*_OPERATING_COST_CODES)} THEN net_debit ELSE 0 END)"
_PROJECT_CODES = _codes(_REVENUE_CODE, *_OPERATING_COST_CODES)


async def _query(sql: str) -> list[dict]:
    result = await execute_query(sql, max_rows=_MAX_ROWS)
    if result.truncated:
        raise DbExecutionError("Project dashboard result exceeded the row limit")
    return _rows_to_dicts(result)


def _figures(revenue: float, cost: float) -> ProjectFigures:
    return ProjectFigures(
        revenue=revenue,
        cost=cost,
        gross_profit=revenue - cost,
        margin=(revenue - cost) / revenue if revenue > 0 else None,
    )


def _overview_sql(fiscal_year: int, from_month: int, to_month: int) -> str:
    """One row per contract × fiscal month (the lines without a contract tafsili form the NULL group)."""
    return f"""
    SELECT contract_dl_code AS code, MAX(contract_name) AS name, fiscal_month_no AS fiscal_month,
           {_REVENUE_SQL} AS revenue,
           {_COST_SQL} AS cost,
           SUM(CASE WHEN {_GL4} = '{_ADMIN_CODE}' THEN net_debit ELSE 0 END) AS admin
    FROM ai.ledger_lines
    WHERE {_BASE_FILTER} AND {_period_filter(fiscal_year, from_month, to_month)}
          AND {_GL4} IN {_codes(_REVENUE_CODE, *_OPERATING_COST_CODES, _ADMIN_CODE)}
    GROUP BY contract_dl_code, fiscal_month_no
    """


def _company_sql(fiscal_year: int, from_month: int, to_month: int) -> str:
    return f"""
    SELECT {_REVENUE_SQL} AS revenue, {_COST_SQL} AS cost
    FROM ai.ledger_lines
    WHERE {_BASE_FILTER} AND {_period_filter(fiscal_year, from_month, to_month)} AND {_GL4} IN {_PROJECT_CODES}
    """


def _monthly_sql(code: str, fiscal_year: int) -> str:
    return f"""
    SELECT fiscal_month_no AS fiscal_month, MAX(contract_name) AS name, {_REVENUE_SQL} AS revenue, {_COST_SQL} AS cost
    FROM ai.ledger_lines
    WHERE {_BASE_FILTER} AND fiscal_year = {fiscal_year} AND contract_dl_code = '{code}' AND {_GL4} IN {_PROJECT_CODES}
    GROUP BY fiscal_month_no
    """


def _years_sql(code: str) -> str:
    return f"""
    SELECT fiscal_year, MAX(contract_name) AS name, {_REVENUE_SQL} AS revenue, {_COST_SQL} AS cost
    FROM ai.ledger_lines
    WHERE {_BASE_FILTER} AND contract_dl_code = '{code}' AND {_GL4} IN {_PROJECT_CODES}
    GROUP BY fiscal_year
    """


def _natures_sql(code: str, fiscal_year: int, from_month: int, to_month: int) -> str:
    return f"""
    SELECT {_LEVEL6_NATURE_CASE} AS title, SUM(net_debit) AS amount
    FROM ai.ledger_lines
    WHERE {_BASE_FILTER} AND NOT ({REVENUE_CLASS}) AND contract_dl_code = '{code}'
          AND {_GL4} IN {_codes(*_OPERATING_COST_CODES)} AND {_period_filter(fiscal_year, from_month, to_month)}
    GROUP BY {_LEVEL6_NATURE_CASE}
    HAVING SUM(net_debit) <> 0
    ORDER BY amount DESC
    """


def _pick_name(names: list[str]) -> str:
    """Titles of one contract code can differ by month in the source; the longest is the most descriptive."""
    cleaned = [name.strip() for name in names if name and name.strip()]
    return max(cleaned, key=len) if cleaned else ""


async def _manual_amounts(db: AsyncSession, fiscal_year: int, from_month: int, to_month: int) -> tuple[float, float]:
    inputs = await _load_period_inputs(db, fiscal_year, from_month, to_month)
    return (
        sum(float(entry.unrecorded_operating_revenue) for entry in inputs),
        sum(float(entry.unrecorded_operating_expense) for entry in inputs),
    )


async def build_overview(*, fiscal_year: int, from_month: int, to_month: int, db: AsyncSession) -> ProjectOverviewResponse:
    rows_task, manual_task, fresh_task = await asyncio.gather(
        _query(_overview_sql(fiscal_year, from_month, to_month)),
        _manual_amounts(db, fiscal_year, from_month, to_month),
        data_freshness(),
    )
    manual_revenue, manual_cost = manual_task

    per_code: dict[str, dict] = {}
    unassigned_revenue = unassigned_cost = admin_total = 0.0
    for row in rows_task:
        revenue, cost, admin = _num(row, "revenue"), _num(row, "cost"), _num(row, "admin")
        admin_total += admin
        code = row.get("code")
        if code is None:
            unassigned_revenue += revenue
            unassigned_cost += cost
            continue
        entry = per_code.setdefault(str(code), {"names": [], "months": defaultdict(lambda: [0.0, 0.0])})
        entry["names"].append(str(row.get("name") or ""))
        month = int(row["fiscal_month"])
        entry["months"][month][0] += revenue
        entry["months"][month][1] += cost

    projects: list[ProjectSummary] = []
    for code, entry in per_code.items():
        revenue = sum(values[0] for values in entry["months"].values())
        cost = sum(values[1] for values in entry["months"].values())
        if abs(revenue) < 1 and abs(cost) < 1:  # e.g. the head-office cost centre (overhead only)
            continue
        projects.append(ProjectSummary(
            code=code,
            name=_pick_name(entry["names"]) or f"پروژه {code}",
            **_figures(revenue, cost).model_dump(),
            months=[
                ProjectMonth(fiscal_month=month, revenue=entry["months"][month][0], cost=entry["months"][month][1])
                for month in range(from_month, to_month + 1)
            ],
        ))

    project_revenue = sum(project.revenue for project in projects)
    project_cost = sum(project.cost for project in projects)
    total_revenue = project_revenue + unassigned_revenue + manual_revenue
    total_cost = project_cost + unassigned_cost + manual_cost
    for project in projects:
        project.revenue_share = project.revenue / total_revenue if total_revenue > 0 else None
    projects.sort(key=lambda project: (-project.revenue, -project.cost, project.code))

    reconciliation = [
        ReconciliationLine(key="unassigned", title="بدون پروژه (سند بدون تفصیلی قرارداد)", revenue=unassigned_revenue, cost=unassigned_cost),
        ReconciliationLine(key="manual", title="ثبت‌نشدهٔ دستی (پنل مدیریت بودجه)", revenue=manual_revenue, cost=manual_cost),
    ]
    totals = ProjectTotals(
        **_figures(total_revenue, total_cost).model_dump(),
        project_count=len(projects),
        profitable_count=sum(1 for project in projects if project.gross_profit > 0),
        loss_count=sum(1 for project in projects if project.gross_profit < 0),
    )
    return ProjectOverviewResponse(
        fiscal_year=fiscal_year,
        from_month=from_month,
        to_month=to_month,
        period_label=period_label(fiscal_year, from_month, to_month),
        data_as_of=fresh_task,
        projects=projects,
        reconciliation=[line for line in reconciliation if abs(line.revenue) >= 1 or abs(line.cost) >= 1],
        totals=totals,
        admin_expense=admin_total,
        note=(
            "درآمد و هزینه‌ی هر پروژه با همان کدها و فرمول داشبورد بودجه محاسبه شده و جمع پروژه‌ها به‌علاوه‌ی ردیف‌های "
            "تطبیق، با درآمد و هزینه‌ی عملیاتی آن داشبورد برابر است. هزینه‌ی اداری (۶۲۱۳) مربوط به دفتر مرکزی است و بین پروژه‌ها تقسیم نمی‌شود."
        ),
    )


async def build_detail(*, code: str, fiscal_year: int, from_month: int, to_month: int, db: AsyncSession) -> ProjectDetailResponse:
    monthly_rows, year_rows, nature_rows, company_rows, manual, fresh = await asyncio.gather(
        _query(_monthly_sql(code, fiscal_year)),
        _query(_years_sql(code)),
        _query(_natures_sql(code, fiscal_year, from_month, to_month)),
        _query(_company_sql(fiscal_year, from_month, to_month)),
        _manual_amounts(db, fiscal_year, from_month, to_month),
        data_freshness(),
    )
    if not year_rows:
        raise NotFoundError("برای این پروژه در دیتابیس حسابداری درآمد یا هزینه‌ای ثبت نشده است")

    by_month = {int(row["fiscal_month"]): (_num(row, "revenue"), _num(row, "cost")) for row in monthly_rows}
    months = [ProjectMonth(fiscal_month=month, revenue=by_month.get(month, (0.0, 0.0))[0], cost=by_month.get(month, (0.0, 0.0))[1]) for month in range(1, 13)]
    in_range = [month for month in months if from_month <= month.fiscal_month <= to_month]
    revenue = sum(month.revenue for month in in_range)
    cost = sum(month.cost for month in in_range)

    years_sorted = sorted(year_rows, key=lambda row: int(row["fiscal_year"]))
    years = [ProjectYear(fiscal_year=int(row["fiscal_year"]), **_figures(_num(row, "revenue"), _num(row, "cost")).model_dump()) for row in years_sorted]

    company = company_rows[0] if company_rows else None
    company_revenue = _num(company, "revenue") + manual[0]
    natures_by_key: dict[str, ProjectNature] = {}
    for row in nature_rows:
        title = str(row["title"])
        key, display = _NATURE_KEYS.get(title, ("", title))
        key = key or "misc"
        amount = _num(row, "amount")
        if key in natures_by_key:
            natures_by_key[key].amount += amount
        else:
            natures_by_key[key] = ProjectNature(key=key, title="سایر هزینه‌ها (شامل دسته‌بندی‌نشده)" if key == "misc" else display, amount=amount)
    natures = sorted(natures_by_key.values(), key=lambda nature: -nature.amount)
    for nature in natures:
        nature.share = nature.amount / cost if cost > 0 else None

    return ProjectDetailResponse(
        code=code,
        name=_pick_name([str(row.get("name") or "") for row in [*monthly_rows, *year_rows]]) or f"پروژه {code}",
        fiscal_year=fiscal_year,
        from_month=from_month,
        to_month=to_month,
        period_label=period_label(fiscal_year, from_month, to_month),
        data_as_of=fresh,
        period=_figures(revenue, cost),
        revenue_share=revenue / company_revenue if company_revenue > 0 else None,
        months=months,
        natures=natures,
        years=years,
        lifetime=_figures(sum(year.revenue for year in years), sum(year.cost for year in years)),
    )


# ----------------------------------------------------------------------------------------------- documents (drill-down)

_SEARCH_TOKEN_RE = re.compile(r"[\w\-/.]+")
_SEARCH_COLUMNS = ("line_description", "voucher_description", "counterparty_name", "sl_title", "equipment_name", "expense_item_name", "created_by")
MAX_PAGE = 200


def _search_conditions(query: str) -> list[str]:
    """T-SQL `AND` conditions for a free-text query. The text never reaches SQL as typed: only word characters, `-`, `/` and `.`
    survive (no quote, bracket, `%` or `_`), up to five words of 40 characters, Persian/Arabic yeh and kaf are matched both ways."""
    conditions: list[str] = []
    for raw in _SEARCH_TOKEN_RE.findall(query or "")[:5]:
        token = raw.replace("_", "")[:40]
        if not token:
            continue
        pattern = token.replace("ی", "[یي]").replace("ي", "[یي]").replace("ک", "[کك]").replace("ك", "[کك]")
        likes = [f"ISNULL({column}, N'') LIKE N'%{pattern}%'" for column in _SEARCH_COLUMNS]
        if token.isdigit():
            likes.append(f"CAST(voucher_number AS NVARCHAR(30)) = N'{token}'")
        conditions.append("(" + " OR ".join(likes) + ")")
    return conditions


def _documents_where(code: str, fiscal_year: int, from_month: int, to_month: int, kind: str, query: str) -> str:
    codes = {"revenue": (_REVENUE_CODE,), "cost": _OPERATING_COST_CODES}.get(kind, (_REVENUE_CODE, *_OPERATING_COST_CODES))
    # is_wip_transfer = 0 drops the year-end «بستن حساب کار در جریان» voucher (1117 → 5111): the original detailed 1117 lines stay,
    # so the sum of the rows equals the dashboard cost of the project without listing the same money twice.
    parts = [
        _BASE_FILTER,
        f"contract_dl_code = '{code}'",
        _period_filter(fiscal_year, from_month, to_month),
        "is_wip_transfer = 0",
        f"{_GL4} IN {_codes(*codes)}",
        *_search_conditions(query),
    ]
    return " AND ".join(parts)


_AMOUNT_SQL = f"CASE WHEN {_GL4} = '{_REVENUE_CODE}' THEN -net_debit ELSE net_debit END"


def _documents_page_sql(where: str, sort: str, offset: int, limit: int) -> str:
    order = (
        f"ABS({_AMOUNT_SQL}) DESC, voucher_date DESC, line_id DESC"
        if sort == "amount"
        else "voucher_date DESC, voucher_number DESC, voucher_id DESC, line_id DESC"
    )
    return f"""
    SELECT voucher_id, voucher_number, jalali_date, voucher_state, voucher_type, created_by,
           {_GL4} AS gl4, sl_code, sl_title, detail_category, counterparty_name, equipment_name, expense_item_name,
           line_description, voucher_description,
           {_AMOUNT_SQL} AS amount,
           CASE WHEN {_GL4} = '{_REVENUE_CODE}' THEN 'revenue' ELSE 'cost' END AS kind
    FROM ai.ledger_lines
    WHERE {where}
    ORDER BY {order}
    OFFSET {int(offset)} ROWS FETCH NEXT {int(limit)} ROWS ONLY
    """


def _documents_totals_sql(where: str) -> str:
    return f"""
    SELECT COUNT_BIG(*) AS total_count,
           SUM(CASE WHEN {_GL4} = '{_REVENUE_CODE}' THEN -net_debit ELSE 0 END) AS revenue,
           SUM(CASE WHEN {_GL4} <> '{_REVENUE_CODE}' THEN net_debit ELSE 0 END) AS cost
    FROM ai.ledger_lines
    WHERE {where}
    """


def _text(row: dict, key: str) -> str:
    value = row.get(key)
    return "" if value is None else str(value).strip()


async def build_documents(
    *, code: str, fiscal_year: int, from_month: int, to_month: int, kind: str = "all", query: str = "",
    sort: str = "date", offset: int = 0, limit: int = 50,
) -> ProjectDocumentsResponse:
    """The project's revenue and operating-cost ledger lines of the period, newest first (who booked what, on which voucher)."""
    kind = kind if kind in ("all", "revenue", "cost") else "all"
    sort = "amount" if sort == "amount" else "date"
    limit = max(1, min(int(limit), MAX_PAGE))
    offset = max(0, int(offset))
    where = _documents_where(code, fiscal_year, from_month, to_month, kind, query)
    rows, totals_rows = await asyncio.gather(
        _query(_documents_page_sql(where, sort, offset, limit)),
        _query(_documents_totals_sql(where)),
    )
    totals = totals_rows[0] if totals_rows else {}
    total_count = int(totals.get("total_count") or 0)
    items = [
        ProjectDocumentLine(
            voucher_id=int(row["voucher_id"]) if row.get("voucher_id") is not None else None,
            voucher_number=_text(row, "voucher_number"),
            date=_text(row, "jalali_date"),
            voucher_state=_text(row, "voucher_state"),
            voucher_type=_text(row, "voucher_type"),
            created_by=_text(row, "created_by"),
            kind=_text(row, "kind") or "cost",
            gl_code=_text(row, "gl4"),
            account_code=_text(row, "sl_code"),
            account_title=_text(row, "sl_title"),
            category=_text(row, "detail_category"),
            counterparty=_text(row, "counterparty_name"),
            equipment=_text(row, "equipment_name"),
            expense_item=_text(row, "expense_item_name"),
            description=_text(row, "line_description") or _text(row, "voucher_description"),
            amount=_num(row, "amount"),
        )
        for row in rows
    ]
    return ProjectDocumentsResponse(
        code=code,
        fiscal_year=fiscal_year,
        from_month=from_month,
        to_month=to_month,
        kind=kind,
        query=(query or "").strip()[:80],
        sort=sort,
        offset=offset,
        limit=limit,
        total_count=total_count,
        has_more=offset + len(items) < total_count,
        total_revenue=_num(totals, "revenue"),
        total_cost=_num(totals, "cost"),
        items=items,
        note=(
            "ردیف‌های سند (هر سند ممکن است چند ردیف داشته باشد) با همان فیلتر و کدهای داشبورد؛ سند «بستن حساب کار در جریان» پایان سال "
            "نمایش داده نمی‌شود چون همان هزینهٔ ریز اسناد را دوباره منتقل می‌کند. اسناد «موقت» هنوز بررسی نشده‌اند."
        ),
    )
