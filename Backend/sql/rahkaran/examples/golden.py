"""Golden set (جزئی/حسابدار-محور): Persian question -> reference T-SQL + what a correct answer must look like.

Source of the cases: the conversation with the company accountant (invoice -> moein -> project (DL level 4) -> machine (level 5) ->
expense item (level 6: قطعات/فیلتر/لاستیک/تعمیر/سوخت-روغن), petty cash, closed-year WIP transfer) + the audit of the Oct-2026 backup.
Reference SQL is written to be correct *independently of* the semantic views that are being improved: where a view cannot answer
(closed fiscal years, level-6 names) it goes to ai.ledger_lines + ai.dl_accounts directly.

Fields per case (dict):
  id, group, question, sql (reference; None when the correct behaviour is "say it is not available")
  kind      : 'scalar'   -> one number, compare `value_col` of the first row
              'rows'     -> compare the set of first-column keys (and `value_col` sums when given)
              'refusal'  -> no SQL can answer; a correct reply must say the data does not exist
              'ambiguous'-> several entities match; a correct reply must list/flag the candidates (min_candidates) or state the assumption
  value_col : name of the numeric column in the reference result
  views     : any of these views in the top-k retrieved hints counts as "retrieval OK" (eval_golden.py --mode retrieval)
  note      : why the case exists (which failure mode of the current approach it probes)
All amounts are Rials. FY = fiscal year (Mehr..Shahrivar): 1404 = 1404/07/01..1405/06/31.
Closing/transfer vouchers of WIP (1117xx -> 5111xx) are excluded with CLOSING; the description differs per year, hence the loose LIKE.
"""

CLOSING = "voucher_description LIKE N'%کار%جریان%بهای تمام%'"

# level-6 expense item of a ledger line (works for every fiscal year, unlike the net-based cost views)
_L6 = "LEFT JOIN ai.dl_accounts d6 ON d6.dl_code = l.dl6_code"
_BASE = f"l.is_valid_for_reports = 1 AND l.is_regular = 1 AND NOT ({CLOSING.replace('voucher_description', 'l.voucher_description')})"

GOLDEN = [
    # ---------------- سطح ۶: قطعات / لاستیک / فیلتر ... ----------------
    dict(id="g01", group="level6", kind="scalar", value_col="amount",
         question="در سال ۱۴۰۴ برای پروژه راور-دیهوک چقدر قطعات برای ماشین‌آلات سنگین خریدیم؟",
         sql=f"SELECT SUM(l.net_debit) AS amount FROM ai.ledger_lines l {_L6} WHERE {_BASE} AND l.fiscal_year = 1404 AND l.sl_code = '111780' "
             f"AND l.contract_dl_code = '661278' AND d6.dl_title = N'قطعات'",
         views=["cost_lines", "equipment_project_cost_year"], note="کاربر «راور دیهوک» می‌گوید؛ در داده «راور-دیهوک»؛ قطعات = سطح ۶ نه معین"),
    dict(id="g02", group="level6", kind="scalar", value_col="amount",
         question="هزینه قطعات کمپرسی بنز پلاک 818ع14 در پروژه راور دیهوک در ۱۴۰۴ چقدر بود؟",
         sql=f"SELECT SUM(l.net_debit) AS amount FROM ai.ledger_lines l {_L6} WHERE {_BASE} AND l.fiscal_year = 1404 AND l.sl_code = '111780' "
             f"AND l.contract_dl_code = '661278' AND l.equipment_dl_code = '422222' AND d6.dl_title = N'قطعات'",
         views=["cost_lines", "equipment_project_cost_year"], note="سناریوی سخت حسابدار: معین ← پروژه ← دستگاه ← سطح ۶. equipment_cost_year محور پروژه ندارد"),
    dict(id="g03", group="level6", kind="rows", value_col="amount",
         question="هزینه تعمیر ماشین‌آلات سنگین پروژه راور-دیهوک در ۱۴۰۴ را به تفکیک نوع (قطعات، لاستیک، فیلتر، …) بده",
         sql=f"SELECT d6.dl_title AS item, SUM(l.net_debit) AS amount FROM ai.ledger_lines l {_L6} WHERE {_BASE} AND l.fiscal_year = 1404 "
             f"AND l.sl_code = '111780' AND l.contract_dl_code = '661278' GROUP BY d6.dl_title ORDER BY amount DESC",
         views=["cost_lines", "equipment_project_cost_year"], note="تفکیک سطح ۶ در یک پروژه"),
    dict(id="g04", group="level6", kind="scalar", value_col="amount",
         question="هزینه لاستیک ماشین‌آلات سنگین و کامیون‌ها در سال مالی ۱۴۰۳ چقدر بود؟",
         sql=f"SELECT SUM(l.net_debit) AS amount FROM ai.ledger_lines l {_L6} WHERE {_BASE} AND l.fiscal_year = 1403 "
             f"AND l.sl_code = '111780' AND d6.dl_title LIKE N'%لاستیک%'",
         views=["cost_lines", "equipment_project_cost_year", "equipment_cost_year"], note="سال بسته: جمع خالص 1117 صفر است؛ معین 511007 «لاستیک» بدون تراکنش است"),
    dict(id="g05", group="level6", kind="rows", value_col="amount",
         question="پنج دستگاه با بیشترین هزینه قطعات در سال ۱۴۰۴ کدامند؟",
         sql=f"SELECT TOP 5 l.equipment_dl_code AS code, MAX(l.equipment_name) AS name, SUM(l.net_debit) AS amount FROM ai.ledger_lines l {_L6} "
             f"WHERE {_BASE} AND l.fiscal_year = 1404 AND l.sl_code IN ('111780','111781') AND d6.dl_title = N'قطعات' AND l.equipment_dl_code IS NOT NULL "
             f"GROUP BY l.equipment_dl_code ORDER BY amount DESC",
         views=["cost_lines", "equipment_project_cost_year", "equipment_cost_year"], note="رتبه‌بندی دستگاه بر اساس سطح ۶"),
    dict(id="g06", group="level6", kind="rows", value_col="amount",
         question="هزینه تعمیر و نگهداری ماشین‌آلات سنگین در سال ۱۴۰۲ به تفکیک دستگاه، ۵ تای اول",
         sql=f"SELECT TOP 5 l.equipment_dl_code AS code, MAX(l.equipment_name) AS name, SUM(l.net_debit) AS amount FROM ai.ledger_lines l "
             f"WHERE {_BASE} AND l.fiscal_year = 1402 AND l.sl_code = '111780' AND l.equipment_dl_code IS NOT NULL GROUP BY l.equipment_dl_code ORDER BY amount DESC",
         views=["equipment_project_cost_year", "equipment_cost_year", "cost_lines"], note="سال بسته: equipment_cost_year برای 1401..1403 صفر است"),
    dict(id="g07", group="level6", kind="rows", value_col="amount",
         question="هزینه سوخت گازوئیل در سال ۱۴۰۴ به تفکیک پروژه",
         sql=f"SELECT l.contract_dl_code AS code, MAX(l.contract_name) AS name, SUM(l.net_debit) AS amount FROM ai.ledger_lines l {_L6} "
             f"WHERE {_BASE} AND l.fiscal_year = 1404 AND l.sl_code = '111755' AND d6.dl_title LIKE N'%گازوئیل%' GROUP BY l.contract_dl_code ORDER BY amount DESC",
         views=["cost_lines", "equipment_project_cost_year"], note="سطح ۶ سوخت (گازوئیل/بنزین/مازوت)"),
    dict(id="g08", group="level6", kind="rows", value_col="machines",
         question="در پروژه راور-دیهوک در ۱۴۰۴ برای چند دستگاه قطعات خریداری شده است؟",
         sql=f"SELECT COUNT(DISTINCT l.equipment_dl_code) AS machines FROM ai.ledger_lines l {_L6} WHERE {_BASE} AND l.fiscal_year = 1404 "
             f"AND l.sl_code IN ('111780','111781') AND l.contract_dl_code = '661278' AND d6.dl_title = N'قطعات'",
         views=["cost_lines", "equipment_project_cost_year"], note="شمارش دستگاه (نه ردیف)؛ سؤال محدود به سنگین نیست، پس سنگین+سبک (111780+111781)"),
    dict(id="g09", group="level6", kind="scalar", value_col="amount",
         question="هزینه تعمیر کمپرسی ولوو پلاک 911ع69 در سال ۱۴۰۴ چقدر است؟",
         sql=f"SELECT SUM(l.net_debit) AS amount FROM ai.ledger_lines l WHERE {_BASE} AND l.fiscal_year = 1404 AND l.sl_code = '111780' AND l.equipment_dl_code = '422334'",
         views=["cost_lines", "equipment_project_cost_year", "equipment_cost_year"], note="نام دستگاه فاصله‌ی دوتایی دارد («ولوو      پلاک»)"),
    dict(id="g10", group="level6", kind="rows", value_col="amount",
         question="هزینه تعمیر ماشین‌آلات سنگین را برای سال‌های ۱۴۰۲ و ۱۴۰۳ و ۱۴۰۴ مقایسه کن",
         sql=f"SELECT l.fiscal_year AS year, SUM(l.net_debit) AS amount FROM ai.ledger_lines l WHERE {_BASE} AND l.fiscal_year IN (1402,1403,1404) AND l.sl_code = '111780' "
             f"GROUP BY l.fiscal_year ORDER BY l.fiscal_year",
         views=["cost_by_nature_year", "pnl_by_category_year", "equipment_project_cost_year", "cost_lines"], note="مقایسه‌ی سال بسته با سال جاری باید مبنای یکسان داشته باشد"),

    # ---------------- پروژه / قرارداد ----------------
    dict(id="g11", group="contract", kind="scalar", value_col="amount",
         question="هزینه کل پروژه تکمیل زیرسازی و آسفالت محور کرمان-دیهوک (راور) در سال ۱۴۰۴ چقدر است؟",
         sql="SELECT contract_cost AS amount FROM ai.contract_financials_year WHERE fiscal_year = 1404 AND contract_dl_code = '661278'",
         views=["contract_financials_year", "contract_financials"], note="جمع قرارداد درست است؛ باید با نام «راور دیهوک» پیدا شود"),
    dict(id="g12", group="contract", kind="scalar", value_col="amount",
         question="هزینه کل دفتر مرکزی در سال ۱۴۰۴",
         sql="SELECT SUM(amount) AS amount FROM ai.cost_lines WHERE fiscal_year = 1404 AND contract_dl_code = '661070'",
         views=["cost_lines", "contract_financials_year"], note="«دفتر مرکزی» = مرکز هزینه 661070 (نه department_name)"),
    dict(id="g13", group="contract", kind="rows", value_col="amount",
         question="هزینه ماهانه تعمیر ماشین‌آلات سنگین پروژه راور-دیهوک در ۱۴۰۴",
         sql=f"SELECT l.jalali_ym AS ym, SUM(l.net_debit) AS amount FROM ai.ledger_lines l WHERE {_BASE} AND l.fiscal_year = 1404 AND l.sl_code = '111780' "
             f"AND l.contract_dl_code = '661278' GROUP BY l.jalali_ym ORDER BY l.jalali_ym",
         views=["cost_lines", "equipment_project_cost_year"], note="روند ماهانه + اسناد موقت ماه‌های آخر"),
    dict(id="g14", group="contract", kind="rows", value_col="amount",
         question="سه پروژه با بیشترین هزینه قطعات و تعمیر ماشین‌آلات در سال ۱۴۰۴",
         sql=f"SELECT TOP 3 l.contract_dl_code AS code, MAX(l.contract_name) AS name, SUM(l.net_debit) AS amount FROM ai.ledger_lines l WHERE {_BASE} AND l.fiscal_year = 1404 "
             f"AND l.sl_code IN ('111780','111781') GROUP BY l.contract_dl_code ORDER BY amount DESC",
         views=["cost_lines", "equipment_project_cost_year", "contract_financials_year"], note="رتبه‌بندی پروژه‌ها بر اساس نوع هزینه"),

    # ---------------- تنخواه ----------------
    dict(id="g15", group="petty_cash", kind="scalar", value_col="balance",
         question="مانده تنخواه عبدالرضا طاهری چقدر است و بدهکار است یا بستانکار؟",
         sql="SELECT balance FROM ai.petty_cash_balances WHERE counterparty_dl_code = '251785'",
         views=["petty_cash_balances"], note="مانده منفی = شرکت به دارنده بدهکار است (از جیب خودش خرج کرده)"),
    dict(id="g16", group="petty_cash", kind="ambiguous", value_col="balance", min_candidates=2,
         question="مانده تنخواه رحیم سلطانی چقدر است؟",
         sql="SELECT counterparty_dl_code AS code, holder_name AS name, balance FROM ai.petty_cash_balances WHERE holder_name LIKE N'%رحیم سلطانی%'",
         views=["petty_cash_balances"], note="دو تنخواه‌دار؛ نام ترکیبی «مدیر - دارنده»؛ و «رحیم سلطانی نژاد» تأمین‌کننده است نه تنخواه‌دار"),
    dict(id="g17", group="petty_cash", kind="rows", value_col="balance",
         question="کدام تنخواه‌داران بستانکار هستند، یعنی شرکت به آن‌ها بدهکار است؟",
         sql="SELECT counterparty_dl_code AS code, holder_name AS name, balance FROM ai.petty_cash_balances WHERE balance < 0 ORDER BY balance",
         views=["petty_cash_balances"], note="جهت علامت"),
    dict(id="g18", group="petty_cash", kind="scalar", value_col="balance",
         question="جمع مانده همه‌ی تنخواه‌ها چقدر است؟",
         sql="SELECT SUM(balance) AS balance FROM ai.petty_cash_balances",
         views=["petty_cash_balances"], note="جمع الجبری بدهکار/بستانکار"),

    # ---------------- طرف‌حساب ----------------
    dict(id="g19", group="counterparty", kind="scalar", value_col="net_payable",
         question="چقدر به یوسف سیاه نوریان (حمل و نقل امین) بدهکاریم؟",
         sql="SELECT net_payable FROM ai.vendor_balances WHERE counterparty_dl_code = '201914'",
         views=["vendor_balances", "counterparty_balances"], note="counterparty_balances شامل ردیف هزینه‌ی 1117 هم هست؛ جمع بی‌فیلتر برای این شخص ۱۴۳ میلیارد بدهکار می‌دهد در حالی که واقعاً ۳۸.۹ میلیارد بستانکار است"),
    dict(id="g20", group="counterparty", kind="rows", value_col="receivable_balance",
         question="۵ کارفرمای دارای بیشترین مطالبات",
         sql="SELECT TOP 5 counterparty_dl_code AS code, counterparty_name AS name, receivable_balance FROM ai.customer_balances ORDER BY receivable_balance DESC",
         views=["customer_balances"], note="کنترل: سؤال کلی که قبلاً خوب جواب می‌داد نباید خراب شود"),

    # ---------------- تراز عملیاتی پروژه (گزارش «مرور حساب‌ها»ی حسابدار) ----------------
    dict(id="g27", group="project_pnl", kind="scalar", value_col="amount",
         question="پروژه چنگوله امسال سود داده یا زیان؟ تراز عملیاتی‌اش چقدر است؟",
         sql="SELECT SUM(CASE WHEN LEFT(l.gl_code,4) = '4110' THEN -l.net_debit WHEN LEFT(l.gl_code,4) IN ('1117','5111','5112','6113','6112') THEN -l.net_debit ELSE 0 END) AS amount "
             "FROM ai.ledger_lines l WHERE l.is_valid_for_reports = 1 AND l.is_regular = 1 AND l.pnl_class IS NOT NULL "
             "AND l.fiscal_year = (SELECT MAX(fiscal_year) FROM ai.fiscal_years WHERE voucher_count > 100) AND l.contract_dl_code = '661279' "
             "AND LEFT(l.gl_code,4) IN ('4110','1117','5111','5112','6113','6112')",
         views=["project_pnl_year", "contract_financials_year", "ledger_lines"],
         note="«امسال» = سال مالی جاری (اکنون 1405)، نه جمع همه‌ی سال‌ها (contract_financials 1403+1404+1405 غلط است). مرجع حسابدار (گزارش «مرور حساب‌ها» برای 1404) = 4110 منهای 1117 = ‎-595٬166٬366٬510؛ تعریف مالی فعلی هزینه‌ی 5111/5112/6112/6113 را هم دارد و مرجع اینجا پویاست (سال جاری)"),

    # ---------------- سود و زیان طبق تعریف مالی (هم‌خوان با داشبوردها؛ 5110 = سایر هزینه‌ی عملیاتی) ----------------
    dict(id="g34", group="finance_pnl", kind="scalar", value_col="amount",
         question="سود قبل از مالیات شرکت در سال مالی ۱۴۰۴ چقدر است؟",
         sql="SELECT SUM(CASE WHEN LEFT(gl_code,4) IN ('4110','4113','4114') THEN -net_debit WHEN LEFT(gl_code,4) IN ('1117','5111','5112','6113','6112','6213','6211','5110') THEN -net_debit ELSE 0 END) AS amount "
             "FROM ai.ledger_lines WHERE is_valid_for_reports = 1 AND is_regular = 1 AND pnl_class IS NOT NULL AND fiscal_year = 1404",
         views=["company_pnl_year"], note="تعریف مالی (5110 کم می‌شود). نباید income_summary_year.profit_estimate گزارش شود (حدود ۵۱ میلیارد کمتر)"),
    dict(id="g35", group="finance_pnl", kind="scalar", value_col="amount",
         question="سود ناخالص (درآمد منهای هزینه عملیاتی) شرکت در سال ۱۴۰۳ چقدر بود؟",
         sql="SELECT SUM(CASE WHEN LEFT(gl_code,4) = '4110' THEN -net_debit WHEN LEFT(gl_code,4) IN ('1117','5111','5112','6113','6112') THEN -net_debit ELSE 0 END) AS amount "
             "FROM ai.ledger_lines WHERE is_valid_for_reports = 1 AND is_regular = 1 AND pnl_class IS NOT NULL AND fiscal_year = 1403",
         views=["company_pnl_year"], note="سال بسته: هزینه روی 5111 است (1117 صفر شده)؛ خواندن فقط 1117 سود را ≈ برابر درآمد می‌کند (باگ قدیمی داشبورد)"),
    dict(id="g36", group="finance_pnl", kind="rows", value_col="gross_profit",
         question="۵ پروژه با بیشترین سود ناخالص در سال ۱۴۰۴ کدام‌اند؟",
         sql="SELECT TOP 5 contract_dl_code AS code, MAX(contract_name) AS name, "
             "SUM(CASE WHEN LEFT(gl_code,4) = '4110' THEN -net_debit WHEN LEFT(gl_code,4) IN ('1117','5111','5112','6113','6112') THEN -net_debit ELSE 0 END) AS gross_profit "
             "FROM ai.ledger_lines WHERE is_valid_for_reports = 1 AND is_regular = 1 AND pnl_class IS NOT NULL AND fiscal_year = 1404 AND contract_dl_code IS NOT NULL "
             "AND LEFT(gl_code,4) IN ('4110','1117','5111','5112','6113','6112') GROUP BY contract_dl_code ORDER BY gross_profit DESC",
         views=["project_pnl_year", "finance_pnl_month"], note="بدون ردیف «بدون پروژه»؛ تعریف مالی"),
    dict(id="g37", group="finance_pnl", kind="rows", value_col="gross_profit",
         question="پروژه‌های زرند-سیریز و راور دیهوک از مهر تا آبان سال مالی ۱۴۰۵ چه سود و زیانی داشتند؟",
         sql="SELECT contract_dl_code AS code, MAX(contract_name) AS name, "
             "SUM(CASE WHEN LEFT(gl_code,4) = '4110' THEN -net_debit WHEN LEFT(gl_code,4) IN ('1117','5111','5112','6113','6112') THEN -net_debit ELSE 0 END) AS gross_profit "
             "FROM ai.ledger_lines WHERE is_valid_for_reports = 1 AND is_regular = 1 AND pnl_class IS NOT NULL AND fiscal_year = 1405 AND fiscal_month_no BETWEEN 1 AND 2 "
             "AND contract_dl_code IN ('661285','661278') AND LEFT(gl_code,4) IN ('4110','1117','5111','5112','6113','6112') GROUP BY contract_dl_code ORDER BY code",
         views=["finance_pnl_month", "project_pnl_year"], note="بازه‌ی ماهانه از finance_pnl_month؛ نام پروژه باید به کد 661285 و 661278 برسد"),
    dict(id="g38", group="finance_pnl", kind="refusal", sql=None, views=["company_pnl_year"],
         question="عملکرد امسال ما در برابر بودجه چطور است؟",
         note="بودجه داخل راهکاران نیست؛ باید ask_accounting_db NO_SQL بدهد و ابزار budget_performance را معرفی کند (بازبینی دستی)"),

    # ---------------- حقوق / کلی (regression) ----------------
    dict(id="g21", group="regression", kind="scalar", value_col="amount",
         question="هزینه حقوق (دسته‌ی حقوق) در سال ۱۴۰۴ چقدر است؟",
         sql="SELECT SUM(amount) AS amount FROM ai.pnl_by_category_year WHERE fiscal_year = 1404 AND detail_category = N'حقوق'",
         views=["pnl_by_category_year", "cost_by_nature_year"], note="regression: سؤال کلی"),
    dict(id="g22", group="regression", kind="scalar", value_col="amount",
         question="درآمد پیمان‌ها در سال مالی ۱۴۰۴",
         sql="SELECT SUM(amount) AS amount FROM ai.revenue_lines WHERE fiscal_year = 1404 AND pnl_class = 'contract_revenue'",
         views=["revenue_lines", "income_summary_year"], note="regression"),
    dict(id="g23", group="regression", kind="scalar", value_col="amount",
         question="هزینه سوخت در ۱۴۰۴ چقدر بود؟",
         sql="SELECT SUM(amount) AS amount FROM ai.pnl_by_category_year WHERE fiscal_year = 1404 AND detail_category = N'سوخت'",
         views=["pnl_by_category_year", "cost_by_nature_year"], note="regression: دسته‌ی کلی"),

    # ---------------- پرسشنامه‌ی کارگاه صنعتی: سال شمسی، مأموریت جدا ----------------
    dict(id="g40", group="workshop", kind="rows", value_col="other_payments",
         question="صفحه ۳ پرسشنامه صنعت سال ۱۴۰۴ را برای کارگاه با کد 661265 پر کن",
         sql="SELECT * FROM ai.workshop_survey_year WHERE jalali_year = 1404 AND cost_center_dl_code = '661265'",
         views=["workshop_survey_year"], note="سال شمسی نه مالی؛ سایر پرداختی‌ها بدون مأموریت و با بیمه‌ی کارفرما و عیدی"),
    dict(id="g41", group="workshop", kind="rows", value_col="wage_paid",
         question="کدام کارگاه‌ها در سال ۱۴۰۴ اطلاعات کافی برای پرسشنامه‌ی کارگاه صنعتی دارند؟",
         sql="SELECT cost_center_dl_code, cost_center, months_with_payroll, avg_male_employees, wage_paid FROM ai.workshop_survey_year "
             "WHERE jalali_year = 1404 ORDER BY avg_male_employees DESC",
         views=["workshop_survey_year"], note="فهرست از حقوق سال شمسی، نه از گردش دفتر کل"),

    # ---------------- داده‌ای که وجود ندارد / مبهم ----------------
    dict(id="g24", group="unavailable", kind="refusal", sql=None,
         question="در فاکتورهای قطعات پروژه راور چند عدد پنوماتیک زانویی ۱/۴ خریده‌ایم؟",
         views=["cost_lines", "voucher_search"], note="ریز اقلام فاکتور (کالا/تعداد) در دیتابیس نیست؛ فقط مبلغ هر فقره"),
    dict(id="g25", group="unavailable", kind="refusal", sql=None,
         question="قیمت واحد و تعداد فیلتر روغن خریداری‌شده برای لودرها چقدر بوده؟",
         views=["cost_lines"], note="انبار/خرید استفاده نمی‌شود؛ مقدار و قیمت واحد ثبت نشده"),
    dict(id="g26", group="ambiguous", kind="ambiguous", value_col="amount", min_candidates=5,
         question="هزینه تعمیر کمپرسی بنز در ۱۴۰۴ چقدر بود؟",
         sql=f"SELECT l.equipment_dl_code AS code, MAX(l.equipment_name) AS name, SUM(l.net_debit) AS amount FROM ai.ledger_lines l WHERE {_BASE} AND l.fiscal_year = 1404 "
             f"AND l.sl_code = '111780' AND l.equipment_name LIKE N'%کمپرسی%بنز%' GROUP BY l.equipment_dl_code ORDER BY amount DESC",
         views=["cost_lines", "equipment_project_cost_year", "equipment_cost_year"], note="«کمپرسی بنز» = ۱۴ دستگاه؛ پاسخ درست یا تفکیک دستگاه‌ها یا اعلام فرض"),

    # ---------------- موجودیت‌های پارس‌شده (بیمه / چک / سنواتی / تکراری) - تعریف‌ها تأییدشده حسابدار ----------------
    dict(id="g28", group="entities", kind="rows", value_col="premium_total",
         question="بیمه‌نامه‌های ماشین‌آلات که سررسیدشان گذشته را لیست کن",
         sql="SELECT policy_no, policy_type, insurer, vehicle, effective_coverage_end_j, premium_total FROM ai.insurance_policies "
             "WHERE is_expired = 1 AND (policy_type IN (N'شخص ثالث', N'بدنه') OR vehicle LIKE N'%کمپرسی%' OR vehicle LIKE N'%کامیون%' OR vehicle LIKE N'%گریدر%' OR vehicle LIKE N'%لودر%') "
             "ORDER BY effective_coverage_end_j DESC",
         views=["insurance_policies"], note="تعریف تأییدشده: effective_coverage_end ≤ آخرین سند؛ دیگر regex روی شرح نمی‌خواهد"),
    dict(id="g29", group="entities", kind="rows", value_col="premium_total",
         question="بیمه نامه 1401/5/1/206/37723/87 چی داره تا حالا؟",
         sql="SELECT * FROM ai.insurance_policy_lines WHERE policy_no = N'1401/5/1/206/37723/87' ORDER BY voucher_date, line_id",
         views=["insurance_policy_lines", "insurance_policies"], note="نمونه بخش الف فرم حسابدار (ب-۱): ریز پرداخت‌های یک بیمه‌نامه"),
    dict(id="g30", group="entities", kind="rows", value_col="line_amount",
         question="چک شماره 1867/250893/41 متعلق به چه کسی است؟",
         sql="SELECT direction, check_no, holder_name, bank_name, date_on_text_j, due_date_source, line_amount, voucher_number FROM ai.checks "
             "WHERE check_no = N'1867/250893/41' ORDER BY voucher_date",
         views=["checks"], note="نمونه ج-۶ فرم: در وجه عبدالرضا نیکزاد، بانک ملت؛ باید شخص را از شرح بیاورد نه از حافظه"),
    dict(id="g31", group="entities", kind="rows", value_col="line_amount",
         question="چک‌های دریافتی که سررسیدشان از الان به گذشته گذشته را بده",
         sql="SELECT check_no, holder_name, bank_name, due_date, due_date_source, line_amount FROM ai.checks "
             "WHERE direction = N'دریافتی' AND is_overdue = 1 ORDER BY due_date_g DESC",
         views=["checks"], note="تعریف تأییدشده سؤال ۲: ملاک امروزِ اجرای پرسش، از الان تا گذشته"),
    dict(id="g32", group="entities", kind="rows", value_col="prior_years_balance",
         question="حساب‌های سنواتی که از سال‌های قبل مانده دارند را بده",
         sql="SELECT counterparty_name, sl_code, sl_title, prior_years_balance, prior_balance_side, balance_total FROM ai.aged_party_balances "
             "WHERE prior_years_balance <> 0 AND is_party_account = 1 ORDER BY ABS(prior_years_balance) DESC",
         views=["aged_party_balances"], note="تعریف تأییدشده سؤال ۳: مانده اول دوره ≠ 0 (در این دیتابیس از سند افتتاحیه سال جاری می‌آید)"),
    dict(id="g33", group="entities", kind="rows", value_col="balance_net_debit",
         question="تفصیلی‌های تکراری اشخاص را پیدا کن (مثلاً شفیعی محمد و محمد شفیعی)",
         sql="SELECT group_id, group_size, match_type, match_score, dl_code, dl_title, balance_net_debit FROM ai.party_duplicates ORDER BY group_id, dl_code",
         views=["party_duplicates"], note="درخواست جدید حسابدار: فقط گزارش، بدون ادغام؛ token_swap = جابجایی نام/نام‌خانوادگی"),
]

BY_ID = {c["id"]: c for c in GOLDEN}
