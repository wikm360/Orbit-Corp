# مسیرها و نقشهٔ featureها

گروه‌های (auth) و (main) نام URL نیستند. به‌جز / و /login، مسیرهای زیر در layout احراز هویت‌شده (main) قرار می‌گیرند.

## Route map

| URL | Page و Screen | مسئولیت/نکته |
|---|---|---|
| / | app/page.tsx | بر اساس نشست به چت یا ورود هدایت می‌کند. |
| /login | (auth)/login/page.tsx → auth/LoginScreen | ورود و ثبت‌نام در یک کارت ساده (بدون تصویر/پنل کناری)، پیام‌های خطای کوتاه، اتصال به auth store. |
| /chat | (main)/chat/page.tsx → chat/ChatScreen | دستیار مکالمه‌ای، history، پیوست، گروه پروژه، منابع، پاسخ استریم‌شده. |
| /documents | → documents/DocumentsScreen | مدیریت اسناد و فایل‌های پروژه/گفتگو، پوشه‌ها، آپلود گروهی و نمایش سند. |
| /memories | → memory/MemoryScreen | حافظه‌های پروژه، جست‌وجو، فیلتر تأیید و CRUD بر اساس دسترسی. |
| /workspace | → workspace/WorkspaceScreen | مدیریت تیم‌ها، اعضا، پروژه‌ها و مجوزهای پروژه؛ خلاصهٔ سازمان، فهرست انتخاب تیم در کنار جزئیات، تب‌های اعضا/پروژه‌ها و فرم‌های ساخت/افزودن زمینه‌مند؛ حذف تیم/پروژه برای leader/admin با انتخاب نگهداری پیش‌فرض اسناد یا حذف آن‌ها؛ منو بر پایهٔ workspace_access. |
| /profile | → profile/ProfileScreen | نمایه، مصرف/سهمیهٔ کاربر؛ `shared/ui` و حالت‌های loading/error/empty روی صفحه مهاجرت شده‌اند، پذیرش بصری با نشست واقعی باقی است. |
| /admin | → admin/AdminScreen | پنل مدیر با ۷ تب (hash در URL: `#users/#teams/#projects/#presets/#cost/#docs/#system`؛ «قالب‌ها»: بسته‌های دسترسی؛ در «کاربران» حالت «انتخاب گروهی» برای اعمال قالب/دسترسی روی چند نفر و کارت «دسترسی به پروژه یا تیم مشخص»؛ تب «پروژه‌ها»: سوییچ خصوصی/عمومی هر پروژه): کاربران (لیست جست‌وجوپذیر + جزئیات: نقش segmented، دسترسی‌ها با سوییچ، سهمیه)، تیم‌ها (لیست + اعضا)، هزینه و سهمیه (نمای کلی/پلن‌ها/قیمت مدل‌ها)، اسناد، سیستم (راهکاران، برند، backup؛ دو مورد آخر فقط super_admin). admin/super_admin. |
| /user-management | → user-management/UserManagementScreen | مدیریت کاربران و رمز عبور؛ منو بر اساس access flag. |
| /budget-dashboard | → budget-dashboard/BudgetDashboardScreen | عملکرد راهکاران در برابر بودجه‌ی تعدیل‌شده‌ی ضریب‌دار و انتخاب بازه‌ی ماهانه؛ مشاهده با accounting access و import/تأیید با budget_management_access. |
| /daily-payments | page قاب‌بندی‌شده → daily-payments/DailyPaymentsScreen | import پرداخت روزانه، تطبیق، صف اجرا و خروجی سند؛ دسترسی و module probe جداگانه. |
| /commerce | → commerce/StockScreen | انبار بازرگانی: موجودی هر کالا، محموله‌های مانده‌دار، KPI بازهٔ فروش/سود، کاردکس، خرید/فروش جدید. قابلیت `commerce.read|write` + probe. |
| /commerce/purchases, /production, /sales, /basics | → commerce/{Purchases,Sales,Basics}Screen (`/production` = `PurchasesScreen source="production"`) | دفتر خرید، تولید و فروش با فیلتر سمت‌سرور و خروجی اکسل؛ فهرست کالا و طرف‌حساب. فرم فروش: کاربر خریدهای مبدأ و مقدار هر کدام را انتخاب می‌کند (`SaleDialog`). |
| /technical-office | redirect به /technical-office/contracts | ورودی گروه دفتر فنی. |
| /technical-office/contracts | → technical-office/ContractsScreen | فهرست سمت‌سرور با فیلتر روی هر ستون، sort، جمع کل-فیلتر، import/export هم‌فیلتر. |
| /technical-office/contracts/[id] | useParams → ContractDetailScreen | سه تب: صورت‌وضعیت‌ها (با نامه‌های هر کدام)، نامه‌های درآمد، مشخصات؛ KPI و پیشرفت مالی. |
| /technical-office/statements | → StatementsScreen | دفتر کل صورت‌وضعیت‌ها (StatementsTable)، گردش تأیید، import/export. |
| /technical-office/incomes | → IncomesScreen | دفتر کل نامه‌ها (IncomesTable)، PDF، پیوست درآمد (ثبت/جایگزینی/نمایش/حذف)، تأیید نهایی تکی/گروهی. |
| /volume-reports | → VolumeReportsScreen | فهرست، بازبینی و تنظیمات (?tab=..., ?project=...). در خاموشی ماژول به چت برمی‌گردد. |
| /volume-reports/new | → NewReportScreen | ویزارد ساخت/ادامهٔ گزارش؛ ورودی project, docs, report در query. |
| /volume-reports/[id] | useParams → ReportDetailScreen | نتایج، EVM، تحلیل، برنامه، روایت، بازبینی، منابع و فعالیت. |
| /volume-reports/analytics | → PortfolioAnalyticsScreen | تحلیل پورتفوی گزارش‌های قابل‌تحلیل. |
| /volume-reports/[id]/presentation | → management-presentation/PresentationScreen | نمایش اسلاید مدیریتی و خروجی PDF/HTML. |
| /volume-reports/insights | → InsightsDashboardScreen | داشبورد پایش: چندسطحی، KPI هلدینگ، نقشهٔ پروژه‌ها و پیش‌بینی. |
| /data-lab | → data-lab/LabOverviewScreen | آزمایشگاه آنالیز داده: پوشش هفته × شرکت، فایل‌ها، نیازمند بررسی (?tab=&week=&company=)، بارگذاری و وارد کردن از گزارشات حجم. قابلیت `data_lab.view|analyst` + probe `/data-lab/status`. |
| /data-lab/files/[fileId] | → data-lab/LabFileScreen | همه‌ی شیت‌های فایل، وضعیت و تطبیق جمع؛ تحلیلگر: اصلاح شرکت/دوره، خواندن دوباره، حذف. |
| /data-lab/sheets/[sheetId] | → data-lab/LabSheetScreen | «دیدن منبع»: گرید با بلوک‌ها و ردیف‌های استخراج‌شده (کلیک روی ردیف → خانه‌ها). |

## دامنه‌های src/features

| Feature | مالکیت اصلی و فایل‌های راهنما |
|---|---|
| auth | api/authApi.ts, hooks/useAuthStore.ts, screens/LoginScreen.tsx, types.ts؛ نشست، ورود/ثبت‌نام، نقش/توکن. |
| branding | BrandingProvider.tsx, BrandLogo.tsx؛ branding پویا در کل اپ و لوگو. داده و CSS در shared/lib/branding.ts. |
| chat | api/chatApi.ts, api/accountingApi.ts, hooks/useChat.ts, screens/ChatScreen.tsx؛ ChatWindow, MessageBubble, SourceCitation, SqlResultCard, MentionDropdown، وضعیت agent و export docx. پیوست‌ها: آپلود در composer منتظر می‌ماند (`message_id = null` و مال همین کاربر)، با پیام بعدی (`attachment_ids`) روی همان پیام می‌رود و در «فایل‌های گفتگو» هم هست (lib/conversationDocuments.ts). |
| documents | api/documentsApi.ts, hooks/useFileManager.ts, hooks/useBatchUpload.ts, lib/fileManager.ts, lib/batchUpload.ts, screens/DocumentsScreen.tsx؛ فایل‌منیجر، پوشه‌ها، batch upload، preview/viewer و archive. جست‌وجو: سوییچ «نام | محتوا» (`scope` در `useFileManager`، ذخیره در localStorage `orbit.fileSearchScope`)؛ نتایج با همان `FileTable` رندر می‌شوند (مسیر پوشه زیر نام؛ در حالت محتوا snippetهای `SearchSnippets` با highlight و صفحه که viewer را روی همان صفحه باز می‌کنند). |
| memory | api/memoryApi.ts, hooks/useProjectMemories.ts, MemoryScreen.tsx, فرم/کارت؛ حافظهٔ پروژه. |
| workspace | WorkspaceScreen.tsx و shared/lib/workspaceApi.ts؛ مدیریت تیم‌ها، پروژه‌ها و membership. انتخاب تیم در فهرست کناری؛ جزئیات در دو تب اعضا و پروژه‌ها؛ عملیات ساخت/افزودن در همان زمینه نمایش داده می‌شود. حذف تیم/پروژه از confirmation dialog با انتخاب حفظ اسناد در کتابخانه (پیش‌فرض) یا حذف کامل انجام می‌شود. |
| admin | api/adminApi.ts, hooks/useAdmin.ts (refresh(silent) بعد از هر mutation بدون وضعیت loading تمام‌صفحه), screens/AdminScreen.tsx (shell+تب‌ها), components/{UsersTab,UserDetail,TeamsTab,QuotaAdminPanel,ui.tsx}، lib/access.ts (نام/آواتار؛ سوییچ‌های دسترسی از `GET /admin/capabilities` می‌آیند)، admin.css (کلاس‌های `ad-*` فقط با توکن). |
| user-management | UserManagementScreen.tsx؛ مدیریت کاربران و reset password. |
| profile | ProfileScreen.tsx + profile.css؛ هویت (آواتار/نقش/دسترسی‌ها)، خروج از حساب (`useAuthStore.logout` ← `/login`)، سهمیهٔ سه‌پنجره‌ای و مصرف ماه/روزانه؛ فقط توکن‌ها و پنل‌های تخت (کلاس‌های `pf-*`). |
| budget-dashboard | api/budgetDashboardApi.ts, screens/BudgetDashboardScreen.tsx (+ components/* و budget-dashboard.css با کلاس‌های `bd-*` و فقط توکن‌های tokens.css)، lib/format.ts و lib/variance.ts؛ انتخابگر بازهٔ ماهانه، کارت ضریب تحقق، KPIهای زنجیرهٔ مالی (۴۱۱۰ → سود قبل از مالیات) و PnlChainTable با کد هر ردیف، نمودارهای ECharts (EChart.tsx)، جدول ماهیت‌ها، نسبت‌ها و پنل مدیریت بودجه (بازشونده). مقایسهٔ سال قبل حذف شده؛ فقط بودجهٔ تعدیل‌شده. |
| daily-payments | api/dailyPaymentsApi.ts, DailyPaymentsScreen.tsx, JobPanel, دیالوگ کد پروژه و ویرایش ردیف؛ import، تطبیق و خروجی. |
| technical-office | api/technicalOfficeApi.ts, چهار screen (contracts/statements/incomes/detail), جدول‌های مشترک StatementsTable/IncomesTable (هم صفحهٔ مستقل هم تب جزئیات قرارداد با `fixed`/`embedded`), components/table (ServerTable, ColumnFilters, ListToolbar), components/form (MoneyInput, JalaliDateInput, RemoteSelect), components/dialogs, hooks/useListQuery (state جدول ↔ URL), types.ts, lib/format.ts + lib/jalali.ts؛ حوزهٔ قرارداد و گردش درآمد؛ مبلغ‌های خلاصه هم مثل جدول‌ها به رقم کامل ریال نمایش داده می‌شوند. |
| volume-reports | api/volumeReportApi.ts, types.ts, screens و components متعدد، hooks و lib؛ ویزارد، اجرای گزارش، review، تحلیل، تنظیمات، chart و ارائهٔ summary. |
| management-presentation | feature مستقل خروجی اسلاید: PresentationScreen.tsx, slide components, lib/presentation.ts, presentationExport.ts؛ route آن زیر volume-reports قرار دارد ولی کدش جدا است. |
| data-lab | api/dataLabApi.ts, types.ts, hooks/{useDataLabStatus,useLoad}, lib/{labels,grid}, components/{LabFrame,CoverageMatrix,SheetGridView,UploadDialog}, screens/{LabOverview,LabFile,LabSheet}Screen, data-lab.css (کلاس‌های `lab-*` فقط با توکن). تست: tests/data-lab-contract.test.cjs. |

## قسمت‌های حساس به رفتار در ریفکتور UI

- chat: SSE/socket، پاسخ موازی، stop (سمت سرور)، ادامهٔ پاسخ در حال تولید بعد از بازگشت به گفتگو (`attachToTurn`)، نشانگر «در حال پاسخ» سایدبار (`has_active_turn`)، آپلود، لینک پروژه و queryهای conversation/new را دست‌نخورده نگه دار؛ UI این حالت‌ها در useChat و ChatScreen مدیریت می‌شود.
- documents: selection بین folder/document، آپلود batch، وضعیت پردازش/خطا، عملیات retry/move/copy/delete، preview و permission project به یک ظاهر صرفاً جدولی محدود نیست.
- volume-reports: wizard و query string برای شروع از File Manager، اجرای در حال پردازش، polling، منطق review، تنظیمات و modalهای فایل تعامل نزدیک دارند. انواع و helperهای lib قبل از بازنویسی screen بخوان.
- management-presentation: canvas اسلاید با نسبت 16:9 ثابت و scale responsive، چاپ/PDF، export مستقل HTML و CSS چاپ در globals.css دارد.
- technical-office: مرتب‌سازی چندستونه (کلیک ← صعودی ← نزولی ← خاموش؛ ستون‌ها به ترتیب کلیک اولویت می‌گیرند و به‌صورت چیپ دیده/حذف می‌شوند)؛ همهٔ sort/فیلتر/جمع‌ها سمت سرور است و export همان پارامترهای جدول را می‌گیرد (`useListQuery().params`)؛ فهرست‌های صفحه‌بندی‌شده و sortable، import پیش‌نمایش، export، داده‌های قرارداد/صورت وضعیت/درآمد و حالت finalized را در API و dialogs حفظ کن. پیوست درآمد در فرم ثبت/ویرایش مدیریت می‌شود؛ هنگام ساخت، درآمد ابتدا ذخیره و سپس فایل بارگذاری می‌شود، پس اگر آپلود خطا داد همان فرم باید قابل تلاش دوباره بماند.
- daily-payments: حالات batch، preview، flags، job progress، unresolved matches و ویرایش ردیف‌ها بخش اصلی UX هستند. چیدمان: نوار فشردهٔ فایل‌ها ← یک «میز کار» (عنوان/اقدام‌ها/شاخص‌ها/مراحل job) ← یک پنل نتایج با تب «ردیف‌های فایل | اقلام سند» (جدول ۵ ستونی؛ در موبایل کارت). پرچم‌های نیازمند اقدام (`ATTENTION_FLAGS` در lib/format.ts) پررنگ‌اند و ردیف را علامت می‌زنند. پروژهٔ مبهم/پیشنهادی: `project_candidates` در RowEditDialog با دکمهٔ «انتخاب» نگاشت را با `POST /settings/project-codes` ثبت می‌کند (اعمال با اجرای دوباره). دیالوگ‌ها فقط با توکن‌ها استایل می‌شوند (نه slate/amber سخت‌کد).
- admin و workspace: کنترل‌های UI بر role و permission بنا شده‌اند؛ در ریفکتور، نمایش/مخفی‌کردن کنترل‌های مجاز و در حال تغییر را با حذف قابلیت اشتباه نگیر.

- **خروجی Excel در چت:** اگر کاربر فایل اکسل بخواهد دستیار آن را می‌سازد و زیر پاسخ کارت دانلود (`GeneratedFileCard`) می‌آید؛ در چت گروهی هم.
