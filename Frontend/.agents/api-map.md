# نقشهٔ ارتباط API فرانت

همهٔ مسیرها به‌صورت path نسبی در کلاینت‌های feature تعریف می‌شوند. پایهٔ درخواست، خطا، توکن/refresh و آپلود در src/shared/lib/apiClient.ts است؛ rewrite /api/v1 به backend در next.config.js تنظیم شده. فهرست زیر دامنه و مسئولیت را نشان می‌دهد، نه schema کامل payloadها.

| دامنه | API client | مسیرهای اصلی/خانواده‌ها |
|---|---|---|
| نشست/برند | features/auth/api/authApi.ts, shared/lib/branding.ts | /auth/login, /auth/register, /auth/logout, /auth/me, /auth/refresh, /auth/me/quota, /auth/me/usage, /branding. |
| چت | features/chat/api/chatApi.ts | /chat/runtime-settings (اجبار reasoning از env), /chat/conversations (هر مورد `has_active_turn`), /chat/conversations/{id}, /messages, /documents, /documents/batch, /documents/{documentId} (DELETE فقط ارسال‌نشده) و /file, /preview, `attachment_ids` در ارسال, **/chat (شروع turn + SSE و reasoning_effort), /chat/conversations/{id}/stream (اتصال دوباره به پاسخ در حال تولید), /chat/conversations/{id}/stop**؛ stream SSE/WebSocket در همین feature. |
| پرس‌وجوی مالی در چت | features/chat/api/accountingApi.ts | /accounting-db/queries/{id}/rows, /export, /feedback. |
| workspace | shared/lib/workspaceApi.ts | /teams (حذف تیم با preserve_documents)، /teams/mine، اعضا/پروژه‌های تیم، /projects/{id} (حذف پروژه با preserve_documents)، /projects/mine، مجوزها و فایل/پوشه‌های پروژه. |
| اسناد | features/documents/api/documentsApi.ts | /projects/{id}/documents, /folders, /files, /archives؛ upload batch، preview/download، retry/reprocess و CRUD فایل/پوشه. |
| حافظه | features/memory/api/memoryApi.ts | /projects/{id}/memories و عملیات روی حافظه. |
| مدیریت | features/admin/api/adminApi.ts | /admin/users، role/access/quota/token usage، /admin/documents، /admin/branding، /admin/model-prices، /admin/usage، backup import/export. |
| مدیریت کاربران | Screen خودش از API مربوطه استفاده می‌کند | /user-management/users, /user-management/users/{id}, /reset-password. |
| بودجه | features/budget-dashboard/api/budgetDashboardApi.ts | /budget-dashboard؛ عملکرد و بودجه‌ی تعدیل‌شده با from/to fiscal month؛ `/budgets` list/import/approve/delete و `/period-inputs` (GET/PUT ورودی‌های دستی ماهانه) برای مجوز مدیریت بودجه؛ تاریخ تصویب و سال مالی خودکار از فایل خوانده می‌شود. |
| پرداخت روزانه | features/daily-payments/api/dailyPaymentsApi.ts | /daily-payments، batch detail/preview/run/job/cancel، aliases، row update، /settings/project-codes، xlsx export. |
| بازرگانی | features/commerce/api/commerceApi.ts | کالا/طرف‌حساب، خرید، فروش (با تخصیص به خریدها)، موجودی، کاردکس، شماره سند گروهی و خروجی XLSX. |
| دفتر فنی | features/technical-office/api/technicalOfficeApi.ts | contracts/statements/incomes با sort و فیلتر ستونی و `summary` کل-فیلتر، facets، bulk-workflow، grouped statements، import/template، export هم‌فیلتر، PDF نامه درآمد و پیوست درآمد (بارگذاری/جایگزینی، دریافت و حذف). |
| ناوبری | features/auth/api/authApi.ts | `GET /auth/me/navigation` → `manages_projects` برای نمایش «کارپوشه». |
| گزارش حجم | features/volume-reports/api/volumeReportApi.ts | /volume-reports, /catalog، report CRUD/run/continue/recompute/reopen/publish، files، questions/review، results، activity، analytics، insights، weekly packs و settings. |
| آزمایشگاه داده | features/data-lab/api/dataLabApi.ts | /data-lab: status (probe)، companies، coverage، files (list/upload/import-volume-reports/PATCH/reprocess/DELETE)، sheets/{id}/source و records. |

## رفتارهای مهم سطح API

- authorizedFetch درخواست دارای توکن می‌سازد، refresh نشست را مدیریت می‌کند و در 401 نشست را revoke/رویداد unauthorized منتشر می‌کند. خطاها با ApiError/parseErrorMessage قابل نمایش‌اند.
- برای ارسال فایل، از uploadRequest استفاده می‌شود تا progress و abort قابل مدیریت باشد. بعضی endpointهای streaming/download مسیرهای خاص دارند و ممکن است authorizedFetch را مستقیم بخواهند.
- **turn شخصی روی سرور مستقل از اتصال است** (جزئیات: Backend/.agents/flows/chat-personal-sse.md): بستن صفحه/رفتن به گفتگوی دیگر فقط اتصال را قطع می‌کند و پاسخ ذخیره می‌شود. `useChat.loadConversation` اگر آخرین پیام assistant `status="generating"` باشد، آن را به‌صورت pending نشان می‌دهد و با `attachToTurn` (`snapshot` سپس رویدادها) دوباره وصل می‌شود؛ دکمهٔ «توقف» `POST …/stop` را می‌زند و stream را باز نگه می‌دارد تا پاسخ نیمه‌کاره‌ی ذخیره‌شده با `done` برسد (فقط اگر سرور `stopped:false` بدهد اتصال محلی قطع می‌شود). ۴۰۹ یعنی هنوز پاسخ می‌دهد. `steps` ذخیره‌شده خام است و با `hydrateAgentSteps` به برچسب فارسی تبدیل می‌شود (در چت گروهی هم، برای پیام WebSocket و catch-up، در `receiveMessage`).
- چت پاسخ SSE را chunk به chunk parse می‌کند (features/chat/lib/eventStream.ts) و وضعیت ابزار/agent را از eventها به فعالیت فارسی تبدیل می‌کند (agentStatus.ts). تغییرات این parser را با تست contract بررسی کن.
- probeهای module روی API backend انجام می‌شوند؛ منوی sidebar ممکن است هنگام probe در حالت نامعلوم باشد. خاموش/روشن‌کردن این featureها صرفاً با تغییر UI انجام نمی‌شود.
- برای endpoint schema، فیلدهای permission و وضعیت دقیق، به features/<domain>/types.ts و متد متناظر در api/*Api.ts مراجعه کن. برای گزارش حجم، FRONTEND_PLAN.md سابقهٔ جزئیات قراردادی و تست‌ها را دارد؛ نسخهٔ روز کد API مرجع است.


## قابلیت‌ها و حریم پروژه
`GET /admin/capabilities`، `PUT /admin/users/{id}/capabilities/{key}`، `GET /admin/projects` (پنل مدیریت)؛ `PUT /projects/{id}/privacy` و فیلد `is_private` در ساخت پروژه (Workspace)؛ `Project.access` (`read_only` = فقط از مسیر `projects.read_all`) و `User.capabilities`. `loadWorkspace` پروژه‌های فقط‌خواندنی را جدا در `readOnlyProjects` می‌دهد (چت: انتخابگر پروژه با برچسب «فقط خواندنی»؛ اسناد: مشاهده بدون کنترل مدیریتی)؛ بقیهٔ مصرف‌کننده‌ها (گروه چت، حافظه، گزارش حجم، سایدبار) فقط `projects` عضو را می‌بینند.

- **فایل Excel دستیار:** `chatApi.downloadGeneratedFile(conversationId, fileId, filename)` → `GET /chat/conversations/{id}/generated-files/{fileId}` (403 = مجوز مالی لازم). artifact پیام: `generated_file`.
