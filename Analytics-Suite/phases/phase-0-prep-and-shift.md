# فاز ۰ — آماده‌سازی و شیفت مسیر به سوئیت آنالیز داده

## هدف فاز
آماده‌سازی کامل بستر فنی، مستندسازی و شیفت پوسته‌ی UI از تک‌صفحه‌ی ساده‌ی «داشبورد پایش» به **ساختار چندصفحه‌ایِ «آزمایشگاه آنالیز داده»** تا از لحظه‌ی شروع فاز ۱ هیچ بدهی ساختاری یا درهم‌ریختگی در `service.py`/`router.py` یا فرانت‌اند وجود نداشته باشد.

## تحویل‌های این فاز

### ۱. پوشه‌ی جامع و خودبسنده‌ی `Analytics-Suite/`
- `README.md`، `01-architecture-and-data-model.md`، `02-data-inventory-and-gaps.md`
- ۶ سند تفصیلی در `phases/` (فاز ۰ تا فاز ۵)
- پوشه‌ی ردیابی پیشرفت در `progress/` (`STATUS.md`, `CHANGELOG.md`, `DECISIONS.md`)
- لینک‌دهی از `Backend/.agents/README.md`، `Backend/.agents/volume-analytics-plan.md` و `Frontend/FRONTEND_PLAN.md`

### ۲. اسکلت ماژولار بک‌اند (`Backend/app/features/volume_report/analytics_suite/`)
برای جلوگیری از بزرگ‌تر شدن `service.py` (که بیش از ۲٬۰۰۰ خط است)، کل موتورهای آماری و endpointهای سوئیت در پکیج مجزای `analytics_suite/` قرار می‌گیرند:
- `analytics_suite/__init__.py`
- `analytics_suite/stats.py` — **کتابخانه‌ی پایه‌ی آمار خالص** (بدون وابستگی خارجی، تست‌شده، `None`-safe):
  - آمار توصیفی: `mean_std`, `percentile`, `median`, `iqr`, `mad`
  - کشف ناهنجاری مقاوم: `modified_z_scores` (`0.6745 × (x − median) / MAD` با fallback روی IQR/std وقتی MAD=0 است)
  - دقت پیش‌بینی: `mpe`, `mape`, `wape`, `rmse`, `theils_u`
  - همبستگی و تمرکز: `pearson_corr` (همراه `t-stat` و `p-value` دوطرفه بدون نیاز به SciPy)، `herfindahl_hhi`
  - شبیه‌سازی پایه: `normal_pair_sample` (Box-Muller + Cholesky برای زوج متغیر همبسته‌ی SPI/CPI با seed دترمینیستیک)
- `analytics_suite/router.py` — روتر `/suite` زیر `/api/v1/volume-reports` با endpoint اولیه `GET /suite/overview?project_id=&report_id=` که فهرست ماژول‌های ۷گانه، وضعیت آماده‌بودن داده‌ی هر ماژول، و خلاصه‌ی موجودی داده‌ی گزارش را برمی‌گرداند (با کنترل دسترسی `check_project_access`).

### ۳. ابزار بنچمارک پوشش پارسر روی فایل‌های واقعی (`Backend/tools/vr_eval/audit_corpus.py`)
- اسکریپت CLI برای اندازه‌گیری عینی پوشش پارسر روی هر پوشه‌ی فایل واقعی (پیش‌فرض: `eval/volume_report/1-25 Azar`) پیش و پس از فاز ۱:
  - تعداد فایل‌ها، شیت‌های visible/hidden، شیت‌های خوانده‌شده در برابر ردشده
  - پوشش EVM، درآمد/قیمت، ماشین‌آلات، پیمانکاران جزء، مصالح، نیروی انسانی، هزینه‌ی پیش‌بینی، `Vlookups`
  - شمارش باگ‌های شناخته‌شده (`layout_unknown`، ساعت `None`، اختلاف جمع بخش‌ها، مقیاس زمانی `hours > 168`)
  - خروجی خلاصه‌ی جدولی + JSON برای ثبت خط پایه در `progress/STATUS.md`.

### ۴. شیفت پوسته‌ی فرانت‌اند به «آزمایشگاه آنالیز داده»
- تغییر برچسب منوی کنار (`AppSidebar.tsx`) از «داشبورد پایش» به **«آزمایشگاه آنالیز داده»** (مسیر `/volume-reports/insights` حفظ می‌شود تا هیچ لینکی نشکند).
- ایجاد ماژول مستقل `Frontend/src/features/analytics-suite/`:
  - `components/SuiteShell.tsx`: پوسته‌ی چندصفحه‌ای با هدر مشترک، انتخابگر پروژه‌ی هوشمند (auto-detect پروژه‌ی دارای گزارش + همگام‌سازی `?project=`)، نوار ناوبری **نمای کلی + ۷ صفحه‌ی تخصصی** با نشانگر وضعیت هر ماژول (`فعال` / `فاز ۲..۵`).
  - `components/PhasePlaceholder.tsx`: نمای توضیحی شیک برای ماژول‌هایی که هنوز فازشان اجرا نشده (دقیقاً می‌گوید این صفحه چه تحلیل‌های آماری/احتمالاتی ارائه خواهد داد و در کدام فاز فعال می‌شود).
- ایجاد `Frontend/src/app/(main)/volume-reports/insights/layout.tsx` و زیرمسیرهای:
  - `/volume-reports/insights` (نمای کلی فعلی — دست‌نخورده و کارا)
  - `/volume-reports/insights/audit` (صفحه ۱ — فاز ۲)
  - `/volume-reports/insights/evm-risk` (صفحه ۲ — فاز ۳)
  - `/volume-reports/insights/revenue` (صفحه ۳ — فاز ۳)
  - `/volume-reports/insights/fleet` (صفحه ۴ — فاز ۲)
  - `/volume-reports/insights/costs` (صفحه ۵ — فاز ۴)
  - `/volume-reports/insights/forecasting` (صفحه ۶ — فاز ۴)
  - `/volume-reports/insights/portfolio` (صفحه ۷ — فاز ۵)

## معیار پذیرش فاز ۰
- [ ] پوشه‌ی `Analytics-Suite/` کامل و از `.agents/` و `FRONTEND_PLAN.md` لینک شده باشد.
- [ ] تست‌های واحد `tests/features/volume_report/test_stats.py` و `GET /suite/overview` (شامل 403/404) پاس شوند.
- [ ] `tools/vr_eval/audit_corpus.py` روی ۱۸ فایل `1-25 Azar` اجرا و خط پایه‌ی عددی در `progress/STATUS.md` ثبت شده باشد.
- [ ] فرانت با پوسته‌ی چندصفحه‌ای، همه‌ی routeهای جدید، `npm test`، `tsc --noEmit`، ESLint و `npm run build` سبز باشد.
