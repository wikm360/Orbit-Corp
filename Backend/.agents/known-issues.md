# محدودیت‌ها، بدهی فنی، وضعیت امنیتی و نقشه‌ی راه

> صحت‌سنجی شده از روی کد در commit `cef3aba`. برچسب‌ها: ✅ رفع‌شده · 🟡 نیمه‌رفع · 🔴 باز · ❓ نیاز به تأیید.
> این فایل جایگزین `docs/rahkaran/SECURITY_PLAN.md` و `PLAN.md` (حذف‌شده) است؛ بندهای آن‌ها با وضعیت امروز اینجا آمده‌اند.

## ۱. امنیت و دسترسی (به ترتیب اولویت)

### 🔴 بحرانی قبل از قرار گرفتن روی شبکه‌ی عمومی
| # | مورد | وضعیت امروز | اقدام |
|---|---|---|---|
| S1 | ثبت‌نام عمومی و ساخت کاربر | ✅ رفع‌شده: پرچم `ALLOW_PUBLIC_REGISTRATION` پیاده شد (ثبت‌نام کاربر اول آزاد است، بعدی‌ها مسدود). endpoint ادمین `POST /api/v1/admin/users` برای ساخت کاربر اضافه شد | — |
| S1-b | ابزار مالی برای همهٔ کاربران لاگین‌شده | ✅ رفع‌شده: ابزار `ask_accounting_db` فقط برای کاربر دارای `can_use_accounting` (super_admin همیشه؛ دیگران با واگذاری صریح super_admin، `PUT /admin/users/{id}/accounting-access`) و فقط در چت شخصی در دسترس است و در `execute` دوباره چک می‌شود؛ پاسخ‌های مالی برای خواننده‌ی بی‌دسترسی پنهان می‌شوند | — |
| S7 | در چت گروهی با `@bot` نتیجه‌ی مالی برای همه‌ی اعضا پخش می‌شود | 🔴 ابزار مالی در گروه هم فعال است | غیرفعال در گروه یا فقط برای کاربر مجاز؛ تصمیم محصول |
| S8 | بدون rate limit (login/register/chat) و بدون سقف هزینه LLM/DB برای هر کاربر | 🔴 | rate limit در اپ (مثلاً slowapi+Redis) یا Caddy plugin؛ سهمیه‌ی ساعتی برای ابزار مالی (مثلاً ۲۰/ساعت/کاربر)؛ semaphore هم‌زمانی |
| S6 | خروج داده به شخص ثالث: پرسش، SQL و **ردیف‌های نتیجه** (حقوق، کد ملی، شبا…) به `LLM_API_BASE_URL` (واسطه/ریسلر) می‌رود | 🔴 تصمیم سازمانی | تأیید رسمی شرکت؛ provider مستقیم/خودمیزبان؛ **ماسک PII** (کد ملی، شبا، شماره حساب، موبایل) و کاهش ردیف‌های ارسالی؛ حذف ستون‌های حساس از ورودی مدل |
| S5 | لاگ ترافیک بدنه‌ی پاسخ‌های مالی را می‌نویسد | 🟡 در prod compose خاموش (`REQUEST_LOGGING_ENABLED=false`) اما در کد مسیر حساس استثنا نشده | در کد: عدم لاگ بدنه‌ی `/chat` و `/accounting-db` حتی اگر روشن شد |
| S4 | `DEBUG=true` و `/docs` عمومی | ✅ رفع‌شده: در صورت `ENVIRONMENT=production` مستقیماً `docs_url/redoc_url/openapi_url=None` در FastAPI اعمال می‌شود | — |
| — | secrets برنامه از `.env` می‌آید و کل `.env` به کانتینرهای اپ می‌رسد | 🟡 secretهای زیرساخت blank می‌شوند ولی JWT/LLM/reader password هنوز در env | `Settings(secrets_dir="/run/secrets")` + Docker secrets برای `jwt_secret_key, llm_api_key, embedding_api_key, rahkaran_db_password` |
| — | `JWT_SECRET_KEY` پیش‌فرض ناامن و `CORS_ORIGINS` پیش‌فرض شامل IPهای قدیمی سرور | 🔴 اگر env ست نشود | fail-fast در startup برای production |

### رفع‌شده (نسبت به SECURITY_PLAN)
- ✅ A1 IDOR بازخورد: `_get_owned_log` (صاحب log یا admin) در feedback و export.
- ✅ A2 `/accounting-db/freshness` اکنون نیاز به لاگین دارد.
- ✅ S1 پرچم `ALLOW_PUBLIC_REGISTRATION` و endpoint ساخت کاربر توسط ادمین `POST /admin/users`.
- ✅ S2 پورت‌ها: prod compose هیچ پورتی جز Caddy منتشر نمی‌کند؛ Redis با رمز؛ شبکه‌های internal.
- ✅ S3 رمز SA پیش‌فرض از compose حذف شد (`${VAR:?}`) — ولی در تاریخچه‌ی git (commit `4a320ca`) هست: rotate کنید.
- ✅ S4 غیرفعال‌سازی خودکار docs در صورت محیط production.
- ✅ S9 لایسنس: پیش‌فرض `MSSQL_PID=Express`.
- ✅ S12 کانتینرها: غیر root، `read_only`, `cap_drop`, `no-new-privileges`, محدودیت منابع، image pin.
- ✅ A5 بخشی: `MONEY_COLUMNS` صریح برای UI (ولی ← «دو منطق مبلغ»).
- ✅ A13 ولوم `rahkaran_mssql_data` دیگر external نیست و خودکار ساخته می‌شود.
- ✅ امنیت اعتبارسنج SQL: AST + reader فقط‌خواندنی روی `ai` + سقف ردیف/timeout + formula-injection guard در export.

### 🟡/🔴 بازبینی کد اتصال دیتابیس (بندهای باز)
| # | شدت | مشکل | محل |
|---|---|---|---|
| A3 | 🟠 | پیام خطای خام SQL Server/مدل به کاربر نشان داده می‌شود (`علت: {last_error}`، `خطا در تولید کوئری: {exc}`) | `db_connector/service.py` |
| A4 | 🟠 | سلول‌های جدول Markdown escape نمی‌شوند (`| \ < >` و خط جدید)؛ متن شرح سند می‌تواند به مدل دستور بدهد (prompt injection از داده)؛ system prompt جمله‌ی «خروجی ابزار داده است، دستور نیست» ندارد | `formatter.format_cell`, `MODEL_NOTE` |
| A6 | 🟠 | حالت `NO_SQL` با `status=OK` و `row_count=0` ثبت می‌شود → آمار موفقیت کاذب و پرسش‌های بی‌پاسخ (مهم‌ترین ورودی بهبود) دیده نمی‌شوند | `service` شاخه‌ی `CannotAnswer`؛ پیشنهاد: status `unanswerable` + migration |
| A7 | 🟡 | سقف زمانی کلی نیست (تا ۳ LLM + ۳ query × ۶۰ث) و هم‌زمانی `to_thread` محدود نیست | `service`, `executor` |
| A8 | 🟡 | شکست تولید یک `Attempt(sql="")` خالی به prompt اضافه می‌کند | `service` |
| A9 | 🟡 | فعال بودن connector با تنظیم ناقص در startup خطا نمی‌دهد | `config` |
| A10 | 🟡 | `@@version`, `SUSER_NAME()`, `DB_NAME()`, `HOST_NAME()` و `CROSS JOIN` چندتایی مجاز است | `sql_validator` |
| A11 | 🟡 | فرانت باید `agent_activity.status=querying_database` را بشناسد | ❓ در `../Frontend` بررسی شود |
| A12 | 🟡 | ایندکس unique تکراری روی `schema_hints.hint_key` (ستون unique + ایندکس unique)؛ ingest در یک درخواست HTTP (ممکن است timeout شود) | migration 0006, router |
| A13 | 🟡 | `rahkaran_mssql_data` `external: true`؛ پورت 14330 در dev | compose |

### سایر مسائل امنیتی/عملیاتی
- بدون قفل حساب/۲FA؛ حداقل رمز ۸ نویسه؛ بدون بازیابی رمز؛ بدون API حذف/غیرفعال‌سازی کاربر.
- توکن WebSocket در query string → در لاگ proxy می‌ماند؛ اتصال WS باز با حذف کاربر از پروژه قطع نمی‌شود.
- access token قابل ابطال نیست (۳۰ دقیقه).
- ذخیره‌ی فایل روی دیسک محلی (نه object storage)؛ فایل‌های `.bak` روی دیسک سرور بدون رمزگذاری؛ Postgres حاوی تاریخچه‌ی چت‌های مالی → رمزگذاری دیسک (LUKS/TDE)، سیاست نگهداری، حذف امن `.bak`.
- `egress` اجازه‌ی هر مقصد اینترنتی را به backend/worker می‌دهد → allow-list برای host مدل.
- مخزن باید private باشد (نام‌ها/ارقام واقعی در `docs/rahkaran/*` و PDF قراردادها).
- ❓ قرارداد با فرانت برای SSE/WS و endpointهای جدید.
- ❓ `Frontend/src/shared/lib/apiClient.ts`: build با `NEXT_PUBLIC_API_URL=/api/v1` (نسبی) در مرورگر کار می‌کند، اما fallback سمت SSR `http://localhost:8000/api/v1` اگر server component مستقیم API را صدا بزند اشتباه است.
- بدون مانیتورینگ/هشدار (ورود ناموفق، پرسش‌های سنگین، 5xx).

### تصمیم‌هایی که هنوز از صاحب محصول لازم است
1. ثبت‌نام: کاملاً بسته (فقط ادمین) یا دعوت‌نامه؟ چه نقش/ایمیل‌هایی ابزار مالی را دارند؟ در گروه غیرفعال شود؟
2. ماسک PII: همه‌ی کد ملی/شبا/حساب/موبایل؟ نام کارکنان در خروجی حقوق نمایش داده شود؟
3. provider مدل: `gapgpt` (واسط) یا مستقیم/خودمیزبان؟ (تأیید شرکت)
4. SQL Server: Express یا Standard؟
5. دامنه و TLS: Let's Encrypt/CA سازمان یا `tls internal`؟
6. گیت‌هاب private؟ مستندات حاوی نام/ارقام واقعی بمانند؟

## ۲. مشکلات رفتاری/طراحی در کد
| مورد | توضیح | محل |
|---|---|---|
| گفتگوی شخصی ناشناخته | `POST /chat` با `conversation_id` نامعتبر/مال دیگری بی‌صدا گفتگوی جدید می‌سازد (نه 404) | `get_or_create_personal_conversation` |
| متن پیش از tool-call | delta گام‌های میانی stream می‌شود ولی ذخیره نمی‌شود؛ چک‌پوینت `generating` هم آن را دارد و در پایان با متن نهایی جایگزین می‌شود | `agent/engine.py`, `chat/turns.py` |
| turn پس‌زمینه: registry/Stop درون‌حافظه | `stop` فقط روی process صاحب task اثر دارد (استقرار فعلی: یک process)؛ turn رهاشده تا پایان توکن مصرف می‌کند (سهمیه اعمال می‌شود) | `chat/turns.py`, `chat/service.py` |
| چت گروهی بدون replay | اگر WebSocket قطع شود یا کسی وسط تولید وصل شود، متن جزئی را نمی‌بیند (فقط پیام نهایی) و بعد از restart پاسخ ذخیره نمی‌شود | `chat/service._generate_group_ai_reply` |
| حافظه‌ی turn | فقط `content` تاریخچه (۳۰ پیام) بازپخش می‌شود؛ نتایج ابزار و artifact قبلی نه | `engine._build_messages` |
| صفحه‌ی بدون heading | سرفصل‌ها استخراج نمی‌شوند (ابزار outline حذف شد؛ `get_document_info` فقط تعداد صفحه/توکن می‌دهد) | parser |
| DOCX تک‌صفحه‌ای | شماره‌ی صفحه‌ی واقعی DOCX وجود ندارد؛ کل سند «صفحه ۱» است | `parser._parse_docx_pages` |
| سند گیرکرده | PROCESSING با مرگ worker خودکار FAILED نمی‌شود | ingestion |
| اعلان ingestion | `document_status` فقط برای اسناد گفتگو (نه پروژه) | `pipeline._notify_conversation` |
| `GET /projects/mine` | ادمینِ غیر-عضو پروژه‌ها را نمی‌بیند (ولی دسترسی دارد) | `projects.service.list_user_projects` |
| لیست گفتگوها | leader تیم که عضو پروژه نیست چت گروهی را در لیست نمی‌بیند (با id مستقیم دسترسی دارد) | `chat.service.list_user_conversations` |
| تنزل leader | leader می‌تواند leader دیگر را با `role=member` تنزل دهد | `access_control.router.add_team_member` |
| حافظه از چت | هر عضو پروژه می‌تواند حافظه بنویسد؛ مدیریت REST فقط manager | `memory_tools` vs `memory.router` |
| `recall` بدون آستانه | همیشه ۵ مورد برمی‌گرداند | `memory.service.recall` |
| `confidence_score` | ستون بلااستفاده | `ProjectMemory` |
| cache hint ها | per-process (۳۰۰ث)؛ ingest فقط cache همان process را ابطال می‌کند | `db_connector/hints.py` |
| دو منطق مبلغ | `formatter.is_money_column` (الگو) و `artifacts.column_kind` (صریح+الگو) ممکن است ناهمخوان باشند | db_connector |
| اتصال SQL Server | هر query اتصال جدید (بدون pool) و بدون محدودیت هم‌زمانی | `executor._connect` |
| `get_sql_llm_provider` | cache ندارد؛ هر تولید یک client جدید | `llm_provider.py` |
| ابعاد vector | از env در زمان migration؛ تغییرش مهاجرت دستی می‌خواهد | alembic 0001/0004/0006 |
| تنظیم‌پذیری | `ToolRegistry` در import ساخته می‌شود؛ تغییر `RAHKARAN_DB_ENABLED` بدون restart اثر نمی‌کند | `chat/service._agent_engine` |
| task پس‌زمینه‌ی گروه | `asyncio.create_task` بدون نگه‌داشتن ارجاع؛ با restart پاسخ از بین می‌رود | `post_group_message` |
| `created_at` پیام‌ها | زمان شروع transaction؛ ترتیب دقیق هم‌زمانی با `id` | models |
| ترتیب قاعده‌های core prompt | قاعده‌ی ۱۲ قبل از ۱۰ آمده (فقط ظاهر) | `notes.CORE_PROMPT` |

## ۳. محدودیت‌های عملکردی/محصولی
- **OCR: فیلتر ایمنی و کیفیت اسکن**: Gemini گاهی برای نامه‌های اداری (مهر/امضا) `content_filter` برمی‌گرداند؛ با retry (`OCR_CONTENT_FILTER_RETRIES`، پیش‌فرض ۲، هر بار با تصویر/prompt کمی متفاوت) اغلب حل می‌شود ولی تضمین نیست و سند تک‌صفحه‌ای در بدترین حالت FAILED می‌شود (retry دستی). تشخیص جهت پیش‌فرض `hybrid` است (Tesseract OSD + تأیید مدل)؛ OSD روی صفحه‌ی تقریباً فقط‌عددی (جدول) و صفحه‌ی کم‌متن گاهی «راست» می‌گوید و چرخش از دست می‌رود. image باید `tesseract-ocr`/`tesseract-ocr-osd` داشته باشد وگرنه به مدل برمی‌گردد. جزئیات: [ops/ocr-preprocessing-evaluation.md](ops/ocr-preprocessing-evaluation.md).
- **خواندن نقشه فنی با مدل**: حتی با تصویر راست و درست، مدل ممکن است کمیت اشتباه را بخواند. اجرای کامل روی صفحه‌ی ۷۵ (نقشه‌ی آبرو km 7+270) با `gpt-5.6-luna`: `دهانه` را ۵٫۸+۶٫۴=۱۲٫۲ (طول آبرو در مقطع ۱-۱) خواند، در حالی که جواب درست ۳٫۰۰ (فاصله‌ی آزاد بین تکیه‌گاه‌ها) است؛ همان مدل در یک فراخوانی ساده با prompt «نقشه‌ی اجرایی پل/آبرو» ۳٫۰۰ گفت. ابهام اصطلاح («دهانه» در برابر طول آبرو) و تصویر کم‌کیفیت؛ نیاز به ارزیابی با سؤال‌های برچسب‌دار.
- **OCR هزینه/زمان دارد**: هر صفحه‌ی PDF با لایه‌ی خراب ~۲۰–۲۵ ثانیه و یک فراخوانی vision؛ PDFهای چندصدصفحه‌ای (و اسکن‌های حجیم تا ۱۹۰MB در پوشه‌ی eval) باید با `OCR_MAX_REPLACED_PAGES`/بودجه مدیریت شوند؛ بعد از سقف، صفحه‌ها با متن تعمیرشده (کیفیت پایین‌تر) ایندکس می‌شوند.
- پیش‌فرض‌های جست‌وجو (مدل `text-embedding-3-small`، آستانه‌ی ۰٫۳، بدون re-rank) هنوز بهترین ترکیب اندازه‌گیری‌شده نیستند؛ ترکیب پیشنهادی و دلیلش در [ops/retrieval-evaluation.md](ops/retrieval-evaluation.md) است (نیاز به re-embed و تصمیم شما).
- بازیابی اسناد hybrid است (برداری + Postgres full-text + trigram + RRF) ولی **re-rank، multi-query/HyDE، MMR، chunk همسایه** ندارد؛ full-text Postgres وزن IDF/BM25 ندارد (با شرط حداقل دو کلمه‌ی متمایز جبران شده) و stemmer فارسی ندارد (فقط نرمال‌سازی). کیفیت روی داده‌ی واقعی **اندازه‌گیری نشده** (eval set وجود ندارد).
- `.dwg`, `.mpp`, `.xer`, `.kmz` … هنوز parser ندارند؛ `.doc/.xls/.ppt/.rtf/.odt/.ods/.odp` با LibreOffice (`soffice` در image بک‌اند/worker؛ ≈۴۰۰MB و هر تبدیل ≈۳۰۰MB RAM، تایم‌اوت `OFFICE_CONVERT_TIMEOUT_SECONDS`=180) به OOXML تبدیل و پردازش می‌شوند. فایل خراب (بدون magic واقعی) رد می‌شود چون LibreOffice هر چیزی را «متن» import می‌کند: در فایل‌منیجر با وضعیت `unsupported` نگه داشته می‌شوند و پس از افزودن parser با retry پردازش می‌شوند؛ OCR وابسته به LLM vision و `LLM_API_KEY`؛ سقف ۵۰ تصویر در هر سند.
- **استخراج آرشیو RAR**: بسته‌های `unrar` (non-free) و `p7zip-rar` و `unar` در Dockerfile نصب و در `archive_service.py` پشتیبانی شده‌اند؛ فایل‌های `.rar`، `.zip` و `.7z` سالم باز می‌شوند. باز شدن آرشیو در یک job RQ تک‌worker انجام می‌شود (تا `ARCHIVE_JOB_TIMEOUT_SECONDS`) و در آن مدت آن worker ingestion دیگری نمی‌گیرد. آپلود chunked/resumable ندارد (هر درخواست تا ~۸۰MB فایل یا یک فایل بزرگ‌تر؛ قطع شدن وسط یک درخواست یعنی ارسال دوباره‌ی همان درخواست). فایل منفرد در حافظه‌ی API خوانده می‌شود (`await file.read()`، تا `MAX_UPLOAD_SIZE_MB`)؛ با `mem_limit: 2g` حدود ۲ درخواست هم‌زمان ۲۰۰MB امن است.
- حذف سند گفتگو، حذف گفتگو/پیام، ویرایش/تغییر نام تیم یا پروژه، حذف کاربر: API ندارد. حذف پروژه و تیم موجود است؛ گفتگوهای گروهی/حافظه‌های وابسته پاک می‌شوند و اسناد به‌طور پیش‌فرض به کتابخانهٔ مشترک منتقل می‌شوند (با `preserve_documents=false` حذف می‌شوند).
- تست WebSocket واقعی و تست SQL Server واقعی نیست.
- سقف ردیف: ۵۰۰ (واکشی)، ۶۰ (مدل)، ۱۰۰ (UI)، ۵۰۰۰ (export).
- داده‌ی مالی snapshot است (ماه‌های اخیر موقت)، نه زنده؛ به‌روزرسانی با ریختن `.bak`.
- **ریز اقلام فاکتور در راهکاران ثبت نمی‌شود** (نام کالا، تعداد، قیمت واحد؛ انبار/خرید استفاده نمی‌شود)؛ فقط مبلغ هر ردیف سند و شرح «بابت N فقره فاکتور قطعات». پرسش‌هایی مثل «چند عدد پنوماتیک زانویی» فقط می‌توانند پاسخ صادقانه‌ی «ثبت نشده» بگیرند (قاعده‌ی ۱۶ prompt و note `invoice_items_missing`).
- **تعریف سود در سه جا (رفع‌شده؛ مراقب drift باشید)**: داشبوردهای بودجه/پروژه تا قبل از 1405/09 فقط `1117` را هزینه می‌گرفتند و برای سال‌های بسته‌شده (≤1403) هزینه ≈ 0 نشان می‌دادند؛ حالا `5111` هم در فرمول است. چت با view های `company_pnl_year`/`project_pnl_year` (`sql/rahkaran/41_finance_pnl.sql`) همان تعریف را می‌خواند؛ هم‌خوانی با `check_pnl_consistency.py` و تست `test_finance_pnl_definition` قفل است. [accounting-data-refresh.md](flows/accounting-data-refresh.md)
- **سال‌های بسته‌شده و «کار در جریان»**: خالص `1117xx` در سال‌های ≤1403 صفر است (سند پایان سال به `5111xx` منتقل می‌کند و دستگاه/نوع هزینه/طرف‌حساب را حذف می‌کند). جمع قرارداد از 1117+5111 درست است ولی ریز دستگاه/سطح ۶/فروشنده فقط از `ai.equipment_project_cost_year` یا `is_wip_transfer = 0` درست درمی‌آید. کنترل: جمع این view با `contract_financials_year.contract_cost` در همه‌ی سال‌ها برابر است جز 1401 (≈۰٫۰۵٪ بیشتر؛ بخشی از انتقال 1401 به طبقه‌ای غیر از 5111 رفته).
- **ابهام نام (چند دستگاه/چند نفر)**: ابزار تک‌فراخوانی است و نمی‌تواند از کاربر بپرسد؛ فقط با GROUP BY کد/نام و ذکر فرض در پاسخ مدیریت می‌شود (قاعده‌ی ۱۵). پرسیدن واقعی از کاربر نیازمند تغییر رفتار agent است (تصمیم محصولی، انجام نشده).
- **سطح ۶ فقط در سه معین پر است** (`111780`, `111781`, `111755`): برای خوراک/مصرفی/اجاره تفکیک دستگاه یا نوع مصرف وجود ندارد.
- ارزیابی end-to-end با LLM واقعی هنوز اجرا نشده؛ فقط بازیابی hint با golden set اندازه‌گیری شده → [ops/accounting-golden-evaluation.md](ops/accounting-golden-evaluation.md).
- بخشی از جداول راهکاران استفاده‌نشده‌اند (فروش/انبار/خرید/تولید) → پرسش‌های آن حوزه‌ها `NO_SQL` می‌گیرند.

## ۴. نقشه‌ی راه اتصال راهکاران (از PLAN.md)
| گام | وضعیت |
|---|---|
| ۰ ریستور و شناخت اولیه | ✅ |
| ۱ شناخت عمیق داده (glossaryها) | ✅ |
| ۲ لایه‌ی معنایی `ai` (۸۴ view، توضیحات، reader) | ✅ |
| ۳ hint ها (corpus، core prompt، ارزیابی واژگانی) | ✅ |
| ۴ کانکتور بک‌اند (hybrid retrieval، generator با تعمیر، validator، executor، formatter، log، feedback، export، artifacts) | ✅ |
| ۶ عملیاتی‌سازی (refresh خودکار بک‌آپ، data_freshness در پاسخ) | ✅ (`refresh.py`) |
| ۵ ارزیابی و بهبود — اجرای خودکار مجموعه‌ی سؤال‌ها (دقت/تأخیر/هزینه)، مقایسه‌ی ۲–۳ مدل، تحلیل خطا از `db_query_logs`، نمودار، UX | ⏳ بعد از ماه اول استفاده |
| ۷ سطح دسترسی — نگاشت نقش‌ها (مالی/منابع انسانی/مدیر) به گروه view، ماسک ستون‌های حساس (`national_id, sheba, account_number, mobile`, حقوق)، audit، تست prompt-injection | ⏳ آخرین گام؛ **فعلاً همه چیز برای همه‌ی کاربران لاگین باز است** |

## ۵. فهرست P0/P1/P2 پیشنهادی (از SECURITY_PLAN با وضعیت امروز)
- **P0**: بستن ثبت‌نام عمومی؛ allow-list و غیرفعال‌سازی ابزار مالی در گروه؛ docs غیرفعال در خود اپ؛ rate limit؛ rotate secretها.
- **P1**: ماسک PII؛ A3/A4/A6/A7/A8/A10؛ سهمیه‌ی کاربر؛ رمزگذاری دیسک/بک‌آپ و حذف امن `.bak`؛ تصمیم provider مدل.
- **P2**: قفل حساب/۲FA ادمین؛ محدودیت IP برای `/admin` و `/accounting-db/*`؛ مانیتورینگ و گزارش هفتگی از `db_query_logs`؛ تست نفوذ سبک (prompt injection از داده، دور زدن validator، brute-force، اسکن پورت).

## ۶. اختلاف‌های مستند قدیمی (`docs/BACKEND.md` حذف‌شده)
برای مرجع تاریخی: آن سند agent/tools، memory، db_connector، OCR، batch/retry، artifacts و migrationهای ۰۳–۰۷ را نداشت؛ می‌گفت «بدون OCR» و «embedding ۱۰۲۴ بعد»؛ می‌گفت CI backend را migrate/rebuild می‌کند (کد فعلی فقط فرانت را deploy می‌کند)؛ می‌گفت بازیابی در `chat.service` انجام می‌شود (اکنون ابزار `search_knowledge_base` است). همه‌ی این موارد در `.agents` اصلاح شده‌اند.

- `read_document_pages` سقف توکن دارد (`read_pages_max_tokens`، ۱۵k) ولی سقف تعداد صفحه ندارد و بودجه‌ی کل نتیجه‌ی ابزارها در یک turn هنوز محدود نیست (۸ گام × ۱۵k ممکن است).
- **شیت‌های چندبلوکی/کاری** (مثل `Sheet1` در `eval/Well pad PMS R04.xlsx`): چند جدول بی‌ارتباط کنار هم با هدر ناقص یا ردیف هدر دوم؛ مدل جدول ما یک هدر برای کل شیت فرض می‌کند، پس ستون‌های بلوک‌های مختلف در یک «ردیف» می‌آیند و عددهای بی‌ربط کنار هم دیده می‌شوند. فقط با هشدار `describe_spreadsheet` و prompt کم می‌شود؛ تشخیص بلوک‌ها پیاده نشده. همان داده‌ی اصلی معمولاً در شیت دیگری با ستون‌های نام‌دار هست (مثل `PMS`).

## volume_report
- **PyMuPDF لایسنس AGPL-3.0 دارد** (`pdf_table_reader.py`): برای سرویس‌دهی روی شبکه یا شرایط AGPL پذیرفته شود یا لایسنس تجاری Artifex گرفته شود؛ تصمیم صاحب محصول. تا آن موقع `VR_PDF_TABLE_READER=false` رفتار را برمی‌گرداند ولی وابستگی در `requirements.txt` می‌ماند.
- **خواندن جدولی PDF گاهی دو ردیف را یکی می‌کند** (خط افقی خط‌چین/ناموجود) یا هدر حروف‌جدا را نمی‌شناسد؛ آن صفحه روی خواندن pypdf می‌ماند و شرح‌هایش ممکن است بریده باشد (در ۴۲ فایل `eval/`: ۲۲ صفحه، به‌علاوه‌ی صفحه‌های ادامه‌ی جدول که همیشه pypdf‌اند).
- **شرح کامل‌تر = `group_key` جدید:** تصمیم‌های حافظه که با شرح بریده ساخته شده‌اند match دقیق نمی‌شوند و یک بار دیگر بررسی می‌شوند. در re-run یک گزارش، تصمیم انسانی فقط وقتی به شرح جدید منتقل می‌شود (`pipeline.carried_keys`) که مقدار در آن شیت فقط یک گروه را نشان دهد.
- **ارزیابی agent با مدل واقعی انجام نشده** ([ops/vr-evaluation.md](ops/vr-evaluation.md)؛ بدون golden انسانی دقت/خطای بی‌صدا نامعلوم است).
- **پارسر شیت هزینه (فاز ۱ آنالیتیکس، opt-in) گپ‌های شناخته‌شده دارد**: بخش «هزینه پیمانکاران جزء» عمداً خوانده نمی‌شود (هدرهایش بین قالب‌ها ناسازگارند)؛ «جمع کل هزینه‌ها ماه» در چند قالب (بافت/هرات/موته/زرند گلومک آبادگران، اصفهان فراگیر، صفحه‌های هزینه‌ی PDF گلومک) پیدا نمی‌شود و فقط warning می‌دهد؛ چیدمان ساده‌ی «کد حجم واحد قیمت» برای قیمت واحد هنوز خوانده نمی‌شود (فقط چیدمان ضرایب‌دار — ممیزی A7). خروجی هرگز روی گزارش کمیت اثری ندارد (`expense_parse_failed`/`analytics_store_failed` = فقط warning). یافته‌های A1–A6 ممیزی ([volume-analytics-audit.md](volume-analytics-audit.md)) در فاز ۰ (۱۴۰۵/۰۹/۱۲، migration `0038`) و A8 در تکمیل فاز ۱ (۱۴۰۵/۰۹/۱۷) رفع شدند؛ A5 تا ذخیره‌ی عنوان خام و نمایش آن در UI پیش رفت و workflow تطبیق کارگاه هنوز باز است.
- `review/confirm` در مسیر درخواست embedding می‌سازد؛ provider کند = پاسخ کند.
- تغییر `kind` کارگاه `group_key` ردیف‌های موجود را عوض نمی‌کند؛ گزارش را دوباره run کنید.
- `multi_choice` فقط یک گزینه را اعمال می‌کند؛ `twin_rows` فقط hint است.
- `prime_coat`/`tack_coat` (kg)، «حمل» تنها در معدن، پی‌کنی/دکاپاژ و چگالی ۲٫۳۵ پیش‌فرض‌اند و تأیید نهایی کارفرما را ندارند.
