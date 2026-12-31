# ۰۴ — مدل داده و migrationها

دیتابیس اصلی: PostgreSQL 16 با افزونه‌ی `vector`. مدل‌ها در `app/features/*/models.py`. دیتابیس جداگانه‌ی SQL Server (راهکاران) در [flows/accounting-query.md](flows/accounting-query.md) توضیح داده شده، نه اینجا.

## نمودار رابطه‌ها
```mermaid
erDiagram
  users ||--o{ refresh_tokens : has
  users ||--o{ team_memberships : "user_id"
  teams ||--o{ team_memberships : has
  teams ||--o{ projects : owns
  projects ||--o{ project_memberships : has
  users ||--o{ project_memberships : "user_id"
  projects ||--o{ conversations : "project_id (group)"
  projects ||--o{ conversations : "linked_project_id (personal)"
  users ||--o{ conversations : created_by
  conversations ||--o{ messages : has
  messages ||--o| messages : reply_to_message_id
  projects ||--o{ documents : "project_id"
  conversations ||--o{ documents : "conversation_id"
  documents ||--o{ document_chunks : has
  projects ||--o{ project_memories : has
  users ||--o{ db_query_logs : asked
  conversations ||--o{ db_query_logs : in
  projects ||--o{ to_contracts : "project_id (اختیاری)"
  users ||--o{ to_contracts : created_by
  to_contracts ||--o{ to_statements : has
  to_statements ||--o{ to_income_registrations : has
```
(`schema_hints` مستقل است؛ به هیچ جدول دیگر FK ندارد.)

## جدول‌ها

**`user_capabilities.scope_type/scope_id`** (migration `0064`، NULL = سوییچ ساده؛ `project|team` = گرانت محدوده‌دار) · **`access_presets`** (`id`, `name` unique, `description`, `capabilities` JSONB، `created_by`, `created_at`).

**`projects.is_private`** bool NOT NULL default false (migration `0062`): پروژهٔ خصوصی از قابلیت `projects.read_all` مستثناست.

### `users` (`auth/models.py`)
`id` UUID PK · `email` unique+index · `hashed_password` (bcrypt) · `full_name` nullable · `role` enum `user_role` (`super_admin|admin|user`، پیش‌فرض user) · **`accounting_access`** bool (پیش‌فرض false؛ واگذاری مالی توسط super_admin، مستقل از role) · `accounting_access_granted_by` FK→users SET NULL · `accounting_access_granted_at` · **`user_management_access`** bool (پیش‌فرض false؛ migration `0030`) + `_granted_by/at` · **`technical_office_access`** bool (پیش‌فرض false؛ migration `0039`) + `_granted_by/at` · `created_at`. **`workspace_access`** bool (migration `0031`) + `_granted_by/at` · **`budget_management_access`** bool (migration `0053`) + `_granted_by/at` · property `has_workspace_access` (admin+ یا فلگ) · property `has_user_management_access` (super_admin یا فلگ) · property `has_accounting_access` = super_admin یا فلگ · property `has_budget_management_access` = super_admin یا فلگ · property `has_technical_office_access` = super_admin یا قابلیت قدیمی دفتر فنی یا هر یک از شش قابلیت granular دفتر فنی. رابطهٔ `capability_grants` (selectin) → **`user_capabilities`** (migration `0062`: `id` · `user_id` FK→users CASCADE index · `capability` String(64) · `granted_by` FK SET NULL · `granted_at`؛ unique `uq_user_capability(user_id, capability)`) + property `capability_keys`/`has_capability` (نقش ضمنی، grant صریح، یا — در دورهٔ گذار — ستون قدیمی؛ registry در `core/capabilities.py`). capabilityهای دفتر فنی در migration `0073` برای grantهای سراسری قدیمی backfill شدند؛ قابلیت‌های جدید در همان جدول بدون ستون تازه‌اند. شش ستون `*_access` قدیمی با migration `0063` به این جدول کپی شدند و dual-write می‌شوند؛ حذفشان کار بعدی است.
رابطه: `team_memberships` (cascade delete-orphan).

### ماژول technical_office (`technical_office/models.py`، migration `0039`+`0040`)
**`to_contracts`** — `id` UUID PK · `project_id` FK→projects **SET NULL** nullable (اتصال اختیاری؛ قراردادِ بدون پروژه با `project_name` متنی هویت می‌یابد) · `project_name`/`name`/`province`/`discipline`/`executive_field`/`employer`/`supervisor` String · `contract_no` String index (**متنی**) · `contract_date` String(20) شمسی (متن آزاد؛ migration `0041` از 10 عریض شد تا تاریخ‌های غلط‌تایپی فایل‌های واقعی عیناً ذخیره شوند) · `amount` Numeric(20,2) ریال · `duration_months` Integer · `contractor_company` String index · `plan_code` · `status` enum `to_contract_status` (`active|closed|cancelled`، پیش‌فرض active) · `created_by` FK→users SET NULL · timestamps. **unique** `uq_to_contract_no_company(contract_no, contractor_company)` · رابطه: `statements` (cascade delete-orphan).
**`to_statements`** — `id` · `contract_id` FK→to_contracts **CASCADE** · `type` enum `to_statement_type` (`وضعیت|تعدیل|مابه‌التفاوت`) · `section` String(50) با مقادیر پسماند/AR2/خرید(کالا)/اجرا/مهندسی/مین روبی (nullable از migration `0071`: فایل ورودی بدون «بخش» → NULL؛ فرم دستی پیش‌فرض «اجرا»؛ NULLها در قید unique برخورد ندارند) · `statement_no` String متنی · `period_from/to` String(20) شمسی (متن آزاد؛ migration `0041`) — قرارداد دفتر فنی: `period_to` = تا تاریخِ خود دوره (همان ستون «دوره»ی فایل‌های ورودی) و `period_from` = تا‌تاریخِ دورهٔ قبلیِ همان نوع (migration داده‌ای `0042` رکوردهای قبلی را منتقل کرد) · `amount` Numeric(20,2) · `is_final` bool · سه جفت `*_approved` bool + `*_approved_at` DateTime nullable (پیمانکار/مشاور/کارفرما) · timestamps. **unique** `uq_to_statement(contract_id, type, section, statement_no)` · رابطه: `incomes` (cascade delete-orphan).
**`to_income_registrations`** — `id` · `statement_id` FK→to_statements **CASCADE** · `letter_no`/`letter_date` (شمسی String(20)، migration `0041`) · `gross_amount` Numeric(20,2) · برای هر کسر هم نرخ Numeric(6,3) و هم مبلغ Numeric(20,2): `insurance` (1.6)، `goodwork` (10)، `commitment` (0)، `vat` (10)؛ `advance_amount` Numeric(20,2) پیش‌فرض 0 (مبلغ ثابت، بدون نرخ) · محاسباتی: `net_paid_amount`، `net_receivable_amount` · `cumulative_gross_before` Numeric(20,2) پیش‌فرض 0 (اسنپ‌شات جمع مبلغ صورت‌وضعیت‌های قبلی با همان قرارداد/نوع/بخش، مستقل از قطعیت؛ migration `0052` و `0053`) · `workflow_status` enum `to_income_workflow` (`draft|final`) · پیوست یکتا و اختیاری: `attachment_path/name/content_type/size` (فایل روی دیسک upload dir، migration `0068`) · `created_by` SET NULL · timestamps.
**`to_company_profiles`** — سربرگ PDF: `name` unique (عیناً `contractor_company`) · `display_name` · `legal_name`/`registration_no`/`national_id`/`logo_path` (مسیر لوگوی سربرگ، نسبی به `letter_template/`)/`footer_note`/`letter_prefix` nullable · timestamps. seed شش شرکت در migration `0040` و لوگوی «شرکت محور گستر نصر» (استخراج‌شده از نامهٔ رسمی) در `0042`؛ قرارداد بدون پروفایل → سربرگ عمومی با نام همان رشته. جزئیات: [flows/technical-office.md](flows/technical-office.md).

### `budget_versions` و `budget_lines` (`budget_dashboard/models.py`، migration `0053`)
نسخه‌ی immutable بودجه با `fiscal_year/version_number/status`، تاریخ تصویب شمسی، نام/hash و محتوای فایل اصلی XLSX، خلاصه‌ی P&L و validation JSONB، بارگذار/تأییدکننده؛ `status`: `draft`، اولین baseline تأییدشده `approved`، نسخه‌های اصلاحی `revised`. رابطه‌ی نسخه به ردیف‌ها CASCADE است. `budget_lines` کلید ماهیت، مبلغ سالانه Numeric(24,4)، مبدأ شیت/ردیف را دارد.

### `refresh_tokens`
`id` · `user_id` FK→users **CASCADE** · `token_hash` char(64) unique+index (SHA-256 توکن خام) · `expires_at` · `revoked_at` nullable (null=معتبر) · `created_at`. توکن خام هرگز ذخیره نمی‌شود.

### `teams` (`access_control/models.py`)
`id` · `name` unique · `description` · `created_by` FK→users SET NULL · `created_at` · `is_system` bool default false (migration `0067`؛ ظرف داخلیِ کتابخانهٔ اسناد که در مدیریت تیم‌ها دیده نمی‌شود).

### `team_memberships`
`id` · `user_id` FK CASCADE · `team_id` FK CASCADE · `role` enum `team_role` (`leader|member`) · `added_by` FK SET NULL · `created_at` · **unique** `uq_user_team(user_id, team_id)`.

### `projects` (`projects/models.py`)
`id` · `team_id` FK→teams CASCADE · `name` · `description` · `created_by` SET NULL · `created_at` · **unique** `uq_project_team_name(team_id, name)` (نام فقط داخل تیم یکتاست) · `is_shared_library` bool default false (migration `0067`؛ ایندکس یکتای جزئی `uq_project_shared_library` یعنی حداکثر یک کتابخانه؛ فقط‌خواندنی برای همه، نگاه کنید به [flows/teams-projects-membership.md](flows/teams-projects-membership.md)).

### `project_memberships`
`id` · `project_id` FK CASCADE · `user_id` FK CASCADE · `added_by` SET NULL · `created_at` · **unique** `uq_project_user(project_id, user_id)`.
قید «کاربر باید عضو تیمِ پروژه باشد» در **سرویس** است نه DB.

### `conversations` (`chat/models.py`)
`id` · `type` enum `conversation_type` (`personal|project_group`) · `project_id` FK→projects **CASCADE** (فقط group؛ کنترل‌کننده‌ی دسترسی) · `linked_project_id` FK→projects **SET NULL** (فقط personal؛ فقط منبع RAG) · `created_by` FK SET NULL · `title` (پیش‌فرض `"New conversation"`) · `created_at`.
ایندکس: `created_by`, `project_id`. (هیچ CHECK بین type و project_id در DB نیست؛ در schema pydantic `ConversationCreate` اعمال می‌شود.)

### `messages`
`id` · `conversation_id` FK CASCADE · `sender_type` enum `sender_type` (`user|assistant`) · `sender_id` FK SET NULL (null برای assistant) · `content` Text · **`sources` JSONB** (list از `SourceCitation`) · **`artifacts` JSONB** (list از artifact؛ پیش‌فرض `[]`) · **`contains_financial`** bool (پاسخ حاوی داده‌ی مالی؛ برای خواننده‌ی بدون دسترسی پنهان می‌شود) · **`unverified_numbers`** JSONB nullable (migration `0045`؛ خروجی soft number-guard روی پاسخ assistant - عددهای ≥۴ رقمی که در خروجی هیچ ابزانی نیستند؛ NULL/خالی = تمیز؛ برای خوانندهٔ بدون دسترسی مالی مثل خود متن پنهان می‌شود) · `reply_to_message_id` FK→messages SET NULL (پاسخ AI به پیام trigger) · `created_at` · **`status`** String(16) (migration `0054`؛ `generating|completed|failed|stopped`، پیش‌فرض `completed`؛ `generating` = turn چت شخصی هنوز در پس‌زمینه می‌نویسد و `content/artifacts/steps` چک‌پوینت‌اند) · **`steps`** JSONB nullable (ردّ خام مراحل agent در چت شخصی و گروهی؛ NULL برای پیام کاربر، پیام‌های قدیمی و پاسخ‌های گروهیِ پیش از حافظه‌ی ابزارها؛ منبع خط «ابزارهای این پاسخ» در history؛ همراه محتوای مالی از خواننده‌ی بدون دسترسی پنهان می‌شود) · **`updated_at`** nullable (heartbeat چک‌پوینت؛ ردیف `generating` با heartbeat کهنه یتیم است → `failed`). ایندکس جزئی `ix_messages_generating(conversation_id)` با شرط `status = 'generating'`. فیلدهای پیام صوتی (migration `0060`، همه NULL برای پیام متنی): **`audio_path`** String(512) (مسیر نسبی به `upload_dir`، مثل `voice/<uuid>.wav`؛ `content` همان transcript است) · **`audio_duration_seconds`** Float · **`audio_peaks`** JSONB (~48 مقدار نرمال‌شده ۰..۱ برای رندر موج؛ کلاینت‌محاسبه) · **`transcription_status`** String(16) (`completed|failed`).

### `generated_files`
فایل‌های Excel ساخته‌شده توسط دستیار (migration `0070`): `id` · `conversation_id` FK CASCADE · `created_by` FK SET NULL · `filename` · `spec` JSONB (منبع هر شیت) · `requires_accounting` · `size_bytes` · `created_at`. خود فایل: `<upload_dir>/generated/<id>.xlsx`.
ترتیب پیام‌ها: `(created_at, id)`. توجه: `created_at` زمان شروع transaction است، نه commit.
⚠️ پیام‌های `tool` و `tool_calls` (دورهای میانی agent) **ذخیره نمی‌شوند**؛ فقط متن نهایی + sources + artifacts.

### `documents` (`documents/models.py`)
`id` · `filename` (≤500) · `file_path` (مسیر روی دیسک؛ ممکن است بین چند سند هم‌محتوا مشترک باشد) · `content_type` · `status` enum `document_status` (`processing|ready|failed|cancelled|unsupported`) · `error_message` · `content_hash` (SHA-256 بایت‌ها، index) · `embedding_model` (مدلی که chunkها با آن ساخته شدند؛ null تا READY) · `project_id` FK CASCADE · `conversation_id` FK CASCADE · `folder_id` FK→`document_folders` CASCADE (null = ریشه‌ی پروژه؛ برای سند گفتگو همیشه null) · `uploaded_by` FK SET NULL · `message_id` FK→messages SET NULL (index؛ فقط آپلود چت: پیام کاربری که فایل با آن ارسال شده، `Message.attachments`؛ NULL = هنوز ارسال‌نشده؛ migration `0069`) · `created_at`.
**CHECK** `ck_document_single_scope`: دقیقاً یکی از `project_id` / `conversation_id` پر باشد.
ایندکس‌ها: `project_id`, `conversation_id`, `content_hash`, و `ix_documents_project_conversation` (در 0004).
رابطه: `chunks` cascade delete-orphan.

### `document_folders` (`documents/models.py`)
درخت پوشه‌های فایل‌منیجر یک پروژه: `id` · `project_id` FK CASCADE · `parent_id` FK خودش CASCADE (null = ریشه) · `name` (≤255) · `created_by` FK SET NULL · `created_at`. فقط سازمان‌دهی است؛ دسترسی را پروژه تعیین می‌کند. یکتایی نام پوشه: ایندکس یکتای `uq_document_folders_name (project_id, coalesce(parent_id, nil-uuid), lower(name))`. یکتایی نام **فایل** در یک پوشه فقط در سرویس چک می‌شود (نه constraint).

### `archive_imports` (`documents/models.py`)
یک `.zip/.rar/.7z` آپلودشده که worker باز می‌کند: `id` · `project_id` FK CASCADE · `folder_id` FK CASCADE (مقصد؛ null = ریشه) · `filename` · `file_path` (فایل موقت؛ پس از پایان null و از دیسک پاک می‌شود) · `status` enum `archive_import_status` (`extracting|done|failed`) · `error_message` · `total_files` / `imported_files` / `skipped_files` · `failed_files` JSONB `[{path,error}]` (سقف ۲۰۰) · `uploaded_by` · `created_at` · `finished_at`. اعضای آرشیو سندهای عادی با وضعیت خودشان‌اند.

### `document_chunks`
`id` · `document_id` FK CASCADE · `content` · `chunk_index` (ترتیب سراسری در سند، نه در صفحه) · `embedding` **`Vector(EMBEDDING_DIMENSIONS)`** · `chunk_metadata` JSONB (`page`, `total_pages`, `chunk_in_page`, `total_chunks_in_page` + metadata صفحه مثل `sheet_name`، و **`path`** = `پوشه/زیرپوشه/نام فایل` هنگام ایندکس؛ با move/rename/copy توسط `chunk_paths.refresh_chunk_paths` به‌روز می‌شود، بدون embed مجدد) · `search_text` Text (`normalize(path) + " " + normalize(content)` — نام فایل و پوشه هم جست‌وجوپذیر است؛ برای chunkهای قدیمی بدون path فقط `normalize(content)` تا اجرای `python -m app.features.documents.backfill_chunk_paths`) · `search_tsv` tsvector (ستون generated stored از `search_text`).
ایندکس: `document_id`، **HNSW** `ix_document_chunks_embedding_hnsw (embedding vector_cosine_ops)`، **GIN** `ix_document_chunks_search_tsv`، **GIN trigram** `ix_document_chunks_search_text_trgm`.

### `ocr_cache` (`documents/models.py`)
`cache_key` PK (`sha256(بایت‌های تصویر):hash16(مدل vision + prompt OCR)`) · `text` · `vision_model` · `rotation` (SmallInteger، nullable؛ درجه‌ی ساعتگردی که تصویر برای راست‌شدن چرخیده: ۰/۹۰/۱۸۰/۲۷۰، NULL = نامعلوم؛ چون cache hit فراخوانی OCR را رد می‌کند و چرخش را از دست می‌داد) · `document_id` (UUID nullable index؛ شناسه‌ی سندی که تصویر به آن تعلق دارد؛ در حذف سند توسط `purge_document_ocr_cache` پاک‌سازی می‌شود) · `source_filename` (String 500 nullable index؛ نام فایل منبع برای جست‌وجو و ردیابی در پنل ادمین) · `page_number` (Integer nullable؛ شماره صفحه درون سند منبع) · `created_at`. نتیجه‌ی OCR vision برای یک تصویر/صفحه‌ی رندرشده؛ بین سندها مشترک است و فقط نتیجه‌ی **غیرخالی** ذخیره می‌شود. پاک‌سازی دستی: دکمه‌های «حذف کش OCR این سند» و «پردازش مجدد بدون کش» در پنل بازرس ادمین (`/admin/ocr-inspector`) و اکشن `purge_ocr_cache` در `DocumentAdmin` در `/db-admin`. حذف سند از سیستم نیز کش OCR مربوط به آن را خودکار پاک می‌کند. تغییر `LLM_VISION_MODEL` یا `SYSTEM_OCR_PROMPT` کلید را عوض می‌کند، پس متن قدیمی بازیابی نمی‌شود.

### `project_memories` (`memory/models.py`)
`id` · `project_id` FK CASCADE · `created_by_user_id` FK SET NULL · `fact_text` · `category` enum `memory_category` (`technical_decision|timeline|business_rule|convention`) · `confidence_score` float (پیش‌فرض ۱٫۰؛ **جایی استفاده نمی‌شود**) · `is_verified` bool · `embedding` Vector · `created_at` · `updated_at`. ایندکس: `project_id` و HNSW.

### `schema_hints` (`db_connector/models.py`)
`id` · `hint_key` unique (مثل `view:ledger_lines:1`, `example:012`, `note:fiscal_year`, `taxonomy:003`) · `kind` (`view|example|glossary|note|taxonomy`، index) · `title` · `content` · `views` JSONB · `keywords` JSONB · `content_hash` (SHA-256 از `model\ntitle\ntext`) · `embedding_model` · `embedding` Vector **nullable** · `updated_at`. HNSW روی embedding. سراسری است، نه per-project.

### `db_query_logs`
`id` · `user_id` SET NULL (index) · `conversation_id` SET NULL (index) · `question` · `hint_keys` JSONB · `sql_text` · `attempts` · `status` enum `db_query_status` (`ok|rejected|error`، index) · `error_message` · `row_count` · `truncated` · `duration_ms` · `feedback` smallint (+1 / −1 / null) · `feedback_note` · `created_at` (index).
هر پرسش مالی (حتی ناموفق یا «بی‌پاسخ») یک ردیف می‌سازد؛ ماده‌ی خام بهبود hintها.

### `rahkaran_backup_sync_runs` (`rahkaran_backup_sync/models.py`, migration `0051`)
یک ردیف برای هر بررسی SMB: `status` (`running|restored|up_to_date|no_backups|failed`) · زمان شروع/پایان و مدت · نام FULL/DIFF کشف‌شده و انتخاب‌شده · `backup_timestamp` از timestamp نام فایل انتخاب‌شده (زمان محلی منبع، بدون ادعای timezone) · `downloaded_files` JSONB · `error_message` بدون credential · `restored_at` فقط وقتی دیتابیس جدید واقعاً swap شده است. این تاریخچه در Postgres می‌ماند و API ادمین آخرین تلاش و آخرین restore موفق را جدا می‌دهد.

### جدول‌های حذف‌شده
`document_permissions` (اشتراک سند بین تیم‌ها، در 0002 حذف شد)، `documents.team_id` (جایش پروژه آمد)، `conversations.user_id` (→`created_by`)، `messages.role` (→`sender_type`).

## Alembic
- `alembic/env.py`: async؛ `sqlalchemy.url` را از `Settings.database_url` می‌گیرد؛ `target_metadata = Base.metadata` پس از import `model_registry`.
- اجرا: `alembic upgrade head` (در compose سرویس `migrate` قبل از backend/worker).
- ⚠️ **ابعاد vector در زمان migration از `settings.embedding_dimensions` خوانده می‌شود** (0001، 0004، 0006). یعنی دیتابیسی که با dimension A ساخته شده با تغییر env به B ناسازگار می‌شود و migration دوباره آن را درست نمی‌کند. تغییر dimension = migration دستی + حذف/ساخت دوباره‌ی ایندکس + ایندکس مجدد اسناد، حافظه‌ها و hintها.
- مقدار پیش‌فرض `config.py` = ۱۵۳۶ و `.env.example` = ۱۵۳۶ (مدل نمونه `bge-m3` ذاتاً ۱۰۲۴ است؛ مقدار واقعی باید با خروجی provider فعلی یکی باشد — نیاز به تأیید روی سرور).

| revision | کار |
|---|---|
| `0001_init` | `vector` extension (و از 0008 `pg_trgm`)؛ users, teams, team_memberships, documents (team-scoped), document_permissions, document_chunks (+HNSW), conversations, messages |
| `0002_projects_chat_roles` | `super_admin`؛ refresh_tokens؛ role/added_by برای team_memberships؛ projects+project_memberships؛ اسناد از team به project (برای هر تیمِ دارای سند، پروژه‌ی «General» ساخته شد)؛ `conversations.type/project_id/linked_project_id`؛ `messages.sender_type/sender_id/reply_to_message_id`. **برگشت‌ناپذیر**. قدیمی‌ترین admin → super_admin. |
| `0003_allow_personal_documents` | CHECK را برای سند «شخصی» (بدون project/conversation ولی با uploaded_by) شل کرد + ایندکس `uploaded_by` |
| `0004_project_memory` | جدول `project_memories` (+HNSW) و ایندکس `ix_documents_project_conversation` |
| `0005_remove_personal_documents` | اسناد بدون scope حذف شدند، CHECK به حالت دقیق برگشت، ایندکس `uploaded_by` حذف |
| `0006_accounting_db_connector` | `schema_hints` و `db_query_logs` |
| `0007_message_artifacts` | ستون `messages.artifacts` |
| `0008_chunk_lexical_search` | افزونه‌ی `pg_trgm`؛ `document_chunks.search_text` (backfill دسته‌ای با همان `normalize` پایتون) و `search_tsv` generated + ایندکس‌های GIN. افزودن ستون generated جدول را یک‌بار بازنویسی می‌کند |
| `0009_ocr_cache` | جدول `ocr_cache` (نتیجه‌ی OCR بر اساس هش تصویر + مدل/prompt) |
| `0010_ocr_cache_rotation` | ستون `ocr_cache.rotation` (چرخش پیداشده برای تصویر) |
| `0011_file_manager` | جدول‌های `document_folders` و `archive_imports`، ستون `documents.folder_id`، مقدارهای `cancelled`/`unsupported` برای `document_status` (در downgrade حذف نمی‌شوند: Postgres حذف مقدار enum را ندارد) |
| `0031_workspace_access` | ستون‌های `users.workspace_access/_granted_by/_granted_at` (پیش‌فرض false) |
| `0030_user_management_access` | ستون‌های `users.user_management_access/_granted_by/_granted_at` (پیش‌فرض false) |
| `0013_accounting_access` | ستون‌های `users.accounting_access/_granted_by/_granted_at` (ادمین‌های موجود `true`)، `messages.contains_financial` (backfill از artifact `sql_result`) |
| `0012_ocr_cache_document_source` | ستون‌های `document_id`، `source_filename` و `page_number` در `ocr_cache` برای اتصال کش OCR به سند، ردیابی و امکان حذف انتخابی/خودکار کش |
| `0039_technical_office` | ماژول دفتر فنی: ستون‌های `users.technical_office_access/_granted_by/_granted_at`؛ enumهای `to_contract_status`، `to_statement_type`، `to_income_workflow`؛ جدول‌های `to_contracts`، `to_statements` (FK CASCADE به قرارداد)، `to_income_registrations` (FK CASCADE به صورت‌وضعیت) و `to_company_profiles` |
| `0043_to_first_period_contract` | داده‌ای: ردیف‌های «اولین دورهٔ نوع» که از تاریخ Null دارند، تاریخ قرارداد را در `period_from` می‌گیرند (وقتی تاریخ قرارداد معتبر باشد) |
| `0053_statement_sections` | افزودن بخش صورت‌وضعیت با پیش‌فرض «اجرا»، یکتایی شماره در قرارداد/نوع/بخش و بازسازی snapshot درآمد بر اساس نوع و بخش |
| `0041_to_date_columns_len` | عریض‌کردن `to_contracts.contract_date`، `to_statements.period_from/to` و `to_income_registrations.letter_date` از varchar(10) به varchar(20) (مقادیر verbatim فایل‌های واقعی) |
| `0040_technical_office_seed` | seed داده‌ای `to_company_profiles` برای شش شرکت شناخته‌شده (idempotent با `ON CONFLICT DO NOTHING`؛ downgrade حذف همان ردیف‌ها) |
| `0068_to_income_attachments` | metadata یک پیوست اختیاری برای هر ثبت درآمد |
| `0069_message_attachments` | ستون `documents.message_id`؛ backfill: هر فایل چت به اولین پیام بعدیِ همان آپلودکننده در همان گفتگو (بدون پیام بعدی = ارسال‌نشده) |
| `0037_db_query_result_rows` | جدول `db_query_results` - ردیف‌های واکشی‌شدهٔ هر کوئری مالی موفق (سقف `RAHKARAN_DB_MAX_ROWS`، TTL `RAHKARAN_RESULT_TTL_HOURS`) برای `inspect`/`compute`/صفحه‌بندی فرانت بدون اجرای مجدد SQL؛ FK CASCADE به `db_query_logs` |
| `0044_to_backfill_letter_numbers` | داده‌ای: backfill شماره نامهٔ خودکار «{سال}-د-{ترتیب}» برای درآمدهای ثبت‌شده قبل از feature شماره‌گذاری خودکار (downgrade داده برنمی‌گرداند) |
| `0042_to_period_from_previous` + `0043_to_first_period_contract` | داده‌ای: `period_from` صورت‌وضعیت = تا‌تاریخ دورهٔ قبلی همان نوع؛ ردیف‌های «اولین دوره» بدون تاریخ از تاریخ قرارداد |
| `0045_message_unverified_numbers` | ستون `messages.unverified_numbers` JSONB nullable - persist شدن خروجی soft number-guard (هشدار کهربایی بعد از reload هم می‌ماند) |
| `0051_rahkaran_backup_sync` | تاریخچه‌ی sync/restore بکاپ راهکاران از SMB برای API ادمین |
| `0053_budget_dashboard` | مجوز مدیریت بودجه، نسخه‌های بودجه، خطوط استانداردشده و فایل منبع |
| `0054_message_turn_state` | `messages.status/steps/updated_at` + ایندکس جزئی `generating`؛ پاسخ assistant از شروع turn در DB است (turn مستقل از اتصال HTTP) |
| `0070_generated_files` | جدول `generated_files` (خروجی Excel چت) |
| `0071_statement_section_nullable` | بخش صورت‌وضعیت nullable و بدون پیش‌فرض دیتابیس |
| `0073_to_permissions` | backfill شش capability دفتر فنی برای کاربرانی که دسترسی سراسری قدیمی `technical_office` داشتند؛ grantهای قدیمی به read/write قرارداد، صورت‌وضعیت و درآمد تبدیل می‌شود |
| `0074_commerce` | ماژول بازرگانی: `com_products`, `com_parties`, `com_purchases`, `com_sales`, `com_sale_allocations` (← [flows/commerce.md](flows/commerce.md)) |

قواعد: ← [guides/add-migration.md](guides/add-migration.md). تست `tests/test_migrations.py` تضمین می‌کند `upgrade head` دقیقاً همان جدول/ستون‌های `Base.metadata` را می‌سازد (فقط نام ستون‌ها مقایسه می‌شود، نه نوع/ایندکس).

## ماژول volume_report (migration `0014_volume_report`)
جدول‌های `vr_companies, vr_sites, vr_reports, vr_report_files, vr_lines, vr_items, vr_lexicon, vr_decisions, vr_classifications, vr_line_results, vr_conversions, vr_item_rules, vr_results, vr_snapshots, vr_agent_runs, vr_agent_steps, vr_activity, vr_questions, vr_settings`. `vr_reports.project_id` → `projects` CASCADE؛ `vr_report_files.document_id` → `documents` SET NULL (با snapshot نام/hash). `vr_evm_exclusions` (migration 0033: پروژه‌های حذف‌شده از EVM یک گزارش، با نام نرمال‌شده). `vr_report_files.forecast_for` (`auto|this_period|next_period`) و `title_period_start/end` (migration 0032) دوره‌ی یک فایل پیش‌بینی را مشخص می‌کنند. `vr_lines.quantity` Numeric(20,4) و هرگز به LLM نمی‌رود. `vr_decisions.embedding` با `settings.embedding_dimensions` + ایندکس HNSW/trigram (فقط در migration). `vr_expense_rows` و `vr_line_prices` (migration 0034، فقط با `VR_ANALYTICS_ENABLED=true` نوشته می‌شوند: ردیف‌های شیت «گزارش هزینه» با `section` و `site_id` اختیاری، و قیمت واحد صورت‌وضعیت با کلید `(report_file, sheet, row_no)`). `vr_expense_rows.code` از migration 0035 نوع `TEXT` دارد تا مقدار طولانی/OCR ادغام‌شده‌ی سلول منبع موجب شکست import نشود. جزئیات: [flows/volume-report.md](flows/volume-report.md).

## ماژول data_lab (migration `0066_data_lab`)
فقط جدول‌های `lab_*`: `lab_companies`, `lab_projects`, `lab_files` (یکتا `content_hash`)، `lab_sheets` (گرید JSONB، پوشش، تطبیق)، `lab_blocks`، و fact‌ها `lab_machine_usage`, `lab_contractor_costs`, `lab_cost_items` (`kind`: materials|consumables|running|labor|sales)، `lab_sheet_totals`, `lab_evm_facts`, `lab_income_lines`, `lab_reference_rates`. حذف فایل همه را cascade می‌کند. تنها FK به بیرون: `lab_files.vr_report_file_id` (SET NULL) و `uploaded_by`. ← [flows/data-lab.md](flows/data-lab.md)


## ماژول daily_expenses (migration `0061_daily_expenses`)
`de_batches` (رونوشت `transcript`، `clips`، `default_project_name`، فیلدهای مشتق `voucher_date/sub_number/header_description` + `rahkaran_last_date` (تاریخ «آخرین سند عطف» راهکاران؛ migration `0065`) + `overrides` JSONB برای فیلدهای دستی، `input_total`، `warnings`، وضعیت job مثل `dp_batches`؛ status رشته: `draft|analyzing|analyzed|processing|ready|failed|cancelled`) · `de_entries` (فاکتور: `payee_name/_norm`، `project_name/_norm/project_code`، `category_text`، `items`، `vendor`، `vendor_code/vendor_matched_name` (حساب فروشگاه = سطح ۵ بدهکار؛ `0065`)، `invoice_count/number`، `amount`+`amount_text`، `entry_date`+`date_text`، `doc_number`، `expense_moein/_source`، تطبیق شخص `level4_code/matched_name/match_source/suggested_*`، `suggested_project_*`، `flags`، `project_candidates`، `confirmed`) · `de_voucher_lines` (`side` debit|credit، `moein_code`، `level4/5_code`، `debit`/`credit`، `description`، `flags`، `decision_trace`؛ `entry_id` فقط روی بدهکار) · `de_job_events` · `de_expense_moeins` (`sl_code` unique، `short_label`، `l5_kind` person|equipment، `enabled`) · `de_expense_aliases` (`keyword_norm` unique → `sl_code`). حافظه‌های نام/پروژه مشترک با `dp_person_aliases`/`dp_project_codes`.

## ماژول daily_payments (migration `0047_daily_payments` + `0048_dp_jobs`)
جدول‌های `dp_batches, dp_rows, dp_voucher_lines, dp_project_codes, dp_person_aliases, dp_job_events` — هر آپلود = یک batch = یک سند راهکاران. کلیدها UUID؛ enum `dp_batch_status` (`draft|processing|ready|failed|cancelled`) با مقدار.

**`dp_batches`** — `id` · `status` enum (پیش‌فرض draft) · `filename` · **`content_hash`** SHA-256 (ایندکس؛ برای هشدار آپلود تکراری) · `input_total` Numeric(20,2) · `file_total` nullable (عدد ردیف «جمع» خود فایل) · `warnings` JSONB پیش‌فرض `[]` (`duplicate_upload`, `total_mismatch`) · **وضعیت job پس‌زمینه** (migration 0048): `job_type` (`preview|run`) · `job_state` (`running|done|failed|cancelled`) · `job_progress` int · `job_stage` String(300) · `cancel_requested` bool · `last_run` JSONB (`{line_count, debit_total, totals_match}`) · `created_by` FK→users SET NULL · `created_at`.
**`dp_job_events`** — لاگ گام‌به‌گام job برای UI/ممیزی: `batch_id` FK CASCADE · `seq` int (unique با batch) · `level` (`info|warn|error`) · `message` Text · `detail` JSONB · `created_at` — هنگام اجرا نوشته و commit می‌شود تا poll زنده باشد.
**`dp_rows`** — `id` · `batch_id` FK **CASCADE** · `row_no` int · `sheet_name` · `raw_name` (شرح خام) · `name_norm` (نرمال‌شده با `norm_key`) · `project_name`/`project_name_norm` · `voucher_date` شمسی String(10) · `amount` Numeric(20,2) · `deposited` nullable (ستون واریزی؛ فقط ذخیره) · **وضعیت پیش‌نمایش**: `level4_code`/`matched_name`/`match_source` (`alias|exact|fuzzy|llm|manual|unmatched`) · `suggested_level4_code`/`suggested_name` (پیشنهاد LLM؛ فقط با تأیید اعمال می‌شود) · `sheba` · `description` (override شرح R9) · `flags` JSONB (`person_unmatched`, `fuzzy_match`, `llm_match`, `sheba_missing`, `project_no_code`, `project_fuzzy`, `project_found`, `project_ambiguous`, `project_suggested`) · `project_candidates` JSONB (نامزدهای پروژه‌ی مبهم/پیشنهادی: `[{code,title,tier?,score?,activity?}]`) · `confirmed` bool · `created_at`.
**`dp_voucher_lines`** — `id` · `batch_id` FK CASCADE · `row_id` FK→dp_rows CASCADE · `line_no` int (1..n پیوسته؛ «ردیف کمکی» سند همیشه ۱) · `moein_code` · `level4_code`/`level5_code` nullable · `debit` Numeric(20,2) (فقط بدهکار — R1) · `description` · `sheba` nullable · `flags` JSONB (+`multi_moein_balance`) · **`decision_trace`** JSONB (قاعده اجراشده، مانده‌های مشاهده‌شده، `rules_version`، `match_source`) · `created_at`.
**`dp_project_codes`** — `project_name_norm` unique · `code` (سطح ۵) · `enabled` · `source` (`manual|seed|auto`؛ `auto` = پیداشده توسط نردبان تطبیق پروژه، قابل مرور) · `matched_title` · `created_at`؛ seed اولیه lazy از `seed_data.py` (منبع: `eval/milad2/codes.txt`).
**`dp_person_aliases`** — `alias_norm` unique · `level4_code` · `person_name` · `confirmed_by` FK→users SET NULL · `confirmed_at` · `hit_count` — حافظه‌ی تطبیق نام (الگوی `vr_decisions`). جزئیات: [flows/daily-payments.md](flows/daily-payments.md).
