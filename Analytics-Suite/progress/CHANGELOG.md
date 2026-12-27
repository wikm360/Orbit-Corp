# تاریخچه‌ی تغییرات و سشن‌ها (`CHANGELOG.md`)

## ۱۴۰۵/۱۰/۰۶ (۲۰۲۶-۱۲-۲۷) — پیاده‌سازی فاز ۰ و ۱
- **بک‌اند:** ماژول `data_lab` (فلگ، صف و worker، دو قابلیت، migration `0066_data_lab`، `/api/v1/data-lab`)، استخراج کامل هزینه/درآمد/EVM/نرخ‌نامه با دفتر پوشش و تطبیق جمع، اتصال PDF چندصفحه‌ای، job خودکار پس از آپلود گزارش حجم.
- **فرانت:** منوی مستقل `/data-lab` (پوشش هفته × شرکت، فایل‌ها، نیازمند بررسی، فایل، «دیدن منبع»)؛ `/volume-reports/insights` دوباره فقط «داشبورد پایش».
- **حذف:** `volume_report/analytics_suite` (و `GET /suite/overview`)، `features/analytics-suite` و ۷ زیرمسیر `insights/*`. `stats.py` به `data_lab` منتقل شد.
- **اصلاح سند:** جمع تجمعی هزینه در بخشی از شیت‌ها وجود دارد (`02`، `07`).

## ۱۴۰۵/۱۰/۰۶ (۲۰۲۶-۱۲-۲۷) — بازنویسی طرح و پلن (فقط اسناد)
- طرح «سوئیت ۷صفحه‌ای» جای خود را به «آزمایشگاه آنالیز داده»ی مستقل داد: ۱۸ صفحه، نقش‌محور، با دفتر پوشش، قواعد یافته، بهینه‌سازی و انتشار برای مدیران.
- سندهای تازه `01`، `03` تا `07`؛ بخش ۰ به سند `02` اضافه شد؛ تصمیم‌ها و وضعیت به‌روز شدند.
- `01-architecture-and-data-model.md` و پوشه‌ی `phases/` حذف شدند. نسخه‌ی قبلی در git (commit `05a338f`).
- مدخل‌های قدیمی پایین، مربوط به طرح قبلی‌اند.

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
