# معماری و قراردادهای بین‌بخشی

## جریان اجرای برنامه

- src/app/layout.tsx ریشهٔ App Router است. فونت‌های محلی Plus Jakarta Sans و Vazirmatn را ثبت می‌کند، getBranding() را برای metadata می‌خواند، lang=fa و dir=rtl می‌گذارد و BrandingProvider را دور کل برنامه قرار می‌دهد. پالت رابط ثابت است و tenant فقط متن/لوگو را تغییر می‌دهد.
- src/app/page.tsx کلاینتی است و بعد از hydrate شدن auth، کاربر را به /chat یا /login می‌فرستد.
- گروه (auth) مسیر ورود را بدون پوستهٔ اصلی نگه می‌دارد. گروه (main) layout احراز هویت‌شدهٔ تمام‌صفحه دارد: rail سمت راست دسکتاپ، دو capsule ناوبری، پنل context بخش فعال، محتوای scroll شونده و کنترل دسترسی سمت کلاینت؛ هدر global در layout نمایش داده نمی‌شود. در موبایل nav پایین صفحه است و با لمس گزینهٔ فعال چت، پنل context باز می‌شود. پنل دفتر فنی زیرمنوی قراردادها، صورت‌وضعیت‌ها و درآمدها را نشان می‌دهد. shell در layout.tsx و ناوبری/گفتگوها در AppSidebar است؛ OrbitTopBar و UserSwitcherHeader در پوسته استفاده نمی‌شوند.
- /volume-reports/insights یک layout داخلی جدا (SuiteShell) دارد که زیرصفحه‌های آزمایشگاه را در بر می‌گیرد.
- صفحه‌ها معمولاً Server Component پیش‌فرض Next هستند و صرفاً Screen را برمی‌گردانند؛ routeهایی که useParams، useSearchParams یا state دارند، مرز client را در صفحه یا Screen دارند. برای افزودن مرز کلاینت، فقط در صورت نیاز به state، event handler یا API مرورگر آن را به‌کار ببر.

## الگوی سازمان‌دهی

- src/app: فقط routing، layout، redirect و گاهی قاب‌بندی سادهٔ صفحه.
- src/features/<feature>: کد دامنه‌ای شامل api/، components/، hooks/، lib/، screens/، types.ts برحسب نیاز. Featureها مستقل از هم در مرز UI نگه داشته شوند؛ کد عمومی در shared قرار می‌گیرد.
- src/shared/components/layout: پوستهٔ برنامه (AppSidebar = سایدبار اصلی/ریل بخش‌ها، sidebar/SubSidebar = زیرسایدبار، sidebar/nav.ts = مدل ناوبری، UserSwitcherHeader).
- src/shared/components/ui: کنترل‌های عمومی (Button, Input, Modal, Select, MultiSelect, Badge, Spinner, Markdown, OrbitIcon).
- src/shared/lib: ارتباط HTTP، پیام خطا، workspace، برند، فرمت عمومی و شناسه.
- src/shared/types/index.ts: مدل‌های مشترک کاربر/نقش/تیم/پروژه/عضویت/سهمیه/برند.
- alias @/ به src/ در tsconfig.json متصل است. ساختار page.tsxها را با URL واقعی اشتباه نگیر؛ route groupهای پرانتزی در URL نیستند.

## نشست، احراز هویت و مجوز

- features/auth/hooks/useAuthStore.ts store پایدار Zustand است؛ کلیدهای مرورگر در apiClient.ts/store استفاده می‌شوند. فرم ورود/ثبت‌نام در LoginScreen و endpointها در authApi است.
- features/auth/types.ts و shared/types/index.ts تعریف نقش و فیلدهای دسترسی را نگه می‌دارند.
- (main)/layout.tsx پس از hydrate نبودن توکن را به /login می‌فرستد، رویدادهای AUTH_UNAUTHORIZED_EVENT و AUTH_REFRESHED_EVENT را مدیریت می‌کند و برای admin، دفتر فنی و پرداخت روزانه redirect حفاظتی سمت UI دارد.
- «گزارشات» فقط برای دارنده‌ی قابلیت `volume_reports` است (منو، دکمه‌ی گزارش در فایل‌منیجر و گارد مسیر در layout). «کارپوشه» فقط برای `workspace_access` یا `manages_projects` (از `/auth/me/navigation`، هوک `useManagesProjects`) نمایش داده می‌شود و زیرصفحه‌ی «حافظه پروژه» فقط برای دسته‌ی دوم.
- AppSidebar آیتم‌ها را بر اساس role، access flags و probe فعال‌بودن بعضی ماژول‌ها پنهان می‌کند. کنترل‌های layout و sidebar تجربهٔ دسترسی‌اند؛ مجوز قطعی باید سمت بک‌اند هم اعمال شود.
- دسترسی‌های مهم در user: accounting_access, workspace_access, user_management_access, technical_office_access, daily_payments_access؛ نقش‌های admin شامل admin و super_admin است.
- کنترل جابه‌جایی کاربر از header حذف شده است؛ state و APIهای impersonation/auth همچنان در auth/admin موجودند، اما shell فعلی کنترل آغاز/توقف impersonation ندارد. دکمهٔ جمع‌کردن rail، گزینهٔ settings تکراری پروفایل و footer profile/role/logout از AppSidebar حذف شده‌اند؛ آواتار پروفایل تنها لینک profile در rail است.

## API و ارتباط با سرور

- src/shared/lib/apiClient.ts: مبنای URL API، apiRequest، authorizedFetch، آپلود XHR دارای progress، تجدید توکن، تجزیه خطا و انتشار رویداد unauthorized. این نقطه را دور نزن و در featureها fetch خام جدید نساز مگر الگوی فعلی واقعاً پاسخگو نباشد.
- NEXT_PUBLIC_API_URL مبنای URL عمومی است؛ در صورت خالی بودن، مسیر نسبی /api/v1 استفاده می‌شود. next.config.js در پیکربندی فعلی /api/v1/:path* را به http://localhost:8000/api/v1/:path* rewrite می‌کند.
- ارتباط‌های دامنه در features/*/api/*Api.ts متمرکزند؛ api-map.md فهرست آن‌ها را دارد.
- چت از SSE برای stream و WebSocket برای رویدادهای وضعیت/آپلود بهره می‌گیرد (chatApi.ts, eventStream.ts, useChat.ts). timeout پروکسی در پیکربندی ۶۰۰ ثانیه است تا پاسخ طولانی قطع نشود.
- ماژول گزارش حجم، دفتر فنی و پرداخت روزانه در feature مربوطه probe فعال‌بودن دارند (useVolumeEnabled, useTechnicalOfficeEnabled, useDailyPaymentsEnabled). نتیجه در منو استفاده می‌شود؛ بعضی صفحه‌ها در صورت خاموش بودن redirect دارند.
- داده‌های workspace از shared/lib/workspaceApi.ts می‌آیند؛ گزارش حجم هم از helper useWorkspaceProjects برای انتخاب پروژه و مجوز ویرایش بهره می‌گیرد.

## داده و قالب‌بندی

- رابط فارسی است؛ رقم فارسی و تاریخ شمسی در چند feature helper جداگانه دارند. فرمت کنندهٔ سراسری تاریخ در shared/lib/utils.ts است، اما قرارداد تخصصی هر feature (خصوصاً گزارش حجم) را جایگزین نکن.
- مبالغ و مقادیر حجیم در گزارش حجم به‌صورت رشتهٔ decimal از API حفظ می‌شوند؛ features/volume-reports/lib/format.ts برای نمایش دقیق است و تبدیل به number فقط برای نمودار مجاز دانسته شده.
- دادهٔ موجود نیست با صفر یکی نیست. این قاعده در گزارش‌ها، داشبورد و پرزنتیشن مهم است.
- runSoon در چند feature برای شروع effectهای بارگذاری وجود دارد؛ ESLint پروژه قواعد hooks را سخت‌گیرانه اجرا می‌کند. پیش از تغییر الگوی بارگذاری، الگوی همان feature و lint config را ببین.

## CSS و build

- Tailwind v4.3 با PostCSS plugin رسمی و `@theme inline` در src/app/globals.css است؛ `tailwind.config.mjs` با `@config` برای سازگاری کلاس‌های موجود بارگذاری می‌شود. AntdRegistry و OrbitThemeProvider در RootLayout قرار دارند؛ provider جهت RTL/fa_IR و theme.darkAlgorithm را اعمال می‌کند.
- توکن‌های Ant Design و نمودار در src/shared/theme/tokens.ts از پالت ثابت Hostpay استفاده می‌کنند. Branding CSS dynamic در RootLayout تزریق نمی‌شود؛ API branding برای سازگاری سازمان همچنان حفظ است.
- Tailwind preflight با reset.css آنت‌دیزاین در globals.css کنار هم تنظیم شده؛ wrapperهای shared/components/ui به Ant Design منتقل شده‌اند و props دامنه‌ای قبلی را نگه می‌دارند.
- next.config.js: output=standalone، reactStrictMode، turbopack root و rewrite API دارد؛ اسکریپت production build صریحاً next build --webpack اجرا می‌کند.
- tsconfig.json: strict, noUncheckedIndexedAccess, alias @/*؛ قبل از انتقال فایل‌ها بررسی importها و route type generation را انجام بده.
- تجمیع CSS شامل قواعد RTL، فونت، فوکوس، reduced-motion، سطوح Emerald Glass و چاپ پرزنتیشن 16:9 است؛ شرح در design-system.md. توکن‌ها در core/styles/tokens.css و theme/shell/bridge در core/styles/hostpay.css هستند.
