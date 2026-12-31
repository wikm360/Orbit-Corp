# مرجع پیکربندی (متغیرهای محیطی)

منبع: `app/core/config.py` (`Settings`, pydantic-settings؛ نام env = نام فیلد به حروف بزرگ، `extra="ignore"`، فایل `.env` در cwd). نمونه: `.env.example`. `get_settings()` با `lru_cache` است → **تغییر env نیازمند restart process است**. برخی مقادیر در زمان import خوانده می‌شوند (`engine`, `Queue`, `ToolRegistry`).

## App
| env | پیش‌فرض | توضیح |
|---|---|---|
| `APP_NAME` | Organization RAG Assistant | عنوان FastAPI |
| `ENVIRONMENT` | development | فعلاً فقط برچسب (کدی به آن شاخه نمی‌زند) |
| `DEBUG` | true | `FastAPI(debug=…)` و `echo` SQLAlchemy ← **در پروداکشن false** (در غیر این صورت traceback و لاگ SQL) |
| `API_PREFIX` | /api/v1 | |
| `REQUEST_LOGGING_ENABLED` | true | middleware لاگ ترافیک (در prod compose: false) |
| `REQUEST_LOG_BODY_LIMIT_BYTES` | 65536 | سقف ضبط بدنه |
| `CORS_ORIGINS` | لیست localhost + چند IP | CSV یا JSON array؛ در پروداکشن فقط origin واقعی https. (پیش‌فرض کد شامل IPهای قدیمی سرور است؛ حتماً با env override کنید) |

## Database / Redis
| env | پیش‌فرض | توضیح |
|---|---|---|
| `DATABASE_URL` | postgresql+asyncpg://postgres:postgres@localhost:5432/org_rag | در compose بازنویسی می‌شود |
| `REDIS_URL` | redis://localhost:6379/0 | در prod با رمز |
| `INGESTION_QUEUE_NAME` | ingestion | نام صف RQ |
Engine: `pool_pre_ping=True`, `pool_recycle=1800`, `echo=settings.debug`.

## Auth
`JWT_SECRET_KEY` (پیش‌فرض ناامن، **باید عوض شود**) · `JWT_ALGORITHM`=HS256 · `ACCESS_TOKEN_EXPIRE_MINUTES`=30 · `REFRESH_TOKEN_EXPIRE_DAYS`=30.

## ذخیره‌سازی و آپلود
`UPLOAD_DIR`=`./data/uploads` (در Docker `/app/data/uploads`، volume `uploads_data`، owner uid 10001) · `MAX_UPLOAD_SIZE_MB`=200 (برای هر فایل؛ بزرگ‌ترین فایل‌های پروژه‌ی واقعی ~۱۳۰MB بودند) · `MAX_BATCH_UPLOAD_FILES`=20.
`DATABASE_BACKUP_DIR`=`./data/database-backups` (در Compose روی پوشه‌ی host mount می‌شود؛ بکاپ‌های job در این مسیر باقی می‌مانند و فقط با دسترسی super_admin از API قابل دانلود هستند).
`OFFICE_CONVERT_TIMEOUT_SECONDS`=180 (تایم‌اوت تبدیل LibreOffice برای هر فایل `.xls/.doc/.ppt/…`).
**آرشیو** (`.zip/.rar/.7z`، باز شدن در worker): `MAX_ARCHIVE_SIZE_MB`=500 (سقف فایل آپلودی؛ جدا از ۵۰ مگابایتِ هر فایل) · `ARCHIVE_MAX_FILES`=5000 · `ARCHIVE_MAX_TOTAL_SIZE_MB`=4096 (مجموع حجم بعد از باز شدن؛ ضد zip-bomb) · `ARCHIVE_MAX_DEPTH`=2 (آرشیو داخل آرشیو) · `ARCHIVE_JOB_TIMEOUT_SECONDS`=3600. Caddy (`infra/caddy/app.caddy`): مسیرهای آپلود سند (`/projects/*/documents[/batch]` و `/chat/conversations/*/documents[/batch]`) سقف بدنه ۶۰۰MB دارند و بقیه‌ی `/api/*` ۶۰MB؛ این سقف باید بالاتر از `MAX_ARCHIVE_SIZE_MB` و `MAX_UPLOAD_SIZE_MB` بماند (فرانت هر درخواست را حداکثر ~۸۰MB فایل می‌بندد، مگر یک فایل بزرگ‌تر که تنها می‌رود). بدنه‌ی multipart در API روی `UPLOAD_DIR/tmp` (دیسک) spool می‌شود نه `/tmp` (tmpfs=RAM)، و آرشیو هم همان‌جا باز می‌شود.

## Embedding
| env | پیش‌فرض | |
|---|---|---|
| `EMBEDDING_API_BASE_URL` | https://api.example.com/v1 | endpoint سازگار با `/embeddings` |
| `EMBEDDING_API_KEY` | "" | |
| `EMBEDDING_MODEL` | bge-m3 | ذخیره در `documents.embedding_model`؛ تغییر آن باعث می‌شود dedup از کپی chunk استفاده نکند و دوباره embed شود |
| `EMBEDDING_SEND_DIMENSIONS` | false (true = فیلد `dimensions` هم در درخواست فرستاده شود؛ برای `text-embedding-3-large` روی ستون ۱۵۳۶ لازم است) |
| `EMBEDDING_DIMENSIONS` | 1536 | ⚠️ ابعاد ستون‌های vector از همین مقدار در زمان migration ساخته می‌شود؛ تغییر بعد از ایندکس = ناسازگار |

## LLM
| env | پیش‌فرض | |
|---|---|---|
| `LLM_API_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | OpenAI / "" / gpt-4o | مدل چت agent (باید tool-calling و stream داشته باشد) |
| `LLM_DISABLE_THINKING` | false | `extra_body.enable_thinking=false` برای مدل‌های reasoning (Qwen3…)؛ برای OpenAI خاموش بماند |
| `LLM_REASONING_EFFORT` | empty | مقدارهای `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`. مقدار غیرخالی انتخاب کاربر چت را اجباراً override می‌کند؛ مقدار خالی کنترل را به کاربر می‌دهد. پشتیبانی هر مقدار به مدل وابسته است. منطق در `chat.service.effective_reasoning_effort`؛ مقدار env علاوه بر چت، پیش‌فرض `get_llm_provider()` است و روی فراخوانی‌های کمکی (`complete`: عنوان، حافظه و …) هم اعمال می‌شود. تست سیم‌کشی: `tests/providers/test_llm_reasoning_effort.py`. |
| `LLM_STRIP_CONTENT_TAGS` | [] | نام تگ‌هایی (بدون <>) که بلوکشان از stream حذف شود (`thought`) |
| `LLM_VISION_MODEL` | None→`LLM_MODEL` | مدل OCR تصاویر و صفحات. پیشنهاد: `gemini-3.5-flash-lite` (روی کثیف‌ترین اسکن شرکت ۵۷/۵۸ عدد درست در ~۱۲ثانیه در برابر ۲۳/۵۸ برای gpt-4.1-mini؛ جدول در ops/retrieval-evaluation.md). مدل reasoning نگذارید |
| `LLM_SQL_MODEL` | None→`LLM_MODEL` | مدل نوشتن SQL |
OCR و SQL از همان `LLM_API_BASE_URL`/`LLM_API_KEY` استفاده می‌کنند (provider جدا برای هر کدام وجود ندارد).

## Ingestion / chunk / retrieval
| env | پیش‌فرض |
|---|---|
| `OCR_ENABLED` | true |
| `OCR_MAX_IMAGES_PER_DOC` | 50 |
| `OCR_MIN_IMAGE_DIMENSION` | 60 (px؛ تصاویر کوچک‌تر نادیده) |
| `OCR_REPLACE_BAD_TEXT_LAYER` | true (صفحه‌ی PDF با لایه‌ی متنی خراب با OCR صفحه جایگزین شود) |
| `OCR_MAX_REPLACED_PAGES` | 300 (هر صفحه یک فراخوانی vision = هزینه/زمان) |
| `OCR_CONCURRENCY` | 12 (صفحه‌ی هم‌زمان در یک سند؛ بار واقعی = `WORKER_REPLICAS` × این عدد؛ با 429 کمش کنید) |
| `PDF_RENDER_DPI` | 300 (رزولوشن رندر صفحات PDF با pdftoppm برای OCR فوق‌دقیق ارقام، دندانه‌ها و جداول فشرده) |
| `OCR_MAX_IMAGE_DIMENSION` | 3500 (سقف ابعاد تصویر برای حفظ وضوح سلول‌های جدول و اعشار) |
| `OCR_TWO_STAGE_ENABLED` | true (تشخیص دومرحله‌ای محدوده جداول با Mistral OCR قبل از استخراج دقیق با Gemini) |
| `MISTRAL_API_KEY` | "" (کلید API برای مدل `mistral-ocr-latest`؛ alias: `mistral_key`) |
| `OCR_CONTENT_FILTER_RETRIES` | 2 (تعداد retry بعد از پاسخ `content_filter` خالی مدل vision؛ هر retry با تصویر و prompt کمی متفاوت. خطای عادی شبکه جدا و ۳ بار است) |
| `OCR_SKIP_BLANK_IMAGES` | true (تصویر/صفحه‌ی خالی بدون فراخوانی vision رد می‌شود) |
| `OCR_AUTO_ORIENT` | true (کلید کلی راست‌کردن صفحه‌ی چرخیده قبل از OCR) |
| `OCR_ORIENT_METHOD` | `hybrid` (پیش‌فرض) \| `osd` \| `model`. `osd`: فقط Tesseract OSD (محلی، بدون فراخوانی API)؛ `model`: probe مدل vision (۱ فراخوانی ارزان برای هر تصویر بزرگ، +۳ تأیید برای صفحه‌ی چرخیده)؛ `hybrid`: اول OSD، و مدل فقط چرخش پیشنهادی OSD را تأیید می‌کند یا وقتی OSD مطمئن نیست تصمیم می‌گیرد. OSD به بسته‌های `tesseract-ocr` و `tesseract-ocr-osd` نیاز دارد (در Dockerfile هست)؛ نبودنشان = یک warning در لاگ و برگشت به مدل |
| `OCR_ORIENT_OSD_UPRIGHT_CONFIDENCE` | 6.0 (فقط hybrid: جواب «راست است»‌ی OSD با اطمینان کمتر از این با مدل دوباره‌چک می‌شود. نقشه‌ی خوابیده (عدد و خط، حرف کم) با اطمینان ۲٫۶ «راست» گفته شد و خوابیده ماند؛ در ۶۴ حالت اندازه‌گیری، صفحه‌های واقعاً راست ۲٫۵–۱۸٫۶ گرفتند و دو «راست»‌ی غلط ۳٫۰ و ۵٫۳) |
| `OCR_ORIENT_OSD_MIN_CONFIDENCE` | 2.0 (پاسخ OSD با اطمینان کمتر «نامطمئن» حساب می‌شود؛ پاسخ‌های درست در اندازه‌گیری ≥۲٫۲ بودند) |
| `OCR_OSD_CONCURRENCY` | 4 (حداکثر پردازش Tesseract هم‌زمان در هر process worker؛ هر کدام تک‌نخی و ~۰٫۶ثانیه CPU) |
| `OCR_ORIENT_MIN_DIMENSION` | 600 (px؛ تصویر کوچک‌تر—لوگو/مهر—هرگز بررسی جهت نمی‌شود) |
| `OCR_MARK_DRAWING_PAGES` | true (صفحه‌ی نقشه/نمودار را با `page_kind=drawing` و یادداشت راهنما برای agent علامت می‌زند) |
| `AGENT_PAGE_VISION_ENABLED` | true (ابزار `view_document_page`: تصویر یک صفحه‌ی PDF به خود مدل گفتگو پیوست می‌شود؛ مدل گفتگو باید vision داشته باشد) |
| `AGENT_MAX_PAGE_VIEWS_PER_TURN` | 3 (حداکثر تصویر صفحه در هر turn؛ هر تصویر ≈۵k توکن ورودی و تا آخر turn در context می‌ماند) |
| `OCR_DESKEW` | false (صاف‌کردن کجی؛ اندازه‌گیری سود پایدار نشان نداد) |
| `OCR_CROP_MARGINS` | false (برش حاشیه‌ی خالی؛ همان) |
| `OCR_JPEG_QUALITY` | 95 (کیفیت تصویر بهینه‌شده برای حذف نویز فشرده‌سازی اطراف اعداد) |
| `EMBEDDING_CONCURRENCY` | 4 (دسته‌ی ۶۴تایی embedding هم‌زمان در یک سند؛ بار واقعی = `WORKER_REPLICAS` × این عدد؛ با 429 کمش کنید) |
| `OCR_MAX_TOKENS` | 6000 (سقف خروجی هر فراخوانی vision؛ قبلاً ثابت ۲۰۴۸ بود و صفحه‌ی جدول متراکم را (~۲٫۵–۳k توکن) می‌برید. مدل reasoning نگذارید: بودجه را صرف تفکر می‌کند و متنی برنمی‌گرداند) |
| `PDF_PARSE_WORKERS` | 4 (process برای parse صفحات یک PDF؛ decode تصاویر اسکن CPU-bound است؛ ۱ = تک‌process؛ فقط برای PDFهای ≥۸ صفحه؛ بار واقعی CPU = `WORKER_REPLICAS` × این عدد) |
| `INGESTION_JOB_TIMEOUT_SECONDS` | 3600 (timeout job RQ برای یک سند) |
| `CHUNK_SIZE_TOKENS` / `CHUNK_OVERLAP_TOKENS` | 500 / 50 |
| `RETRIEVAL_TOP_K` / `RETRIEVAL_SCORE_THRESHOLD` | 5 / 0.3 (آستانه‌ی cosine؛ chunk پیداشده‌ی واژگانی از آن معاف است) |
| `SEARCH_PAGE_EXPANSION_MAX_TOKENS` | 6000 (بودجه‌ی متن صفحه‌ی کامل در هر `search_knowledge_base`؛ ۰ = گسترش خاموش و فقط chunk) |
| `RETRIEVAL_HYBRID_ENABLED` | true (false = فقط برداری، مثل قبل) |
| `RETRIEVAL_CANDIDATES` | 30 (کاندیدا از هر رتبه‌بندی پیش از ادغام) |
| `RETRIEVAL_RRF_K` | 60 |
| `RETRIEVAL_LEXICAL_MIN_TERM_HITS` | 2 (حداقل کلمه‌ی متمایز پرسش در chunk برای match واژگانی) |
| `RETRIEVAL_TRIGRAM_ENABLED` | true |
| `RETRIEVAL_TRIGRAM_MAX_TERMS` | 3 (فقط پرسش کوتاه) |
| `RETRIEVAL_TRIGRAM_THRESHOLD` | 0.65 (`word_similarity`) |
| `RETRIEVAL_RERANK_ENABLED` | false (true = LLM re-rank کاندیدای hybrid؛ یک فراخوانی LLM در هر جست‌وجو؛ ← ops/retrieval-evaluation.md) |
| `LLM_RERANK_MODEL` | None → `LLM_MODEL` (پیشنهاد: مدل کوچک و سریع مثل `gpt-4.1-mini`) |
| `RETRIEVAL_RERANK_CANDIDATES` | 20 (کاندیدای ارسالی به re-ranker) |
| `RETRIEVAL_RERANK_PASSAGE_CHARS` | 600 (حداکثر نویسه‌ی هر کاندیدا در prompt) |
| `RETRIEVAL_RERANK_TIMEOUT_SECONDS` | 30 (بعد از آن بدون re-rank برمی‌گردد) |

## چت
`AI_TRIGGER_TOKEN`=`@bot` (پیشوند صدا زدن AI در گروه؛ در build فرانت هم باید یکی باشد — `NEXT_PUBLIC_AI_TRIGGER_TOKEN`).

## دیتابیس راهکاران (connector)
| env | پیش‌فرض | |
|---|---|---|
| `RAHKARAN_DB_ENABLED` | false | **سوییچ اصلی**: ثبت ابزار `ask_accounting_db` + بند system prompt |
| `SPREADSHEET_QUERY_MAX_ROWS` | 200 | سقف ردیف برگشتی هر `query_spreadsheet` (پیش‌فرض مدل ۵۰) |
| `SPREADSHEET_QUERY_TIMEOUT_SECONDS` | 5 | محدودیت زمان اجرای هر query شیت |
| `RAHKARAN_DB_HOST` / `_PORT` / `_NAME` | mssql / 1433 / MehvarGostar | |
| `RAHKARAN_DB_USER` / `_PASSWORD` | rahkaran_ai_reader / "" | |
| `RAHKARAN_DB_QUERY_TIMEOUT_SECONDS` | 60 | |
| `RAHKARAN_DB_MAX_ROWS` | 500 | سقف سخت ردیف از SQL Server (`SET ROWCOUNT`) |
| `RAHKARAN_DB_ROWS_TO_MODEL` | 60 | ردیف‌هایی که مدل می‌بیند |
| `RAHKARAN_SQL_MAX_ATTEMPTS` | 3 | تلاش تولید/تعمیر SQL |
| `RAHKARAN_HINTS_TOP_K` | 8 | |
| `RAHKARAN_ARTIFACT_MAX_ROWS` | 100 | ردیف ذخیره‌شده در پیام برای UI |
| `RAHKARAN_EXPORT_MAX_ROWS` | 5000 | سقف export Excel/CSV |
| `RAHKARAN_RESULT_TTL_HOURS` | 24 | مدت نگهداری ردیف‌های ذخیره‌شدهٔ نتیجه (db_query_results) برای inspect_accounting_result و صفحه‌بندی ردیف‌ها؛ منقضی‌ها هنگام insert حذف می‌شوند |
هیچ اعتبارسنجی در startup وجود ندارد (فعال با رمز خالی تا اولین پرسش خطا نمی‌دهد).

## Docker/Compose و SMB
موارد فهرست‌شده‌ی زیر در بخش Docker فقط برای Compose هستند و توسط app خوانده نمی‌شوند. تنظیمات SMB که در بخش بعد می‌آید توسط worker خوانده می‌شود.
`POSTGRES_USER, POSTGRES_PASSWORD (الزامی), POSTGRES_DB` · `REDIS_PASSWORD` (prod الزامی) · `RAHKARAN_SA_PASSWORD` (الزامی، قوی) · `MSSQL_PID` (Express پیش‌فرض؛ Developer فقط توسعه) · `RAHKARAN_BACKUP_DIR` (پیش‌فرض `./data/rahkaran-backups`) · `DATABASE_BACKUP_HOST_DIR` (پیش‌فرض `./data/database-backups`، محل دائمی dump دیتابیس روی host) · `BACKUP_HOST_GID` (پیش‌فرض 1000، گروه میزبان برای خواندن فایل بکاپ) · `WORKER_REPLICAS` (3) · `BIND_IP` (127.0.0.1) · `PUBLIC_PORT` (443) · `SITE_ADDRESS` (localhost) · `CADDY_CONFIG` (`Caddyfile` یا `Caddyfile.http`).
در prod compose: `RAHKARAN_SA_PASSWORD`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD` برای کانتینرهای اپ **خالی** می‌شوند.

### همگام‌سازی بکاپ راهکاران از SMB
| env | پیش‌فرض | توضیح |
|---|---|---|
| `RAHKARAN_SMB_SYNC_ENABLED` | false | روشن‌کردن poller دوره‌ای؛ در production پس از تنظیم مسیر و اعتبارنامه true شود |
| `RAHKARAN_SMB_SERVER` | `200.20.20.156` | میزبان SMB |
| `RAHKARAN_SMB_SHARE` | `win-o7ir3mtsni3$mssqlserver2022` | نام share ویندوز (علامت `$` بخشی از نام است) |
| `RAHKARAN_SMB_ROOT` | `MehvarGostar` | پوشه‌ی داخل share |
| `RAHKARAN_SMB_FULL_DIR` / `RAHKARAN_SMB_DIFF_DIR` | `FULL` / `DIFF` | پوشه‌های جداگانه‌ی بکاپ؛ نسبت به root بالا |
| `RAHKARAN_SMB_USERNAME` / `RAHKARAN_SMB_PASSWORD` | خالی | credential فقط برای سرویس sync؛ در production از Docker secrets تزریق می‌شوند |
| `RAHKARAN_SMB_TIMEOUT_SECONDS` | 60 | timeout اتصال SMB |
| `RAHKARAN_FULL_CHECK_INTERVAL_SECONDS` | 86400 | فاصله‌ی بررسی FULL، ثانیه؛ حداقل عملی 60 |
| `RAHKARAN_DIFF_CHECK_INTERVAL_SECONDS` | 3600 | فاصله‌ی بررسی DIFF، ثانیه؛ حداقل عملی 60 |
| `RAHKARAN_BACKUP_DIR` | `./data/rahkaran-backups` | پوشه‌ی میزبان؛ sync در آن می‌نویسد و SQL Server/refresh فقط می‌خوانند |

سرویس از نام فایل شامل `_FULL_YYYYMMDD_HHMMSS.bak` و `_DIFF_YYYYMMDD_HHMMSS.bak` استفاده می‌کند. مسیر پوشه‌ها قابل تنظیم است؛ بازه‌ها باید متناسب با cadence تولید بکاپ در راهکاران باشند.
`.env.example` پیش‌فرض‌های `ENVIRONMENT=production`, `DEBUG=false`, `REQUEST_LOGGING_ENABLED=false` را در انتهای بلوک docker هم دارد.

## فقط تست / ابزار
`TEST_DATABASE_URL` (اگر نبود `<DB>_test` روی همان سرور) · برای `sql/rahkaran/*`: `RAHKARAN_SA_PASSWORD, RAHKARAN_AI_PASSWORD, RAHKARAN_AI_USER, RAHKARAN_HOST, RAHKARAN_PORT(14330 محلی), RAHKARAN_DB, RAHKARAN_SKIP_TF4138, RAHKARAN_BACKUP_LOCAL_DIR, RAHKARAN_BACKUP_SQL_DIR, RAHKARAN_SET_READ_ONLY, RAHKARAN_QUESTIONS_OUT`.

## فایل‌های env موجود در پوشه
`.env` (توسعه)، `.env.example` (نمونه، در git)، `.env.production` و `.env.production.bak-*` (نسخه‌های پروداکشن؛ **حاوی secret واقعی، در git نیستند**؛ `.gitignore` همه‌ی `.env*` به‌جز `.env.example` را نادیده می‌گیرد).

## Volume report (`volume_report`)
| env | پیش‌فرض | توضیح |
|---|---|---|
| `VOLUME_REPORT_ENABLED` | false | سوییچ اصلی: ثبت router؛ خاموش = هیچ endpoint/job فعال نیست |
| `VR_QUEUE_NAME` | volume_report | صف RQ جدا از ingestion؛ worker: `python -m workers.volume_report_worker` |
| `VR_JOB_TIMEOUT_SECONDS` | 1800 | timeout هر job |
| `VR_PUBLISH_GATE` | strict | `strict` انتشار را با هر مورد تأییدنشده/حل‌نشده رد می‌کند؛ `warn` منتشر می‌کند و علل را در snapshot می‌نویسد |
| `LLM_VR_MODEL` | None → `LLM_MODEL` | مدل tool-calling agent؛ مدل reasoning سنگین نگذارید |
| `VR_AGENT_MAX_STEPS` | 40 | سقف گام هر دور (گام آخر بدون ابزار) |
| `VR_MAX_QUESTIONS_PER_PASS` | 15 | سقف سؤال باز؛ کم‌اثرها حذف و گروهشان `needs_input` می‌ماند |
| `VR_AGENT_BATCH_SIZE` | 40 | سقف گروه در هر `get_groups`/`classify` |
| `VR_LLM_AUTO_ACCEPT_CONFIDENCE` | 1.0 | 1.0 = هرگز؛ کمتر → پیشنهاد با اطمینان ≥ آستانه وارد حافظه می‌شود (تا چند هفته فعال نکنید) |
| `VR_PDF_TABLE_READER` | true | صفحه‌ی درآمد PDF با خانه‌های جدول (PyMuPDF) هم خوانده می‌شود و اگر چیزی نسبت به pypdf گم نشود جایگزین آن می‌شود ([flows/volume-report.md](../flows/volume-report.md))؛ false = فقط pypdf |
| `VR_ANALYTICS_ENABLED` | false | گذر آنالیتیکس فاز ۱: پارس شیت «گزارش هزینه» + قیمت واحد صورت‌وضعیت (`vr_expense_rows`/`vr_line_prices`) و endpointهای `GET /volume-reports/{id}/analytics|expenses`. خاموش = دقیقاً رفتار قبل (هیچ پارس/نوشته‌ی اضافه، endpointها 404) |

## Data lab (`data_lab`)
| env | پیش‌فرض | توضیح |
|---|---|---|
| `DATA_LAB_ENABLED` | false | سوییچ اصلی: ثبت `/data-lab` و job خودکار پس از آپلود گزارش حجم؛ خاموش = هیچ اثری |
| `DATA_LAB_QUEUE_NAME` | data_lab | صف RQ؛ worker: `python -m workers.data_lab_worker` (سرویس `lab-worker`) |
| `DATA_LAB_JOB_TIMEOUT_SECONDS` | 900 | timeout خواندن هر فایل |

فایل‌ها در `UPLOAD_DIR/data_lab/` کپی می‌شوند. ← [../flows/data-lab.md](../flows/data-lab.md)

## Technical office (`technical_office`)
| متغیر | پیش‌فرض | کار |
|---|---|---|
| `COMMERCE_ENABLED` | false | ماژول بازرگانی؛ با false هیچ endpointی از `/commerce` ثبت نمی‌شود و منوی فرانت پنهان است |
| `TECHNICAL_OFFICE_ENABLED` | false | سوییچ اصلی: با false هیچ endpointی از `/technical-office` ثبت نمی‌شود (فرانت با probe 404 منو را پنهان می‌کند) |
| `TECHNICAL_OFFICE_CHROMIUM_PATH` | خالی | مسیر صریح Chrome/Chromium برای رندر PDF «کاربرگ ثبت درآمد»؛ خالی = ترتیب خودکار (google-chrome/chromium سیستم، سپس Chromium خود Playwright) |

قالب و فونت: `app/features/technical_office/letter_template/letter.html` + `letter_template/fonts/Vazirmatn-{Regular,Bold}.ttf` (داخل مخزن؛ به‌صورت data-URI تزریق می‌شوند). لوگوی شرکت‌ها از ستون `to_company_profiles.logo_path` (مسیر فایل؛ نبود → سربرگ فقط‌متن). ← [../flows/technical-office.md](../flows/technical-office.md)

## Daily payments (`daily_payments`)
| متغیر | پیش‌فرض | کار |
|---|---|---|
| `DAILY_PAYMENTS_ENABLED` | false | سوییچ اصلی: با false هیچ routerای از `/daily-payments` ثبت نمی‌شود (تست زیرفرآیندی این را اثبات می‌کند) |
| `DP_MAX_ROWS` | 1000 | سقف ردیف یک فایل آپلودی؛ عبور → 400 |
| `DP_QUERY_TIMEOUT_SECONDS` | 30 | سقف زمان wall-clock هر کوئری راهکاران این ماژول (روی اتصال مشترک `rahkaran_ai_reader`) |
| `DP_DEFAULT_UNMATCHED_MOEIN` | 111904 | معین پیش‌فرض برای شخص ناشناس/بدون مانده اعتباری (R6/R7) |
| `DP_TANHOH_MOEIN` | 111003 | معین حساب‌های تنخواه‌گردان: شخصِ تطبیق‌شده‌ای که در `ai.petty_cash_balances` باشد → پرداختش روی این معین ثبت می‌شود (نه جریان 211/111904) |
| `DP_MOEIN_CREDIT_CODES` | 211238,211001,211002 | کدهای اعتباری که اول بررسی می‌شوند؛ کد دارای مانده معین همان ردیف می‌شود (R7) |
| `DP_LLM_ASSIST_ENABLED` | true | پیشنهاد تطبیق نام و استخراج شبا با LLM (فقط رشته، با اعتبارسنجی؛ خروج PII نام به LLM — نکته S6 در flows) |
| `DP_LLM_DISABLE_THINKING` | true | thinking مدل فقط برای این ماژول خاموش می‌شود (پاسخ‌های رده‌بندی کوچک؛ با thinking روشن ~۹ث به ازای هر فراخوانی) |
| `DP_LLM_CONCURRENCY` | 3 | فراخوانی‌های هم‌زمان LLM داخل یک job (پیشنهاد نام‌ها / شباهای باقی‌مانده) |
| `DP_LLM_TIMEOUT_SECONDS` | 25 | سقف زمان هر فراخوانی LLM؛ timeout = «بدون پیشنهاد/شبا» و ردیف برای کاربر می‌ماند (provider زیر بار تا دقیقه‌ها گیر می‌کند) |

← [../flows/daily-payments.md](../flows/daily-payments.md)

## Daily expenses (`daily_expenses`)
| متغیر | پیش‌فرض | معنی |
|---|---|---|
| `DAILY_EXPENSES_ENABLED` | false | با false هیچ routerای از `/daily-expenses` ثبت نمی‌شود |
| `DE_MAX_ENTRIES` | 300 | سقف فاکتور یک ارسال |
| `DE_MAX_TRANSCRIPT_CHARS` | 40000 | سقف طول رونوشت |
| `DE_DEFAULT_CREDIT_MOEIN` | 211238 | بستانکار شخصِ بدون پیش‌پرداخت، بدون مانده‌ی ۲۱۱ و بدون سابقه (اندازه‌گیری: ۹۷٪ موارد) |
| `DE_LLM_TIMEOUT_SECONDS` | 120 | سقف زمان فراخوانی مدل تمیزکاری (JSON بلند) |
| `DE_LLM_DISABLE_THINKING` | true | فلگ vendor `enable_thinking=false` (روی بعضی gatewayها نادیده گرفته می‌شود) |
| `DE_LLM_REASONING_EFFORT` | none | `reasoning_effort` برای فراخوانی تمیزکاری. اندازه‌گیری روی gateway فعلی: بدون آن ≈۹۵ث تفکر پنهان قبل از اولین توکن، با `none` ≈۴ث (کل استخراج ۳ فاکتور ≈۱۰ث). خالی = ارسال نشود. اگر gateway پارامتر را رد کند (۴۰۰) یک‌بار بدون آن تکرار می‌شود |
| `DE_AGENT_ENABLED` | true | agent راستی‌آزمایی نام‌های حل‌نشده (ابزار جستجوی فقط‌خواندنی؛ فقط پیشنهاد/اعمال‌شده‌ی پرچم‌دار) |
| `DE_AGENT_MAX_ROUNDS` | 4 | دور ابزار برای هر نام (+ یک دور اجباریِ final) |
| `DE_AGENT_MAX_ITEMS` | 12 | نام حل‌نشده‌ی بررسی‌شده در هر سند |
| `DE_AGENT_CONCURRENCY` | 3 | موازی‌سازی agent |
مشترک با پرداختی‌ها: `DP_MOEIN_CREDIT_CODES`، `DP_DEFAULT_UNMATCHED_MOEIN` (= معین پیش‌پرداخت 111904)، `DP_TANHOH_MOEIN`، `DP_LLM_*` (تطبیق نام)، `VOICE_MAX_*`، `STT_*`. ← [../flows/daily-expenses.md](../flows/daily-expenses.md)

### صوت به متن (پیام صوتی چت) — migration `0060`
- `STT_API_BASE_URL` (پیش‌فرض خالی = پیام صوتی غیرفعال؛ endpoint پاسخ 400 می‌دهد) · `STT_API_KEY` (Bearer اختیاری) · `STT_TIMEOUT_SECONDS=120` · `VOICE_MAX_DURATION_SECONDS=300` · `VOICE_MAX_SIZE_MB=25`.
- سرویس مستقل FastConformer (Shenava-Koochik v1.5، هد CTC) در [`services/stt/`](../../services/stt/README.md)؛ کلاینت: `app/providers/stt_provider.py` (الگوی llm_provider). فعلاً روی سرور LAN (10.54.146.1:8765) اجرا است.
- **docker compose:** سرویس `stt` در `docker-compose.prod.yml` پیش‌فرض است (شبکهٔ `app`، مدل bakeشده در `/models/model.nemo`، read_only + non-root) و backend prod با `STT_API_BASE_URL: ${STT_API_BASE_URL:-http://stt:8765}` خودکار به آن وصل می‌شود. در base (dev) پشت `--profile stt` است تا build سنگین torch اختیاری بماند.
- فایل‌های کلیپ: `<upload_dir>/voice/<uuid>.wav` (16kHz mono، مرورگر تبدیل می‌کند).
