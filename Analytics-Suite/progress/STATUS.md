# تابلوی وضعیت اجرای سوئیت آنالیز داده (`STATUS.md`)

> **آخرین به‌روزرسانی:** ۱۴۰۵/۰۹/۱۷ (۲۰۲۶-۱۲-۰۸)
> **آخرین Migration head:** `0046_vr_phase1_completion` (روی `orbit_dump_2026_11_21` هم اعمال شده است)
> **فاز فعال / نقطه‌ی شروع سشن بعدی:** **آماده‌ی شروع فاز ۱ (`phases/phase-1-full-extraction.md`)**

---

## نمای کلی فازها

| فاز | عنوان | وضعیت | پیشرفت | فایل مشخصات |
|---|---|---|---|---|
| **فاز ۰** | آماده‌سازی، مستندات، اسکلت `analytics_suite/`، ابزار بنچمارک و شیفت UI چندصفحه‌ای | ✅ **تکمیل‌شده** | ۱۰۰٪ | [phase-0-prep-and-shift.md](../phases/phase-0-prep-and-shift.md) |
| **فاز ۱** | موتور استخراج جامع ۱۰۰٪ داده‌ها (`Full-Fidelity Extraction Engine` + `0047`) | ⬜ آماده برای شروع | ۰٪ | [phase-1-full-extraction.md](../phases/phase-1-full-extraction.md) |
| **فاز ۲** | صفحه ۱ (ممیزی تناقض‌ها `forensic.py`) + صفحه ۴ (آزمایشگاه ناوگان و نشت هزینه `fleet.py`) | ⬜ در انتظار فاز ۱ | ۰٪ | [phase-2-forensic-audit-and-fleet.md](../phases/phase-2-forensic-audit-and-fleet.md) |
| **فاز ۳** | صفحه ۲ (EVM احتمالاتی، مونت‌کارلو و SPC) + صفحه ۳ (درآمد، تعدیل و قیمت واحد) | ⬜ در انتظار فاز ۲ | ۰٪ | [phase-3-probabilistic-evm-and-revenue.md](../phases/phase-3-probabilistic-evm-and-revenue.md) |
| **فاز ۴** | صفحه ۵ (پیمانکاران، مصالح و اقتصاد واحد) + صفحه ۶ (آزمایشگاه پیش‌بینی و What-If) | ⬜ در انتظار فاز ۳ | ۰٪ | [phase-4-unit-economics-and-forecasting.md](../phases/phase-4-unit-economics-and-forecasting.md) |
| **فاز ۵** | صفحه ۷ (همبستگی، بهینه‌سازی سبد و Data Explorer) + هشدارهای هوشمند و دفتر اقدامات | ⬜ در انتظار فاز ۴ | ۰٪ | [phase-5-portfolio-optimization-and-actions.md](../phases/phase-5-portfolio-optimization-and-actions.md) |

---

## چک‌لیست دقیق فاز ۰ (تکمیل‌شده ✅)
- [x] ساخت پوشه‌ی `Analytics-Suite/` (`README`, `01-architecture-and-data-model`, `02-data-inventory-and-gaps`)
- [x] نگارش ۶ سند کامل فازها در `phases/`
- [x] ایجاد `progress/` (`STATUS.md`, `CHANGELOG.md`, `DECISIONS.md`)
- [x] اتصال لینک‌ها از `Backend/.agents/README.md`، `volume-analytics-plan.md` و `Frontend/FRONTEND_PLAN.md`
- [x] ساخت پکیج `Backend/app/features/volume_report/analytics_suite/` (`stats.py` + `router.py` + `GET /suite/overview`) و تست‌های `test_stats_and_suite.py` (۶/۶ سبز)
- [x] ساخت و اجرای ابزار بنچمارک `Backend/tools/vr_eval/audit_corpus.py` روی ۱۸ فایل `1-25 Azar` و ثبت خط پایه‌ی عددی
- [x] شیفت UI فرانت‌اند به پوسته‌ی چندصفحه‌ای «آزمایشگاه آنالیز داده» (`Frontend/src/features/analytics-suite/` + ۷ زیرمسیر زیر `/volume-reports/insights/*`) + ۷۲/۷۲ تست، `tsc`، ESLint و `build` سبز

---

## خط پایه‌ی عددی پوشش پارسر روی `eval/volume_report/1-25 Azar` (پیش از فاز ۱)

اجرا با `.venv/bin/python tools/vr_eval/audit_corpus.py` در تاریخ ۱۴۰۵/۰۹/۱۷:

| شاخص | خط پایه (پیش از فاز ۱) | هدف پس از فاز ۱ |
|---|---:|---:|
| کل فایل‌ها / خطای خواندن فایل | ۱۸ / ۰ | ۱۸ / ۰ |
| شیت‌های visible / خوانده‌شده | ۹۱ / ۸۶ (۹۴٫۵٪) | ۹۱ / ≥۸۹ (>۹۷٪) |
| شیت‌های EVM / ردیف EVM | ۱۷ / ۴۳ | ۱۷ / ۴۳ (+مدت/پیشرفت/توضیحات) |
| شیت‌های درآمد / ردیف حجم / ردیف قیمت | ۳۹ / ۲۴۹ / ۸۰۰ | ۳۹ / ۲۴۹ / ≥۸۵۰ (+ضرایب/تعدیل/ساده) |
| شیت‌های هزینه‌ی واقعی / هزینه‌ی پیش‌بینی | ۳۰ / ۰ | ۳۸+ (شامل بردسیر + پیش‌بینی‌ها) |
| ردیف‌های ماشین / `active=None` / `idle_but_paid` | ۴۹۵ / ۱۳۸ / ۴۲ | ۵۲۰+ / ~۰ / دقیق |
| **ردیف‌های پیمانکاران جزء (بخش ۲)** | **۰** | **۱۵۰+** |
| شیت‌های با `expense_layout_unknown` | ۱ (`هزینه بردسیر`) | **۰** |
| شیت‌های با اختلاف جمع ماشین (`machine_total_mismatch`) | **۲۵** | **~۰** |
| شیت‌های با ساعت غیرهفتگی (`>168h`) | ۲ (`معدن آبادگران`، `چنگوله`) | برچسب‌گذاری‌شده با `time_scale=monthly` |
| هشدارهای مهم کشف‌شده | `excel_formula_error: 32`, `expense_month_total_missing: 13`, `evm_total_mismatch: 3`, `evm_negative_value: 1` | حفظ و ارسال به ممیزی فاز ۲ |

---

## نقطه‌ی دقیق شروع سشن بعدی (فاز ۱)
1. این فایل (`STATUS.md`) و [`phases/phase-1-full-extraction.md`](../phases/phase-1-full-extraction.md) را بخوانید.
2. از `Backend/app/features/volume_report/extraction/` شروع کنید:
   - ابتدا ۴ باگ قطعی `expense.py` (بردسیر، گلومک PDF، سیرجان، `section.total`) + پارس بخش ۲ (پیمانکاران جزء) + هزینه‌ی پیش‌بینی (`basis=planned`) + تشخیص مقیاس زمانی (`time_scale.py`)
   - سپس تکمیل `evm_parser.py` (مدت، پیشرفت، توضیحات پروژه) + `income_financial.py` (ضرایب، تعدیل، چیدمان ساده) + `vlookups.py`
   - سپس migration `0047_vr_full_extraction.py` و گسترش `scripts/backfill_vr_analytics.py`
3. با اجرای مجدد `tools/vr_eval/audit_corpus.py` مقایسه‌ی قبل/بعد را در همین `STATUS.md` ثبت کنید و ۴ هفته‌ی واقعی `orbit_dump_2026_11_21` را backfill کنید.
