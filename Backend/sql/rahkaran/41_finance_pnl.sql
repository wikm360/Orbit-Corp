-- 41_finance_pnl.sql — THE finance team's profit-and-loss definition, written once.
--
-- The budget dashboard, the project dashboard (app/features/budget_dashboard, project_dashboard) and the accounting chat all report operating
-- revenue/cost/profit. They must agree, so the definition lives here and in `_OPERATING_COST_CODES` & co. of budget_dashboard/service.py;
-- tests/features/db_connector/test_finance_pnl_definition.py fails when the two drift apart (and `check_pnl_consistency.py` compares the live numbers).
--
-- Definition (4-digit GL code = LEFT(gl_code, 4); documents: valid for reports AND regular, i.e. no opening/closing vouchers):
--   operating revenue            4110
--   operating cost               1117 (project WIP, during the year) + 5111 (the same cost after the year-end transfer; 1117 then nets to ZERO)
--                                + 5112 (machinery unit cost, allocated to contracts only at year end) + 6113 + 6112
--   gross operating profit       operating revenue - operating cost
--   operating profit             gross - admin (6213) + other operating revenue (4113) - other operating expense (5110)
--   profit before tax            operating profit - financial (6211) + non-operating revenue (4114)
-- Everything else posted to the P&L (5114, 62xx other expense ...) is OUTSIDE the formula on purpose and only reported
-- in the excluded_* columns. Manual month inputs of the dashboards («ثبت‌نشده») live in Postgres and are NOT here.
-- ai.income_summary_year.profit_estimate is a different, wider ESTIMATE (it also subtracts every other class) — do not mix them.

-- ai.finance_pnl_month: one row per fiscal year x fiscal month x contract (contract_dl_code NULL = lines without a contract cost-center).
CREATE OR ALTER VIEW ai.finance_pnl_month AS
SELECT l.fiscal_year, l.fiscal_month_no, MIN(l.jalali_ym) AS jalali_ym, l.contract_dl_code,
       MAX(l.contract_name) AS contract_name,
       SUM(CASE WHEN LEFT(l.gl_code, 4) = '4110' THEN -l.net_debit ELSE 0 END) AS operating_revenue,
       SUM(CASE WHEN LEFT(l.gl_code, 4) IN ('1117', '5111', '5112', '6113', '6112') THEN l.net_debit ELSE 0 END) AS operating_cost,
       SUM(CASE WHEN LEFT(l.gl_code, 4) = '6213' THEN l.net_debit ELSE 0 END) AS admin_expense,
       SUM(CASE WHEN LEFT(l.gl_code, 4) = '4113' THEN -l.net_debit ELSE 0 END) AS other_operating_revenue,
       SUM(CASE WHEN LEFT(l.gl_code, 4) = '6211' THEN l.net_debit ELSE 0 END) AS financial_expense,
       SUM(CASE WHEN LEFT(l.gl_code, 4) = '4114' THEN -l.net_debit ELSE 0 END) AS non_operating_revenue,
       SUM(CASE WHEN LEFT(l.gl_code, 4) = '5110' THEN l.net_debit ELSE 0 END) AS other_operating_expense,
       SUM(CASE WHEN LEFT(l.gl_code, 4) NOT IN ('4110','4113','4114','1117','5111','5112','6113','6112','6213','6211','5110') THEN l.net_debit ELSE 0 END) AS excluded_other_net_debit
FROM ai.ledger_lines l
WHERE l.is_valid_for_reports = 1 AND l.is_regular = 1 AND l.pnl_class IS NOT NULL
GROUP BY l.fiscal_year, l.fiscal_month_no, l.contract_dl_code;
GO

-- ai.company_pnl_year: the finance chain per fiscal year (whole company). months_with_data / last_fiscal_month_with_data tell how much of the
-- year exists (the current year is partial; documents of recent months are provisional).
CREATE OR ALTER VIEW ai.company_pnl_year AS
SELECT fiscal_year,
       SUM(operating_revenue) AS operating_revenue,
       SUM(operating_cost) AS operating_cost,
       SUM(operating_revenue) - SUM(operating_cost) AS gross_profit,
       SUM(admin_expense) AS admin_expense,
       SUM(other_operating_revenue) AS other_operating_revenue,
       SUM(other_operating_expense) AS other_operating_expense,
       SUM(operating_revenue) - SUM(operating_cost) - SUM(admin_expense) + SUM(other_operating_revenue)
         - SUM(other_operating_expense) AS operating_profit,
       SUM(financial_expense) AS financial_expense,
       SUM(non_operating_revenue) AS non_operating_revenue,
       SUM(operating_revenue) - SUM(operating_cost) - SUM(admin_expense) + SUM(other_operating_revenue)
         - SUM(other_operating_expense) - SUM(financial_expense) + SUM(non_operating_revenue) AS profit_before_tax,
       SUM(excluded_other_net_debit) AS excluded_other_net_debit,
       COUNT(DISTINCT fiscal_month_no) AS months_with_data,
       MAX(fiscal_month_no) AS last_fiscal_month_with_data
FROM ai.finance_pnl_month
GROUP BY fiscal_year;
GO

-- ai.project_pnl_year: operating revenue / cost / gross profit per project (contract cost-center 66xxxx) per fiscal year. The row with
-- is_unallocated = 1 holds the cost/revenue that carries no contract cost-center (e.g. machinery cost not yet allocated in the current year);
-- Sigma of all rows (including it) = company_pnl_year.operating_revenue / operating_cost. Head-office admin (6213) is shown, never allocated.
CREATE OR ALTER VIEW ai.project_pnl_year AS
SELECT fiscal_year, contract_dl_code,
       ISNULL(MAX(contract_name), N'بدون پروژه (فاقد تفصیلی قرارداد)') AS contract_name,
       CASE WHEN contract_dl_code IS NULL THEN 1 ELSE 0 END AS is_unallocated,
       SUM(operating_revenue) AS operating_revenue,
       SUM(operating_cost) AS operating_cost,
       SUM(operating_revenue) - SUM(operating_cost) AS gross_profit,
       CASE WHEN SUM(operating_revenue) > 0 THEN (SUM(operating_revenue) - SUM(operating_cost)) / SUM(operating_revenue) END AS margin_ratio,
       SUM(admin_expense) AS admin_expense
FROM ai.finance_pnl_month
GROUP BY fiscal_year, contract_dl_code
HAVING SUM(operating_revenue) <> 0 OR SUM(operating_cost) <> 0;
GO
