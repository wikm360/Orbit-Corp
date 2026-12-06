-- ai.project_liquidity: monthly bank turnover attributed to contracts («نقدینگی پروژه»).
-- TEMPORARY ASSUMPTION (proposed answer of accountant feedback form round 1, 1405/09; NOT yet confirmed): a project's
-- liquidity ≈ the movements of the bank accounts (account_role = 'bank') that carry the contract's level-4 tafsili
-- (contract_dl_code 66xxxx). Lines whose bank movement carries NO contract tafsili (transfers, bank fees, salaries,
-- payments booked against the head office ...) roll up under contract_name = N'نامشخص' - they are REAL money movement
-- that just cannot be attributed to one contract, so «جمع کل نقدینگی همه‌ی پروژه‌ها» = money_in/money_out of ALL rows
-- INCLUDING نامشخص, while per-contract answers must exclude it (or say how much stayed unattributed).
-- money_in = debit of bank accounts, money_out = credit of bank accounts (same convention as ai.bank_movements);
-- opening/closing vouchers are excluded (is_regular = 1, same set ai.bank_movements drops); temporary vouchers
-- (state 1) count (is_valid_for_reports = 1). One row per fiscal_year × jalali_ym × contract.
CREATE OR ALTER VIEW ai.project_liquidity AS
SELECT l.fiscal_year,
       l.jalali_ym,
       MAX(l.jalali_month_name) AS jalali_month_name,
       l.contract_dl_code,
       CASE WHEN l.contract_dl_code IS NULL THEN N'نامشخص' ELSE MAX(l.contract_name) END AS contract_name,
       SUM(l.debit) AS money_in,
       SUM(l.credit) AS money_out,
       SUM(l.debit) - SUM(l.credit) AS net_flow,
       COUNT(DISTINCT l.voucher_id) AS voucher_count
FROM ai.ledger_lines l
WHERE l.is_valid_for_reports = 1 AND l.is_regular = 1 AND l.account_role = 'bank'
GROUP BY l.fiscal_year, l.jalali_ym, l.contract_dl_code;
GO
