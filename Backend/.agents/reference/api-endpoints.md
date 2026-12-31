# مرجع API

پیشوند همه‌ی endpointها: `/api/v1` (`API_PREFIX`) مگر `GET /health`. احراز هویت: هدر `Authorization: Bearer <access_token>` مگر ذکر شده. خطاها: `400` درخواست نامعتبر، `401` احراز هویت، `403` دسترسی، `404` یافت نشد، `409` تکراری، `422` اعتبارسنجی pydantic. بدنه‌ی خطا: `{"detail": "..."}`.
مستندات تعاملی Swagger روی `/docs` (در پروداکشن توسط Caddy مسدود).
منطق دسترسی هر مورد: [../03-access-control.md](../03-access-control.md).

## Auth (عمومی مگر `me`)
| متد/مسیر | بدنه | پاسخ |
|---|---|---|
| `POST /auth/register` | `{email, password(8..72), full_name?}` | `TokenResponse` |
| `POST /auth/login` | `{email, password}` | `TokenResponse` |
| `POST /auth/refresh` | `{refresh_token}` | `TokenResponse` (rotation) |
| `POST /auth/logout` | `{refresh_token}` | 204 |
| `GET /auth/me` | — | `UserRead{id,email,full_name,role,created_at}` |
| `GET /auth/me/navigation` | — | `{manages_projects}`: آیا کاربر حافظه‌ی دست‌کم یک پروژه را مدیریت می‌کند (برای نمایش «کارپوشه») |
`TokenResponse = {access_token, refresh_token, token_type:"bearer", user}`.

## Teams / Projects
| endpoint | دسترسی | نکته |
|---|---|---|
| `POST /teams` `{name, description?}` · `GET /teams` | admin | |
| `GET /teams/mine` | لاگین | |
| `DELETE /teams/{id}?preserve_documents=true` | leader همان تیم/admin | همهٔ پروژه‌های تیم و داده‌های وابسته حذف می‌شوند؛ پیش‌فرض اسناد همهٔ پروژه‌ها را به کتابخانه منتقل می‌کند. با `false` اسناد و فایل‌های بدون مرجع هم حذف می‌شوند؛ آرشیو در حال استخراج → 409. پاسخ `{preserved_document_count,deleted_project_count}` |
| `GET /teams/{id}/members` | عضو تیم/admin | `[{user, role}]` |
| `POST /teams/{id}/members` `{user_id, role=member}` | leader/admin (leader شدن: admin) | 204، upsert |
| `DELETE /teams/{id}/members/{user}` | leader/admin (حذف leader: admin) | 204، عضویت پروژه‌ها هم پاک |
| `POST /teams/{id}/projects` `{name, description?, is_private?}` | leader/admin (+ مدیر فضای کاری) | `ProjectRead{id,team_id,name,description,my_permissions,is_private,access}` |
| `DELETE /projects/{id}?preserve_documents=true` | leader همان تیم/admin | پروژه و داده‌های وابسته حذف می‌شوند؛ پیش‌فرض اسناد را بدون حذف chunk/embedding به کتابخانهٔ مشترک فقط‌خواندنی منتقل می‌کند. با `false` اسناد و فایل‌های بدون مرجع هم پاک می‌شوند؛ آرشیو در حال استخراج → 409. پاسخ `{preserved_document_count}` |
| `PUT /projects/{id}/privacy` `{is_private}` | leader همان تیم/admin | `ProjectRead`؛ پروژهٔ خصوصی از `projects.read_all` پنهان می‌شود |
| `GET /teams/{id}/projects` | عضو تیم/admin | فیلتر برای member |
| `GET /projects/mine` · `GET /projects/{id}` | لاگین / عضو پروژه (یا دارندهٔ `projects.read_all` برای پروژهٔ عمومی) | `/mine` پروژه‌های فقط‌خواندنی را هم با `access="read_only"` می‌آورد؛ کتابخانهٔ مشترک برای همهٔ کاربران فقط‌خواندنی است |
| `GET /projects/{id}/members` | عضو پروژه | `[{user, permissions}]` |
| `PUT /projects/{id}/members/{user}/permissions` `{permissions:[…]}` | manager (leader/admin) | عضو با پرمیشن‌های جدید؛ نام ناشناخته 400، غیرعضو 404 |
| `GET /project-permissions` | لاگین‌شده | نام پرمیشن‌های قابل‌واگذاری |
| `PUT /admin/users/{id}/token-limit` `{limit\|null}` · `POST …/token-limit/extend {add}` · `POST …/token-limit/reset` · `GET …/token-usage?days=` | admin/super_admin (admin روی admin ✗، super_admin هدف ✗) | `UserRead` با `token_limit/tokens_used/token_period_start`؛ `/auth/me` هم همین فیلدها را دارد |
| `POST /projects/{id}/members` `{user_id}` · `DELETE …/{user}` | manager | 204 |

## Documents
| endpoint | دسترسی |
|---|---|
| `GET /projects/{id}/documents` | عضو پروژه (لیست تخت همه‌ی اسناد) |
| `GET /projects/{id}/documents/{doc}/file?disposition=` | عضو پروژه (فایل با هدر Content-Disposition inline یا attachment) |
| `GET /projects/{id}/documents/{doc}/download` | عضو پروژه (دانلود مستقیم فایل سند با نام اصلی) |
| `GET /projects/{id}/documents/{doc}/preview` | عضو پروژه (`DocumentPreviewResponse`: صفحات و متن استخراج‌شده / OCR) |
| `POST /projects/{id}/documents` (multipart `file` + اختیاری `folder_id`) | manager |
| `POST /projects/{id}/documents/batch` (multipart `files[]` ≤۲۰ + اختیاری `folder_id`) | manager |
| `POST /projects/{id}/documents/{doc}/retry` | manager (`failed`/`cancelled`/`unsupported` که حالا پشتیبانی می‌شود) |
| `POST /projects/{id}/documents/{doc}/cancel` | manager (فقط `processing`) |
| `PATCH /projects/{id}/documents/{doc}` `{filename}` (تغییر نام؛ 409 اگر نام در همان پوشه هست) | manager |
| `DELETE /projects/{id}/documents/{doc}` | manager (204) |
`DocumentRead{id,filename,content_type,status:processing|ready|failed|cancelled|unsupported,error_message,project_id,conversation_id,folder_id,uploaded_by,created_at}`.
آپلود پروژه: فایل با نوع بدون parser رد نمی‌شود، با `status=unsupported` نگه داشته می‌شود؛ نام نسبی (`a/b/c.pdf`، آپلود پوشه‌ی مرورگر) پوشه می‌سازد؛ نام تکراری در همان پوشه `name (1).ext` می‌شود؛ `.zip/.rar/.7z` به‌جای `document` یک `archive` (`ArchiveImportRead`) برمی‌گرداند که worker داخل `folder_id` باز می‌کند. پاسخ تک‌فایل: `{document|null, archive|null, message}`؛ آیتم batch: `{filename,status,document,archive,error}`.

### File manager (فقط scope پروژه؛ دسترسی همان دسترسی پروژه است، پوشه دسترسی را محدود نمی‌کند)
| endpoint | دسترسی |
|---|---|
| `GET /projects/{id}/files?folder_id=` (بدون `folder_id` = ریشه) | عضو پروژه |
| `GET /projects/{id}/files/search?q=&scope=name\|content` — `name` (پیش‌فرض): نام فایل با مسیر پوشه. `content`: متن داخل فایل‌های READY، رتبه‌بندی‌شده؛ هر نتیجه `match`، `score` و حداکثر ۳ `snippets` (`page`، `text`، `highlights` = offsetهای [start,end) در `text`) دارد. حداقل ۲ نویسه و حداقل یک کلمه‌ی غیرتکراری (فقط stopword = 400)؛ `"عبارت دقیق"` پشتیبانی می‌شود؛ timeout ۵ ثانیه | عضو پروژه |
| `POST /projects/{id}/folders` `{name,parent_id?}` (201؛ 409 نام تکراری) | manager |
| `PATCH /projects/{id}/folders/{folder}` `{name}` | manager |
| `POST /projects/{id}/files/move` `{document_ids,folder_ids,target_folder_id,on_conflict}` | manager |
| `POST /projects/{id}/files/copy` (همان بدنه؛ پوشه‌ها بازگشتی) | manager |
| `POST /projects/{id}/files/delete` `{document_ids,folder_ids}` | manager |
| `POST /projects/{id}/files/retry` · `/files/cancel` `{document_ids,folder_ids}` | manager |
| `DELETE /projects/{id}/archives/{archive}` (حذف رکورد آرشیو تمام‌شده/ناموفق؛ 400 اگر هنوز در حال باز شدن) | manager (204) |
`FolderListing{folder_id,breadcrumb[FolderRead],folders[{folder,status_counts{status:n} (بازگشتی روی زیرشاخه‌ها)}],documents[DocumentRead],archives[ArchiveImportRead]}`؛ `ArchiveImportRead{id,folder_id,filename,status:extracting|done|failed,error_message,total_files,imported_files,skipped_files,failed_files[{path,error}],created_at,finished_at}`. `BulkResult{count,skipped}`.
`on_conflict`: `fail` (پیش‌فرض) ← 409 بدون هیچ تغییری؛ `rename` ← `name (n)`. مقصد `null` = ریشه. انتقال پوشه به داخل خودش/زیرشاخه‌اش 400. آیتم پروژه‌ی دیگر 404. move فقط `folder_id`/`filename` را عوض می‌کند (بدون پردازش مجدد)؛ copy سند READY را با کپی chunk بدون OCR/embedding می‌سازد.

## Memory (manager)
`GET|POST /projects/{id}/memories` · `PATCH|DELETE /projects/{id}/memories/{mid}`. `ProjectMemoryRead{id,project_id,created_by_user_id,fact_text,category,confidence_score,is_verified,created_at,updated_at}`.

## Chat
| endpoint | کار |
|---|---|
| `GET /chat/runtime-settings` | تنظیم مؤثر قابل‌نمایش چت، از جمله `forced_reasoning_effort`؛ null یعنی انتخاب با کلاینت است |
| `POST /chat` `{message, conversation_id?, reasoning_effort?}` | چت شخصی: turn را در پس‌زمینه شروع می‌کند و پاسخ SSE آن را دنبال می‌کند؛ 409 اگر هنوز پاسخ می‌دهد ([../flows/chat-personal-sse.md](../flows/chat-personal-sse.md)). مقدار env غیرخالی انتخاب درخواست را override می‌کند |
| `GET /chat/conversations/{id}/stream?message_id=<uuid>` | اتصال دوباره به پاسخ در حال تولید: `snapshot` سپس رویدادهای زنده تا `done` (فقط مالک) |
| `POST /chat/conversations/{id}/stop` | توقف پاسخ در حال تولید، متن جزئی حفظ می‌شود → `{stopped: bool}` (فقط مالک) |
| `POST /chat/conversations` · `GET /chat/conversations` | ساخت / لیست (هر مورد `has_active_turn`) |
| `GET /chat/conversations/{id}` | `ConversationDetail` (با `messages`) |
| `PATCH /chat/conversations/{id}` `{linked_project_id (الزامی, nullable), title?}` | |
| `GET /chat/conversations/{id}/messages?after=<uuid>` | catch-up |
| `POST /chat/conversations/{id}/messages` `{content, reasoning_effort?}` | پیام گروهی (فقط group)؛ برای پاسخ AI، effort درخواست استفاده می‌شود مگر env آن را اجبار کرده باشد |
| `GET /chat/conversations/{id}/documents` | وضعیت اسناد گفتگو |
| `GET /chat/conversations/{id}/documents/{doc}/file` و `/download` و `/preview` | دسترسی گفتگو (فایل/دانلود/پیش‌نمایش) |
| `POST /chat/conversations/{id}/documents` · `/documents/batch` | آپلود سند گفتگو |
| `POST /chat/conversations/{id}/voice` (multipart: `file` WAV 16k mono, `duration_seconds`, `peaks`, `reasoning_effort?`) | پیام صوتی: STT همگام و ذخیره به‌عنوان Message با `content`=transcript → `VoiceMessageResponse{message, turn_started, assistant_message_id?}`. شخصی: turn بعد از ذخیره شروع می‌شود (attach با `GET …/stream`)؛ گروهی: مثل متن فقط با trigger. `enforce_quota` دارد. STT failure → پیام با `transcription_status=failed` ذخیره می‌شود (retry پایین). |
| `GET /chat/conversations/{id}/messages/{mid}/audio` | پخش کلیپ صوتی (audio/wav)؛ پیام باید متعلق به همان گفتگو و دارای `audio_path` باشد |
| `POST /chat/conversations/{id}/messages/{mid}/transcribe` | retry ترنسکرایب؛ فقط sender؛ شخصی: در صورت نبود turn فعال، turn شروع می‌شود؛ گروهی: broadcast `message_updated` |
| `WS /chat/conversations/{id}/ws?token=<access>` | رویدادهای زنده |
`MessageRead{id,sender_type,sender_id,content,sources:[SourceCitation],artifacts:[dict],attachments:[{id,filename,content_type,status,error_message,created_at}],contains_financial,unverified_numbers?,reply_to_message_id,created_at,status,steps?,audio_path?,audio_duration_seconds?,audio_peaks?,transcription_status?}` (فیلدهای audio فقط پیام صوتی؛ content همان transcript است) — `status` ∈ `generating|completed|failed|stopped`؛ پیام `generating` متن جزئی را دارد. `ConversationRead{…,has_active_turn}`.

`GET /chat/conversations/{cid}/generated-files/{fid}` — دانلود Excel ساخته‌شده توسط دستیار (دسترسی گفتگو؛ 403 اگر فایل داده‌ی مالی دارد و کاربر مجوز حسابداری ندارد؛ 404 اگر متعلق به این گفتگو نیست). artifact متناظر: `{type:"generated_file",version,file_id,filename,size_bytes,sheets:[{name,rows,columns}]}`.

**پیوست‌های پیام:** آپلود چت (`POST …/documents[/batch]`) فایل را «ارسال‌نشده» می‌گذارد (`DocumentRead.message_id = null`). ارسال پیام با `attachment_ids` آن را به همان پیام کاربر وصل می‌کند: `POST /chat` `{conversation_id, message?, attachment_ids?}`، `POST …/messages` `{content?, attachment_ids?}`، `POST …/voice` فیلد فرم `attachment_ids` (آرایه‌ی JSON). متن **یا** پیوست الزامی است (422). فقط فایل ارسال‌نشده‌ی خود کاربر در همین گفتگو پذیرفته می‌شود (وگرنه 400 و هیچ چیز ذخیره نمی‌شود)؛ `POST /chat` با پیوست به `conversation_id` نیاز دارد. حذف فایل ارسال‌نشده: `DELETE /chat/conversations/{id}/documents/{document_id}` (فقط آپلودکننده؛ ارسال‌شده → 409). سقف هر پیام ۱۰۰۰ فایل. وصل‌شدن به پیام دسترسی را عوض نمی‌کند: فایل همچنان در کل گفتگو خواندنی است.
`SourceCitation{document_id,document_filename,chunk_index,snippet,score,page?}`.

### رویدادهای SSE (`POST /chat` و `GET …/stream`)
`start{conversation_id,title,message_id}` · `snapshot{message_id,content,artifacts,steps,status}` (فقط `GET …/stream`) · `status{status,tool?,args?}` · `delta{content}` · `artifact{artifact}` · `done{sources,artifacts,message_id,unverified_numbers,status}` · `idle{}` (`GET …/stream` وقتی چیزی در حال اجرا نیست).

### رویدادهای WebSocket
`message{message}` · `message_updated{message}` (جایگزینی درجا؛ فعلاً فقط retry ترنسکرایب) · `assistant_start{reply_to_message_id}` · `assistant_status{reply_to_message_id,status,tool?,args?}` · `assistant_delta{reply_to_message_id,delta}` · `conversation_updated{conversation_id,title}` · `document_status{document_id,status,filename}`.
جزئیات: [../flows/chat-group-ws.md](../flows/chat-group-ws.md).

### artifact: `sql_result` (نسخه ۱)
```json
{
  "type": "sql_result", "version": 1,
  "query_id": "<uuid db_query_logs>", "question": "…", "sql": "SELECT …",
  "columns": [{"name": "fiscal_year", "kind": "text"}, {"name": "net_pay", "kind": "money"}],
  "rows": [[1404, 123456789]],
  "row_count": 1234, "rows_fetched": 500, "rows_shown": 100, "total_exact": true,
  "truncated": true, "duration_ms": 820, "executed_at": "2026-10-10T08:00:00+00:00",
  "data_as_of": {"<کلید فارسی ai.data_freshness>": "<مقدار>"}, "currency": "IRR"
}
```
`kind ∈ money|ratio|number|date|text` (تعیین نحوه‌ی فرمت در کلاینت). `row_count` تعداد کل واقعی نتیجه است وقتی `total_exact`.

## Accounting DB (`/accounting-db`)
| endpoint | دسترسی |
|---|---|
| `POST /queries/{id}/feedback` `{feedback:-1..1, note?}` | دسترسی مالی + (صاحب log یا admin) |
| `GET /queries/{id}/export?format=xlsx\|csv` | دسترسی مالی + (صاحب log یا admin) |
| `GET /queries/{id}/rows?offset=&limit=` | صفحه‌بندی ردیف‌های ذخیره‌شدهٔ نتیجه (بدون اجرای مجدد SQL؛ تا پایان TTL) — دسترسی مالی + (صاحب log یا admin) |
| `GET /queries?limit&offset&status` · `GET /queries/stats` | admin **با** دسترسی مالی (`require_accounting_admin`) |
| `POST /hints/ingest` · `GET /freshness` | admin |
`DbQueryStats{total_queries,successful_queries,rejected_queries,error_queries,positive_feedback,negative_feedback,avg_duration_ms}`؛ `IngestResponse{total,unchanged,embedded,stored_without_embedding,deleted}`.

## Rahkaran backup sync (`/admin/rahkaran-backups`)
| endpoint | دسترسی |
|---|---|
| `GET /sync-status` | admin؛ آخرین بررسی، آخرین restore و آخرین بررسی موفق، `config` زمان‌بندی، `next_check_at` (تخمینی)، `overdue`، `data_as_of` (کارت پنل مدیریت؛ جزئیات در [flows/rahkaran-backup-sync.md](../flows/rahkaran-backup-sync.md)) |
| `GET /sync-runs?limit=&offset=` | admin؛ تاریخچه‌ی صفحه‌بندی‌شده‌ی کشف/انتقال/restore بکاپ‌ها |

## Budget Dashboard (`/budget-dashboard`) ← [flows/budget-dashboard.md](../flows/budget-dashboard.md)
| endpoint | دسترسی |
|---|---|
| `GET /budget-dashboard?fiscal_year=&from_month=1..12&to_month=1..12` | دسترسی مالی؛ عملکرد بازه با بودجه‌ی تعدیل‌شده بر مبنای تحقق درآمد عملیاتی |
| `GET /budget-dashboard/fiscal-years` | دسترسی مالی؛ سال‌های مالی + `is_current` (پیش‌فرض سلکتور) |
| `GET /budget-dashboard/budgets?fiscal_year=` | دسترسی مالی + `budget_management_access`؛ فهرست نسخه‌ها |
| `POST /budget-dashboard/budgets/import?fiscal_year=&approval_date=` | multipart xlsx، draft + کنترل جمع‌ها؛ مجوز مدیریت بودجه. سال مالی فایل از هدر «منتهی به …/06/xx» شیت 7/15 استخراج و با `fiscal_year` مقایسه می‌شود (ناهم‌خوان → 400). تاریخ تصویب از جمله‌ی «… به تصویب هیئت مدیره …» شیت جلد/1 خوانده می‌شود؛ `approval_date` فقط fallback فایل‌های بدون این جمله است. |
| `POST /budget-dashboard/budgets/{id}/approve` | تأیید baseline یا ثبت نسخه‌ی اصلاحی؛ مجوز مدیریت بودجه |
| `GET/PUT /budget-dashboard/period-inputs?fiscal_year=` | ورودی‌های دستی ماهانه (تعداد نفرات، درآمد/هزینه‌ی عملیاتی ثبت‌نشده)؛ مجوز مدیریت بودجه. جزئیات: flows/budget-dashboard.md |
| `DELETE /budget-dashboard/budgets/{id}` | حذف نسخه در هر وضعیتی (به‌همراه ردیف‌ها؛ حذف baseline یعنی داشبورد موقتاً بدون بودجه‌ی مبنا)؛ مجوز مدیریت بودجه |

## Project Dashboard (`/project-dashboard`) ← [flows/project-dashboard.md](../flows/project-dashboard.md)
| endpoint | دسترسی |
|---|---|
| `GET /project-dashboard?fiscal_year=&from_month=1..12&to_month=1..12` | دسترسی مالی؛ درآمد/هزینه/سود ناخالص هر پروژه‌ی (قرارداد `66xxxx`) بازه + ردیف‌های تطبیق با داشبورد بودجه + جمع کل |
| `GET /project-dashboard/{code}/documents?fiscal_year=&from_month=&to_month=&kind=&q=&sort=&offset=&limit=` | دسترسی مالی؛ ریز اسناد درآمد/هزینهٔ پروژه، جدیدترین اول، با جمع کل مجموعهٔ فیلترشده (← flows/project-dashboard) |
| `GET /project-dashboard/{code}?fiscal_year=&from_month=&to_month=` | دسترسی مالی؛ جزئیات یک پروژه (`code` = `^66\d{4}$`): ارقام بازه، روند ۱۲ ماه، ترکیب هزینه، سابقه‌ی سال‌ها؛ 404 اگر دیتایی نباشد |

## Admin (`require_admin`)
`GET /admin/capabilities` (admin+؛ registry قابلیت‌ها) · `PUT /admin/users/{id}/capabilities/{key}` `{enabled}` (super_admin؛ مثل `projects.read_all`؛ کلید ناشناخته 404، نقش ضمنی 400) · `GET /admin/projects` (admin+؛ همهٔ پروژه‌ها با تیم و `is_private`) · `GET|POST /admin/users/{id}/grants` · `DELETE /admin/users/{id}/grants/{grant_id}` (گرانت محدوده‌دار `projects.read`) · `GET|POST /admin/presets` · `PUT|DELETE /admin/presets/{id}` · `POST /admin/presets/{id}/apply` · `POST /admin/capabilities/{key}/bulk` (نوشتن: super_admin) · `GET /admin/users` · `POST /admin/users` · `PATCH /admin/users/{id}/role` `{role}` (super_admin) · `POST /admin/impersonate/{user_id}` (super_admin؛ ورود بدون پسورد به حساب هر کاربر با ثبت impersonator در JWT) · `POST /admin/stop-impersonation` (بازگشت به حساب مدیریت اصلی و صدور توکن‌های مجدد super_admin) · `PUT /admin/users/{id}/accounting-access` `{enabled}` (super_admin) · `PUT /admin/users/{id}/budget-management-access` `{enabled}` (super_admin؛ هدف super_admin → 400؛ نیازمند accounting access) · `PUT /admin/users/{id}/technical-office-access` `{enabled}` (super_admin) · `PUT /admin/users/{id}/daily-payments-access` `{enabled}` (super_admin) · `POST /admin/users` فیلد اختیاری `accounting_access` (فقط super_admin) · `PUT /admin/users/{id}/workspace-access` `{enabled}` (super_admin) · `GET /teams/directory/users` (admin یا دارنده‌ی workspace_access) · `PUT /admin/users/{id}/user-management-access` `{enabled}` (super_admin) · `GET /admin/documents?limit=&offset=&q=` (صفحه‌بندی سمت سرور + جست‌وجوی نام فایل؛ پاسخ `{items,total}`).

**مدیریت کاربران (دسترسی واگذارشده، `/user-management`)** — dependency: `require_user_management_access` (super_admin یا فلگ؛ ادمین بدون فلگ 403): `GET /user-management/users` (هر کاربر + `manageable` برای فراخواننده) · `POST /user-management/users` `{email,password(8..72),full_name}` (نقش همیشه `user`؛ ایمیل تکراری 409) · `PATCH /user-management/users/{id}` `{email?,full_name?}` · `POST /user-management/users/{id}/reset-password` `{password}` (204؛ refresh tokenهای هدف باطل می‌شوند) · `DELETE /user-management/users/{id}` (204؛ حذف خود 400).
داشبورد بازرس دیداری و متنی: `/db-admin/ocr-inspector` و `/admin/ocr-inspector` شامل:
- بازرسی دیداری OCR و برش‌ها (`/api/v1/admin/ocr-debug/*`)
- بازرسی متنی اسناد و صفحات، تصویر رندرشده صفحه و پردازش مجدد با OCR (`/api/v1/admin/documents-inspect/list`، `GET /documents-inspect/{id}`، `GET /documents-inspect/{id}/page-image/{page}`، `POST /documents-inspect/{id}/reprocess`، `POST /admin/documents/{id}/reprocess-fresh`)
- راهنمای لاگ‌های زنده Agent و RAG

## بکاپ دیتابیس (Admin)
`POST /admin/backup/export` — دانلود فایل `.dump` از دیتابیس؛ اگر کانتینر Postgres در دسترس باشد `pg_dump` داخل همان کانتینر اجرا می‌شود تا نسخه‌ی client با server هماهنگ باشد، وگرنه client سیستم استفاده می‌شود. پاسخ: `application/octet-stream`.
پنل مدیریت از jobهای بکاپ استفاده می‌کند: `POST /admin/backup/export/jobs` شروع، `GET /admin/backup/export/jobs/{job_id}` وضعیت/گزارش/حجم/پیشرفت تقریبی جدول جاری، و `GET /admin/backup/export/jobs/{job_id}/download` دریافت فایل آماده. dump در `DATABASE_BACKUP_DIR` (در Compose: پوشه‌ی دائمی host `data/database-backups/`) نگه داشته می‌شود و دانلود از API آن را پاک نمی‌کند؛ برای همین در صورت قطع شبکه می‌توان با SSH/SCP برداشتش. درصد کل و ETA دقیق قابل محاسبه نیست؛ شمارنده و ETA فقط برای `COPY` جدول جاری تخمینی است. وضعیت job در Redis تا ۲۴ ساعت می‌ماند.
`POST /admin/backup/import` — آپلود فایل `.dump` و restore دیتابیس (`pg_restore`). **این عملیات دیتابیس موجود را پاک و بازسازی می‌کند.** فقط super_admin.

## بکاپ دیتابیس (Admin)
`POST /admin/backup/export` — دانلود فایل `.dump` از دیتابیس؛ اگر کانتینر Postgres در دسترس باشد `pg_dump` داخل همان کانتینر اجرا می‌شود تا نسخه‌ی client با server هماهنگ باشد، وگرنه client سیستم استفاده می‌شود. پاسخ: `application/octet-stream`. فقط super_admin.
پنل مدیریت از `POST /admin/backup/export/jobs`، `GET /admin/backup/export/jobs/{job_id}` و `GET /admin/backup/export/jobs/{job_id}/download` استفاده می‌کند تا مرحله، لاگ، حجم و پیشرفت تقریبی جدول جاری را نمایش دهد. فایل در پوشه‌ی host باقی می‌ماند و download آن را پاک نمی‌کند؛ راه‌اندازی و دریافت SCP در [runbook](../ops/runbook.md) است. ETA کل در دسترس نیست.
`POST /admin/backup/import` — آپلود فایل `.dump` و restore دیتابیس (`pg_restore`). **این عملیات دیتابیس موجود را پاک و بازسازی می‌کند.** فقط super_admin.

## پنل مدیریت دیتابیس (SQLAdmin)
مسیر `/db-admin`: پنل تعاملی وب برای مشاهده و مدیریت کامل جداول دیتابیس (مشابه Django Admin برای Users, Teams, Projects, Documents, Chunks, Messages, Conversations, QueryLogs, SchemaHints).
احراز هویت: مبتنی بر Session با ایمیل و رمز عبور؛ منحصراً برای نقش‌های `super_admin` و `admin` (CEO).

## سلامت
`GET /health` → `{"status":"ok"}` (بدون احراز؛ خارج از `/api/v1`؛ healthcheck کانتینر از آن استفاده می‌کند).

## ناسازگاری‌های شناخته‌شده‌ی قرارداد
- فرانت قبلاً با مسیرهای قدیمی (`/documents`, `/admin/teams`, `sender_type` جدید, refresh token, چت گروهی) هماهنگ نبود؛ وضعیت فعلی هماهنگی را در `../Frontend` بررسی کنید (نیاز به تأیید).
- وضعیت `agent_activity.status = querying_database` را کلاینت باید بشناسد.

## volume-reports (فقط با `VOLUME_REPORT_ENABLED=true`)
پیشوند `/api/v1/volume-reports`؛ همه `get_current_user_context`. دسترسی: عضو پروژه‌ی گزارش (یا leader تیم والد/admin)؛ تنظیمات نوشتنی فقط admin یا leader. اعداد رشته‌ی دسیمال. شرح فازها: [../flows/volume-report.md](../flows/volume-report.md).

| مسیر | شرح |
|---|---|
| `GET /{id}/plan-vs-actual?group_by=` · `GET /{id}/results?basis=` | مقایسه‌ی پیش‌بینیِ دوره‌ی قبل با واقعیِ این گزارش (+`next_plan`)؛ `basis` = actual یا planned |
| `POST /` · `GET /?project_id=&status=` · `GET/DELETE /{id}` | ساخت draft، فهرست، جزئیات (+`issues`)، حذف هر گزارش به‌جز processing (409) |
| `PUT /{id}/files` | `{files:[{document_id, company_id}]}` → `suggested_company` هر فایل |
| `POST /{id}/run` · `POST /{id}/continue` · `POST /{id}/recompute` · `GET /{id}/progress` | اجرا (202، صف جدا)، دور بعد پس از پاسخ، محاسبه‌ی مجدد، polling |
| `GET /{id}/activity?after_id=&limit=` | تاریخچه‌ی فعالیت job (قدیمی‌ترین اول) + `status`/`progress`؛ با `after_id` = آخرین `id` دریافتی poll می‌شود |
| `GET /{id}/sources` | `sheet_log` و هشدارها به‌تفکیک فایل |
| `GET /{id}/questions?status=` · `POST …/{qid}/answer` · `POST …/{qid}/skip` | کارت‌ها |
| `GET /{id}/review/groups?state=` · `POST /{id}/review/confirm` | تأیید/اصلاح گروهی |
| `GET /{id}/results?group_by=holding\|company\|site&include=other,problems,nonphysical` · `GET /{id}/lines` · `GET /{id}/trace` | نتایج و drill-down |
| `POST /{id}/publish` · `POST /{id}/reopen` · `GET /{id}/export?format=xlsx\|csv` | انتشار (قفل strict/warn)، نسخه‌ی جدید، export |
| `GET /{id}/weekly-pack` · `POST /{id}/weekly-pack/generate` · `GET /{id}/weekly-pack/download?format=pdf\|xlsx` | بسته‌ی گزارش هفتگی خودکار (فاز ۱): وضعیت و شناسنامه‌ی زمان دریافت فایل‌ها، تولید/بازتولید دستی، دانلود PDF مدیریتی و اکسل ۵شیته؛ فقط عضو پروژه (403) |
| `GET /catalog` | آیتم‌های فعال (هر کاربر) |
| `GET /insights?project_id=&weeks=8\|12\|26` | داشبورد پایش سه‌سطحی: چراغ‌راهنمای آخرین گزارش پردازش‌شده + روند هفتگی + بایاس پیش‌بینی + تابلوی علل؛ فقط عضو پروژه (403)؛ بدون گزارش 404 |
| `GET/POST/PUT /settings/{items,lexicon,companies,sites,conversions}` · `GET/POST /settings/item-rules` · `PUT/DELETE /settings/item-rules/{id}` · `GET /settings/decisions[/similar]` · `POST /settings/decisions/{id}/revoke` | تنظیمات (GET برای همه؛ نوشتن و تصمیم‌ها admin/leader) |
| `GET /settings/thresholds` · `PUT /settings/thresholds` | آستانه‌های مدیریتی چراغ‌راهنما/هشدار (فاز ۰): GET هر کاربر لاگین‌شده؛ PUT فقط admin/leader؛ merge روی پیش‌فرض‌ها (`service.DEFAULT_THRESHOLDS`) |

## data-lab (فقط با `DATA_LAB_ENABLED=true`) ← [flows/data-lab.md](../flows/data-lab.md)
پیشوند `/api/v1/data-lab`. خواندن: `data_lab.view` یا `data_lab.analyst`؛ تغییر: فقط `data_lab.analyst` (وگرنه 403). با فلگ خاموش router ثبت نمی‌شود (404).

| مسیر | کار |
|---|---|
| `GET /status` | `{enabled, can_analyze}`؛ probe فرانت |
| `GET /companies` · `GET /coverage` | شرکت‌ها؛ خلاصه‌ی «هفته × شرکت» + شیت‌های نیازمند بررسی |
| `GET /files?company_id&status&q&limit&offset` · `GET /files/{id}` | فهرست `{total, items}`؛ فایل با همه‌ی شیت‌ها، وضعیت و تطبیق |
| `POST /files` (multipart `files`، اختیاری `company`, `period_start`, `period_end`) | 201؛ برای هر فایل `accepted|duplicate|rejected` |
| `POST /files/import-volume-reports` | بازخوانی فایل‌های موجود گزارشات حجم `{queued, existing, skipped}` |
| `PATCH /files/{id}` · `POST /files/{id}/reprocess` (202) · `DELETE /files/{id}` | اصلاح شرکت/دوره؛ خواندن دوباره؛ حذف با داده‌ها |
| `GET /sheets/{id}/source` · `GET /sheets/{id}/records` | «دیدن منبع»: گرید + بلوک‌ها؛ fact‌های استخراج‌شده |

## commerce (فقط با `COMMERCE_ENABLED=true`) ← [flows/commerce.md](../flows/commerce.md)
زیر `/commerce`: `products`, `parties`, `products/{id}/ledger`, `purchases`, `sales`, `stock`, `lots`, `doc-number`, `export/{kind}`. خواندن `commerce.read`، تغییر `commerce.write`.

## technical-office (فقط با `TECHNICAL_OFFICE_ENABLED=true`)
پیشوند `/api/v1/technical-office`؛ دسترسی هر مسیر با capability خواندن/نوشتن همان بخش کنترل می‌شود؛ `write` خواندن را هم می‌دهد. دسترسی legacy `technical_office` همچنان full access می‌دهد. با فلگ خاموش کل router ثبت نمی‌شود (404). لیست‌ها `limit/offset` با پاسخ `{items,total}`؛ اعداد رشته‌ی دسیمال. جزئیات: [../flows/technical-office.md](../flows/technical-office.md).

| مسیر | شرح |
|---|---|
| `GET /contracts?q=&province=&employer=&contractor_company=&discipline=&executive_field=&supervisor=&status=a,b&amount_min=&amount_max=&date_from=&date_to=&order_by=&order=` | لیست قراردادها؛ فیلترهای متنی «شامل»، `q` روی شماره/پروژه/عنوان/پیمانکار، `order_by` whitelist (`created_at` دیفالت، `display_name`، `contract_no`، `contractor_company`، `province`، `employer`، `amount`، `status`، `contract_date`، `duration_months`…)؛ پاسخ `summary` (تعداد به تفکیک وضعیت + جمع مبلغ **کل فیلتر**) هم دارد. جزئیات: flows/technical-office.md |
| `GET /contracts/facets` | مقدارهای موجود استان/کارفرما/پیمانکار/رشته/زمینه/نظارت برای dropdown فیلتر |
| `POST /contracts` · `GET/PATCH/DELETE /contracts/{id}` | CRUD؛ GET جزئیات شامل `statement_count` و جمع ناخالص/خالص قطعی‌ها؛ تکراری `(contract_no, contractor_company)` 409؛ حذف cascade |
| `GET /contracts/{id}/income-summary` | جمع‌های تجمعی درآمد (ناخالص، بستانکاری، تعداد؛ تفکیک draft/final) |
| `GET /statements?contract_id=&type=a,b&is_final=&q=&statement_no=&contract_no=&project_name=&contractor_company=&approval=&amount_min=&amount_max=&period_from=&period_to=&order_by=&order=` | لیست سراسری صورت‌وضعیت‌ها + اطلاعات والد؛ `approval` = `pending`/`pending_contractor`/`pending_consultant`/`pending_employer`/`approved`؛ `order_by` whitelist (`created_at` دیفالت، `statement_no`، `amount`، `type`، `is_final`، `period_from`، `period_to`، `project_name`، `contract_no`، `contractor_company`) و `order` = `asc`/`desc`؛ نامعتبر → 400؛ پاسخ `summary` روی کل فیلتر |
| `GET /statements/grouped?contract_id=&type=&is_final=&q=&order_by=&order=&limit=&offset=` | نمای گروهی صفحه‌ی صورت‌وضعیت‌ها: ردیف‌ها قراردادهای دارای حداقل یک صورت‌وضعیتِ منطبق‌اند (صفحه‌بندی روی قرارداد، `total` = تعداد قرارداد) و هر ردیف `contract` + `statement_count` + `statements_amount` + `statements` (فقط منطبق‌ها، با ترتیب انتخابی) دارد. فیلد `summary` جمع/تعدادِ **کلِ مجموعه‌ی فیلترشده** (مستقل از limit/offset) است: تفکیک قطعی/غیرقطعی + `by_type` (هر سه نوع همیشه حاضرند) |
| `GET /contracts/{id}/statements?type=&is_final=&q=&order_by=&order=` · `POST /contracts/{id}/statements` | لیست/ساخت ذیل قرارداد؛ لیست دیفالتش از آخرین به اولین است؛ تکراری `(contract_id, type, statement_no)` 409؛ تایید بدون تاریخ → تاریخ همان لحظه |
| `PATCH/DELETE /statements/{id}` | ویرایش/حذف صورت‌وضعیت |
| `GET /incomes?statement_id=&contract_id=&workflow_status=a,b&q=&letter_no=&contract_no=&project_name=&contractor_company=&statement_type=&gross_min=&gross_max=&net_receivable_min=&net_receivable_max=&date_from=&date_to=&order_by=&order=` | لیست سراسری ثبت درآمد + اطلاعات والد؛ `q` روی نامه/صورت‌وضعیت/قرارداد/پروژه/پیمانکار؛ `order_by` whitelist (`created_at`، `letter_no`، `letter_date`، `gross_amount`، `net_paid_amount`، `vat_amount`، `net_receivable_amount`، `workflow_status`، `statement_type`، `project_name`…)؛ پاسخ `summary` روی کل فیلتر |
| `POST /incomes/bulk-workflow` `{income_ids, action: finalize\|unfinalize}` | تأیید نهایی/بازگشت گروهی (حداکثر ۲۰۰)؛ `{updated, missing}` |
| `GET /statements/{id}/incomes` · `POST /statements/{id}/incomes` | لیست/ساخت نامه؛ مبلغ کسرها محاسبه/override می‌شوند؛ `cumulative_gross_before` اسنپ‌شات ساخت |
| `PATCH/DELETE /incomes/{id}` | ویرایش (کسرهای overrideنشده با تغییر gross/نرخ بازمحاسبه) / حذف |
| `PUT /incomes/{id}/attachment` (multipart `file`) · `GET /incomes/{id}/attachment` · `DELETE /incomes/{id}/attachment` | بارگذاری/جایگزینی، نمایش PDF/تصویر یا دانلود، و حذف پیوست اختیاری یکتای درآمد؛ سقف فایل `MAX_UPLOAD_SIZE_MB`؛ مشخصات پیوست در پاسخ‌های Income می‌آید |
| `POST /incomes/{id}/finalize` · `POST /incomes/{id}/unfinalize` | تأیید نهایی ✓ / بازگرداندن به پیش‌نویس |
| `GET /incomes/{id}/letter.pdf` | کاربرگ ثبت درآمد (Playwright/Chromium، RTL) با نام فایل `income-letter-{letter_no|id}.pdf` |
| `GET /contracts/export?format=csv\|xlsx&…` · `GET /statements/export?…` · `GET /incomes/export?…` | خروجی با همان فیلترهای لیست؛ CSV با BOM و سرستون‌های فارسی هم‌قالب ایمپورت |
| `POST /import/contracts?dry_run=` · `POST /import/statements?dry_run=` · `POST /import/incomes?dry_run=` | multipart؛ `dry_run=true` پیش‌فرض → گزارش جدید/تکراری/خطادار + تطبیق پروژه. ورودی درآمد (HTML-as-.xls اکسل شرکت، XLSX/CSV) هر ردیف را با هویت «پروژه + نوع + شماره» به صورت‌وضعیتِ موجود وصل می‌کند (شباهت ≥۰٫۹) و هرگز صورت‌وضعیت/قرارداد نمی‌سازد؛ کسرها با نرخ‌های پیش‌فرض محاسبه می‌شوند |
| `GET /import/template/{contracts\|statements\|incomes}?format=csv\|xlsx` | قالب نمونه با سرستون‌های فارسی + ردیف راهنما |

### واگذاری دسترسی (در router ادمین)
`PUT /admin/users/{user_id}/capabilities/{key}` برای شش کلید `technical_office.{contracts|statements|incomes}.{read|write}` — فقط super_admin؛ write شامل read همان بخش است. `GET /admin/capabilities` فهرست را به UI می‌دهد و `/auth/me.capabilities` قابلیت‌های مؤثر را برمی‌گرداند. `PUT /admin/users/{user_id}/technical-office-access {enabled}` همچنان alias سازگار برای full access است؛ هدف super_admin → 400. migration `0073` دسترسی‌های قبلی را به هر شش capability منتقل می‌کند. مسیرهای write شامل mutation/import/finalize/پیوست هستند؛ export/PDF/attachment GET در سطح read قرار دارند؛ حذف قرارداد نیازمند write هر سه بخش است.

## daily-expenses (فقط با `DAILY_EXPENSES_ENABLED=true`)
پیشوند `/api/v1/daily-expenses`؛ همه‌ی مسیرها `require_daily_payments_access` (همان permission مستقل پرداختی‌ها؛ در service هم دوباره چک می‌شود)؛ batch فقط برای سازنده/ادمین (غیرمالک = 404). جزئیات و قواعد: [../flows/daily-expenses.md](../flows/daily-expenses.md).
| مسیر | کار |
|---|---|
| `POST /` `{transcript?, default_project_name?}` · `GET /` · `GET /{id}` · `PUT /{id}` | ساخت/فهرست/جزئیات (فاکتورها + اقلام)/ویرایش رونوشت، پروژه‌ی پیش‌فرض و فیلدهای مشتق (`voucher_date`, `sub_number`, `header_description` → override) |
| `POST /{id}/voice` (multipart: `file` WAV 16kHz، `duration_seconds`) | STT مشترک چت؛ متن به رونوشت اضافه می‌شود (سقف `VOICE_MAX_*`) |
| `POST /{id}/analyze` (202) · `POST /{id}/run` (202) · `GET /{id}/job?after_seq=` · `POST /{id}/cancel` | job پس‌زمینه (پیشرفت/لاگ/لغو)؛ run بدون مبلغ/معین هزینه → 400 |
| `PUT /{id}/entries/{eid}` · `DELETE /{id}/entries/{eid}` | اصلاح فاکتور: مبلغ/تاریخ/نام/نوع، `expense_moein` (+`remember_category`)، `level4_code`، `project_code`، `accept_suggestion`، `accept_project_suggestion`، `confirm_match` |
| `POST /aliases` | alias شخص (مشترک با پرداختی‌ها) |
| `GET /settings/moeins` · `PUT /settings/moeins/{sl_code}` | کاتالوگ معین‌های هزینه (`short_label`, `l5_kind`, `enabled`) |
| `GET /{id}/export` | xlsx ۵۰ ستونی؛ هدرها `X-Line-Count X-Debit-Total X-Credit-Total X-Balanced` |

## daily-payments (فقط با `DAILY_PAYMENTS_ENABLED=true`)
پیشوند `/api/v1/daily-payments`؛ **همه** مسیرها `Depends(require_daily_payments_access)` دارند (permission مستقل `daily_payments_access`، نه `can_use_accounting`؛ در service هم دوباره چک می‌شود) و batch فقط برای سازنده و ادمین‌هاست (غیرمالک = 404). با فلگ خاموش کل router ثبت نمی‌شود (404). جزئیات و قواعد R1–R12: [../flows/daily-payments.md](../flows/daily-payments.md).

| مسیر | شرح |
|---|---|
| `POST /` (multipart) | آپلود + پارس + ذخیره ردیف‌ها (batch=`draft`)؛ `content_hash` تکراری → batch جدید با هشدار `duplicate_upload`؛ اختلاف جمع → هشدار `total_mismatch` |
| `GET /` | فهرست batchها (`limit/offset`، `{items,total}`)؛ ادمین همه، بقیه فقط مال خودشان |
| `GET /{id}` | جزئیات: ردیف‌ها (با وضعیت تطبیق/پرچم‌ها/`project_code`)، اقلام سند، پرچم‌ها و `decision_trace` |
| `POST /{id}/preview` → **202** | شروع job پس‌زمینه‌ی تطبیق (alias→دقیق→head دقیق→فازی تک‌نامزد prefix/coverage→پیشنهاد LLM موازی) + کد پروژه؛ پیشرفت با `GET /{id}/job` |
| `GET /{id}/job?after_seq=` | وضعیت job (نوع/حالت/درصد/مرحله/فلگ لغو/last_run) + لاگ گام‌به‌گام incremental — رفرش‌مقاوم |
| `POST /{id}/cancel` | لغو تعاونی job در حال اجرا (بین گام‌ها چک می‌شود → وضعیت `cancelled`) |
| `PUT /{id}/rows/{row_id}` | اصلاح دستی: کد سطح ۴ (`match_source=manual`)، پذیرش پیشنهاد LLM (`accept_suggestion`)، ویرایش/تأیید شبا (فرمت نامعتبر → 400) و شرح، `confirm_match` |
| `POST /{id}/aliases` | ذخیره alias تأییدشده در حافظه‌ی تطبیق (`dp_person_aliases`) |
| `POST /{id}/run` → **202** | شروع job پس‌زمینه‌ی ساخت سند: مانده/شبا **دسته‌ای** از راهکاران + موتور تصمیم + اقلام 1..n؛ نتیجه در `last_run` (خطای هم‌زمانی: job در حال اجرا → 409) |
| `GET /{id}/export?format=xlsx` | فایل ۵۰ ستونی سند راهکاران؛ جمع کنترلی در هدرهای `X-Line-Count/X-Debit-Total/X-Totals-Match`؛ بدون اقلام → 400 |
| `GET/POST/PUT /settings/project-codes[/{id}]` | نگاشت نام پروژه → کد سطح ۵ (seed اولیه lazy از codes.txt؛ تکراری 409) |

### artifact چت: `volume_table` (ابزار `get_volume_report`)
```json
{"type":"volume_table","version":1,"report_id":"<uuid>","title":"…","period":"شهریور 1405",
 "columns":["شرکت","کارگاه","آیتم","مقدار"],   // پیشوند بسته به group_by: holding/item → ["آیتم","مقدار"]; company → +شرکت؛ site → +شرکت،کارگاه
 "rows":[["محورگستر","سیرجان","اساس","563.00"]],   // مقدار با `decimals` آیتم؛ «*» انتهای مقدار = شامل ردیف تأییدنشده
 "unit_by_row":["m3"],                              // هم‌طول rows
 "notes":["گزارش منتشرشده: …"]}
```
ابزار فقط snapshotهای منتشرشده‌ی پروژه‌ی متصل به گفتگو را می‌خواند (scope از `resolve_retrieval_scope`)؛ بدون پروژه: «This conversation isn't linked to any project.»؛ بدون گزارش منتشرشده: «No published volume report… Existing drafts: …» (بدون عدد).
