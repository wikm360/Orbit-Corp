-- Payroll views that a deploy must be able to add to the LIVE database (ensure_layer.py, INCREMENT_PREFIXES), not only a restore of a new backup.
-- Plain views only, over what 60_payroll.sql already built (ai.payroll_monthly, ai.periodic_payments). Keep this file free of tables and materialisation.

-- ai.payroll_by_cost_center_month / ai.payroll_by_department_month: payroll cost per month by contract/equipment cost center and by department.
CREATE OR ALTER VIEW ai.payroll_by_cost_center_month AS
SELECT issue_year_month, MAX(jalali_year) AS jalali_year, MAX(jalali_month_name) AS jalali_month_name, MAX(fiscal_year) AS fiscal_year, cost_center_dl_code, MAX(cost_center) AS cost_center,
       COUNT(*) AS employee_count, SUM(total_benefits) AS total_benefits, SUM(net_pay) AS net_pay,
       SUM(employer_total_cost) AS employer_total_cost, SUM(income_tax) AS income_tax, SUM(employee_social_insurance + employer_social_insurance + unemployment_insurance) AS social_insurance_total
FROM ai.payroll_monthly
GROUP BY issue_year_month, cost_center_dl_code;
GO

CREATE OR ALTER VIEW ai.payroll_by_department_month AS
SELECT issue_year_month, MAX(jalali_year) AS jalali_year, MAX(jalali_month_name) AS jalali_month_name, MAX(fiscal_year) AS fiscal_year, ISNULL(department_name, N'(بدون حکم)') AS department_name,
       COUNT(*) AS employee_count, SUM(total_benefits) AS total_benefits, SUM(net_pay) AS net_pay,
       SUM(employer_total_cost) AS employer_total_cost, SUM(income_tax) AS income_tax
FROM ai.payroll_monthly
GROUP BY issue_year_month, department_name;
GO

-- ai.workshop_survey_year: ONE row per Jalali CALENDAR year and contract/workshop cost center (66xxxx), following page 3 of the
-- industrial-workshop statistics questionnaire. The definitions live here so the SQL model does not re-invent them per question:
--   * headcounts are the average over the months that have payroll (not over 12);
--   * wage_paid = base_pay; other_payments = every other benefit + the employer's insurance shares + the year's Nowruz bonus,
--     EXCLUDING mission pay (the form excludes it; kept apart in mission_pay), end-of-service pay (not in monthly payroll) and
--     factor 54 (debt carried to the month, not a payment);
--   * the bonus of a year is split over an employee's cost centers in proportion to the months worked in each;
--   * job groups come from job_title; drivers, guards, cooks, storekeepers and office staff are non-production.
CREATE OR ALTER VIEW ai.workshop_survey_year AS
WITH paid AS (
    SELECT m.pay_calc_id, m.employee_id, m.issue_year_month, m.jalali_year, m.cost_center_dl_code, m.job_title, m.base_pay, m.total_benefits,
           m.mission_input, m.shift_work_pay,
           m.employer_social_insurance + m.unemployment_insurance + m.employer_supplementary_insurance + m.parents_supplementary_insurance_employer AS employer_insurance,
           COUNT(*) OVER (PARTITION BY m.employee_id, m.jalali_year) AS employee_months_in_year
    FROM ai.payroll_monthly m
    WHERE m.total_benefits > 0
),
carried_debt AS (
    SELECT PayCalcRef AS pay_calc_id, SUM(Value) AS amount FROM HCM3.PayCalcItem WHERE CompensationFactorRef = 54 GROUP BY PayCalcRef
),
bonus AS (
    SELECT employee_id, issue_year_month / 100 AS jalali_year, SUM(reward_benefit) AS amount
    FROM ai.periodic_payments
    WHERE calc_type = N'عیدی' AND sub_type = N'پرداخت'
    GROUP BY employee_id, issue_year_month / 100
),
lines AS (
    SELECT p.*,
           pa.Gender AS gender_code,
           ISNULL(d.amount, 0) AS carried_debt,
           ISNULL(b.amount, 0) / p.employee_months_in_year AS bonus_share,
           CASE
               -- office / finance / legal staff first, so their «کارشناس» titles are not counted as engineers
               WHEN p.job_title LIKE N'%حساب%' OR p.job_title LIKE N'%اداری%' OR p.job_title LIKE N'%امور دفتری%' OR p.job_title LIKE N'%حقوق%'
                    OR p.job_title LIKE N'%اسناد%' OR p.job_title LIKE N'%بیمه%' OR p.job_title LIKE N'%مدیر عامل%' OR p.job_title LIKE N'%مدیر مالی%'
                    OR p.job_title LIKE N'%قرارداد%' OR p.job_title LIKE N'%آموزش%' THEN 'other'
               WHEN p.job_title LIKE N'%مدیر%' OR p.job_title LIKE N'%رئیس کارگاه%' OR p.job_title LIKE N'%مسئول اجرائی%' OR p.job_title LIKE N'%دفتر فنی%'
                    OR p.job_title LIKE N'%طرح و برنامه%' OR p.job_title LIKE N'%کارشناس%' THEN 'engineer'
               WHEN p.job_title LIKE N'%تکنسین%' OR p.job_title LIKE N'%کاردان%' OR p.job_title LIKE N'%نقشه%' OR p.job_title LIKE N'%ناظر%'
                    OR p.job_title LIKE N'%امور عمرانی%' OR p.job_title LIKE N'%مباشر%' OR p.job_title LIKE N'%کنترلچی%' THEN 'technician'
               WHEN p.job_title LIKE N'%اپراتور%' OR p.job_title LIKE N'%تعمیرکار%' OR p.job_title LIKE N'%پمپ چی%' THEN 'skilled'
               WHEN p.job_title LIKE N'%کارگر%' THEN 'simple'
               ELSE 'other' END AS job_group
    FROM paid p
    JOIN HCM3.Employee e ON e.EmployeeID = p.employee_id
    JOIN GNR3.Party pa ON pa.PartyID = e.PartyRef
    LEFT JOIN carried_debt d ON d.pay_calc_id = p.pay_calc_id
    LEFT JOIN bonus b ON b.employee_id = p.employee_id AND b.jalali_year = p.jalali_year
    WHERE p.cost_center_dl_code LIKE '66%'
),
first_month AS (
    SELECT cost_center_dl_code, MIN(issue_year_month) AS first_payroll_year_month FROM paid GROUP BY cost_center_dl_code
),
totals AS (
    SELECT jalali_year, cost_center_dl_code,
           COUNT(DISTINCT issue_year_month) AS months_with_payroll,
           SUM(CASE WHEN gender_code = 1 THEN 1 ELSE 0 END) AS male_months,
           SUM(CASE WHEN gender_code = 2 THEN 1 ELSE 0 END) AS female_months,
           SUM(CASE WHEN job_group = 'simple' THEN 1 ELSE 0 END) AS simple_months,
           SUM(CASE WHEN job_group = 'skilled' THEN 1 ELSE 0 END) AS skilled_months,
           SUM(CASE WHEN job_group = 'technician' THEN 1 ELSE 0 END) AS technician_months,
           SUM(CASE WHEN job_group = 'engineer' THEN 1 ELSE 0 END) AS engineer_months,
           SUM(CASE WHEN job_group = 'other' THEN 1 ELSE 0 END) AS other_months,
           SUM(base_pay) AS wage_paid,
           SUM(total_benefits - base_pay - mission_input - carried_debt) AS other_benefits,
           SUM(employer_insurance) AS employer_insurance,
           SUM(bonus_share) AS annual_bonus,
           SUM(mission_input) AS mission_pay,
           SUM(shift_work_pay) AS shift_work_pay
    FROM lines
    GROUP BY jalali_year, cost_center_dl_code
)
SELECT t.jalali_year, t.cost_center_dl_code, RTRIM(d.Title) AS cost_center,
       CASE WHEN t.cost_center_dl_code = '661070' THEN 1 ELSE 0 END AS is_head_office,
       t.months_with_payroll, f.first_payroll_year_month,
       CAST(t.male_months * 1.0 / t.months_with_payroll AS decimal(9,1)) AS avg_male_employees,
       CAST(t.female_months * 1.0 / t.months_with_payroll AS decimal(9,1)) AS avg_female_employees,
       CAST(t.simple_months * 1.0 / t.months_with_payroll AS decimal(9,1)) AS avg_simple_workers,
       CAST(t.skilled_months * 1.0 / t.months_with_payroll AS decimal(9,1)) AS avg_skilled_workers,
       CAST(t.technician_months * 1.0 / t.months_with_payroll AS decimal(9,1)) AS avg_technicians,
       CAST(t.engineer_months * 1.0 / t.months_with_payroll AS decimal(9,1)) AS avg_engineers,
       CAST(t.other_months * 1.0 / t.months_with_payroll AS decimal(9,1)) AS avg_non_production_staff,
       CAST(t.wage_paid AS decimal(19,0)) AS wage_paid,
       CAST(t.other_benefits + t.employer_insurance + t.annual_bonus AS decimal(19,0)) AS other_payments,
       CAST(t.employer_insurance AS decimal(19,0)) AS employer_insurance,
       CAST(t.annual_bonus AS decimal(19,0)) AS annual_bonus,
       CAST(t.mission_pay AS decimal(19,0)) AS mission_pay,
       CAST(t.shift_work_pay AS decimal(19,0)) AS shift_work_pay
FROM totals t
JOIN first_month f ON f.cost_center_dl_code = t.cost_center_dl_code
LEFT JOIN FIN3.DL d ON d.DLTypeRef = 4 AND d.Code = t.cost_center_dl_code;
GO
