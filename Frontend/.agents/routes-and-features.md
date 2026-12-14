# مسیرها و نقشهٔ featureها

گروه‌های (auth) و (main) نام URL نیستند. به‌جز / و /login، مسیرهای زیر در layout احراز هویت‌شده (main) قرار می‌گیرند.

## Route map

| URL | Page و Screen | مسئولیت/نکته |
|---|---|---|
| / | app/page.tsx | بر اساس نشست به چت یا ورود هدایت می‌کند. |
| /login | (auth)/login/page.tsx → auth/LoginScreen | ورود و ثبت‌نام، فرم فارسی و اتصال به auth store. |
| /chat | (main)/chat/page.tsx → chat/ChatScreen | دستیار مکالمه‌ای، history، پیوست، گروه پروژه، منابع، پاسخ استریم‌شده. |
| /documents | → documents/DocumentsScreen | مدیریت اسناد و فایل‌های پروژه/گفتگو، پوشه‌ها، آپلود گروهی و نمایش سند. |
| /memories | → memory/MemoryScreen | حافظه‌های پروژه، جست‌وجو، فیلتر تأیید و CRUD بر اساس دسترسی. |
| /workspace | → workspace/WorkspaceScreen | تیم، پروژه و عضویت‌ها؛ منو بر پایهٔ workspace_access. |
| /profile | → profile/ProfileScreen | نمایه، مصرف/سهمیهٔ کاربر. |
| /admin | → admin/AdminScreen | پنل مدیر: کاربر/تیم، دسترسی، سهمیه، برندینگ، اسناد و backup؛ admin/super_admin. |
| /user-management | → user-management/UserManagementScreen | مدیریت کاربران و رمز عبور؛ منو بر اساس access flag. |
| /budget-dashboard | → budget-dashboard/BudgetDashboardScreen | مقایسهٔ داشبورد بودجه و ماه/سال؛ مشروط به accounting access. |
| /daily-payments | page قاب‌بندی‌شده → daily-payments/DailyPaymentsScreen | import پرداخت روزانه، تطبیق، صف اجرا و خروجی سند؛ دسترسی و module probe جداگانه. |
| /technical-office | redirect به /technical-office/contracts | ورودی گروه دفتر فنی. |
| /technical-office/contracts | → technical-office/ContractsScreen | فهرست/فیلتر قرارداد، import/export. |
| /technical-office/contracts/[id] | useParams → ContractDetailScreen | جزئیات قرارداد و صورت‌وضعیت/درآمدهای مرتبط. |
| /technical-office/statements | → StatementsScreen | فهرست، فیلتر، گردش صورت‌وضعیت، import/export. |
| /technical-office/incomes | → IncomesScreen | ثبت درآمد، PDF و تأیید نهایی. |
| /volume-reports | → VolumeReportsScreen | فهرست، بازبینی و تنظیمات (?tab=..., ?project=...). در خاموشی ماژول به چت برمی‌گردد. |
| /volume-reports/new | → NewReportScreen | ویزارد ساخت/ادامهٔ گزارش؛ ورودی project, docs, report در query. |
| /volume-reports/[id] | useParams → ReportDetailScreen | نتایج، EVM، تحلیل، برنامه، روایت، بازبینی، منابع و فعالیت. |
| /volume-reports/analytics | → PortfolioAnalyticsScreen | تحلیل پورتفوی گزارش‌های قابل‌تحلیل. |
| /volume-reports/[id]/presentation | → management-presentation/PresentationScreen | نمایش اسلاید مدیریتی و خروجی PDF/HTML. |
| /volume-reports/insights | → InsightsDashboardScreen در SuiteShell | پایش چندسطحی، KPI هلدینگ، نقشهٔ پروژه‌ها و پیش‌بینی. |
| /volume-reports/insights/audit | → PhasePlaceholderScreen(audit) | placeholder فاز آزمایشگاه. |
| /volume-reports/insights/costs | → PhasePlaceholderScreen(costs) | placeholder فاز آزمایشگاه. |
| /volume-reports/insights/evm-risk | → PhasePlaceholderScreen(evm-risk) | placeholder فاز آزمایشگاه. |
| /volume-reports/insights/fleet | → PhasePlaceholderScreen(fleet) | placeholder فاز آزمایشگاه. |
| /volume-reports/insights/forecasting | → PhasePlaceholderScreen(forecasting) | placeholder فاز آزمایشگاه. |
| /volume-reports/insights/portfolio | → PhasePlaceholderScreen(portfolio) | placeholder فاز آزمایشگاه. |
| /volume-reports/insights/revenue | → PhasePlaceholderScreen(revenue) | placeholder فاز آزمایشگاه. |

## دامنه‌های src/features

| Feature | مالکیت اصلی و فایل‌های راهنما |
|---|---|
| auth | api/authApi.ts, hooks/useAuthStore.ts, screens/LoginScreen.tsx, types.ts؛ نشست، ورود/ثبت‌نام، نقش/توکن. |
| branding | BrandingProvider.tsx, BrandLogo.tsx؛ branding پویا در کل اپ و لوگو. داده و CSS در shared/lib/branding.ts. |
| chat | api/chatApi.ts, api/accountingApi.ts, hooks/useChat.ts, screens/ChatScreen.tsx؛ ChatWindow, ConversationSidebar, MessageBubble, SourceCitation, SqlResultCard, MentionDropdown، وضعیت agent و export docx. |
| documents | api/documentsApi.ts, hooks/useFileManager.ts, hooks/useBatchUpload.ts, lib/fileManager.ts, lib/batchUpload.ts, screens/DocumentsScreen.tsx؛ فایل‌منیجر، پوشه‌ها، batch upload، preview/viewer و archive. |
| memory | api/memoryApi.ts, hooks/useProjectMemories.ts, MemoryScreen.tsx, فرم/کارت؛ حافظهٔ پروژه. |
| workspace | WorkspaceScreen.tsx و shared/lib/workspaceApi.ts؛ مدیریت تیم‌ها، پروژه‌ها و membership. |
| admin | api/adminApi.ts, hooks/useAdmin.ts, AdminScreen.tsx؛ پنل‌هایی برای کاربران/اسناد/backup/branding/quota. |
| user-management | UserManagementScreen.tsx؛ مدیریت کاربران و reset password. |
| profile | ProfileScreen.tsx؛ مصرف و سهمیهٔ خود کاربر. |
| budget-dashboard | api/budgetDashboardApi.ts, screen/charts, lib/format.ts؛ نمای مالی/بودجه و تبدیل ارقام. |
| daily-payments | api/dailyPaymentsApi.ts, DailyPaymentsScreen.tsx, JobPanel, دیالوگ کد پروژه و ویرایش ردیف؛ import، تطبیق و خروجی. |
| technical-office | api/technicalOfficeApi.ts, چهار screen، dialogهای قرارداد/درآمد/صورت‌وضعیت/import, types.ts, lib/format.ts؛ حوزهٔ قرارداد و گردش درآمد. |
| volume-reports | api/volumeReportApi.ts, types.ts, screens و components متعدد، hooks و lib؛ ویزارد، اجرای گزارش، review، تحلیل، تنظیمات، chart و ارائهٔ summary. |
| management-presentation | feature مستقل خروجی اسلاید: PresentationScreen.tsx, slide components, lib/presentation.ts, presentationExport.ts؛ route آن زیر volume-reports قرار دارد ولی کدش جدا است. |
| analytics-suite | SuiteShell.tsx, PhasePlaceholder.tsx, lib/modules.ts, api/analyticsSuiteApi.ts, types.ts؛ پوسته و کاتالوگ placeholderهای آزمایشگاه. |

## قسمت‌های حساس به رفتار در ریفکتور UI

- chat: SSE/socket، پاسخ موازی، stop، آپلود، لینک پروژه و queryهای conversation/new را دست‌نخورده نگه دار؛ UI این حالت‌ها در useChat و ChatScreen مدیریت می‌شود.
- documents: selection بین folder/document، آپلود batch، وضعیت پردازش/خطا، عملیات retry/move/copy/delete، preview و permission project به یک ظاهر صرفاً جدولی محدود نیست.
- volume-reports: wizard و query string برای شروع از File Manager، اجرای در حال پردازش، polling، منطق review، تنظیمات و modalهای فایل تعامل نزدیک دارند. انواع و helperهای lib قبل از بازنویسی screen بخوان.
- management-presentation: canvas اسلاید با نسبت 16:9 ثابت و scale responsive، چاپ/PDF، export مستقل HTML و CSS چاپ در globals.css دارد.
- technical-office: فهرست‌های صفحه‌بندی‌شده و sortable، import پیش‌نمایش، export، داده‌های قرارداد/صورت وضعیت/درآمد و حالت finalized را در API و dialogs حفظ کن.
- daily-payments: حالات batch، preview، flags، job progress، unresolved matches و ویرایش ردیف‌ها بخش اصلی UX هستند.
- admin و workspace: کنترل‌های UI بر role و permission بنا شده‌اند؛ در ریفکتور، نمایش/مخفی‌کردن کنترل‌های مجاز و در حال تغییر را با حذف قابلیت اشتباه نگیر.
