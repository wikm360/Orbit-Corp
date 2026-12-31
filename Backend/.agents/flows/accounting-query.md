# جریان: پرسش مالی از دیتابیس راهکاران (Text-to-SQL)

پیچیده‌ترین قابلیت پروژه. فایل‌ها: `features/db_connector/*` و `features/agent/tools/accounting_tools.py`؛ دادهٔ دانش: `sql/rahkaran/**`. دانش دامنه: [../../docs/rahkaran/README.md](../../docs/rahkaran/README.md).

## تصویر کلی
```
کاربر: «هزینه‌ی حقوق قرارداد X در ۱۴۰۴ چقدر بود؟»
   │ agent ابزار ask_accounting_db(question) را صدا می‌زند (برای یک پرسش می‌تواند چند بار باشد: کاوش ← پالایش)
   ▼
run_accounting_query(db, question, user_id, conversation_id)
  1) retrieve_hints   : BM25 + بردار (RRF) روی schema_hints → بلوک‌های دانش
  2) حلقه‌ی ≤ N بار (RAHKARAN_SQL_MAX_ATTEMPTS=3):
       generate  → LLM مدل SQL (core_prompt + hints + پرسش + تلاش‌های قبلی با خطا)
       extract_sql (یا NO_SQL → CannotAnswer)
       validate_sql → sqlglot AST (فقط یک SELECT روی ai.*)
       execute_query → SQL Server با کاربر فقط‌خواندنی، سقف ردیف/زمان
       اگر 0 ردیف و فیلتر متنی داشت → یک بار با «مقادیر واقعی ستون» دوباره
  3) compute_totals   : شمارش کل و جمع ستون‌های مبلغ اگر نتیجه ناقص دیده می‌شود
  4) DbQueryLog       : ثبت پرسش/SQL/وضعیت/زمان
  5) format + artifact: متن برای مدل (Markdown) + artifact نسخهٔ ۲ برای UI (result_id، role=final|source)
   ▼
مسیر عادی: آخرین نتیجهٔ غیرخالی نوبت خودکار final می‌شود (`engine.finalize_sql_roles`؛ در turn متوقف/ناموفق هم اجرا می‌شود).
فقط اگر جدول پاسخ آخرین نتیجه نیست، مدل با present_accounting_result(result_id=query_id, title?, note?)
آن را علامت می‌زند (هر فراخوانی آن یک فراخوانی کامل مدل هزینه دارد). بدون آن، کارت عنوان را از `question` می‌گیرد و خط note ندارد.
UI: کارت final باز و برجسته با عنوان/تعریف؛ بقیهٔ کوئری‌ها آکاردئون بستهٔ «کوئری‌های پشتیبان».
artifactهای بدون role (پیام‌های قدیمی نسخهٔ ۱) مثل قبل باز رندر می‌شوند.
```

## ابزارهای agent
`AskAccountingDbTool` (`agent/tools/accounting_tools.py`): پارامتر `question` (فارسی، خودبسنده).
`InspectAccountingResultTool`: `result_id` (= query_id یک نتیجهٔ موفق همین کاربر) + `action` = profile (پروفایل همهٔ ستون‌ها روی کل ردیف‌های ذخیره‌شده: تهی/متمایز/min-max/جمع + سر و ته نمونه) یا rows (صفحه با offset/limit و فیلتر contains تک‌ستونی) یا values (شمارش مقادیر یک ستون). منطق در `db_connector/inspector.py`؛ همه‌چیز پایتونی و قطعی روی `db_query_results` است — دسترسی: صاحب log یا admin. `include_sql_in_text=False` ← متن مدل SQL ندارد و با `MODEL_NOTE` شروع می‌شود (راهنمای نقل اعداد/عدم ساختن عدد + راهنمای present_accounting_result و compute_accounting_result). خروجی: `ToolExecutionResult(text, artifacts=[artifact])`.
`PresentAccountingResultTool`: پارامترهای `result_id` (همان query_id)، `title?` و `note?`. خروجی‌اش یک artifact کنترلی `sql_result_role` است که **هرگز به کلاینت نمی‌رسد**؛ `engine._apply_result_marker` نقش artifact هدف را `final` می‌کند (قبلی demote می‌شود)، title/note را می‌گذارد و artifact به‌روز را دوباره استریم می‌کند (`useChat` با query_id جایگزین می‌کند). `engine.finalize_sql_roles` در پایان نوبت نقش پیش‌فرض را اعمال می‌کند. صحت result_id در خود ابزار (فرمت UUID) چک می‌شود؛ عدم تطابق با artifactهای نوبت فقط بی‌اثر است نه خطا.
`ComputeAccountingResultTool` (فاز ۴): محاسبهٔ قطعی روی نتیجهٔ ذخیره‌شده — پایین «نتیجه‌های ذخیره‌شده» توضیح داده شد.
`BudgetPerformanceTool` (`budget_dashboard/chat_tool.py`): `fiscal_year?, from_month?, to_month?` — خروجی همان `build_dashboard` داشبورد بودجه (زنجیره‌ی سود، بودجه‌ی تعدیل‌شده، نسبت‌ها، مانده‌ها، ورودی‌های دستی، حساب‌های خارج از فرمول) به‌صورت متن؛ بدون SQL مدل. برای سؤال‌های «بودجه/تحقق/انحراف» (راهکاران بودجه ندارد).
هر پنج ابزار فقط وقتی `RAHKARAN_DB_ENABLED=true` فعال می‌شوند و **دسترسی‌شان با `can_use_accounting` کنترل می‌شود** (super_admin همیشه؛ دیگران با واگذاری) و در چت گروهی (`PROJECT_GROUP`) در دسترس نیستند - [../03-access-control.md](../03-access-control.md). گردش `ask → inspect → compute → present → پاسخ` قدم بیشتری از ۸ می‌خورد؛ `MAX_STEPS` نوبت agent از فاز ۴ روی **۱۰** است.

## موجودیت‌های پارس‌شده (فاز ۱۴۰۵/۰۸)
شرح‌های متنی سند منبعِ ساختاریافتهٔ بیمه‌نامه و چک است (فیلدهای FollowUp در این دیتابیس همیشه خالی‌اند). parser قطعی پایتونی در `sql/rahkaran/entities.py` در هر refresh (هوک در `apply.py` قبل از descriptions) جدول‌های مادی را می‌سازد؛ تعریف‌ها با فرم بازخورد حسابدار (1405/08/21) تأیید شده‌اند و در hint به‌صورت `DOMAIN_NOTES: confirmed_definitions` هم هست:
- `ai.insurance_policies` (+ `ai.insurance_policy_lines`): یک ردیف به‌ازای شماره بیمه‌نامه؛ `effective_coverage_end_j` = آخرین «تا تاریخ» بین الحاقیه‌ها؛ `is_expired` = پایان پوشش ≤ آخرین سند معتبر (سؤال کلیدی ۱: بله). سال دو رقمی قدیمی (93/05/13) هم پارس می‌شود.
- `ai.checks`: چک‌های اسناد دریافتنی (111303) و پرداختنی (211004/211259)؛ `due_date` = تاریخ صریح «سررسید» و در نبودش تاریخ چک ذکرشده (`due_date_source`)؛ `is_overdue` نسبت به **امروزِ اجرای پرسش** در view (سؤال کلیدی ۲: «از الان تا گذشته»، نه پایان سال مالی).
- `ai.aged_party_balances` (`36_aged_party_balances.sql`، view خالص): ماندهٔ اول دورهٔ هر (طرف‌حساب × معین) ≠ 0 = حساب سنواتی باز (سؤال کلیدی ۳: بله). ⚠️ در این دیتابیس سال‌های بسته دقیقاً صفر می‌شوند و مانده با **سند افتتاحیهٔ سال جاری** جلو می‌آید - پس prior_years_balance = `is_opening = 1` سال جاری است، نه جمع سال‌های قبل.
- `ai.party_duplicates`: تفصیلی‌های احتمالاً تکراری اشخاص/شرکت‌ها (dl_type 1/2). کلید = توکن‌های مرتب نرمال‌شده («شفیعی محمد» = «محمد شفیعی» → token_swap) + جفت‌های فازی pairwise (فاصله ویرایش ≤ 2، **بدون closure زنجیره‌ای** تا اشخاص متفاوتِ هم‌نام‌خانواده ادغام نشوند). فقط گزارش؛ هیچ ادغامی انجام نمی‌شود.
- اسناد موقت (State=1) در همهٔ این‌ها شمرده می‌شوند (سؤال کلیدی ۴: بله) - همان `is_valid_for_reports`.
پس از هر restore، refresh کل این‌ها را بازتولید می‌کند؛ روی دیتابیس زنده به‌صورت دستی: `RAHKARAN_SA_PASSWORD=… python sql/rahkaran/entities.py` (خودش READ_ONLY را موقتاً برمی‌دارد) و بعد `python sql/rahkaran/apply.py descr` اگر توضیح ستون‌های جدید اضافه شده باشد.

## گزارش‌های پروژه و فرض‌های موقت دور اول (فاز ۴)
حسابدار به فرم بازخورد جواب نداده؛ پاسخ‌های پیشنهادیِ فرم دور اول به‌عنوان **فرض موقت** مستند و در hint آمده‌اند (note `assumption_round1` — «تا تأیید حسابدار»؛ اگر جواب داد، همین‌ها قفل/اصلاح می‌شوند):
- **هزینهٔ پروژه** = جمع 1117 (کار در جریان، طی سال) + 5111 (بعد از انتقال پایان سال) — همان `pnl_class IN ('project_cost_wip','project_cost_recognized')`.
- **نقدینگی پروژه** ≈ گردش حساب‌های بانکی با تفصیلی قرارداد → view جدید `ai.project_liquidity` (`38_project_liquidity.sql`): یک ردیف به‌ازای سال مالی × ماه شمسی × قرارداد با `money_in`/`money_out`/`net_flow` (قرارداد بانکی = تفصیلی سطح ۴ روی ردیف‌های بانک)؛ ردیف‌های بدون تفصیلی قرارداد `contract_name = N'نامشخص'` — جمع کل واقعی بانک **شامل** نامشخص‌هاست. از `ledger_lines` با `account_role='bank'` و همان حذف اسناد افتتاحیه/اختتامیه‌ی `bank_movements` ساخته شده و جمع سالانه‌اش با آن برابر است.
- **غیرعملیاتی** = گروه حساب 62 + فروش دارایی.
- **حقوق پروژه** دو مبنا: سند حسابداری با تفصیلی قرارداد vs ماژول حقوق بر اساس مرکز هزینه (`payroll_by_cost_center_month`)؛ در پاسخ مبنا ذکر شود.

## نتیجه‌های ذخیره‌شده و placeholder ها (فاز ۳)
- پس از هر کوئری موفق، ردیف‌های واکشی‌شده (سقف `RAHKARAN_DB_MAX_ROWS`) در جدول `db_query_results` (migration 0037) با TTL `RAHKARAN_RESULT_TTL_HOURS` (پیش‌فرض ۲۴ ساعت) ذخیره می‌شود؛ منقضی‌ها هنگام insert حذف می‌شوند. مصرف‌ها: `inspect_accounting_result`، `compute_accounting_result`، `GET /queries/{id}/rows` (صفحه‌بندی فرانت بدون اجرای مجدد SQL). `column_sums` (جمع دقیق ستون‌های مبلغ روی همهٔ ردیف‌ها) داخل artifact (ستون column_sums) آمده است.
- **placeholder اعداد**: مدل نباید تعداد/جمع را تایپ کند؛ `{{rN.row_count}}` و `{{rN.sum.ستون}}` می‌نویسد (r1/r2/… = alias نوبت که engine به artifact می‌دهد) و `PlaceholderFilter` در engine آن را در حین استریم جایگزین می‌کند (تoken ناقص hold می‌شود تا با chunk بعدی کامل شود؛ id/ستون ناشناس literal می‌ماند). `full_response` از متنِ فیلترشده ساخته می‌شود، پس در پیام ذخیره‌شده هم عدد درست است.
- **number guard (نرم)**: پس از پایان پاسخ `_scan_unverified_numbers` عددهای ≥۴ رقمِ غایب در خروجی ابزارها را پیدا می‌کند (تبدیل‌های تومان/میلیون/میلیارد و سال‌ها مستثنا)؛ در `AgentTurnResult.unverified_numbers` برمی‌گردد، در done SSE هم می‌آید، فرانت هشدار کهربایی زنده نشان می‌دهد و engine آن را لاگ می‌کند. از فاز ۴ همین فهرست روی پیام assistant هم **persist** می‌شود (`messages.unverified_numbers`، migration 0045) و در `MessageRead` برمی‌گردد تا هشدار بعد از reload هم بماند؛ برای خوانندهٔ بدون دسترسی مالی مثل خود متن پنهان می‌شود (`financial.messages_for_reader`). مسدودکننده نیست (بازنویسی توسط مدل = فاز بعد).

## محاسبهٔ قطعی روی نتیجه‌ها: `compute_accounting_result` (فاز ۴)
`db_connector/computer.py` + `ComputeAccountingResultTool`. به‌جای تولید کوئری جدید (هزینهٔ LLM + رفت‌وبرگشت SQL Server)، مدل می‌تواند روی ردیف‌های ذخیره‌شدهٔ یک نتیجه (`result_id`) محاسبهٔ قطعی بخواهد: `filter` (عبارت بولی)، `derive` (ستون ردیف‌سطح `نام = عبارت`)، `group_by` + `aggregates` (`sum/avg/min/max/count`، ترکیب با + - * / و `nullif` برای نسبت/تفاضل؛ بدون group_by = جمع کل؛ فقط group_by = ردیف‌های متمایز) و `join`/`diff` بین دو نتیجه (`second_result_id` + `on`). همه‌چیز pure-Python و قطعی است؛ مبالغ با `Decimal` جمع می‌شوند (ریال هرگز float نمی‌شود) و خروجی int/float مطابق executor برمی‌گردد.
- عبارت‌های ورودی با **همان sqlglot** (dialect tsql) parse و با whitelist گره‌ها اعتبارسنجی می‌شوند (`_check_expr`)؛ خطاها `ComputeError` با پیام قابل‌اقدام برای مدل است و ابزار آن را به‌عنوان متن برمی‌گرداند (نه exception).
- خروجی = یک **نتیجهٔ جدید**: `DbQueryLog` خودش (question = `compute_accounting_result: <spec>`، `sql_text` خالی — چیزی روی SQL Server اجرا نشده) + ردیف‌ها در `db_query_results` با همان TTL (`service.store_derived_result`)؛ پس `inspect`/صفحه‌بندی/present روی آن هم کار می‌کند. artifact نسخهٔ ۲ با `derived_from` (lineage) و `sql` = متن spec؛ سقف ردیف‌ها `RAHKARAN_DB_MAX_ROWS`.
- دسترسی مثل بقیهٔ ابزارهای مالی: `can_use_accounting`، هرگز در چت گروهی؛ صاحب log یا admin برای نتیجهٔ منبع (`inspector.load_inspectable_result`).
- تست: `tests/features/db_connector/test_compute_tool.py`.

## ۱. بازیابی hint (`hints.py`)
**ورودی دانش** = `sql/rahkaran/hints/out/{hints.jsonl, core_prompt.md}` (در git هست — با `git add -f` ثبت شده چون `.gitignore` الگوی `out/` دارد؛ بازتولید: [accounting-data-refresh.md](accounting-data-refresh.md)). `ingest_hints` آن را در `schema_hints` می‌ریزد.

`retrieve_hints(db, question, top_k=RAHKARAN_HINTS_TOP_K=8)`:
1. `_load_hints`: همه‌ی hintها (فقط ستون‌های متنی) + ساخت `Bm25Index`؛ **cache در حافظه‌ی process با TTL ۳۰۰ث**. اگر جدول خالی است از فایل jsonl می‌خواند (فقط واژگانی؛ warning).
2. رتبه‌ی واژگانی (`lexical.Bm25Index`): ۳۰ مورد برتر.
3. رتبه‌ی برداری: embedding پرسش (cache ۲۵۶ ورودی/۱ ساعت) و `cosine_distance` روی `schema_hints.embedding IS NOT NULL`، ۳۰ مورد. اگر embedding شکست خورد → فقط واژگانی (warning).
4. ادغام با **RRF** (`1/(60+rank+1)`).
5. انتخاب با سقف per-kind: `view:4, example:2, note:2, glossary:2, taxonomy:2` و کل ≤ top_k.
6. برای هر view انتخاب‌شده، سایر بخش‌های ستون‌های همان view (`view:<name>:<n>`) هم اضافه می‌شود.
7. سقف طول prompt ≈ ۲۲٬۰۰۰ نویسه (`_MAX_PROMPT_CHARS`).
خروجی: `RetrievedHints(keys, blocks)`.

`lexical.py`: BM25 خودکفا با توکن‌های کلمه + 4-gram نویسه (تحمل غلط املایی، نیم‌فاصله، «ي/ك» عربی، ارقام فارسی/عربی)؛ stopword فارسی؛ `boosts` (عنوان+کلمات کلیدی ×۲).

## ۲. تولید SQL (`generator.py`)
- `build_messages`: system = `core_prompt.md` + قواعد فرمت خروجی + «دانش بازیابی‌شده»؛ user = `پرسش: …`؛ برای هر تلاش قبلی جفت (assistant: ```sql…```، user: «این SQL خطا داد: … SQL اصلاح‌شده را بنویس»). اگر تلاش قبلی `raw` داشته باشد (مثلاً NO_SQL) همان پخش می‌شود.
- مدل: `get_sql_llm_provider()` (`LLM_SQL_MODEL` یا `LLM_MODEL`).
- `extract_sql`: اگر خروجی با `NO_SQL:` شروع شود → `CannotAnswer(reason)`؛ وگرنه بلوک ```sql (یا کل متن).
- قاعده‌ی خروجی: فقط یک `SELECT` T-SQL داخل بلوک sql.

## ۳. اعتبارسنج استاتیک (`sql_validator.py`) — لایه‌ی دفاعی اصلی
ترتیب بررسی (`validate_sql`):
1. خالی نبودن؛ طول ≤ ۸۰۰۰ نویسه.
2. حذف کامنت‌ها بدون آسیب به literal/identifier (`strip_comments`) و حذف `;` انتهایی.
3. literalها خالی می‌شوند (تا متن فارسی داخل LIKE باعث رد نشود)؛ `;` میانی → رد.
4. کلمات ممنوع (regex): `openrowset, opendatasource, openquery, openxml, xp_*, sp_*, fn_*, dbcc, waitfor, bulk, shutdown, exec, execute, declare, kill, backup, restore, reconfigure, grant, revoke, deny, option, tablesample`. (`option` ممنوع است چون hint را خود executor اضافه می‌کند.)
5. پیشوند سیستمی `sys. information_schema. master. msdb. tempdb. model.` ممنوع.
6. parse با `sqlglot` (dialect `tsql`)؛ باید دقیقاً **یک** statement از نوع `exp.Query` (SELECT/UNION/CTE) باشد؛ گره‌های `Insert/Update/Delete/Drop/Create/Alter/Merge/Truncate/Command/Use/Set/Into/Transaction/Commit/Rollback/Grant` ممنوع.
7. هر `Table` باید schema `ai` داشته باشد (یا نام یک CTE باشد)؛ cross-database و table-valued function ممنوع؛ حداقل یک view `ai.*`.
خطاها پیام انگلیسی قابل‌اقدام برای مدل هستند (`SqlValidationError`) و به‌عنوان بازخورد تعمیر برمی‌گردند.
شکاف‌های شناخته‌شده: `SELECT @@version/SUSER_NAME()/DB_NAME()` و سقف `CROSS JOIN` مسدود نیست (← known-issues).

## ۴. اجرا (`executor.py`)
- اتصال `pymssql` با کاربر `RAHKARAN_DB_USER` (فقط `SELECT` روی schema `ai`)، `login_timeout=15`, `timeout=RAHKARAN_DB_QUERY_TIMEOUT_SECONDS`(۶۰), `autocommit`.
- در thread (`asyncio.to_thread`) چون pymssql sync است. هر query اتصال جدید باز و می‌بندد (بدون pool).
- `SET ROWCOUNT (max_rows+1)` سپس `<sql>\nOPTION (USE HINT('DISABLE_OPTIMIZER_ROWGOAL'))` (جلوگیری از planهای فاجعه‌بار nested-loop برای `TOP n … ORDER BY`؛ trace flag 4138 هم در `apply.py` سراسری فعال می‌شود ولی با restart سرور از بین می‌رود). `max_rows` = `RAHKARAN_DB_MAX_ROWS`=۵۰۰؛ ردیف اضافه برای تشخیص `truncated`.
- مقادیر JSON-safe: Decimal→int/float، تاریخ→ISO، bytes→`<N bytes>`، UUID→str.
- خطاها → `DbExecutionError(message, timeout)` (پیام خطای خوانا از pymssql، تفکیک صریح خطای تایم‌اوت ۲0047 همراه با راهنمای بهینه‌سازی برای مدل در تلاش‌های مجدد، و پیام فارسی کاربرپسند در صورت شکست نهایی).
- `data_freshness()`: `SELECT item,value FROM ai.data_freshness` با cache ۶۰۰ث؛ هرگز استثنا نمی‌دهد.
هیچ semaphore/محدودیت هم‌زمانی روی اجرای SQL نیست.

## ۵. حلقه‌ی تعمیر (`service.run_accounting_query`)
- `CannotAnswer` در تلاش اول (اگر `max_attempts>1`): به‌جای تسلیم، یک `Attempt(raw="NO_SQL: …", error=_REFUSAL_CHALLENGE)` اضافه می‌شود تا مدل با پیش‌فرض‌های معقول (آخرین ماه/سال، همه‌ی ردیف‌ها) SQL بنویسد. اگر باز `NO_SQL` داد → log با **status=OK** و `error_message="unanswerable: …"` و متنی که به مدل می‌گوید صادقانه اعلام کند «کوئری ساخته نشد» (نه «داده نیست»).
- خطای تولید (استثنا) ← تلاش بعد؛ `SqlValidationError` ← `status=REJECTED` و تلاش بعد؛ `DbExecutionError` ← `status=ERROR` و تلاش بعد.
- **صفر ردیف**: اگر هنوز تلاش باقی است و فیلتر متنی (`=`, `LIKE`, `IN` با literal رشته‌ای روی ستون view های `ai.`) وجود دارد، `empty_result_feedback` تا ۳ ستون فیلتر را با `SELECT DISTINCT TOP 40` کاوش می‌کند و مقادیر واقعی را به مدل می‌دهد («احتمالاً مقدار فیلتر نیست، نه اینکه داده نباشد»). یک بار؛ اگر تلاش بعد هم نتیجه نداد همان اولین نتیجه‌ی خالی گزارش می‌شود (OK با ۰ ردیف).
- پایان بدون نتیجه: متن خطای عمومی فارسی با `علت` (⚠️ علت خام خطای SQL Server/مدل است) و شناسه‌ی پیگیری.

## ۶. جمع‌ها (`summary.py`)
مدل و UI فقط بخشی از ردیف‌ها را می‌بینند (`RAHKARAN_DB_ROWS_TO_MODEL`=۶۰ برای مدل؛ `RAHKARAN_ARTIFACT_MAX_ROWS`=۱۰۰ برای UI)، پس برای جلوگیری از ساخت عدد توسط مدل:
- اگر نتیجه کامل واکشی شده (`truncated=False`) و >۶۰ ردیف: `total_rows` و جمع ستون‌های مبلغ در پایتون محاسبه می‌شود.
- اگر `truncated`: `build_totals_sql` عبارت را (با حذف ORDER BY و حفظ CTE) داخل `SELECT COUNT(*), SUM(CAST(col AS DECIMAL(38,2))) FROM (…) q` می‌پیچد؛ برای UNION یا `TOP` ممکن نیست (`total_rows=None` یعنی «بیش از N»).
- ستون‌های مبلغ از `artifacts.column_kind` (حداکثر ۶ ستون).

## ۷. قالب‌بندی (`formatter.py`) و artifact (`artifacts.py`)
- `format_query_result` متن Markdown برای مدل: جدول (تا ۶۰ ردیف) با `format_cell`؛ هشدار `⚠️ مهم` با تعداد کل و جمع ستون‌ها وقتی ناقص است؛ فراداده‌ی اجرا (زمان، تعداد ردیف، `query_id`)؛ «وضعیت تازگی داده» از `data_freshness`. مبالغ ستون‌های «پولی» (`is_money_column` با الگوهای نام) به `ریال (… تومان / میلیون تومان / میلیارد تومان)` فرمت می‌شوند.
- `build_sql_result_artifact` → dict برای UI و ذخیره در `messages.artifacts`:
  ```json
  {"type":"sql_result","version":1,"query_id":"…","question":"…","sql":"…",
   "columns":[{"name":"…","kind":"money|ratio|number|date|text"}],
   "rows":[[…]],"row_count":N,"rows_fetched":M,"rows_shown":K,"total_exact":bool,
   "truncated":bool,"duration_ms":int,"executed_at":"ISO","data_as_of":{…},"currency":"IRR"}
  ```
  `column_kind` ترکیبی از: فهرست صریح `MONEY_COLUMNS` (تولید از `descriptions.py` ستون‌هایی که توضیحشان «(ریال)» دارد)، regexهای فارسی/انگلیسی (نسبت/درصد/تعداد/تاریخ/شناسه/سال‌ماه)، و توکن‌های مبلغ. ⚠️ دو منطق مبلغ‌شناسی موازی وجود دارد: `formatter.is_money_column` (برای متن مدل) و `artifacts.column_kind` (برای UI)؛ ممکن است اختلاف داشته باشند.
- `money_columns.py` را وقتی ستون ریالی جدیدی به view ها اضافه می‌شود بازتولید/ویرایش کنید.

## ۸. لاگ و بازخورد
هر اجرا یک `DbQueryLog` می‌سازد. endpointهای `/accounting-db/*` در [../reference/api-endpoints.md](../reference/api-endpoints.md).
- `POST /queries/{id}/feedback` `{feedback: -1|0|1, note?}` — نیاز به دسترسی مالی و (صاحب log یا admin) (`_get_owned_log`).
- `GET /queries/{id}/export?format=xlsx|csv` — **SQL ذخیره‌شده دوباره اعتبارسنجی و اجرا می‌شود** تا سقف `RAHKARAN_EXPORT_MAX_ROWS`=۵۰۰۰. Excel: RTL، هدر رنگی، freeze؛ CSV با BOM. محافظ formula-injection: مقدار متنی که با `= + @ \t \r` شروع شود با `'` پیشوند می‌گیرد.
- نظارت (admin با دسترسی مالی): `GET /queries` (فیلتر status, صفحه‌بندی), `GET /queries/stats`. admin: `POST /hints/ingest`, `GET /freshness`.
- **چه کسی می‌تواند بپرسد:** هر کاربری که `can_use_accounting` دارد (super_admin همیشه؛ دیگران با واگذاری super_admin) و فقط در چت شخصی ← [../03-access-control.md](../03-access-control.md).

## ارزیابی با golden set
`sql/rahkaran/examples/golden.py` (۲۷ سؤال به سبک حسابدار + SQL مرجع) و `eval_golden.py retrieval|e2e`؛ روال و نتایج: [../ops/accounting-golden-evaluation.md](../ops/accounting-golden-evaluation.md). هر تغییر در view/hint/prompt را با حالت `retrieval` (رایگان و محلی) بسنجید و پیش از انتشار `e2e` را (با LLM واقعی) اجرا کنید.

## پیکربندی مرتبط
`RAHKARAN_DB_ENABLED, _HOST, _PORT, _NAME, _USER, _PASSWORD, _QUERY_TIMEOUT_SECONDS, _MAX_ROWS, _ROWS_TO_MODEL`, `RAHKARAN_SQL_MAX_ATTEMPTS`, `RAHKARAN_HINTS_TOP_K`, `RAHKARAN_ARTIFACT_MAX_ROWS`, `RAHKARAN_EXPORT_MAX_ROWS`, `LLM_SQL_MODEL` — ← [../reference/configuration.md](../reference/configuration.md).

## تست‌ها
`tests/features/db_connector/`: `test_sql_validator` (اعتبارسنج)، `test_generator`، `test_hints`، `test_lexical`، `test_summary`، `test_formatter`، `test_artifacts`، `test_service_and_executor`، `test_agent_accounting_tool`، `test_compute_tool` (محاسبهٔ قطعی + persist نتیجهٔ مشتق)، `test_router` (۴۱ تست). SQL Server در تست‌ها stub می‌شود؛ هیچ تستی به SQL Server واقعی وصل نیست. persist شدن number guard: `tests/features/chat/test_unverified_numbers_persist.py`.

## معنی «سال» و پرسشنامه‌ی کارگاه صنعتی
- دفتر کل / سود و زیان: «سال ۱۴۰۴» = `fiscal_year` (مهر تا شهریور).
- حقوق، نیروی انسانی و پرسشنامه‌های آماری: `jalali_year` (فروردین تا اسفند)، مگر کاربر «سال مالی» بگوید. قاعده در `sql/rahkaran/hints/notes.py`.
- صفحه ۳ پرسشنامه‌ی کارگاه صنعتی از `ai.workshop_survey_year` (در `61_payroll_reports.sql`، نمای معمولی تا هنگام deploy هم اعمال شود) خوانده می‌شود؛ تعریف‌ها در SQL ثابت‌اند، نه در پرامپت.
  - مأموریت جدا (`mission_pay`) و خارج از مزد و سایر پرداختی‌ها. این‌که در اصل مزد است یا نه هنوز با حسابداری تأیید نشده (در ۱۴۰۴ حدود نیمی از کل مزایا و عملاً مشمول بیمه بوده).
  - `other_payments` = سایر مزایا + بیمه‌ی کارفرما + عیدی (به نسبت ماه‌های کارکرد در هر کارگاه).
  - رده‌ی شغلی از `job_title` با الگوی متنی است؛ عنوان شغلی جدید را بررسی کنید.
