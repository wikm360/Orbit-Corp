# پلن: جست‌وجو داخل محتوای فایل‌ها (File Manager)

> وضعیت: **فاز ۰ تا ۲ پیاده‌سازی شده** (دسامبر ۲۰۲۶)؛ فاز ۳ (معنایی) انجام نشده و فعلاً لازم نیست. کد: `app/features/retrieval/content_search.py`، تست: `tests/features/documents/test_file_manager.py` (بخش content search).
> تفاوت پیاده‌سازی با پلن: امتیاز chunk در Python از روی پوشش واژه‌ها حساب می‌شود (نه `ts_rank_cd`؛ آن فقط برای انتخاب کاندیدا است)؛ شباهت trigram در مرحله‌ی تأیید به‌صورت «سهم trigramهای واژه‌ی query» است تا با `<%`ی SQL هم‌جهت باشد؛ حالت «محتوا» فقط محتواست (تصمیم کاربر).
> مرتبط: [flows/document-ingestion.md](flows/document-ingestion.md)، [03-access-control.md](03-access-control.md)، `app/features/retrieval/service.py`، `app/features/documents/chunk_paths.py`.

## هدف
کنار کادر جست‌وجوی File Manager یک **سوییچ دوحالته** باشد:
- **نام فایل** (رفتار فعلی): فقط `Document.filename`.
- **محتوای فایل**: جست‌وجو در متن استخراج‌شده (`document_chunks`) و نمایش «کدام فایل، کدام صفحه، چه عبارتی».

## وضعیت فعلی (از کد)
- `GET /projects/{id}/files/search?q=` فقط `Document.filename ILIKE %q%` (`folder_service.search_documents`). نه normalize فارسی، نه رتبه‌بندی.
- هر chunk این‌ها را دارد: `content`، `search_text` (= `normalize(مسیر + محتوا)`)، `search_tsv` (generated، `simple`)، `chunk_metadata.page`. روی `search_tsv` ایندکس GIN و روی `search_text` ایندکس GIN trigram **از قبل وجود دارد** → **migration لازم نیست**.
- `HybridRetriever` همین منطق (FTS + trigram + RRF) را برای چت دارد، ولی به `conversation_id` و embedding وابسته است و برای File Manager مناسب نیست.
- ⚠️ `search_text` با **مسیر پوشه و نام فایل** شروع می‌شود (برای کمک به چت). پس جست‌وجوی «فقط محتوا» روی آن بدون احتیاط، با نام فایل/پوشه هم match می‌شود.

## فاز ۰ — یکدست‌سازی UI نتایج (✅ انجام شد، فرانت)
علت اختلاف: حالت جست‌وجو یک لیست جدا (`SearchResults`) رندر می‌کرد بدون آیکن/تاریخ/چک‌باکس و بدون لینک روی نام؛ نوار ابزار هم روی `listing` پوشه‌ی باز کار می‌کرد، نه نتایج.
- نتایج با همان `FileTable` رندر می‌شوند (نام کلیک‌پذیر، آیکن، تاریخ، وضعیت، مشاهده/دانلود/تغییر نام/پردازش مجدد). مسیر پوشه زیر نام و دکمه‌ی «نمایش در پوشه» اضافه شده.
- `selectAll` حالا کلیدهای همان چیزی را که دیده می‌شود انتخاب می‌کند؛ انتخاب با هر نتیجه‌ی جدید به سطرهای قابل‌دیدن محدود می‌شود (عملیات روی سطر نامرئی ممکن نباشد).
- بعد از rename/delete/move یا polling، نتایج دوباره گرفته می‌شوند (stale نمی‌مانند). «چسباندن» در حالت جست‌وجو غیرفعال است.

## فاز ۱ — Backend

### API
`GET /projects/{id}/files/search?q=&scope=name|content` (`scope` پیش‌فرض `name` ← سازگار با کلاینت فعلی).
پاسخ `DocumentSearchHit` فیلدهای اختیاری می‌گیرد:
```
document, path,
match: "name" | "content",
score: float | null,
snippets: [{ page: int|null, text: str, highlights: [[start,end], ...] }]   # حداکثر ۳ تا برای هر سند
```
`highlights` به‌صورت offset برمی‌گردد، نه HTML (جلوگیری از XSS؛ فرانت با `<mark>` می‌سازد).

### دسترسی
فقط عضو پروژه (`require_project_access`). `accessible_documents_filter` به `conversation_id` نیاز دارد؛ یک تابع هم‌خانواده **در همان فایل** `retrieval/access_filter.py` اضافه شود (`project_documents_filter(project_id)`: `project_id == X` و `status == READY`)، تا همه‌ی queryهای chunk از یک فایل مجاز بیایند. در [03-access-control.md](03-access-control.md) ثبت شود. اسناد غیر READY قابل جست‌وجوی محتوا نیستند (UI این را بگوید).

### الگوریتم (سه مرحله، بدون فراخوانی مدل/embedding)
1. **آماده‌سازی query**: `normalize` مشترک (ی/ک عربی، ZWNJ، ارقام فارسی→لاتین). عبارت داخل `"..."` = عبارت دقیق؛ بقیه = `query_terms` (stopword و تک‌حرفی حذف). اگر چیزی نماند (فقط stopword) → ۴۰۰ با پیام روشن. حداقل ۲ نویسه.
2. **کاندیدا (در SQL، با ایندکس‌های موجود)**
   - لایه A — AND: `to_tsquery('simple', 't1 & t2 …')` روی `search_tsv` (برای عبارت دقیق `phraseto_tsquery` + بررسی substring روی `search_text`).
   - اگر کمتر از N سند (پیشنهاد ۱۰) پیدا شد → لایه B: OR با حداقل `retrieval_lexical_min_term_hits` (همان تنظیم فعلی).
   - اگر باز هم کم بود و query ≤ `retrieval_trigram_max_terms` → لایه C: trigram (`<%` / `word_similarity`) برای غلط‌های OCR و املایی. (متن OCR فارسی نویزی است؛ این لایه مهم است.)
   - رتبه‌ی chunk: `ts_rank_cd`. با `row_number() OVER (PARTITION BY document_id …)` حداکثر ۳ chunk برتر هر سند، و سقف کل ~۲۰۰ chunk.
3. **تأیید و برش در Python (با خودِ `content`)**: برای هر chunk کاندیدا روی `normalize(content)` (نه `search_text`) دوباره match گرفته می‌شود؛
   chunk‌هایی که فقط با مسیر/نام فایل match شده بودند حذف می‌شوند ← مشکل ⚠️ بالا بدون migration حل می‌شود. همین مرحله snippet می‌سازد: پنجره‌ی ≈۱۶۰ نویسه دور چگال‌ترین خوشه‌ی termها، و offsetهای highlight. چون `normalize` نویسه‌به‌نویسه است (طول عوض نمی‌شود) offsetها مستقیم به متن اصلی برمی‌گردند؛ اگر طول فرق کرد → بدون highlight (fallback امن).
   - **امتیاز سند** = `max(chunk_score) + 0.15·log(1 + تعداد chunk مطابق) + (۰٫۲ اگر همه‌ی termها در یک chunk باشند)`؛ مرتب‌سازی نزولی، سقف ۵۰ سند.

> اگر روی داده‌ی واقعی دیده شد chunkهای «فقط-مسیر» جای chunkهای واقعی را در سقف کاندیدا می‌گیرند، گام بعدی: ستون جدا `body_search_text` (+ backfill) یا ذخیره‌ی طول پیشوند مسیر در `chunk_metadata`. تا زمان اندازه‌گیری، پیچیدگی اضافه نشود.

### حالت معنایی (اختیاری، فاز ۳)
Embedding همه‌ی chunkها هست، ولی هر keystroke یک فراخوانی embedding می‌شود (هزینه/تأخیر). اگر خواستید: سومین گزینه‌ی سوییچ «معنایی» با اجرا فقط روی Enter، با `HybridRetriever` در scope پروژه و شمارش مصرف توکن (`usage_purpose`).

## فاز ۲ — Frontend
- `useFileManager`: state `searchScope: "name" | "content"`؛ `searchFiles(projectId, q, scope, signal)`؛ debounce ۳۰۰ms برای نام و ~۵۰۰ms برای محتوا؛ `AbortController` برای لغو درخواست قبلی؛ حداقل ۲ نویسه برای محتوا.
- UI: segmented switch کوچک کنار کادر («نام | محتوا»)؛ placeholder و پیام «یافت نشد» متناسب با حالت. در حالت محتوا زیر هر نام، snippetها با `<mark>` و برچسب «صفحه N».
- کلیک روی snippet → `DocumentViewerModal` با prop جدید `initialPage` باز شود (الان `activePage` همیشه ۱ است).
- یادداشت زیر لیست: «فقط فایل‌های آماده جست‌وجو می‌شوند؛ N فایل هنوز در حال پردازش است».
- انتخاب سوییچ در `localStorage` یادآوری شود.

## تست
- Backend (`tests/features/documents/test_file_manager.py`، Postgres لازم): نرمال‌سازی (ي/ی، ارقام فارسی)، AND و fallback به OR، عبارت دقیق، تایپوی trigram، **عدم match فقط با نام فایل در scope=content**، فقط READY، پروژه‌ی دیگر دیده نشود، query خالی/فقط stopword → ۴۰۰، حذف/rename → نتیجه‌ی stale نماند.
- Frontend (`tests/file-manager-contract.test.cjs`): query string شامل `scope`؛ رندر snippet؛ باز شدن viewer با صفحه‌ی درست.
- ارزیابی کیفیت: ۲۰–۳۰ پرسش واقعی روی پروژه‌ی واقعی (مثل `tools/retrieval_eval/`) و ثبت زمان p95 (هدف < ۳۰۰ms روی چند ده‌هزار chunk).

## ریسک‌ها
| ریسک | کاهش |
|---|---|
| متن OCR نویزی | لایه‌ی trigram + نمایش snippet تا کاربر خودش تشخیص دهد |
| query سنگین/spam | حداقل طول، سقف ۱۶ term، debounce، abort، `statement_timeout` |
| نشت بین پروژه‌ها | فقط `project_documents_filter` + تست صریح |
| `normalize` طول را عوض کند (نادر) | highlight بدون offset (fallback) |

## تصمیم‌ها
1. حالت «محتوا» فقط محتوا را جست‌وجو می‌کند (تأیید شد).
2. حالت معنایی (فاز ۳) فعلاً لازم نیست.

## بعد از پیاده‌سازی
به‌روزرسانی: `reference/api-endpoints.md` (پارامتر `scope` و فیلدهای جدید)، `03-access-control.md`، `flows/document-ingestion.md`، و `.agents/` فرانت‌اند.
