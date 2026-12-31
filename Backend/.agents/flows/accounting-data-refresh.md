# جریان: داده‌ی راهکاران، لایه‌ی `ai`، hintها و refresh

این فایل **چرخه‌ی عمر داده‌ی حسابداری** را توضیح می‌دهد (از `.bak` شرکت تا hint در Postgres). نحوه‌ی پرسش‌وپاسخ: [accounting-query.md](accounting-query.md). افزودن view/hint: [../guides/extend-accounting-layer.md](../guides/extend-accounting-layer.md).

## اجزا
```
SMB share (FULL/DIFF) → workers/rahkaran_backup_sync.py → data/rahkaran-backups/ (gitignore)
        │  sql/rahkaran/refresh.py (همچنین قابل اجرای دستی)
        ▼
SQL Server (mssql) : MehvarGostar  (READ_ONLY)  ←  schema `ai` (84 view) + کاربر rahkaran_ai_reader
        │  python sql/rahkaran/hints/build_hints.py  (خواندن catalogها + examples + notes)
        ▼
sql/rahkaran/hints/out/{hints.jsonl, core_prompt.md, hints_stats.json}   (در git با `git add -f` ثبت شده؛ بعد از `build_hints.py` دوباره commit شود)
        │  python -m app.features.db_connector.ingest   (یا POST /accounting-db/hints/ingest)
        ▼
Postgres.schema_hints (embedding + متن)  ← مصرف: db_connector/hints.retrieve_hints
```

## دیتابیس مبدأ
دیتابیس «MehvarGostar» (راهکاران نسل ۳، SQL Server 2022، ~۵GB، collation `Persian_100_CI_AI`) متعلق به «شرکت محور گستر نصر». ۳۴۹۴ جدول که فقط ~۳۹۳ جدول داده دارد؛ فقط **FIN3 (مالی)، HCM3 (منابع انسانی/حقوق)، FAM3 (دارایی ثابت)** + RPA3/GNR3 استفاده واقعی دارند. جزئیات در [../../docs/rahkaran/README.md](../../docs/rahkaran/README.md) و `schema/*.md`، glossaryها (`GLOSSARY_ACCOUNTS/DIMENSIONS/PAYROLL/ENUMS`).

## لایه‌ی `ai` (`sql/rahkaran/*.sql`)
فایل‌ها به ترتیب شماره اجرا می‌شوند (batch با خط `GO`): `00_schema, 10_calendar_lookup, 15_taxonomy, 20_reference, 30_ledger, 35_ledger_materialize, 40_finance_reports, 50_hr, 60_payroll, 61_payroll_reports, 70_assets, 80_meta`. سپس `descriptions.py` توضیح فارسی هر view/ستون را به‌صورت `MS_Description` می‌نویسد (و پوشش را چاپ می‌کند)، و کاربر خواننده ساخته می‌شود.
- ۸۴ view با نام‌های `snake_case` انگلیسی؛ **نام ستون یکسان = معنی یکسان در همه‌ی view ها** (`fiscal_year`, `jalali_ym`, `net_debit`, `contract_dl_code`).
- فهرست کامل view ها با توضیح: [../../sql/rahkaran/README.md](../../sql/rahkaran/README.md).
- طبقه‌بندی حسابدار (`15_taxonomy.sql`، view `ai.account_taxonomy` از فایل Excel حسابدار `docs/rahkaran/data/mehvargostar_code.xlsx` با `docs/rahkaran/tools/gen_taxonomy.py`): سرفصل سود و زیان ← `detail_category` ← معین؛ معین‌های آینه‌ای با تطبیق پسوند/شباهت عنوان `taxonomy_source='derived'` می‌گیرند؛ موارد مبهم در `TAXONOMY_REVIEW.md` برای حسابدار.
- کاربر `rahkaran_ai_reader` (ساخته‌شده در `apply.py` وقتی `RAHKARAN_AI_PASSWORD` ست باشد؛ `refresh.py` بدون آن fail می‌شود و هر دو سرویس `rahkaran-smb-sync` و `rahkaran-refresh` آن را از `RAHKARAN_DB_PASSWORD` می‌گیرند، چون هر restore کاربر را داخل DB جدید دوباره می‌سازد): `GRANT SELECT ON SCHEMA::ai`. view ها owner=`dbo` هستند و **ownership chaining** اجازه می‌دهد جدول‌های خام FIN3/HCM3 را بخوانند بدون دسترسی مستقیم. جدول خام برای reader بسته است.

### مادی‌سازی `ai.ledger_lines` (`35_ledger_materialize.sql`)
- query منبع در schema مخفی `ai_src.ledger_lines` (فایل `30_ledger.sql`؛ ستون جدید را **آنجا** اضافه کنید). در هر apply کپی فیزیکی `ai.ledger_lines_mat` (کلاستر `fiscal_year, voucher_date, line_id`، PAGE compression، ایندکس روی counterparty/حساب/قرارداد/دستگاه/voucher) ساخته می‌شود و `ai.ledger_lines` یک **view** روی همین جدول می‌ماند؛ بقیه‌ی view ها، descriptions، catalog و hint ها دست‌نخورده‌اند.
- دلیل: view های تجمیعی روی ledger (`counterparty_balances` ← `vendor_balances`…) روی SQL Server 30–100ث بودند و query timeout می‌خوردند (مثلاً «مانده بستانکار فلان شخص»). ساخت جدول ≈ ۲۴ث و ≈ ۰٫۹GB خام (فشرده کمتر).
- امن: DB فقط با بک‌آپ جدید عوض می‌شود و refresh همیشه دوباره می‌سازد. اگر تعداد ردیف یا جمع debit/credit کپی با منبع نخواند `THROW` می‌شود و refresh قبل از swap شکست می‌خورد (DB زنده دست‌نخورده). smoke test هم خالی نبودن `ai.ledger_lines` را چک می‌کند.
- reader به `ai_src` دسترسی ندارد؛ جدول `ai.ledger_lines_mat` در catalog نیست.

### مادی‌سازی `ai.payroll_monthly` (داخل `60_payroll.sql`)
- query منبع در `ai_src.payroll_monthly` (ستون جدید را **آنجا** اضافه کنید)؛ در هر apply کپی فیزیکی `ai.payroll_monthly_mat` (~۸۰K ردیف، ایندکس `issue_year_month`/`cost_center_dl_code`/`employee_id`) ساخته و `ai.payroll_monthly` یک view روی آن می‌شود. بقیه‌ی view های حقوق (`payroll_by_cost_center_month` …) دست‌نخورده‌اند.
- دلیل: منبع کل ~۳٫۴M ردیف `PayCalcItem` را با ۵۰+ SUM شرطی و دو OUTER APPLY می‌خواند؛ هر سؤال حقوقیِ بدون فیلتر ماه (مثلاً فیلتر روی نام پروژه) ≈ ۳۰ث CPU بود و query timeout (۳۰ث) می‌خورد → agent ۳ تلاش × چند مرحله ≈ ۹ دقیقه. بعد از مادی‌سازی ≈ ۰٫۱ث.
- مثل ledger: اگر تعداد ردیف/جمع `net_pay`/`total_benefits` کپی با منبع نخواند `THROW 50002` و refresh شکست می‌خورد.

### `apply.py`
`python sql/rahkaran/apply.py [prefix…]` (مثلاً `30 40`، یا `descr` فقط برای توضیحات). Env: `RAHKARAN_SA_PASSWORD` (الزامی)، `RAHKARAN_HOST/PORT/DB`، `RAHKARAN_AI_PASSWORD/USER`، `RAHKARAN_SKIP_TF4138=1`.
- idempotent؛ اگر DB `READ_ONLY` است موقتاً `READ_WRITE` می‌کند و برمی‌گرداند.
- `DBCC TRACEON (4138, -1)` (غیرفعال‌سازی row-goal) را سراسری روشن می‌کند؛ با restart SQL Server از بین می‌رود، به همین دلیل executor هم hint را در هر query می‌گذارد.
- **باید بعد از هر ریستور جدید دوباره اجرا شود** (view ها و `ai.calendar_data` با ریستور از بین می‌روند) — `refresh.py` این را خودکار انجام می‌دهد.

## restore (`sql/rahkaran/refresh.py`)
job idempotent است که توسط `rahkaran-smb-sync` بعد از انتقال فایل تازه اجرا می‌شود؛ برای عملیات دستی، سرویس `rahkaran-refresh` روی Compose profile به نام `manual` است.
1. `scan()` در `RAHKARAN_BACKUP_LOCAL_DIR` (`/backups`) به‌دنبال `*_FULL_YYYYMMDD_HHMMSS.bak` / `*_DIFF_…` (هر زیرپوشه). نبود FULL = «nothing to do».
2. `choose()`: جدیدترین FULL؛ و جدیدترین DIFF **متعلق به همان FULL** (مقایسه‌ی `DifferentialBaseLSN` DIFF با `CheckpointLSN` FULL با `RESTORE HEADERONLY`). فایل‌های `.trn` نادیده.
3. جدول نشانگر `master.dbo.rahkaran_restore_state` (id=1؛ signature شامل نام/اندازه و metadata بکاپ مثل `BackupSetGUID` و LSN/date). اگر signature برابر و DB ONLINE است و `--force` نیست → «already up to date».
4. `--dry-run` فقط گزارش می‌دهد.
5. بازیابی در دیتابیس جانبی `<DB>_new` با `MOVE` فایل‌های logical به `/var/opt/mssql/data/<DB>_<stamp>_<i>.mdf|ldf` (FULL با NORECOVERY سپس DIFF با RECOVERY).
6. `apply.py` روی `<DB>_new` (subprocess، env `RAHKARAN_DB=<DB>_new`) + smoke test: `COUNT(*) FROM ai.view_catalog` و `TOP 1 FROM ai.data_freshness`.
7. هر شکست قبل از swap → `<DB>_new` حذف و **DB زنده دست‌نخورده**.
8. swap (تنها لحظه‌ی قطعی چند ثانیه‌ای): DB فعلی (اگر READ_ONLY → ابتدا READ_WRITE) SINGLE_USER و rename به `<DB>_old`؛ `<DB>_new` → `<DB>`; MULTI_USER؛ در صورت `RAHKARAN_SET_READ_ONLY=1` (پیش‌فرض) READ_ONLY؛ حذف `_old`. شکست swap → rollback به نام قبلی.
9. به‌روزرسانی signature؛ پیام `done - the new data is live`.
نیاز: فضای دیسک برای دو نسخه هم‌زمان؛ FULL و DIFF از یک زنجیره‌ی backup. روی SQL Server Express محدودیت ۱۰GB هر DB (DB فعلی ~۵GB). آزمایش‌شده با FULL 2026-10-02 + DIFF 2026-10-05 (~۱۰ثانیه روی SSD).
در compose: سرویس `rahkaran-smb-sync` با تصویر backend اجرا می‌شود و به Postgres (تاریخچه)، SQL Server و SMB متصل است. پوشه‌ی `${RAHKARAN_BACKUP_DIR:-./data/rahkaran-backups}` برای sync read/write و برای `mssql`/refresh فقط‌خواندنی mount است. پارامترها و مجوز uid 10001: [flows/rahkaran-backup-sync.md](rahkaran-backup-sync.md).

## ریز هزینه‌ی ماشین‌آلات و سطح ۶ (از اکتبر ۲۰۲۶ اضافه شد)
زنجیره‌ی تفصیلی هزینه (زبان حسابدار): معین (`111780` تعمیر ماشین سنگین، `111781` وسایط سبک، `111755` سوخت) ← سطح ۴ پروژه (`contract_*`) ← سطح ۵ دستگاه (`equipment_*`) ← سطح ۶ نوع مصرف (`expense_item_name`: قطعات، فیلتر، لاستیک، هزینه تعمیر، باطری، سوخت). افزوده‌ها:
- `ai.ledger_lines`: `expense_item_dl_code/_name` (تفصیلی نوع 27 در سطح ۶ روی ردیف‌های هزینه) و `is_wip_transfer` (اسناد پایان سال انتقال 1117→5111).
- `ai.cost_lines`: همان‌ها + `contract_name_norm`، `equipment_name_norm` (خط تیره→فاصله، فاصله‌ی تکراری حذف) و `equipment_plate` (پلاک استخراج‌شده با `PATINDEX`؛ ۱۷۹ از ۳۴۲ دستگاه پلاک دارند، بقیه ماشین‌آلات سنگین بدون پلاک‌اند).
- **view جدید `ai.equipment_project_cost_year`**: سال × قرارداد × دستگاه × معین × طبقه × سطح ۶، بدون اسناد انتقال → برای همه‌ی سال‌ها درست. `ai.equipment_cost_year` روی آن بازنویسی شد (دیگر برای ≤1403 صفر نیست).
- `ai.petty_cash_balances`: `holder_name_norm`، `balance_side`. `ai.counterparty_balances`: `is_party_account` (0 = ردیف هزینه‌ی 1117).
- بررسی صحت بعد از هر ریستور: جمع `equipment_project_cost_year` (طبقه‌ی `project_cost_wip`/`project_cost_recognized`) = `contract_financials_year.contract_cost` برای هر سال.

## ساخت hint ها (`sql/rahkaran/hints/`)
- `notes.py`: دانش دست‌نویس — `CORE_PROMPT` (قواعد همیشه‌فعال)، `VIEW_HINTS[view]={keywords,use,filters,pitfalls}`، `DOMAIN_NOTES=[(id,title,text,keywords)]`.
- `../examples/questions.py`: `Q=[(group, سؤال فارسی, SQL)]` — ۶۷+ سؤال نمونه (few-shot و مجموعه‌ی ارزیابی).
- `build_hints.py` (با `RAHKARAN_AI_PASSWORD`، خواندن از `ai.view_catalog/column_catalog/glossary/account_taxonomy`): تولید `out/hints.jsonl` (هر خط `{id,kind,title,text,views,keywords}`)، `core_prompt.md`، `hints_stats.json`. انواع: `view` (هر view تا ۲۸ ستون در هر chunk + توضیح + نمونه پرسش‌ها)، `example`، `glossary`، `note`، `taxonomy` (یک chunk برای هر دسته‌ی تحلیلی + chunk فهرست `taxonomy:000`).
- `eval_retrieval.py [k]` / `eval_set.py`: ارزیابی واژگانی (BM25) بازیابی؛ ~۹۶٪ روی نمونه‌ها در k=6 (leave-one-out)، ۵۰ سؤال بازنویسی‌شده ۱۰۰٪ ولی خوش‌بینانه (کلیدواژه‌ها بعد از دیدن خطا تنظیم شده‌اند). بعد از جمع‌آوری سؤال‌های واقعی باید جایگزین شود.
- `examples/run.py`: همه‌ی نمونه‌ها را با reader اجرا، زمان/خطا چاپ می‌کند و در صورت `RAHKARAN_QUESTIONS_OUT` فایل `docs/rahkaran/QUESTIONS.md` را بازتولید می‌کند.

### ingest در Postgres (`hints.ingest_hints`, CLI: `python -m app.features.db_connector.ingest`)
- upsert بر اساس `hint_key`؛ `content_hash = sha256(model+title+text)`؛ بدون تغییر و با embedding موجود = `unchanged`.
- تغییرکرده/جدید در دسته‌های ۳۲تایی embed می‌شود؛ اگر embedding API در دسترس نباشد chunk **بدون بردار** ذخیره می‌شود (بازیابی واژگانی کار می‌کند) و `stored_without_embedding` شمرده می‌شود.
- hintهایی که دیگر در corpus نیستند حذف می‌شوند؛ cache حافظه‌ی process با `invalidate_cache()` ابطال می‌شود (⚠️ **فقط در همان process**؛ بقیه‌ی instance ها تا ۳۰۰ث قدیمی می‌مانند).
- `POST /accounting-db/hints/ingest` (admin) همین کار را داخل یک درخواست HTTP انجام می‌دهد (ممکن است timeout شود؛ CLI ترجیح دارد).
- `out/` الان داخل git است (با `git add -f`؛ الگوی `out/` در `.gitignore` هنوز هست، پس بعد از هر `build_hints.py` فایل‌ها را دوباره با `git add -f` ثبت کنید) و روی سرور با `git pull` می‌آید؛ بعد از هر تغییر `ingest` دوباره زده شود.

## چرخه‌ی کامل پس از تغییر دانش
| تغییر | دستورها |
|---|---|
| backup جدید شرکت | poller SMB آن را در بازه‌ی env دریافت و refresh می‌کند؛ دستی: فایل‌ها را در `data/rahkaran-backups/` بریزید → `dc run --rm rahkaran-refresh` |
| view/ستون جدید یا ویرایش `*.sql` | `apply.py [prefix…] descr` → `build_hints.py` → ingest |
| ویرایش `notes.py`/`questions.py`/`descriptions.py` | `build_hints.py` → ingest |
| ویرایش فایل Excel حسابدار | `gen_taxonomy.py` → `apply.py 15 20 30 40 descr` → `build_hints.py` → ingest |

## سود و زیان (شرکت و پروژه‌ها): تعریف مالی واحد
منبع واحد: `sql/rahkaran/41_finance_pnl.sql` (`ai.finance_pnl_month` سال×ماه مالی×پروژه ← `ai.company_pnl_year` و `ai.project_pnl_year`). تعریف (کد ۴ رقمی GL؛ اسناد معتبر و عادی): درآمد عملیاتی `4110`؛ هزینه‌ی عملیاتی `1117 + 5111 + 5112 + 6113 + 6112`؛ سود ناخالص = درآمد − هزینه؛ سود عملیاتی = ناخالص − `6213` + `4113` − `5110` (سایر هزینه‌ی عملیاتی)؛ سود قبل از مالیات = عملیاتی − `6211` + `4114`. **هر حساب دیگر سود و زیان عمداً بیرون از فرمول است** (ستون‌های `excluded_*`). `5111` همان هزینه‌ی `1117` بعد از سند انتقال پایان سال است (بعدش خالص `1117` صفر می‌شود)؛ پس سال بسته فقط با `5111` درست جمع می‌خورد و در سال باز `5111` خالی است (دوبار شمرده نمی‌شود). ردیف `is_unallocated = 1` (بدون تفصیلی قرارداد؛ مثلاً `5112` تسهیم‌نشده‌ی سال جاری) در جمع شرکت هست و باید جدا توضیح داده شود.
- داشبوردهای بودجه/پروژه همین تعریف را با ثابت‌های `_OPERATING_COST_CODES` و … در `budget_dashboard/service.py` محاسبه می‌کنند (SQL خودشان، ماهانه و با ورودی‌های دستی). **دو نسخه‌ی تعریف** با تست `tests/features/db_connector/test_finance_pnl_definition.py` (بدون DB) و اسکریپت زنده‌ی `python sql/rahkaran/examples/check_pnl_consistency.py` (همه‌ی سال‌ها؛ باید همه OK باشند) هم‌خوان نگه داشته می‌شوند. هر تغییر در فرمول = هر دو جا + اجرای این دو.
- چت: قاعده‌های 18 و 19 `CORE_PROMPT`، note `project_pnl`، hint سه view بالا؛ `ai.income_summary_year.profit_estimate` برآورد عمومی دیگری است (همه‌ی کلاس‌ها را کم می‌کند) و به‌عنوان سود شرکت گزارش نمی‌شود. «عملکرد در برابر بودجه» و ورودی‌های دستی ماهانه با ابزار `budget_performance` (همان `build_dashboard`) جواب داده می‌شود، نه SQL.
- **روی سرور خودکار است:** سرویس یک‌بارمصرف `rahkaran-layer-sync` (`sql/rahkaran/ensure_layer.py --soft-fail`) در هر `docker compose up` هش فایل‌های افزایشی (`INCREMENT_PREFIXES`، فعلاً `41_*.sql` + `61_*.sql` + `descriptions.py`) را با marker `master.dbo.orbit_layer_state` مقایسه می‌کند و فقط اگر فرق داشت `apply.py 41 61 descr` را روی دیتابیس زنده اجرا می‌کند (چند ثانیه READ_WRITE و برگشت به READ_ONLY)؛ backend صبر می‌کند این job **تمام شود** (نه لزوماً موفق) و بعد بالا می‌آید و خودش hint ها را ingest می‌کند (`_auto_sync_schema_hints`)، پس hint ها هرگز قبل از view هایشان نمی‌رسند. شکست فقط لاگ می‌شود (`docker compose logs rahkaran-layer-sync`). فایل جدید افزایشی = پیشوندش را به `INCREMENT_PREFIXES` اضافه کنید (فقط فایل‌های `CREATE OR ALTER VIEW`؛ تست قفل است). نمای تازه‌ای که در فایل‌های دیگر باشد تا بک‌آپ بعدی روی سرور ساخته نمی‌شود، در حالی که hint آن همان موقع deploy می‌رسد. فقط `build_hints.py` را قبل از commit خودتان اجرا کنید (`out/` داخل git است).
- `ai.contract_financials(_year)` فقط برای کارفرما/مطالبات/حسن انجام کار است (هزینه‌ی آن 1117+5111 است و 5112/6112/6113 را ندارد).

## حساسیت داده
`ai.parties`, `ai.employees`, `ai.employee_bank_accounts` شامل کد ملی/شبا/موبایل/حقوق‌اند و هیچ ماسکی روی خروجی اعمال نمی‌شود؛ نتیجه‌ی query (ردیف‌ها) به LLM provider خارجی فرستاده می‌شود. ← [../known-issues.md](../known-issues.md).
