# تاریخچه‌ی تغییرات و سشن‌ها (`CHANGELOG.md`)

## ۱۴۰۵/۰۹/۱۷ (۲۰۲۶-۱۲-۰۸) — بازتعریف چشم‌انداز و اجرای فاز ۰ (آماده‌سازی و شیفت مسیر)

### تصمیم استراتژیک
پس از بازبینی خروجی اولیه‌ی «داشبورد پایش» و کالبدشکافی مستقیم ۱۸ فایل واقعی هفته‌ی ۲۵ آبان–۱ آذر (`Backend/eval/volume_report/1-25 Azar/`), مشخص شد که:
- حدود ۴۰–۵۰٪ از ارزشمندترین داده‌های تحلیلی فایل‌ها (پیمانکاران جزء، تعدیل و ضرایب درآمد، مدت پیمان/پیشرفت/توضیحات EVM، هزینه‌های پیش‌بینی، `Vlookups` و ۳ قالب مهم هزینه: بردسیر، گلومک PDF و سیرجان) هنوز توسط پارسر خوانده نمی‌شوند یا ناقص‌اند.
- هدف نهایی یک داشبورد سطحی چراغ‌راهنما نیست، بلکه یک **سوئیت تخصصی آنالیز داده‌ی ۷صفحه‌ای** با روش‌های آماری، احتمالاتی (مونت‌کارلو، SPC، Modified Z-Score/MAD، همبستگی `r`/`p-value`، WAPE/Theil-U، HHI) و ممیزی کشف تناقض است.

### کارهای انجام‌شده در این سشن
- ایجاد پوشه‌ی مستقل و خودبسنده‌ی `Analytics-Suite/` با مستندات کامل معماری، کالبدشکافی داده‌ها، ۶ فایل فاز جداگانه (`phases/phase-0..5`) و ردیاب پیشرفت (`progress/STATUS.md`, `CHANGELOG.md`, `DECISIONS.md`) + لینک از `Backend/.agents/` و `Frontend/FRONTEND_PLAN.md`.
- **بک‌اند فاز ۰:**
  - ایجاد پکیج `Backend/app/features/volume_report/analytics_suite/` شامل `stats.py` (آمار مقاوم MAD/Modified Z-Score، WAPE/MAPE/MPE/RMSE/Theil's U، HHI، Pearson با `p-value` دقیق بتای ناکامل، نمونه‌برداری همبسته‌ی Box-Muller/Cholesky برای مونت‌کارلو) و `router.py` (`GET /api/v1/volume-reports/suite/overview` با کنترل دسترسی پروژه).
  - ایجاد و اجرای ابزار بنچمارک `Backend/tools/vr_eval/audit_corpus.py` روی ۱۸ فایل `1-25 Azar` و ثبت خط پایه‌ی عددی در `STATUS.md`.
  - تست‌ها: `tests/features/volume_report/test_stats_and_suite.py` (۶/۶ passed).
- **فرانت‌اند فاز ۰:**
  - ایجاد `Frontend/src/features/analytics-suite/` (`SuiteShell.tsx`, `PhasePlaceholder.tsx`, `lib/modules.ts`, `api/analyticsSuiteApi.ts`, `types.ts`) و `insights/layout.tsx` به همراه ۷ زیرمسیر `/volume-reports/insights/{audit,fleet,evm-risk,revenue,costs,forecasting,portfolio}`.
  - تغییر برچسب منو در `AppSidebar.tsx` به «آزمایشگاه آنالیز داده» و اصلاح `isActive` تا روی زیرمسیرهای `insights/*` فقط همان آیتم روشن شود.
  - تست‌ها: `npm test` (۷۲/۷۲ passed)، `tsc --noEmit` ✓، ESLint (0 errors) ✓، `npm run build` ✓.
