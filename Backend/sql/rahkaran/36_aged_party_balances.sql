-- ai.aged_party_balances: balances carried from fiscal years before the current one («حساب‌های سنواتی»).
-- Definition confirmed by the accountant (form 1405/08/21, key question 3): the balance of every counterparty (tafsili) on every
-- balance-sheet SL as of the start of the current fiscal year (مانده اول دوره) + this year's movement.
-- HOW IT IS COMPUTED: in this database every closed fiscal year nets to exactly zero (year-end closing), and the open balance is
-- carried forward by the OPENING voucher of the next year (type افتتاحیه, is_opening = 1; e.g. voucher 1 of 1404 «ثبت بابت سند افتتاحیه»).
-- So مانده سنواتی = the opening voucher's net for the current year - NOT the sum of older years (that sums the closed-out history).
-- Temporary vouchers (state 1) count (key question 4); memo-state (2) never enters ledger_lines. Positive = debit (they owe us / we paid ahead).
-- prior_years_balance <> 0 = the account is still open from earlier years; same entity on several SLs = several rows (filter account_role or sl_code).
CREATE OR ALTER VIEW ai.aged_party_balances AS
WITH cur AS (SELECT MAX(fiscal_year) AS fy FROM ai.fiscal_years WHERE voucher_count > 100)
SELECT b.counterparty_dl_code, b.counterparty_name, b.party_id,
       b.gl_code, b.gl_title, b.sl_code, b.sl_title, b.account_role,
       CASE WHEN b.gl_code = '1117' THEN 0 ELSE 1 END AS is_party_account,
       c.fy AS current_fiscal_year,
       b.prior_years_balance,
       CASE WHEN b.prior_years_balance > 0 THEN N'بدهکار' WHEN b.prior_years_balance < 0 THEN N'بستانکار' ELSE N'صفر' END AS prior_balance_side,
       b.current_year_net,
       b.balance_total,
       b.first_activity_date, b.last_activity_date, b.voucher_count
FROM (
    SELECT l.counterparty_dl_code, MAX(l.counterparty_name) AS counterparty_name, MAX(l.counterparty_party_id) AS party_id,
           l.gl_code, MAX(l.gl_title) AS gl_title, l.sl_code, MAX(l.sl_title) AS sl_title, MAX(l.account_role) AS account_role,
           SUM(CASE WHEN l.is_opening = 1 AND l.fiscal_year = c.fy THEN l.net_debit ELSE 0 END) AS prior_years_balance,
           SUM(CASE WHEN l.is_opening = 0 AND l.fiscal_year = c.fy THEN l.net_debit ELSE 0 END) AS current_year_net,
           SUM(l.net_debit) AS balance_total,
           MIN(l.voucher_date) AS first_activity_date, MAX(l.voucher_date) AS last_activity_date,
           COUNT(DISTINCT l.voucher_id) AS voucher_count
    FROM ai.ledger_lines l
    CROSS JOIN cur c
    WHERE l.is_valid_for_reports = 1 AND l.counterparty_dl_code IS NOT NULL AND l.statement = 'balance_sheet'
    GROUP BY l.counterparty_dl_code, l.gl_code, l.sl_code, c.fy
) b
CROSS JOIN cur c
WHERE b.balance_total <> 0 OR b.prior_years_balance <> 0;
GO
