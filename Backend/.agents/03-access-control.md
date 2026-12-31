# ۰۳ — نقش‌ها و مدل دسترسی

این مهم‌ترین بخش برای تغییر ایمن است: داده‌ی سازمان (اسناد، چت‌ها، داده‌ی مالی) فقط با همین قواعد محافظت می‌شود.

## دو نوع نقش
**نقش سراسری** — `users.role` (`UserRole` در `features/auth/models.py`):
| مقدار | معنی |
|---|---|
| `super_admin` | بالاترین سطح. **اولین کاربر ثبت‌نام‌شده** خودکار این نقش را می‌گیرد (قفل `pg_advisory_xact_lock(7_204_001)` تا دو ثبت‌نام هم‌زمان هر دو ادمین نشوند). فقط او می‌تواند نقش دیگران را عوض کند. |
| `admin` | مدیر سازمان (CEO). به همه‌ی تیم‌ها/پروژه‌ها/گفتگوها (حتی چت شخصی دیگران) دسترسی دارد. |
| `user` | کاربر عادی؛ فقط به چیزهایی که اضافه شده. |

**دسترسی مالی (permission مستقل از نقش)** — `users.accounting_access` (+ `accounting_access_granted_by/at`). فقط **super_admin** با `PUT /admin/users/{id}/accounting-access {enabled}` آن را به هر کاربری (admin یا user) می‌دهد/می‌گیرد. مؤثر = `User.has_accounting_access` = super_admin **یا** فلگ (`UserContext.can_use_accounting`). super_admin همیشه دارد و قابل تغییر نیست (400) تا سازمان قفل نشود؛ ادمین معمولی نمی‌تواند واگذار کند حتی اگر خودش دسترسی داشته باشد. دسترسی از DB در هر درخواست خوانده می‌شود، پس لغو فوری اثر می‌کند. migration `0013` به ادمین‌های موجود فلگ را `true` داد (رفتار قبلی حفظ شد)؛ ادمین‌های جدید پیش‌فرض بدون دسترسی‌اند.

**دسترسی دفتر فنی (permission مستقل از نقش)** — registry شش قابلیت دارد: `technical_office.contracts.read|write`، `technical_office.statements.read|write` و `technical_office.incomes.read|write`. فقط **super_admin** با `PUT /admin/users/{id}/capabilities/{key} {enabled}` واگذار/سلب می‌کند؛ `GET /admin/capabilities` و `/auth/me.capabilities` از registry ساخته می‌شوند. مجوز `write` در همان بخش، `read` را هم می‌دهد؛ مجوزها بین سه بخش مستقل‌اند. همه‌ی GETها، exportها، PDF و دریافت پیوست به `read` یا `write` همان بخش نیاز دارند؛ mutationها، import، گردش‌کار درآمد و تغییر/حذف پیوست به `write` نیاز دارند. حذف قرارداد علاوه بر write قرارداد، write صورت‌وضعیت و درآمد می‌خواهد چون cascade حذف می‌کند؛ ساخت صورت‌وضعیت/درآمد و endpointهای ترکیبی به مجوز والد مربوط هم نیاز دارند. دسترسی برای همه‌ی شرکت‌هاست و scoping پروژه‌ای ندارد. router فقط با `TECHNICAL_OFFICE_ENABLED=true` ثبت می‌شود.

مجوز قدیمی `technical_office` و endpoint `PUT /admin/users/{id}/technical-office-access` برای سازگاری باقی‌اند و معنای «دسترسی کامل» دارند: واگذاری/لغو آن شش capability را هم واگذار/لغو می‌کند. migration `0073` دسترسی‌های قبلی را به هر شش مجوز تبدیل می‌کند. `super_admin` همه‌ی شش مجوز را ضمنی دارد؛ admin عادی دسترسی ضمنی ندارد. لغو مجوزها در درخواست بعدی اعمال می‌شود.

**گزارشات (گزارش حجم)** — قابلیت `volume_reports`؛ فقط super_admin واگذار می‌کند و ضمنی دارد؛ admin عادی نه. کل router ماژول (`require_volume_reports` در سطح router)، ابزار چت `get_volume_report` و بند آن در system prompt پشت همین قابلیت‌اند. عضویت پروژه همچنان جداگانه برای هر گزارش بررسی می‌شود. migration/backfill ندارد: بعد از deploy باید دستی واگذار شود. (در چت گروهی، پاسخ ابزارِ کاربرِ دارنده را همه‌ی اعضای همان پروژه می‌بینند.)

**بخش «کارپوشه» در UI** — فقط برای دارنده‌ی `workspace` یا کسی که حافظه‌ی دست‌کم یک پروژه را مدیریت می‌کند (admin، leader تیمی که پروژه دارد، یا عضو دارای permission `memory`). UI این را از `GET /auth/me/navigation` (`manages_projects`) می‌گیرد؛ endpointهای حافظه خودشان گارد دارند.

**بازرگانی** — قابلیت‌های `commerce.read` و `commerce.write` (write به read نیاز دارد)؛ فقط super_admin واگذار می‌کند و ضمنی دارد؛ admin عادی نه. GETها و exportها read و همه‌ی تغییرها write می‌خواهند (`require_commerce_read/write`). router فقط با `COMMERCE_ENABLED=true` ثبت می‌شود.

**مدیریت بودجه (permission مستقل از نقش)** — `users.budget_management_access` (+ `_granted_by/at`، migration `0053`). فقط **super_admin** با `PUT /admin/users/{id}/budget-management-access {enabled}` می‌دهد/می‌گیرد. مؤثر = super_admin یا فلگ، اما دارنده باید دسترسی مالی هم داشته باشد تا به صفحه‌ی داشبورد و پنل import دسترسی پیدا کند. لغو `accounting_access` مجوز مدیریت بودجه را هم پاک می‌کند. فقط این مجوز اجازه‌ی `GET/POST/DELETE /budget-dashboard/budgets*` (فهرست نسخه، import draft، تأیید و حذف) را می‌دهد؛ مشاهده‌ی عملکرد همچنان `accounting_access` می‌خواهد.

**دسترسی پرداختی‌های روزانه (permission مستقل از نقش)** — `users.daily_payments_access` (+ `_granted_by/at`، migration `0049`). فقط **super_admin** با `PUT /admin/users/{id}/daily-payments-access {enabled}` می‌دهد/می‌گیرد (هدف super_admin → 400؛ super_admin همیشه دارد؛ ادمین عادی خودکار ندارد). مؤثر = `User.has_daily_payments_access` = super_admin یا فلگ؛ از DB در هر درخواست خوانده می‌شود (لغو فوری). کل router `/daily-payments` با `require_daily_payments_access` بسته است و فقط با `DAILY_PAYMENTS_ENABLED=true` ثبت می‌شود. **کاملاً مستقل از دسترسی مالی است** (بدون backfill — دارنده‌ی `accounting_access` خودکار این را ندارد). جزئیات مالکیت و مصرف توکن در بخش daily_payments پایین همین سند.

**دسترسی مدیریت کاربران (permission مستقل از نقش)** — `users.user_management_access` (+ `_granted_by/at`، migration `0030`). فقط **super_admin** با `PUT /admin/users/{id}/user-management-access {enabled}` می‌دهد/می‌گیرد (super_admin هدف → 400؛ super_admin همیشه دارد). مؤثر = `User.has_user_management_access`؛ از DB در هر درخواست خوانده می‌شود (لغو فوری). برای تیم IT مشتری است بی‌آنکه admin شود: endpointها زیر `/user-management` (نه `/admin`) با `require_user_management_access`. کارها: لیست، ساخت (نقش همیشه `user`)، تغییر ایمیل/نام، ریست رمز (refresh tokenهای هدف باطل)، حذف. **دارنده‌ی غیر‌super فقط روی کاربر با نقش `user` که خودش هم این دسترسی را ندارد عمل می‌کند** (admin/super_admin/هم‌رده‌ها 403 — وگرنه با ریست رمز آن‌ها را تصاحب می‌کرد)؛ ریست رمز/ایمیل خودش مجاز، حذف خود برای همه 400. super_admin روی همه عمل می‌کند. تغییر نقش و واگذاری دسترسی‌ها همچنان فقط super_admin. حذف کاربر: FKها CASCADE/SET NULL‌اند (عضویت‌ها، توکن‌ها، چت‌های شخصی حذف؛ ستون‌های سازنده NULL).

**دسترسی مدیریت فضای کاری (permission مستقل از نقش)** — `users.workspace_access` (+ `_granted_by/at`، migration `0031`). فقط **super_admin** با `PUT /admin/users/{id}/workspace-access {enabled}` می‌دهد/می‌گیرد (هدف admin/super_admin → 400، چون همیشه دارند). مؤثر = `User.has_workspace_access` = admin/super_admin یا فلگ → `UserContext.manages_workspace`. دارنده می‌تواند: ساخت تیم، لیست همه‌ی تیم‌ها و دایرکتوری کاربران (`GET /teams/directory/users`، فقط id/email/name)، افزودن/حذف عضو و **leader** تیم، ساخت پروژه در هر تیم، لیست پروژه‌ها/اعضا، افزودن/حذف عضو پروژه و تعیین پرمیشن‌های عضو. **فقط مدیریت است، نه محتوا:** عمداً وارد `leads_team`/`is_project_member`/`require_project_access` نشده (اسناد، چت گروهی، حافظه، فایل‌منیجر و `require_project_manager` برای دارنده 403 می‌ماند). برای جلوگیری از تبدیل مدیریت به دسترسی محتوا، `forbid_self_grant`: دارنده‌ی غیر‌leader نمی‌تواند خودش را عضو تیم/پروژه کند یا پرمیشن خودش را بالا ببرد. dependencyها: `require_workspace_manager`، `require_team_workspace_manager`، `require_project_membership_manager`. فرانت: آیتم «فضای کاری» فقط برای `workspace_access` مؤثر نمایش داده می‌شود (leader بدون این دسترسی منو را نمی‌بیند ولی API برایش مثل قبل کار می‌کند).

**قابلیت‌های عمومی (Capabilities) — مکانیزم جدید به‌جای فلگ‌های بولی** — registry در `app/core/capabilities.py` (کلید، برچسب، توضیح، `implied_roles`، `requires`) و جدول `user_capabilities(user_id, capability, granted_by, granted_at)` با unique(user, capability) (migration `0062`). افزودن قابلیت تازه = یک ورودی در registry + guard با `context.has_capability(KEY)`؛ endpointها، `UserRead.capabilities` (`/auth/me`) و لیست سوییچ‌های UI ادمین همه از registry می‌آیند. `User.capability_grants` با `lazy="selectin"` همیشه همراه کاربر بارگذاری می‌شود؛ مؤثر = grant صریح **یا** نقش ضمنی (`User.capability_keys/has_capability`). فقط super_admin: `PUT /admin/users/{id}/capabilities/{key} {enabled}` (کلید ناشناخته 404؛ نقشی که ضمناً دارد 400)؛ `GET /admin/capabilities` (admin+). **شش فلگ قدیمی (`accounting`، `budget_management`، `technical_office`، `daily_payments`، `workspace`، `user_management`) هم اکنون ورودی registry هستند** (migration `0063` داده را به جدول کپی کرد). همهٔ `PUT /admin/users/{id}/*-access`های قدیمی فقط wrapper روی `admin.service.set_capability`اند (قواعد در registry: `implied_roles`، `requires` و لغو آبشاری وابسته‌ها، مثلاً لغو مالی ⇒ لغو مدیریت بودجه). **دورهٔ گذار:** ستون‌های `users.*_access(+granted_by/at)` هنوز وجود دارند، با هر grant/revoke dual-write می‌شوند و `User.has_capability` آن‌ها را هم می‌پذیرد تا rollback کد امن باشد؛ `has_*_access`ها فقط `has_capability` را صدا می‌زنند. حذف ستون‌ها = migration بعدی، وقتی هیچ کد/تستی مستقیم نمی‌خواندشان (`legacy_column` را هم از registry بردارید). فرانت: لیست سوییچ‌های پنل مدیریت کاملاً از `GET /admin/capabilities` (با `group`/`requires`) ساخته می‌شود.

**گرانت‌های محدوده‌دار (`projects.read`)** — قابلیتی با `scoped_types=("project","team")`؛ ردیف `user_capabilities` با `scope_type/scope_id` (migration `0064`؛ unique روی `(user, capability, coalesce(scope_type), coalesce(scope_id))`). یعنی «خواندنِ فقط یک پروژه» یا «همهٔ پروژه‌های یک تیم» برای کسی که عضو نیست، **حتی اگر پروژه خصوصی باشد** (گرانت صریح بر `is_private` غالب است). همان سطح `read_only` است (نه نوشتن/حافظه/چت گروهی)؛ idها در `build_user_context` به `read_all_project_ids` اضافه می‌شوند. API (فقط super_admin برای نوشتن، admin+ برای خواندن): `GET/POST /admin/users/{id}/grants`، `DELETE /admin/users/{id}/grants/{grant_id}`؛ نوع scope غیرمجاز/قابلیت غیرمحدوده‌دار 400، پروژه/تیم ناموجود 404، نقش ضمنی 400. سوییچ ساده برای قابلیت محدوده‌دار 400 است. `has_capability` فقط ردیف‌های بدون scope را می‌شمارد.

**قالب‌ها و انتساب گروهی** — جدول `access_presets` (نام یکتا، توضیح، فهرست کلیدهای قابلیت ساده؛ migration `0064`). فقط قابلیت‌های بدون scope و با پیش‌نیازِ داخل همان قالب (وگرنه 400). `GET /admin/presets` (admin+)، `POST/PUT/DELETE /admin/presets` و `POST /admin/presets/{id}/apply {user_ids, mode: add|replace}` و `POST /admin/capabilities/{key}/bulk {user_ids, enabled}` (فقط super_admin). `apply` قابلیت‌های ضمنیِ نقش را رد می‌کند، هرگز روی خود فراخواننده/super_admin اثر نمی‌گذارد (`skipped`)، و در `replace` دسترسی‌های ساده‌ی دیگر را هم برمی‌دارد؛ `bulk` خطای هر کاربر را در `failed` برمی‌گرداند و متوقف نمی‌شود. UI: تب «قالب‌ها» و «انتخاب گروهی» در تب کاربران.

**ماژول `core/policy.py`** — تصمیم‌های دسترسی سطح پروژه در یک جا (`can_participate_in_project`، `can_read_project_content`، `can_write_project_documents`، `can_use_project_memory`، `can_manage_project`، `can_manage_project_members`، `can_view_project_members`)؛ `require_project_access`، volume_report، لیست اعضا، ساخت چت گروهی، `require_conversation_access` و WebSocket همه از آن می‌گذرند. **ماتریس اجرایی:** `tests/features/access_control/test_permission_matrix.py` (۹ بازیگر × ۷ عمل روی پروژهٔ عمومی و خصوصی) — با تغییر هر قاعده باید این جدول و بخش «ماتریس دسترسی» همین سند هم‌زمان عوض شوند.

**`projects.read_all` (مشاهدهٔ همهٔ پروژه‌ها — فقط خواندنی)** — ضمنی برای admin/super_admin. دارنده‌ی غیر‌admin می‌تواند: اسناد/فایل‌ها/پوشه‌ها/پیش‌نمایش و دانلود **پروژه‌های غیرخصوصی** را ببیند (`require_project_access`)، آن پروژه‌ها را در `GET /projects/mine` با `access="read_only"` ببیند، و در چت شخصی به‌عنوان پایگاه دانش لینک کند (agent از `resolve_retrieval_scope` می‌خواند؛ هر بار دوباره چک می‌شود پس لغو فوری اثر می‌کند). **نمی‌تواند:** نوشتن/آپلود/پوشه، مدیریت اعضا یا پرمیشن، حافظهٔ پروژه (REST و ابزارهای agent: `resolve_member_scope` فقط عضویت)، چت گروهی پروژه، لیست اعضا، گزارش حجم (endpointهای گزارش فقط عضو؛ فقط ابزار چت `get_volume_report` گزارش‌های منتشرشده را از scope می‌خواند). پیاده‌سازی: `UserContext.read_all_project_ids` (در `build_user_context` فقط برای دارنده‌ی غیر‌admin: idهای پروژه‌های `is_private=false`) و `can_read_project()`؛ `is_project_member` عمداً بی‌تغییر (مشارکت/چت گروهی). هر خواندن از مسیر read-all لاگ می‌شود (`read-all access: user= project=`). `build_user_context` تنها سازندهٔ `UserContext` است (REST و WebSocket هر دو).

**پروژهٔ خصوصی (`projects.is_private`)** — پیش‌فرض false (همهٔ پروژه‌های موجود عمومی ماندند؛ اعطای `projects.read_all` عملی عمدی است). پروژهٔ خصوصی از دید دارندگان `read_all` پنهان است؛ اعضا/سرپرست تیم/admin بی‌تأثیر. سازنده هنگام ساخت (`POST /teams/{id}/projects {is_private}`) و بعداً سرپرست همان تیم یا admin با `PUT /projects/{id}/privacy {is_private}` (`require_project_manager`؛ مدیر فضای کاری تفویضی نه) تعیین می‌کند. `GET /admin/projects` (admin+) فهرست پروژه‌های عادی با تیم و وضعیت را برای پنل مدیریت می‌دهد؛ کتابخانهٔ مشترک را نمایش نمی‌دهد.

**کتابخانهٔ اسناد نگهداری‌شده** — پروژهٔ داخلی یگانه با `projects.is_shared_library=true` و تیم والد `teams.is_system=true` است. برای همهٔ کاربران به شکل `access="read_only"` در `/projects/mine` ظاهر می‌شود و در `/teams`, `/teams/mine` و فهرست پروژه‌های پنل ادمین نمایش داده نمی‌شود. `require_project_access` محتوایش را می‌خواند، اما dependencyهای نوشتن، مدیریت اعضا، تغییر privacy و حذف آن را رد می‌کنند. هنگام حذف پروژه با `DELETE /projects/{id}?preserve_documents=true` (پیش‌فرض)، اسناد به کتابخانه منتقل می‌شوند و فایل فیزیکی/chunks/embeddings حفظ می‌شوند؛ با `false` سندها از مسیر cleanup عادی حذف می‌شوند. آپلود بایت‌به‌بایت یکسان در پروژهٔ دیگر از dedup فعلی استفاده می‌کند و پردازش/embedding را دوباره اجرا نمی‌کند.

**نقش داخل تیم** — `team_memberships.role` (`TeamRole`): `leader` یا `member`. یک نفر می‌تواند در تیم A لیدر و در تیم B عضو ساده باشد. (مفهوم «Leader Team» در سند اولیه‌ی نیازمندی.)

**سقف مصرف توکن** — `users.token_limit` (NULL = نامحدود)، `tokens_used`، `token_period_start`، `token_limit_set_by/at` (migration `0017`) + جدول audit `llm_usage`. مدیریت (از migration `0027` فقط super_admin؛ admin فقط می‌خواند): تعیین/حذف سقف `PUT /admin/users/{id}/token-limit {limit|null}`، تمدید `POST …/extend {add}` (فقط وقتی سقف دارد؛ مصرف دست‌نخورده)، ریست `POST …/reset` (مصرف=۰ و دوره‌ی جدید؛ تاریخچه‌ی `llm_usage` می‌ماند)، گزارش `GET …/token-usage`. **super_admin هرگز محدود نمی‌شود** (هدف → 400)؛ super_admin برای همه جز خودش. اعمال: ۴۲۹ با `detail="token_quota_exceeded"` قبل از شروع چت شخصی (قبل از ذخیره‌ی پیام) و Run/Continue گزارش حجم؛ در چت گروهی پیام انسانی ثبت و به‌جای پاسخ AI یک پیام اعلان؛ **نرم**: بین گام‌های agent (چت: پیام ثابت، گزارش حجم: `agent_incomplete`) هم چک می‌شود، پس حداکثر یک فراخوانی مدل سرریز دارد. **سقف دلاری** (پلن نقش‌ها، override کاربر، سوئیچ enforced، و endpointهای token-limit قدیمی): نوشتن فقط super_admin، خواندن admin+ (جزئیات در flows/token-quota.md). **قیمت مدل‌ها** (`/admin/model-prices`): ویرایش/حذف فقط super_admin، خواندن و `cost-summary` برای admin+. جزئیات: [flows/token-quota.md](flows/token-quota.md).

**دسترسی واگذارشده‌ی پروژه** — `project_memberships.permissions` (JSONB، پیش‌فرض خالی؛ migration `0016`). فهرست مجاز در `projects/permissions.py`: `documents` (آپلود/حذف/تغییر نام/انتقال/کپی/پوشه/retry/cancel در فایل‌منیجر) و `memory` (حافظه‌ی پروژه). **روی هر پروژه جدا** است (در پروژه‌ی A بله، در B نه). فقط leader همان تیم، admin یا super_admin می‌دهد/می‌گیرد: `PUT /projects/{id}/members/{user_id}/permissions {permissions:[…]}` (نام ناشناخته 400، غیرعضو پروژه 404). leader/admin همیشه همه را دارند. **مدیریت اعضای پروژه و خود واگذاری هرگز واگذار نمی‌شود** (عضو نمی‌تواند دسترسی خودش را بالا ببرد). دسترسی مالی همان‌طور سراسری و فقط super_admin می‌ماند.

**سلسله‌مراتب سازمانی**: `System Admin` ← `CEO(admin)` ← `Leader Team` ← `User`. «افراد باید توسط لیدر تیم به پروژه assign شوند و پروژه هم توسط لیدر ساخته می‌شود.»

**سوییچ حساب / جعل هویت کاربر (Impersonation)**:
- فقط `super_admin` مجاز است بدون نیاز به کلمه عبور وارد حساب هر کاربر دیگر شود (`POST /api/v1/admin/impersonate/{user_id}`).
- توکن JWT کاربر هدف با claim اختیاری `impersonator_id` تولید می‌شود و `UserContext` فیلدهای `impersonator` و `is_impersonated` را ست می‌کند.
- برای انجام عملیات عادی (چت، اسناد، پروژه‌ها، سهمیه توکن)، سیستم دقیقاً با هویت و دسترسی‌های کاربر هدف رفتار می‌کند.
- در وابستگی‌های مدیریتی (`require_role`)، اگر `impersonator` سوپر ادمین باشد، دسترسی به endpointهای مدیریت کاربران و سوییچ کاربر حفظ می‌شود تا سوپر ادمین بتواند مستقیم بین کاربران جابه‌جا شود یا با `POST /api/v1/admin/stop-impersonation` به حساب اصلی خود برگردد.

## `UserContext` (`core/dependencies.py`)
در هر درخواست احراز‌هویت‌شده ساخته می‌شود (`get_current_user_context`) و شامل:
- `user`, `id`, `role`
- `team_ids` — همه‌ی تیم‌های کاربر (leader یا member)
- `led_team_ids` — تیم‌هایی که لیدرش است
- `project_ids` — `get_user_project_ids`: عضویت پروژه **join‌شده با عضویت تیمِ همان پروژه**؛ یعنی عضویت پروژه‌ای که کاربر دیگر عضو تیمش نیست نادیده گرفته می‌شود
- `is_admin` = `role in (SUPER_ADMIN, ADMIN)`
- `leads_team(team_id)` = `is_admin or team_id in led_team_ids`
- `project_permissions` — `{project_id: frozenset}` از همان query عضویت (بدون query اضافه)؛ `project_permission_set/has_project_permission(project_id, team_id, perm)` = leader/admin همه، وگرنه آنچه عضویت دارد
- `project_permissions` — `{project_id: frozenset}` از همان query عضویت (بدون query اضافه)؛ `project_permission_set/has_project_permission(project_id, team_id, perm)` = leader/admin همه، وگرنه آنچه عضویت دارد (WebSocket هم همین را می‌سازد)
- `is_project_member(project_id)` = `is_admin or project_id in project_ids`  ← ⚠️ **ادمین به‌طور خودکار عضو همه‌ی پروژه‌ها حساب می‌شود**

هزینه: هر درخواست ۳ query اضافه برای ساخت context (+ query خود کاربر).

## Dependencyها
| dependency | شرط | استثنا |
|---|---|---|
| `get_current_user` | Bearer JWT معتبر (HS256، `sub`=uuid) و کاربر **هنوز در DB وجود دارد** | 401 |
| `get_current_user_context` | بالا + ساخت `UserContext` | |
| `require_role(*roles)` | `user.role in roles` | 403 |
| `require_admin` / `require_super_admin` | admin+super / فقط super | 403 |
| `require_team_manager(team_id)` | `context.leads_team(team_id)` | 403 |
| `require_project_manager(project_id)` | لیدر تیمِ پروژه یا admin → خروجی `Project` | 404 اگر پروژه نباشد |
| `require_project_permission(perm)` | leader تیمِ پروژه، admin، یا عضو پروژه‌ای که `perm` به او داده شده → خروجی `Project` | 403 / 404 |
| `require_project_access(project_id)` | عضو پروژه، یا لیدر تیم پروژه، یا admin → خروجی `Project` | |
| `chat.dependencies.require_conversation_access` | شخصی: صاحب یا admin. گروهی: عضو پروژه (`is_project_member`) یا لیدر تیم پروژه | 403/404 |

نکات:
- نقش از **DB** در هر درخواست خوانده می‌شود (نه از claim `role` داخل JWT)، پس تغییر نقش فوراً اثر می‌کند. access token را نمی‌شود ابطال کرد (stateless)؛ فقط حذف کاربر از DB یا انقضا (۳۰ دقیقه).
- WebSocket دور از `Depends` است: `_authenticate_websocket` در `chat/router.py` همان منطق را دستی تکرار می‌کند (**اگر قاعده‌ی دسترسی عوض شد هر دو جا را عوض کنید**).

## ماتریس دسترسی (رفتار واقعی کد)
| کار | user عادی | عضو پروژه | leader همان تیم | admin | super_admin |
|---|:-:|:-:|:-:|:-:|:-:|
| ساخت تیم / لیست همه‌ی تیم‌ها | ✗ | ✗ | ✗ | ✓ | ✓ |
| دیدن اعضای تیم | ✗ (مگر عضو تیم) | عضو تیم ✓ | ✓ | ✓ | ✓ |
| افزودن/تغییر نقش **member** | ✗ | ✗ | ✓ (تیم خودش) | ✓ | ✓ |
| تعیین **leader** / حذف leader | ✗ | ✗ | ✗ | ✓ | ✓ |
| حذف member از تیم (+ قطع دسترسی پروژه‌های آن تیم) | ✗ | ✗ | ✓ | ✓ | ✓ |
| ساخت پروژه در تیم | ✗ | ✗ | ✓ | ✓ | ✓ |
| لیست پروژه‌های تیم | عضو تیم: فقط پروژه‌های خودش | | همه‌ی پروژه‌های تیم | همه | همه |
| افزودن/حذف عضو پروژه (فقط از اعضای همان تیم) | ✗ | ✗ | ✓ | ✓ | ✓ |
| دیدن پروژه / اعضا / اسناد / چت گروهی | ✗ | ✓ | ✓ | ✓ | ✓ |
| آپلود/retry/cancel/حذف/تغییر نام سند **پروژه** و همه‌ی عملیات فایل‌منیجر (پوشه، move/copy، آپلود آرشیو) | ✗ | فقط با پرمیشن `documents` | ✓ | ✓ | ✓ |
| دیدن درخت پوشه‌ها و جست‌وجوی نام فایل | ✗ | ✓ | ✓ | ✓ | ✓ |
| لیست/ساخت/ویرایش/حذف **حافظه‌ی پروژه** از REST | ✗ | فقط با پرمیشن `memory` | ✓ | ✓ | ✓ |
| واگذاری/لغو پرمیشن پروژه به عضو | ✗ | ✗ | ✓ | ✓ | ✓ |
| آپلود سند داخل **گفتگو** | صاحب گفتگو | هر شرکت‌کننده‌ی گروه | ✓ | ✓ | ✓ |
| ارسال **پیام صوتی** داخل گفتگو (`POST …/voice`) و retry ترنسکرایب | صاحب گفتگو (+`enforce_quota`) | هر شرکت‌کننده‌ی گروه | ✓ | ✓ | ✓ |
| دانلود کلیپ پیام صوتی (`GET …/messages/{mid}/audio`) | صاحب گفتگو | هر شرکت‌کننده‌ی گروه | ✓ | ✓ | ✓ |
| دیدن چت شخصی دیگران | ✗ | ✗ | ✗ | ✓ | ✓ |
| تغییر نقش سراسری | ✗ | ✗ | ✗ | ✗ | ✓ |
| `/admin/users`, `/admin/documents` | ✗ | ✗ | ✗ | ✓ | ✓ |
| `/hints/ingest`, `/freshness` (عملیاتی؛ داده‌ی مالی نمی‌دهند) | ✗ | ✗ | ✗ | ✓ | ✓ |
| `/accounting-db/queries`, `/queries/stats` (نظارت) | ✗ | ✗ | ✗ | ✓ **و** دسترسی مالی | ✓ |
| feedback و export یک پاسخ مالی | ✗ | ✗ | ✗ | دسترسی مالی؛ صاحب log یا ادمین | ✓ |
| استفاده از ابزار مالی `ask_accounting_db` (فقط چت شخصی، نه گروهی) | ✗ (مگر دسترسی مالی داده شده) | ✗ (مگر داده شده) | ✗ (مگر داده شده) | **فقط با دسترسی مالی** | ✓ همیشه |
| `PUT /admin/users/{id}/accounting-access` | ✗ | ✗ | ✗ | ✗ | ✓ |
| دیدن اسناد/فایل‌های پروژهٔ **عمومی** بدون عضویت (`projects.read_all`) | فقط با قابلیت (read-only) | — | — | ✓ (ضمنی) | ✓ |
| `PUT /admin/users/{id}/capabilities/{key}` · `PUT /projects/{id}/privacy` | ✗ · ✗ | ✗ · ✗ | ✗ · ✓ (تیم خودش) | ✗ · ✓ | ✓ · ✓ |
| `/technical-office/*` | ✗ (مگر capability همان بخش) | ✗ (مگر capability همان بخش) | ✗ (مگر capability همان بخش) | **فقط با capability همان بخش** | ✓ همیشه |
| `PUT /admin/users/{id}/technical-office-access` | ✗ | ✗ | ✗ | ✗ | ✓ |
| ساخت تیم/پروژه، مدیریت اعضای تیم/پروژه و پرمیشن‌ها در **هر** تیم | ✗ | ✗ | فقط تیم خودش | ✓ | ✓ (و دارنده‌ی «مدیریت فضای کاری») |
| `PUT /admin/users/{id}/workspace-access` | ✗ | ✗ | ✗ | ✗ | ✓ |
| `PUT /admin/users/{id}/user-management-access` | ✗ | ✗ | ✗ | ✗ | ✓ |
| `/user-management/*` (ساخت/ریست رمز/ایمیل/حذف کاربر عادی) | ✗ (مگر دسترسی داده شده) | ✗ (مگر داده شده) | ✗ (مگر داده شده) | **فقط با دسترسی مدیریت کاربران** | ✓ (روی همه) |

قواعد مهم:
0. **محتوای مالی در چت:** ابزار مالی در گفتگوی گروهی (`project_group`) در دسترس نیست (پاسخ برای همه‌ی اعضا پخش می‌شود). پیام assistant با artifact `sql_result` علامت `messages.contains_financial` می‌گیرد؛ در `GET /chat/conversations/{id}` و `/messages` برای خواننده‌ی **بدون دسترسی مالی** متن به `FINANCIAL_PLACEHOLDER` تبدیل و `sources`/`artifacts` خالی می‌شود (ادمین بدون دسترسی که چت شخصی دیگران را می‌بیند، یا کاربری که دسترسی‌اش لغو شده)، پخش websocket همیشه بدون محتوای مالی است، و در تاریخچه‌ی ارسالی به مدل نیز همین جایگزینی انجام می‌شود تا مدل ارقام را تکرار نکند (`financial.py`، `AgentEngine._build_messages`). بخش مالی system prompt فقط برای کاربر دارای دسترسی (و چت غیرگروهی) اضافه می‌شود. ⚠️ حافظه‌ی پروژه برای همه‌ی اعضا خوانا است؛ فقط prompt ابزار حافظه ذخیره‌ی داده‌ی مالی را ممنوع می‌کند (کد جلویش را نمی‌گیرد).
1. دسترسی به **پروژه** فقط از راه `project_memberships` است و عضو پروژه باید عضو **تیمِ پروژه** هم باشد (در `add_project_member` چک می‌شود و در `get_user_project_ids` هم join است).
2. **حذف از تیم** در `access_control.service.remove_user_from_team` همه‌ی `project_memberships` کاربر در پروژه‌های آن تیم را هم پاک می‌کند.
3. سازنده‌ی پروژه خودکار عضو پروژه می‌شود.
4. تغییر نقش `leader→member` توسط leader دیگر ممکن است: `POST /teams/{id}/members` با `role=member` فقط `leads_team` می‌خواهد؛ فقط **ارتقا به leader** admin می‌خواهد. (رفتار فعلی؛ در صورت نیاز سخت‌گیری شود.)
5. حذف تیم با `DELETE /teams/{id}` فقط برای leader همان تیم یا admin/super_admin است؛ مدیر واگذارشدهٔ فضای کاری مجاز نیست. پروژه با `DELETE /projects/{id}` فقط برای leader همان تیم/admin حذف می‌شود. در هر دو، نگهداری اسناد پیش‌فرض و گفتگوهای گروهی/حافظه‌های وابسته حذف می‌شوند؛ تغییر نام تیم/پروژه endpoint ندارد.

## تعیین «scope بازیابی» برای agent (`agent/scope.py`)
`resolve_retrieval_scope(context, conversation) -> project_id | None` تعیین می‌کند agent کدام **پایگاه دانش پروژه** را ببیند:
- گفتگوی `project_group` ← همیشه `conversation.project_id`
- گفتگوی `personal` ← `linked_project_id` اگر تنظیم شده **و کاربر هنوز عضو آن پروژه است** (هر بار دوباره چک می‌شود؛ ادمین همیشه عضو حساب می‌شود)؛ وگرنه `None`
علاوه بر پروژه، همیشه اسناد **خود گفتگو** (`conversation_id`) قابل‌دیدن‌اند.

## فیلتر دسترسی اسناد (`retrieval/access_filter.py`)
`accessible_documents_filter(project_id, conversation_id)`:
```
Document.status == READY  AND  ( Document.conversation_id == :conversation_id
                                  OR Document.project_id == :project_id   -- فقط اگر project_id داده شده )
```
- این فیلتر **داخل خود query برداری** اعمال می‌شود (نه بعد از آن) تا chunk غیرمجاز هرگز به LLM نرسد.
- `conversation_id` عمداً non-optional است: `== None` در SQLAlchemy به `IS NULL` تبدیل می‌شود و اسناد پروژه را بی‌قید باز می‌کرد.
- ابزارهای خواندن سند (`get_document_info`, `read_document_pages`, `read_entire_document`) از `_get_accessible_document` استفاده می‌کنند که همین فیلتر را روی یک سند اعمال می‌کند؛ پس مدل با حدس زدن UUID نمی‌تواند سند پروژه‌ی دیگر را بخواند (نتیجه: «Document not found or not accessible»).
- **جست‌وجوی محتوا در File Manager** (`retrieval/content_search.py`) conversation ندارد و از `project_documents_filter(project_id)` در **همان فایل** استفاده می‌کند: `status == READY AND project_id == :project_id` (اسناد گفتگو هرگز). فقط پشت `require_project_access`.
- `uploaded_by` فقط metadata است و **هیچ‌وقت دسترسی نمی‌دهد**.

## اصل «ابزار به آرگومان مدل اعتماد نمی‌کند»
`BaseTool` مستند می‌کند که هر ابزار باید دسترسی را از `context` و `conversation` خودش دوباره بسنجد. مدل فقط *انتخاب* می‌کند کدام سند/پروژه، نه اینکه اجازه داشته باشد. `ToolRegistry.dispatch` هر `ForbiddenError` را به متن `Permission Denied` تبدیل می‌کند.

## WebSocket
- توکن در query string (`?token=`) — محدودیت مرورگر.
- بعد از handshake و چک دسترسی، اتصال باز می‌ماند؛ **حذف کاربر از پروژه اتصال باز را قطع نمی‌کند** (فقط اتصال‌های جدید رد می‌شوند). ← [known-issues.md](known-issues.md)
- گفتگوی شخصی هم WS دارد (فقط برای event `document_status`): مجاز برای صاحب یا admin.

## فهرست «کجا چه چیزی چک می‌شود» (برای بازبینی/تغییر)
| مکان | چک |
|---|---|
| `core/dependencies.py` | همه‌ی dependencyهای بالا |
| `access_control/router.py` | قواعد leader/member داخل خود handlerها (نه dependency) |
| `projects/service.add_project_member` | عضو تیم بودن کاربر هدف |
| `projects/router.list_team_projects` | فیلتر پروژه‌های قابل‌دیدن عضو ساده |
| `chat/service.create_conversation` / `update_conversation` | عضویت پروژه برای group/link |
| `chat/service.get_or_create_personal_conversation` | `conversation.created_by == context.id` (وگرنه **بی‌صدا گفتگوی جدید می‌سازد**) |
| `chat/router.conversation_websocket` | احراز و دسترسی WS |
| `documents/router.py` | `require_project_access` / `require_project_manager`؛ بررسی `document.project_id == project.id` در retry/delete/cancel. فایل‌منیجر: `folder_service.get_folder` و `file_ops.resolve_selection` هر پوشه/سند را با `project_id` تطبیق می‌دهند (آیتم پروژه‌ی دیگر = 404). پوشه هرگز مرز دسترسی نیست؛ `accessible_documents_filter` دست‌نخورده است |
| `memory/router.py` | `require_project_manager` + `memory.project_id == project.id` |
| `db_connector/router._get_owned_log` | صاحب log یا admin (برای feedback/export) |
| `agent/tools/*` | `resolve_retrieval_scope` (خواندن؛ شامل read_all) + فیلتر اسناد؛ ابزارهای حافظه `resolve_member_scope` (فقط عضو) |

## data_lab
router `/data-lab` (فقط با `DATA_LAB_ENABLED=true`). دو قابلیت registry: `data_lab.view` (خواندن) و `data_lab.analyst` (خواندن و تغییر)؛ super_admin ضمنی. **هر دو همه‌ی شرکت‌ها و پروژه‌ها را می‌بینند** و مستقل از عضویت پروژه‌ی Orbit و دسترسی مالی‌اند؛ دسترسی محدوده‌دار مدیر پروژه در فاز ۴ می‌آید. ← [flows/data-lab.md](flows/data-lab.md)

## volume_report
پیش‌شرط همه‌ی endpointها قابلیت `volume_reports` است (وگرنه 403). دامنه‌ی دسترسی = پروژه‌ی Orbit (`vr_reports.project_id`)؛ جدول دسترسی جدید ندارد. اعضای پروژه (و leader تیم والد/admin) گزارش را می‌بینند/می‌سازند/اجرا و منتشر می‌کنند؛ غیرعضو 403، گزارش ناموجود 404، سند پروژه‌ی دیگر 404. ویرایش تنظیمات سراسری (شرکت‌ها، نوع کارگاه، پارامترهای تبدیل، **آستانه‌های مدیریتی `PUT /settings/thresholds`**، **کد پروژه‌ی واحد `PUT /settings/sites/{id}`**): فقط admin یا کاربری با `led_team_ids` غیرتهی (وگرنه 403)؛ `GET /catalog` و `GET /settings/thresholds` برای هر دارنده‌ی `volume_reports` (داشبورد برای رنگ چراغ‌راهنما به آن نیاز دارد). آپلود فایل منبع همچنان فقط leader/admin در فایل‌منیجر. `GET /volume-reports/insights?project_id=` و مسیرهای بسته‌ی هفتگی (`/{id}/weekly-pack*`) = عضو پروژه (مثل هر endpoint گزارش؛ غیرعضو 403).

## daily_expenses
router `/daily-expenses` (فقط با `DAILY_EXPENSES_ENABLED=true`) با **همان** `require_daily_payments_access` بسته است (permission مستقل پرداختی‌های روزانه؛ مجوز جدا ندارد) و service دوباره چک می‌کند؛ batch فقط برای سازنده/ادمین.

## daily_payments
کل router `/daily-payments` (فقط با `DAILY_PAYMENTS_ENABLED=true` ثبت می‌شود) با `Depends(require_daily_payments_access)` بسته است — **فلگ مستقل `daily_payments_access`** (migration `0049`؛ super_admin همیشه؛ دیگران فقط با واگذاری super_admin از `PUT /admin/users/{id}/daily-payments-access`؛ **کاملاً مستقل از `accounting_access`** — داشتن دسترسی مالی این ماژول را باز نمی‌کند و برعکس) و service هم همان را دوباره چک می‌کند (`can_use_daily_payments`؛ لغو فوری مؤثر است). مالکیت batch = سازنده یا ادمین (`_get_owned_batch`، الگوی `_get_owned_log`)؛ کاربر دیگری با دسترسی batch غریبه را **404** می‌بیند (بدون افشای وجود)؛ لیست batchها برای ادمین همه و برای بقیه فقط ساختِ خودشان. endpointهای `/settings/project-codes` و عملیات ردیف/alias/preview/run/export همگی زیر همین dependency هستند. مصرف LLM (تطبیق نام/شبا) داخل `usage_scope(سازنده‌ی batch, "dp")` ثبت می‌شود و `tokens_used` او را کم می‌کند؛ شروع preview/run با `enforce_quota` هم بسته می‌شود (past-سقف = 429). داده‌ی حساس: شبا فقط در `dp_rows/dp_voucher_lines` ذخیره می‌شود و هرگز در لاگ نمی‌آید؛ LLM فقط نام (و برای شبا فقط رشته‌ی شرح) می‌گیرد — نکته S6 در [flows/daily-payments.md](flows/daily-payments.md) آمده است.

## تاریخچه‌ی بکاپ راهکاران
`GET /admin/rahkaran-backups/*` با `require_admin` محافظت می‌شود. دسترسی مالی جداگانه لازم نیست؛ این API فقط metadata فایل، زمان‌بندی و نتیجه‌ی عملیات را می‌دهد و credential SMB یا محتوای فایل بکاپ را برنمی‌گرداند.
