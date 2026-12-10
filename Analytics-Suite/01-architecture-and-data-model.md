# ۱. معماری و مدل داده‌ی سوئیت آنالیز

## معماری ۳لایه

```
فایل‌های اکسل / XLS / XLSB / PDF هفتگی (واقعی + پیش‌بینی + مرجع)
                           │
                           ▼
┌────────────────────────────────────────────────────────────────────┐
│ لایه ۱: موتور استخراج جامع (Full-Fidelity Extraction Engine)       │
│  - extraction/evm_parser.py       (EVM کامل + مدت + پیشرفت + یادداشت) │
│  - extraction/income_financial.py (درآمد + ضرایب + تعدیل + کد فهرست)  │
│  - extraction/expense.py          (ماشین + پیمانکاران جزء + مصالح + نیرو + پیش‌بینی) │
│  - extraction/vlookups.py         (نرخ‌نامه‌ی مرجع ماشین/پیمانکار/درآمد) │
│  - extraction/time_scale.py       (تشخیص خودکار مقیاس زمانی: هفتگی/ماهانه/روزانه) │
│  - vr_raw_sheets                  (آرشیو گرید خام برای بازخوانی آینده) │
└────────────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌────────────────────────────────────────────────────────────────────┐
│ لایه ۲: انبار داده‌ی نرمال‌سازی‌شده (PostgreSQL — جداول vr_*)      │
│  موجود: vr_companies, vr_sites(+project_code), vr_reports,         │
│         vr_report_files, vr_lines, vr_results, vr_evm_rows,        │
│         vr_income_totals, vr_expense_rows, vr_line_prices,         │
│         vr_raw_sheets, vr_weekly_packs, vr_settings                │
│  توسعه‌ی فاز ۱: ستون‌های جدید EVM/درآمد/هزینه + vr_subcontractor_rows│
│                 + vr_reference_rates + vr_income_financial_lines   │
│  توسعه‌ی فاز ۲-۵: vr_audit_findings, vr_alerts, vr_actions,        │
│                   vr_cause_overrides                               │
└────────────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌────────────────────────────────────────────────────────────────────┐
│ لایه ۳: موتورهای تحلیلی-آماری-احتمالاتی (analytics_suite/)          │
│  همه توابع خالص، دترمینیستیک، تست‌پذیر؛ LLM هرگز عددی حساب نمی‌کند │
│  - stats.py           (میانه، IQR، MAD، Modified Z-Score، همبستگی، WAPE/Theil-U، HHI) │
│  - forensic.py        (۸ آزمون کشف تناقض متقابل + ضریب واقعی آماده‌به‌کار α) │
│  - fleet.py           (بهره‌وری، نشت ریالی بیکاری/خرابی، OEE، بنچ‌مارک نرخ) │
│  - evm_prob.py        (EAC/TCPI/IEAC(t)، شبیه‌سازی مونت‌کارلو با Cholesky، SPC) │
│  - revenue.py         (تجزیه‌ی درآمد پایه/ضرایب/تعدیل، شکنندگی، Outlier قیمت واحد) │
│  - unit_econ.py       (پارتو هزینه، HHI پیمانکاران، Burn Rate، هزینه‌ی واحد کار) │
│  - forecasting.py     (Backtest مدل‌های پایه/Holt/Bias-Corrected، شبیه‌ساز What-If) │
│  - portfolio.py       (ماتریس همبستگی r/p-value، خوشه‌بندی، بهینه‌ساز تخصیص، Explorer) │
│  - alerts_actions.py  (هشدارهای هوشمند متصل به تحلیل‌ها + دفتر اقدامات با سنجش اثر) │
│  - router.py          (مسیرهای /api/v1/volume-reports/suite/*)     │
└────────────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌────────────────────────────────────────────────────────────────────┐
│ لایه ۴: فرانت‌اند چندصفحه‌ای (Frontend/src/features/analytics-suite/) │
│  پوسته‌ی مشترک در /volume-reports/insights/layout.tsx + ۷ صفحه‌ی تخصصی │
│  نمودارهای ECharts (BoxPlot, Scatter, Waterfall, FanChart, Heatmap,│
│  Pareto, Sankey/Stacked) + جداول تحلیلی با ردیابی منبع و Export خام │
└────────────────────────────────────────────────────────────────────┘
```

---

## اصول و قواعد سخت (غیرقابل نقض در همه‌ی فازها)

1. **LLM هرگز عدد نمی‌بیند و حساب نمی‌کند:** همه‌ی شاخص‌ها، آزمون‌های آماری، مونت‌کارلو، Z-Score، همبستگی و ممیزی تناقض‌ها با کد خالص پایتون محاسبه می‌شوند.
2. **دقت عددی و نبود داده ≠ صفر:** مبالغ و کمیت‌ها در دیتابیس `Numeric`/`Decimal` و در API رشته‌ی دسیمال دقیق‌اند؛ تبدیل به `float` فقط درون محاسبات آماری/نمودار مجاز است و هیچ داده‌ی مفقود (`None`) هرگز به `0` تبدیل نمی‌شود.
3. **هم‌ترازی مقیاس زمانی اجباری است:** قبل از مقایسه‌ی ساعت ماشین یا هزینه‌ی دو پروژه، `time_scale` (`weekly | monthly | daily | unknown`) بررسی می‌شود؛ پروژه‌ی ماهانه (مثل چنگوله با ۳۶۰ ساعت) هرگز خام کنار پروژه‌ی هفتگی (مثل خاش با ۷۰ ساعت) جمع نمی‌بندد و حتماً یا جداگانه نشان داده می‌شود یا با برچسب شفاف نرمال‌سازی به «معادل هفتگی» می‌شود.
4. **ردیابی کامل تا منبع (Full Lineage):** هر تناقض، Outlier، نشت هزینه یا نقطه‌ی نمودار باید شناسه‌ی فایل، نام شیت و شماره‌ی ردیف منبع (`filename`, `sheet_name`, `row_no`) را همراه داشته باشد.
5. **ایمنی پایپ‌لاین موجود:** هیچ تغییری در پارسرهای تحلیلی نباید پایپ‌لاین احجام (`vr_lines`, `vr_results`) یا گزارش‌ها را fail کند؛ خطای هر پارسر جدید فقط به‌صورت warning ساختاریافته ثبت می‌شود.
6. **کنترل دسترسی یکپارچه:** همه‌ی endpointهای `/volume-reports/suite/*` از `service.check_project_access(db, context, project_id)` (یا `get_report_for_member`) می‌گذرند؛ عضو پروژه = 200، غیرعضو = 403، ناموجود = 404. ویرایش تنظیمات/تطبیق‌ها فقط admin یا team leader (`require_settings_editor`). هر endpoint جدید حتماً تست منفی ۴۰۳ و ۴۰۴ دارد.
7. **قاعده‌ی Migration:** migration اجراشده هرگز ویرایش نمی‌شود. هر تغییر schema در یک فایل جدید با `down_revision` متصل به آخرین head واقعی (`alembic heads`) ساخته و با `tests/test_migrations.py` تأیید می‌شود.
8. **تفکیک از راهکاران:** داده‌های شیت‌های هفتگی ابزار تحلیل عملیاتی‌اند و جایگزین دفتر مالی راهکاران نیستند؛ این یادداشت کنار جداول مالی باقی می‌ماند.
9. **تکرارپذیری (Deterministic Randomness):** در شبیه‌سازی مونت‌کارلو (فاز ۳) seed تولید عدد تصادفی از هش `(project_id, report_id)` گرفته می‌شود تا رفرش صفحه اعداد را بی‌دلیل نپراند و تست‌ها ۱۰۰٪ تکرارپذیر باشند.

---

## طرح کلی جداول جدید در فازهای پیش‌رو

| جدول | فاز | هدف و ستون‌های کلیدی |
|---|---|---|
| گسترش `vr_evm_rows` | فاز ۱ | `contract_duration_months`, `avg_monthly_work`, `planned_progress_pct`, `actual_progress_pct`, `elapsed_t`, `project_note`, `amount_unit` (`rial\|million_rial`) |
| `vr_income_financial_lines` | فاز ۱ | هر ردیف مالی شیت درآمد (`basis = actual\|planned`): `item_code`, `description`, `unit`, `quantity`, `break_coef`, `unit_price`, `base_total`, `overhead_coef`, `regional_coef`, `bid_coef`, `adjusted_total`, `chapter`, `base_index`, `work_index`, `escalation_coef`, `escalation_amount`, `layout_kind` (`coefficient\|simple\|lump`) |
| گسترش `vr_income_totals` | فاز ۱ | `claims_prev_months`, `deductions`, `sheet_net_income`, `sheet_cost`, `sheet_profit_loss` (از باکس «مقایسه درآمد و هزینه») |
| گسترش `vr_expense_rows` | فاز ۱ | `basis` (`actual\|planned`), `time_scale` (`weekly\|monthly\|daily\|unknown`), `work_volume`, `unit`, `raw_status_text` |
| `vr_subcontractor_rows` | فاز ۱ | بخش ۲ شیت هزینه + زیرجدول‌ها: `report_file_id`, `sheet_name`, `row_no`, `basis`, `site_id`, `raw_site_name`, `kind` (`summary\|detail\|vehicle_rental`), `contractor_name`, `work_description`, `location_km`, `role_or_category`, `quantity_or_hours`, `unit_rate`, `cost` |
| `vr_reference_rates` | فاز ۱ | جدول‌های مرجع مثل شیت `Vlookups`: `report_file_id`, `sheet_name`, `row_no`, `category` (`machine\|subcontractor\|income_front`), `entity_name`, `entity_code`, `subject`, `unit`, `rate` |
| `vr_audit_findings` | فاز ۲ | ذخیره‌ی نتایج ۸ آزمون کشف تناقض به تفکیک گزارش/شرکت/پروژه/فایل/شیت/ردیف با `check_code`, `severity`, `declared_value`, `computed_value`, `delta_rial`, `detail` JSONB |
| `vr_alerts` & `vr_actions` | فاز ۵ | هشدارهای هوشمند (از موتور تناقض + مونت‌کارلو + نشت ناوگان + بایاس) و دفتر اقدامات با `owner`, `due_date`, `status`, `baseline_metric`, `followup_metric`, `improved` |
| `vr_cause_overrides` | فاز ۵ | اصلاح دستی دسته‌ی علت روی یادداشت‌ها توسط مدیر (تا در اجراهای بعدی حفظ شود) |

---

## قرارداد API سوئیت آنالیز (`/api/v1/volume-reports/suite`)

همه‌ی مسیرها زیر `/api/v1/volume-reports/suite` ثبت می‌شوند (فقط وقتی `VOLUME_REPORT_ENABLED=true`):

- `GET /suite/overview?project_id=&report_id=` — نمای کلی + شمارش خلاصه‌ی وضعیت همه‌ی ۷ ماژول (فاز ۰/۱)
- `GET /suite/audit?project_id=&report_id=` — نتایج ۸ آزمون ممیزی تناقض (فاز ۲)
- `GET /suite/fleet?project_id=&report_id=&normalize_scale=true` — آزمایشگاه ناوگان، نشت ریالی، نرخ‌ها و OEE (فاز ۲)
- `POST /suite/expense-sites/map` — تطبیق سریع `raw_site_name → site_id` + ثبت alias (فاز ۲، admin/leader)
- `GET /suite/evm-risk?project_id=&report_id=&simulations=2000` — EAC/TCPI، مونت‌کارلو و SPC (فاز ۳)
- `GET /suite/revenue?project_id=&report_id=` — تجزیه‌ی درآمد/تعدیل، شکنندگی و Outlier قیمت واحد (فاز ۳)
- `GET /suite/costs?project_id=&report_id=` — پارتو هزینه، پیمانکاران جزء (HHI)، مصالح، نیرو و اقتصاد واحد (فاز ۴)
- `GET /suite/forecasting?project_id=&weeks=12` — ارزیابی آماری (WAPE/Theil-U)، تجزیه‌ی خطا و Backtest مدل‌ها (فاز ۴)
- `POST /suite/what-if` — شبیه‌ساز تعاملی سناریوهای مالی/ناوگان (فاز ۴)
- `GET /suite/portfolio?project_id=&weeks=12` — ماتریس همبستگی (`r`, `p-value`)، خوشه‌بندی و بهینه‌ساز تخصیص (فاز ۵)
- `GET /suite/explorer?project_id=&dataset=evm|income|machines|subcontractors|materials&format=json|xlsx|csv` — کاوشگر و خروجی دیتاست تمیز برای تحلیلگر (فاز ۵)
- `GET/POST/PUT /suite/alerts` و `/suite/actions` — هشدارهای هوشمند و دفتر اقدامات با سنجش اثر (فاز ۵)
