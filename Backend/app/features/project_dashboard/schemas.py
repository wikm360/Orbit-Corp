"""Response schemas of the per-project (contract) revenue & cost dashboard (Rahkaran financial DB).

All amounts are Rial. «Project» = a contract cost centre of Rahkaran (tafsili level 4, code 66xxxx).
"""

from pydantic import BaseModel, Field


class ProjectMonth(BaseModel):
    fiscal_month: int  # 1 = مهر … 12 = شهریور
    revenue: float = 0.0
    cost: float = 0.0


class ProjectFigures(BaseModel):
    """The two figures the finance team defines per project plus the derived ones."""

    revenue: float = 0.0  # 4110
    cost: float = 0.0  # 1117 + 5111 + 5112 + 6113 + 6112
    gross_profit: float = 0.0
    margin: float | None = None  # gross profit ÷ revenue, None when revenue <= 0


class ProjectSummary(ProjectFigures):
    code: str  # contract_dl_code, e.g. «661279»
    name: str
    revenue_share: float | None = None  # of the company's operating revenue in the period
    months: list[ProjectMonth] = Field(default_factory=list)  # only the selected fiscal months


class ReconciliationLine(BaseModel):
    """Money that is part of the budget-dashboard totals but belongs to no listed project."""

    key: str
    title: str
    revenue: float = 0.0
    cost: float = 0.0


class ProjectTotals(ProjectFigures):
    project_count: int = 0
    profitable_count: int = 0
    loss_count: int = 0


class ProjectOverviewResponse(BaseModel):
    fiscal_year: int
    from_month: int
    to_month: int
    period_label: str
    unit: str = "rial"
    data_as_of: dict[str, str] = Field(default_factory=dict)
    projects: list[ProjectSummary] = Field(default_factory=list)
    # unassigned (no contract tafsili on the line) + manual (unrecorded amounts typed in the budget panel)
    reconciliation: list[ReconciliationLine] = Field(default_factory=list)
    # Σ projects + reconciliation = the budget dashboard's operating revenue / operating cost / gross profit.
    totals: ProjectTotals
    admin_expense: float = 0.0  # 6213: head-office overhead, never allocated to a project
    note: str = ""


class ProjectNature(BaseModel):
    key: str
    title: str
    amount: float
    share: float | None = None  # of the project's operating cost in the period


class ProjectYear(ProjectFigures):
    fiscal_year: int


class ProjectDetailResponse(BaseModel):
    code: str
    name: str
    fiscal_year: int
    from_month: int
    to_month: int
    period_label: str
    unit: str = "rial"
    data_as_of: dict[str, str] = Field(default_factory=dict)
    period: ProjectFigures
    revenue_share: float | None = None
    months: list[ProjectMonth] = Field(default_factory=list)  # all 12 fiscal months of fiscal_year
    natures: list[ProjectNature] = Field(default_factory=list)
    years: list[ProjectYear] = Field(default_factory=list)  # every fiscal year with activity, oldest first
    lifetime: ProjectFigures


class ProjectDocumentLine(BaseModel):
    """One ledger line (a row of a voucher) of the project that is part of its revenue or operating cost."""

    voucher_id: int | None = None
    voucher_number: str = ""
    date: str = ""  # Jalali, e.g. «1405/08/30»
    voucher_state: str = ""  # «موقت» / «بررسی‌شده» / «قطعی»
    voucher_type: str = ""  # «عمومی»، «جبران خدمات» …
    created_by: str = ""  # who registered the voucher
    kind: str  # revenue | cost
    gl_code: str = ""
    account_code: str = ""  # sl_code
    account_title: str = ""  # sl_title (the معین)
    category: str = ""  # detail_category (حقوق، سوخت …)
    counterparty: str = ""
    equipment: str = ""
    expense_item: str = ""
    description: str = ""
    amount: float = 0.0  # Rial; revenue = credit − debit, cost = debit − credit (a reversal is negative)


class ProjectDocumentsResponse(BaseModel):
    """A page of the project's documents (newest first) + totals over the WHOLE filtered set."""

    code: str
    fiscal_year: int
    from_month: int
    to_month: int
    kind: str = "all"
    query: str = ""
    sort: str = "date"
    offset: int = 0
    limit: int = 50
    total_count: int = 0
    has_more: bool = False
    total_revenue: float = 0.0
    total_cost: float = 0.0
    items: list[ProjectDocumentLine] = Field(default_factory=list)
    note: str = ""
