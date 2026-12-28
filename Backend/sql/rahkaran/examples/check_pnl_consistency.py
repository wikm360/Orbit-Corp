"""Live parity check: the finance P&L views (ai.company_pnl_year / ai.project_pnl_year, sql/rahkaran/41_finance_pnl.sql — what the chat reads)
must equal the figures the budget and project dashboards compute with their own SQL, for every fiscal year with data.

Run from Backend/ with the project's venv against a restored database that has the 41_* views applied:
    python sql/rahkaran/examples/check_pnl_consistency.py [--years 1403,1404,1405] [--tolerance 1]

Exit code 1 when any figure differs by more than the tolerance (Rial). Read-only (SELECTs through the app's reader).
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # Backend/

from app.features.budget_dashboard import service as budget  # noqa: E402
from app.features.db_connector.executor import execute_query  # noqa: E402
from app.features.project_dashboard import service as project  # noqa: E402


async def _rows(sql: str, max_rows: int = 5000) -> list[dict]:
    result = await execute_query(sql, max_rows=max_rows)
    return budget._rows_to_dicts(result)  # noqa: SLF001


def _num(value) -> float:
    return float(value or 0)


async def check_year(year: int, tolerance: float) -> list[str]:
    problems: list[str] = []
    dash = (await _rows(budget._pnls_sql(year, 1, 12)))[0]  # noqa: SLF001
    view = (await _rows(f"SELECT * FROM ai.company_pnl_year WHERE fiscal_year = {year}"))
    if not view:
        return [f"{year}: ai.company_pnl_year has no row"]
    view = view[0]
    expected = {
        "operating_revenue": _num(dash["revenue_operating"]),
        "operating_cost": _num(dash["expense_operating"]),
        "admin_expense": _num(dash["expense_admin"]),
        "other_operating_revenue": _num(dash["revenue_other_operating"]),
        "other_operating_expense": _num(dash["expense_other_operating"]),
        "financial_expense": _num(dash["expense_financial"]),
        "non_operating_revenue": _num(dash["revenue_non_operating"]),
    }
    expected["profit_before_tax"] = (
        expected["operating_revenue"] - expected["operating_cost"] - expected["admin_expense"]
        + expected["other_operating_revenue"] - expected["other_operating_expense"] - expected["financial_expense"] + expected["non_operating_revenue"]
    )
    for key, want in expected.items():
        got = _num(view[key])
        if abs(got - want) > tolerance:
            problems.append(f"{year} company {key}: view {got:,.0f} ≠ dashboard {want:,.0f}")

    # projects: Σ rows of ai.project_pnl_year (incl. the unallocated row) = company figures; per contract = project dashboard SQL (month rows summed)
    dash_by_code: dict[str | None, list[float]] = {}
    for row in await _rows(project._overview_sql(year, 1, 12)):  # noqa: SLF001
        acc = dash_by_code.setdefault(row["code"], [0.0, 0.0])
        acc[0] += _num(row["revenue"])
        acc[1] += _num(row["cost"])
    view_rows = await _rows(f"SELECT contract_dl_code, operating_revenue, operating_cost FROM ai.project_pnl_year WHERE fiscal_year = {year}")
    view_by_code = {r["contract_dl_code"]: (_num(r["operating_revenue"]), _num(r["operating_cost"])) for r in view_rows}
    for code in sorted(set(dash_by_code) | set(view_by_code), key=lambda c: (c is None, str(c))):
        d_rev, d_cost = dash_by_code.get(code, (0.0, 0.0))
        v_rev, v_cost = view_by_code.get(code, (0.0, 0.0))
        if abs(d_rev - v_rev) > tolerance or abs(d_cost - v_cost) > tolerance:
            if abs(d_rev) < tolerance and abs(d_cost) < tolerance:
                continue  # dashboard hides contracts with neither revenue nor operating cost
            problems.append(f"{year} project {code}: view {v_rev:,.0f}/{v_cost:,.0f} ≠ dashboard {d_rev:,.0f}/{d_cost:,.0f}")
    total_rev = sum(r for r, _ in view_by_code.values())
    total_cost = sum(c for _, c in view_by_code.values())
    if abs(total_rev - expected["operating_revenue"]) > tolerance or abs(total_cost - expected["operating_cost"]) > tolerance:
        problems.append(f"{year}: Σ project_pnl_year ({total_rev:,.0f}/{total_cost:,.0f}) ≠ company ({expected['operating_revenue']:,.0f}/{expected['operating_cost']:,.0f})")
    return problems


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", default="")
    parser.add_argument("--tolerance", type=float, default=1.0)
    args = parser.parse_args()
    if args.years:
        years = [int(y) for y in args.years.split(",")]
    else:
        years = [int(r["fiscal_year"]) for r in await _rows("SELECT fiscal_year FROM ai.fiscal_years WHERE voucher_count > 100 ORDER BY fiscal_year")]
    failures: list[str] = []
    for year in years:
        problems = await check_year(year, args.tolerance)
        print(f"FY{year}: {'OK' if not problems else f'{len(problems)} mismatch(es)'}")
        failures += problems
    for line in failures:
        print("  ✗", line)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
