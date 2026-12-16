# برنامهٔ بازطراحی کامل فرانت‌اند Orbit با هویت Dark Emerald Glass

## وضعیت اجرای فعلی

Foundation سراسری پیاده‌سازی شده است: توکن‌های مرجع و aliasهای گذار، Tailwind 4.3/PostCSS، فونت‌های self-hosted، dark-only، theme نمودارها، نورپردازی، rail دوکپسولی سمت راست دسکتاپ، bottom navigation موبایل و بازآرایی فرم ورود. طبق بازخورد کاربر، اپ authenticated تمام‌صفحه است و `OrbitTopBar` شامل لوگو/جست‌وجو/account switcher و قاب inset از پوسته حذف شده‌اند. Branding tenant نام/لوگو/متن را حفظ می‌کند و palette را تغییر نمی‌دهد. کلاس‌های utility فعلی از طریق bridge به palette جدید map می‌شوند تا API و stateهای موجود باقی بمانند.

اعتبارسنجی آخرین اجرا: production build و TypeScript موفق؛ `npm test` شامل ۷۲ قرارداد موفق؛ ESLint بدون خطا و warning. مرور تصویری ورود در 1440×900 و 390×844 انجام شد. مرور بصری تمام routeهای محافظت‌شده و browser tests انتهابه‌انتها هنوز نیازمند نشست/backend قابل‌دسترسی است؛ utility bridge نیز تا مهاجرت routeها باقی می‌ماند.

## ردیاب پیاده‌سازی

هر مورد فقط پس از تغییر واقعی کد و بررسی رفتار به «تمام» می‌رود. هر بار که یک route جلو می‌رود، همین جدول به‌روزرسانی می‌شود.

| خوشه / route | وضعیت | خروجی فعلی / باقی‌مانده |
|---|---|---|
| Tokens، Tailwind 4، fonts، dark-only | تمام | token source، `@theme inline`، PostCSS و config سازگار |
| App shell، RTL، تمام‌صفحه، header و sidebar | اصلاح شد | rail دسکتاپ سمت راست، قاب محدود حذف، `OrbitTopBar` و کنترل collapse حذف، مرکز آیکون active/hover اصلاح؛ پنل chat history بدون spacer/link/footer تکراری |
| Login / register | تمام | dark glass و responsive؛ desktop/mobile screenshot دیده شد |
| `/profile` | پیاده‌سازی کد؛ بازبینی تعاملی باقی است | `PageHeader`، `GlassPanel`، `StatCard`، `ProgressBar` و `StatusPill`؛ سهمیه، خطا/تلاش مجدد، skeleton، حالت خالی و نمودار روزانه به tokenهای Dark Emerald منتقل شدند؛ مرور با نشست واقعی هنوز لازم است |
| `/workspace` | پیاده‌سازی کد؛ بازبینی تعاملی باقی است | تیم/پروژه، اعضا، نقش سرپرست و permissionها در پنل‌های تیره؛ access denied، بارگذاری و empty stateها مشخص؛ APIها حفظ شده‌اند |
| `/user-management` و `/admin` | در صف | جدول‌ها، نقش/مجوز، سهمیه، برندینگ، backup و اسناد |
| `/memories` | در صف | جست‌وجو، تأیید، ویرایش و حذف |
| `/documents` و file manager | در صف | پوشه/فایل، batch upload، preview، archive و dialogs |
| `/budget-dashboard`, `/daily-payments`, `/technical-office/*` | در صف | KPI، نمودارها، import/job، table و export |
| `/chat` | composer پیاده‌سازی؛ باقی صفحه در صف | قاب یکپارچهٔ emerald glass، focus beam و تعامل attach/send/stop؛ پیام‌ها، history، artifact و stream هنوز route-level مهاجرت نشده‌اند |
| `/volume-reports/*`, analytics suite, presentation | در صف | wizard، detail، chart، export، print و 16:9 |
| route-by-route responsive/keyboard review | در صف | به نشست authenticated و backend قابل‌دسترسی نیاز دارد |

## هدف و دامنه

این سند برنامهٔ اجرایی بازطراحی کل فرانت‌اند موجود Orbit بر پایهٔ فایل «Hostpay Visual Identity & Design System (Dark Emerald Glass)» است. مرجع بصری، رفتاری، معماری و کیفیت همان سند پیوست‌شده (بخش‌های ۰ تا ۱۹) است؛ این فایل فقط آن را با وضعیت واقعی Orbit تطبیق می‌دهد.

هدف، تبدیل همهٔ مسیرهای فعلی به تجربه‌ای یکپارچه، تیره، زمردی، شیشه‌ای، responsive و دسترس‌پذیر است؛ درحالی‌که URLها، مجوزها، نشست، APIها، payloadها، پردازش‌ها، فایل‌ها و خروجی‌های فعلی حفظ شوند. این کار بازنویسی بک‌اند یا ساخت دادهٔ مالی جدید نیست.

مرزهای محصولی پیشنهادی:

- هویت Dark Emerald Glass و ساختار تمام‌صفحه/ناوبری Hostpay روی کل محصول اعمال می‌شود؛ براساس بازخورد کاربر، قاب inset و هدر global در shell احراز‌شده استفاده نمی‌شوند.
- نام، لوگو، توضیح و favicon سازمان از BrandingProvider باقی می‌ماند؛ «Hostpay» نام ثابت محصول نمی‌شود، مگر اینکه تصمیم محصولی جداگانه گرفته شود.
- پالت رابط از توکن‌های ثابت سند پیروی می‌کند. قابلیت فعلی تغییر پالت سازمانی باید پیش از اجرا تعیین تکلیف شود؛ پیشنهاد این برنامه حفظ تنظیم نام/لوگو و کنار گذاشتن تغییر رنگ‌های خارج از پالت است.
- مسیر آزمایشی /transactions که پیش‌تر با دادهٔ ساختگی ساخته شده بود، بخشی از قابلیت‌های کسب‌وکار Orbit نیست؛ در شروع پیاده‌سازی حذف شد تا محصول دادهٔ نمایشی مالی نداشته باشد. دادهٔ ساختگی وارد API/بک‌اند نمی‌شود.

## مطالعهٔ وضعیت فعلی

### پشتهٔ فنی موجود

| بخش | وضعیت فعلی | هدف فایل طراحی | اثر بر برنامه |
|---|---|---|---|
| Framework | Next.js 16.3.4، App Router | Next.js 16 | نسخهٔ موجود حفظ می‌شود؛ APIهای هر تغییر با مستندات نصب‌شده تطبیق داده می‌شوند. |
| UI runtime | React 19.2.8، TypeScript strict، noUncheckedIndexedAccess | React 19.2، TypeScript strict | حفظ؛ هر فاز باید typecheck شود. |
| CSS | Tailwind 3.4.17، PostCSS، CSS سراسری بزرگ | Tailwind 4، CSS variables و @theme inline | مهاجرت کنترل‌شدهٔ build/CSS؛ قواعد چاپ و RTL باید حفظ شوند. |
| UI primitives | Ant Design 6 + wrapperهای Orbit در shared/components/ui | shadcn با ظاهر کاملاً سفارشی | ساخت shared/ui و جایگزینی تدریجی؛ حذف AntD فقط پس از صفر شدن مصرف. |
| Motion | motion 15 از قبل نصب است؛ بعضی CSS animationها هم وجود دارند | Motion 15 + CSS transition | کتابخانه اضافه نمی‌شود؛ حرکت‌ها به توکن‌ها محدود و prefers-reduced-motion سراسری می‌شود. |
| Icons | lucide-react موجود است، همراه OrbitIcon | Lucide outline، stroke حدود ۱٫۶ | نگاشت و اندازه/ضخامت یکسان می‌شود؛ emoji و آیکن چندرنگ حذف می‌شوند. |
| Data/cache | API client سفارشی + Zustand؛ بدون TanStack Query | Service → Query → Screen، TanStack Query | افزودن لایهٔ query تدریجی؛ نحوهٔ احراز هویت Server Component باید قبل از prefetch مشخص شود. |
| Forms/schema | فرم‌های سفارشی/AntD؛ Zod و React Hook Form نصب نیستند | Zod + React Hook Form | فقط در فرم‌هایی که بازطراحی می‌شوند و با حفظ schema/payload فعلی وارد شوند. |
| Charts | ECharts با theme اختصاصی Orbit | Recharts یا visx پیشنهادی | ECharts در فاز اول حفظ و فقط retheme می‌شود؛ بازنویسی کتابخانه‌ای بدون نیاز واقعی انجام نمی‌شود. |
| Fonts | Vazirmatn محلی؛ فونت لاتین مشخص نشده | Plus Jakarta Sans + Vazirmatn | هر دو self-host شوند تا build/runtime به Google Fonts وابسته نباشد. |
| Localization | فارسی و RTL سراسری؛ تاریخ شمسی در چند feature | next-intl، fa/en | قرارداد locale و URL قبل از جابه‌جایی routeها بسته شود؛ مسیرهای فارسی فعلی نباید ناخواسته بشکنند. |
| Background | OrbitBackground مبتنی بر Three/WebGL با fallback و تم روز/شب | glow ثابت CSS زمردی/بنفش، تم فقط تیره | جایگزینی canvas و حذف تم روشن؛ وابستگی Three فقط بعد از بررسی همهٔ usages حذف شود. |

### ساختار و جریان برنامه

- src/app/(auth) ورود را جدا می‌کند؛ src/app/(main)/layout.tsx گیت نشست، مجوزهای UI، sidebar و topbar را مدیریت می‌کند.
- src/features منطق دامنه را نگه می‌دارد؛ src/shared شامل API client، branding، theme، layout و primitiveهای فعلی است.
- نشست با Zustand در مرورگر hydrate می‌شود؛ access/refresh و unauthorized/refresh events در apiClient و useAuthStore مدیریت می‌شوند.
- AppSidebar فقط منو نیست: گفتگوها/پروژه‌ها را می‌خواند، module probe دارد، عضویت و دسترسی را نمایش می‌دهد، و گفتگو را شروع/انتخاب می‌کند. بازطراحی آن باید این رفتارها را حفظ کند.
- APIها از authorizedFetch/uploadRequest عبور می‌کنند. چت SSE و WebSocket دارد؛ آپلودها progress و abort دارند. هیچ feature نباید برای راحتی endpoint یا fetch client موازی بسازد.
- BrandingProvider نام و پالت tenant را به CSS تزریق می‌کند؛ توکن‌های AntD و CSS فعلی نیز با آن هماهنگ شده‌اند.
- globals.css علاوه بر theme شامل RTL، reset AntD، scrollbar، focus، animation، کلاس‌های legacy و قواعد چاپ PDF/HTML برای پرزنتیشن است. جایگزینی آن پرریسک است و باید مرحله‌ای باشد.

### مسیرها و قابلیت‌هایی که باید کامل بازطراحی شوند

| خوشه | مسیرها/featureها | رفتارهایی که نباید از دست بروند |
|---|---|---|
| احراز هویت | /login، /؛ auth، branding | login/register، خطاهای فارسی، hydration نشست، refresh/logout، نقش و redirect. |
| پوسته و پروفایل | layout، AppSidebar، OrbitTopBar، UserSwitcherHeader، /profile | دسترسی‌های منو، impersonation، تغییر کاربر، quota/usage، ناوبری موبایل/desktop. |
| چت | /chat؛ chat | SSE، WebSocket گروه، تاریخچه، stop، آپلود فایل، @bot، Markdown، منابع، وضعیت agent، artifactهای SQL/حجم و export DOCX. |
| اسناد | /documents؛ documents | پروژه/گفتگو، folder/document selection، batch upload، progress/abort، retry، move/copy/delete، archive، viewer/preview و permission. |
| حافظه و فضای کاری | /memories، /workspace؛ memory، workspace | CRUD و تأیید حافظه، تیم/پروژه/عضویت، leader/admin، مجوز و حالت خالی/خطا. |
| مدیریت | /admin، /user-management؛ admin، user-management | کاربران/نقش/دسترسی/quota، اسناد و backup، branding، reset password و محدودیت admin. |
| مالی و عملیات | /budget-dashboard، /daily-payments، /technical-office/* | بودجه و نسخه/تأیید، import و تطبیق پرداخت، صف/job/cancel/export، قرارداد/صورت‌وضعیت/درآمد، import، PDF و finalized state. |
| گزارش حجم | /volume-reports، /new، /[id]، /analytics، /insights و هفت زیرمسیر Suite | wizard و query string، polling، review، وضعیت اجرا، هشدارها، EVM، منابع، تنظیمات، analytics، export هفتگی و feature probe. |
| پرزنتیشن | /volume-reports/[id]/presentation؛ management-presentation | نسبت ۱۶:۹، navigation/zoom، PDF و HTML آفلاین، چاپ، fullscreen و CSS print. |
| نمونهٔ Hostpay | /transactions؛ feature افزوده‌شده در این شاخه | دادهٔ فعلی ساختگی و بدون endpoint است؛ محصول نهایی نباید آن را به‌عنوان تراکنش واقعی نشان دهد. |

مبنای جزئی‌تر هر route در .agents/routes-and-features.md، قراردادها در .agents/api-map.md و فهرست کد در .agents/file-catalog.md است. FRONTEND_PLAN.md تاریخچهٔ تغییرات چت/گزارش حجم است، نه فهرست کامل status امروز.

### ملاحظات وضعیت کاری فعلی

در زمان تهیهٔ این برنامه، working tree تمیز نیست و تغییرات ذخیره‌نشده در Frontend و Backend وجود دارد؛ از جمله budget dashboard، branding/admin، OrbitBackground/shader و فایل‌های جدید. فاز صفر باید baseline/diff را ثبت کند و این کارها را از بازطراحی جدا کند. هیچ‌کدام نباید reset، overwrite یا ناخواسته به commit بازطراحی ملحق شوند. فایل‌های .env* و .zcode/ نیز نباید وارد commit شوند.

## تطبیق هویت Hostpay با محصول Orbit

### توکن و ظاهر

یک منبع حقیقت CSS برای palette، radius، spacing، shadow، glass blur، easing و duration ساخته می‌شود. مقادیر مجاز شامل پس‌زمینهٔ #0F0F10، پنل سبز شیشه‌ای، accent #3DB48F، violet محدود، متن/خطوط و وضعیت‌های تعیین‌شده در بخش‌های ۲، ۵ و ۸.۱ فایل مرجع است. هیچ صفحه یا component مقدار رنگ/شعاع/سایه/مدت‌زمان مستقل تعریف نمی‌کند.

تم نهایی فقط dark است. glow زمردی بالا-راست و violet پایین-چپ به‌صورت لایه‌های ثابت CSS پیاده می‌شود؛ solid fallback و backdrop-filter استفاده می‌شود. پوستهٔ authenticated تمام viewport را می‌گیرد، بدون قاب inset یا حاشیهٔ بیرونی. Rail سمت راست است و محتوای RTL در کنار آن قرار می‌گیرد؛ rail روی موبایل به کپسول پایین می‌رود. لوگوی tenant و صفحه‌ها می‌توانند برند خود را حفظ کنند؛ هدر global حذف است. nav، pills، KPI، table، entity list و statusها با الگوی Hostpay یکسان می‌شوند.

### معماری هدف

- src/app صرفاً route/layout/loading/error نازک.
- src/core: fonts، providers، shell/layout، config و styles.
- src/features/<domain>: screen/view/components/hooks/service/query/models، مستقل از featureهای دیگر.
- src/shared/ui: primitiveهای Hostpay (Panel, PillButton, SearchPill, SidebarCapsule, KpiCard, Badge, StatusPill, ChipTabs, DataTable, AvatarStack, Dropdown, Tooltip, Toast, Drawer, Modal, Skeleton).
- src/shared: cn، API client، formatters، hooks (spotlight/ripple/hotkey)، motion variants و type/model عمومی.
- page.tsxها server و نازک می‌مانند؛ use client فقط از مرز state/event/browser API به پایین می‌آید.
- shadcn فقط اسکلت behavior/a11y است؛ هیچ primitive با ظاهر پیش‌فرض ارائه نمی‌شود. Base UI یا Radix یکی انتخاب می‌شود، نه ترکیبی.
- نام‌گذاری جدید kebab-case برای فایل‌های UI و export عمومی feature از index.ts است. مرزهای import و circular dependency در lint بررسی می‌شوند.

### ماتریس state و حرکت برای همهٔ featureها

هر کنترل تعاملی hover/focus-visible/active/disabled دارد؛ فرم‌ها loading/error/success و دکمه‌ها عرض ثابت هنگام loading دارند. وضعیت selected، empty و permission-denied باید جدا از disabled و دادهٔ صفر قابل تشخیص باشد.

- hover رنگ/border در ۱۶۰ms؛ press در ۹۰ms؛ panel/page reveal تا ۴۲۰ms؛ جابه‌جایی‌های معمول ۲–۸px و scale در ۰٫۹۶–۱٫۰۴.
- page choreography با stagger؛ filter indicator متحرک؛ dropdown exit سریع؛ جدول/لیست stagger کوتاه؛ CountUp فقط روی KPI عددی و وقتی مقدار مشخص است.
- spotlight از CSS variables، ripple روی کنترل‌های clickable، tooltip با delay، drawer/dialog با focus trap/restore و تمرکز روی مقصد.
- فقط transform/opacity برای حرکت مکانی؛ رنگ/border/shadow transition مجاز؛ انیمیت width/height/top/left ممنوع.
- reduced-motion کل انیمیشن‌های تکراری/محیطی را خاموش می‌کند. glowهای blur ثابت می‌مانند؛ spotlight، Three/WebGL و انیمیشن ambient فعلی حذف یا خاموش می‌شوند.
- toast, skeleton, empty, error, disabled, loading, success و live-update stateها token-based هستند.

## اختلاف‌های مهم و تصمیم‌های معماری پیشنهادی

این موارد باید در فاز صفر نهایی شوند؛ پیشنهاد پیش‌فرض این برنامه داخل پرانتز آمده است.

1. **Branding چندمستاجری در برابر palette ثابت:** پنل مدیر امروز palette سازمان را می‌پذیرد، اما سند رنگ جدید را ممنوع می‌کند. (نام/logo/description را نگه داریم؛ palette را ثابت Hostpay کنیم و کنترل palette بلااستفاده را از UI برداریم.)
2. **URL زبان:** سند fa/en و next-intl می‌خواهد، ولی همهٔ routeهای فعلی فارسی و بدون prefix هستند. (از prefix اختیاری استفاده کنیم تا URL فارسی فعلی حفظ شود و انگلیسی زیر /en بیاید؛ در صورت عدم نیاز محصول به انگلیسی، next-intl را محدود به fa نگه داریم و این انحراف را ثبت کنیم.)
3. **Server prefetch و نشست:** توکن‌های protected API در نشست مرورگری Zustand/local storage هستند؛ Server Component فعلی به آن‌ها دسترسی امن ندارد. (TanStack Query را اضافه کنیم اما queryهای authenticated تا زمانی که انتقال session به cookie/BFF جداگانه مجاز نشده، در client prefetch/hydrate شوند؛ auth/backend را برای رعایت معماری نمونه بی‌اجازه تغییر ندهیم.)
4. **Ant Design:** بسیاری از فرم‌ها/جدول‌ها از AntD یا wrapperهای آن استفاده می‌کنند. (ابتدا primitive سازگار و adapter بسازیم؛ AntD را feature به feature حذف کنیم؛ تا زمانی که آخرین مصرف تمام نشده package/reset را نگه داریم.)
5. **پالت مالی:** زرد/قرمز/آبی فعلی نمودارها و محصولات legacy با palette محدود تعارض دارند. (وضعیت مثبت/منفی/خنثی را با accent/violet/danger تعریف کنیم؛ هشدارهای معنایی را فقط پس از بررسی contrast و policy توکن‌ها در همان palette جا دهیم.)
6. **مسیر تراکنش:** backend در API map فعلی endpoint تراکنش Hostpay ندارد. (route mock فقط نمونهٔ طراحی داخلی باشد یا حذف شود؛ هیچ‌وقت به منو/محصول دادهٔ واقعی نسبت داده نشود.)

## نقشهٔ اجرای فازبندی‌شده

### فاز ۰ — تثبیت baseline، ممیزی تعاملی و بستن تصمیم‌ها

**کارها**

- ثبت commit/branch و snapshot جدا از همهٔ تغییرات dirty Frontend/Backend؛ دسته‌بندی تغییرات کاربر از تغییرات این بازطراحی.
- فهرست route، permission gate، module probe، API call، query param، modal، export، print، loading/empty/error و breakpoint هر صفحه؛ تطبیق کد با .agents/* و ثبت ناهمخوانی‌ها.
- اجرای baseline موجود (lint, typecheck, unit/contract tests, browser tests قابل اجرا, production build)، ذخیرهٔ نتیجه و گرفتن screenshot در 1440×900، 1024×768، 768×1024 و 390×844 برای routeهای نماینده.
- مرور تصویری و keyboardی تمام بخش‌های پُرریسک: Login، Chat، File Manager، budget، daily payments، technical office، wizard/detail volume و presentation.
- نهایی‌کردن شش تصمیم معماری بخش قبل، URLهای locale، جایگاه branding، ترجیح primitive (Base UI/Radix) و مرز auth/RSC.
- ثبت API contractهای فعلی با fixtureهای تست؛ هیچ API یا شکل داده در این فاز تغییر نمی‌کند.

**خروجی/شرط پایان**: baseline قابل مقایسه، فهرست رفتارهای route به route، لیست screenshot، تصمیم‌های ثبت‌شده، و جداسازی تغییرات ذخیره‌نشده. تا بسته‌شدن این فاز تغییر سراسری CSS یا حذف dependency انجام نشود.

### فاز ۱ — foundation: tokens، فونت، Tailwind 4 و مسیرهای locale

**کارها**

- ارتقای CSS pipeline از Tailwind 3 به 4 مطابق راهنمای نسخهٔ دقیق نصب‌شونده؛ تغییر PostCSS plugin و @import "tailwindcss"؛ انتقال محتاطانهٔ utility/config موجود.
- ایجاد src/core/styles/tokens.css, theme.css, base.css, motion.css; واردکردن فقط theme جدید از root، حذف بلوک‌های متعارض shadcn و تعریف @theme inline semantic.
- self-host Plus Jakarta Sans (latin) و استفاده از Vazirmatn موجود برای فارسی؛ عدم استفاده از fetch فونت در build/runtime.
- ایجاد palette dark-only، semantic mapping برای AntD موقت، background glow CSS با solid fallback، logical RTL، focus-visible، selection، scrollbar، reduced motion و font features/tabular nums.
- طراحی route-locale strategy و انتقال App Router فقط با codemod/redirectهای آزموده‌شده؛ proxy.ts جایگزین middleware جدید باشد. URLهای مستقیم فعلی و deep linkهای چت/گزارش حفظ شوند.
- اضافه‌کردن cn، clsx، tailwind-merge، class-variance-authority و mapping توکن‌ها فقط در صورت نیاز واقعی؛ تثبیت lint boundaries و jsx-a11y.
- CSS canvas/theme قبلی را هنوز حذف نکن؛ OrbitBackground تا فاز shell نگه‌داری می‌شود تا foundation برگشت‌پذیر باشد.

**خروجی/شرط پایان**: صفحهٔ probe داخلی با palette/token test، build dev/production موفق، RTL/LTR پایه، هیچ تغییر بصری در routeهای legacy قبل از مهاجرت‌شان، و lockfile/upgrade مستقل.

### فاز ۲ — shared UI و سیستم تعامل

**کامپوننت‌ها**

1. Panel/GlassPanel و spotlight؛ fallback solid، border 1px، radius 24px، focus/hover glow.
2. PillButton/IconButton/SearchPill؛ loading بدون تغییر عرض، clear، hotkey /، همهٔ چهار state.
3. SidebarCapsule/NavItem با indicator سفید layoutId، tooltip، responsive bottom capsule، active route و permission state.
4. ChipTabs/FilterChips، Badge، StatusPill، CountUp، KPI/Stat.
5. DataTable wrapper: sorting/filter/loading/empty/error/pagination/selection؛ domain behavior داخل feature بماند.
6. Avatar/AvatarStack و EntityListItem.
7. Dropdown/Menu، Tooltip، Toast، Drawer، Modal؛ keyboard navigation، dismiss، focus trap/restore و reduced motion.
8. Skeleton و Empty/Error views، Spinner و feedback pattern.

**حرکت**: CSS برای hover/focus/color/press؛ Motion 15 برای entrance/stagger/layout/AnimatePresence. پیاده‌سازی ripple/spotlight با cleanup و بدون rerender غیرضروری. اجزای shared هیچ API/store/router/business logic ندارند.

**خروجی/شرط پایان**: component gallery داخلی یا route آزمایشی غیرمحصولی، state matrix کامل برای هر primitive، تست‌های component/unit و تست keyboard/a11y؛ شکل API props تثبیت‌شده قبل از مهاجرت routeها.

### فاز ۳ — App Shell، احراز هویت و branding

**کارها**

- بازطراحی RootLayout/AppShell: atmospheric backdrop، تمام‌صفحه، responsive sidebar، content canvas و mobile bottom bar؛ header global در shell حذف می‌شود.
- بازطراحی AppSidebar با حفظ logout/refresh/unauthorized، project/conversation sections، module probes، permission visibility و route active state. کنترل collapse حذف است؛ impersonation نشست/auth حفظ می‌شود، اما account switcher در shell نمایش داده نمی‌شود.
- بازطراحی login/register/error/initial hydration/permission-denied screens.
- Dark-only: حذف control/branch تم روشن، next-themes transition و AntD light algorithm بعد از اطمینان از usages؛ کل اپ در وضعیت dark ثابت.
- BrandingProvider: لوگو/نام tenant حفظ؛ dynamic palette با تصمیم فاز صفر همسو؛ خطای branding/API fallback تیره و پایدار.
- focus route change، focus mobile nav، close drawer با Escape، focus restore و aria labels.

**شرط پایان**: shell جدید در تمام routeها بدون دوبار sidebar/topbar، auth و access contract بدون تغییر، desktop/mobile screenshots تأییدشده، هیچ route محافظت‌شده از gate عبور نکند.

### فاز ۴ — صفحه‌های ساده و مدیریتی

ترتیب مهاجرت:

1. /profile — pattern نمونه برای summary, usage/quota, empty/error.
2. /workspace — list/cards, roles, membership dialogs و permissions.
3. /user-management — table, access controls, reset password confirmations.
4. /admin — تب‌ها/panels برای users, docs, backups, branding, quota, pricing؛ route admin-only و stateهای خطرناک با dialog.
5. /memories — filter/search, approve/edit/delete و ownership/project selection.

هر feature ساختار مشخص screen/view/component/hook/api/service/model می‌گیرد؛ API response و permission از implementation فعلی استخراج و به DTO/schema تبدیل می‌شود. pageها نازک، loading/error route-specific و هر modal قابل‌استفاده با keyboard خواهد بود.

### فاز ۵ — مدارک و فضای گفتگوهای فایل

**/documents و documents**

- بازطراحی folder tree، toolbar، table/list، batch upload zone، progress/abort summary، archive import، status، selection، preview/viewer و dialogs.
- اندازه/نوع فایل، unsupported/processing/failed، retry، move/copy/delete و project permission هر کدام نمایش جدا داشته باشند.
- اندازهٔ عریض جدول در موبایل به card/scroll کنترل‌شده تبدیل شود؛ scroll container تودرتو و focus viewer کنترل شود.
- uploadRequest, abort/progress و payload دست‌نخورده بمانند؛ contract test file-manager/batch ادامه یابد.

**شرط پایان**: اجرای end-to-end file-manager و batch upload روی mock server در desktop/mobile، بدون regress در cancellation، folder/document selection، preview و permission.

### فاز ۶ — عملیات مالی و دفتر فنی

به ترتیب کم‌ریسک تا پیچیده: /budget-dashboard، /technical-office/contracts و detail، /statements، /incomes، سپس /daily-payments.

- KPIها، نمودارها، filter/date controls، tables و detail side-panels از shared/ui استفاده می‌کنند.
- رشته‌های decimal/ریال، تاریخ شمسی، نبود داده در برابر صفر، fiscal month و from/to قراردادها حفظ شود؛ برای نمایش دقیق، پول به float تبدیل نشود.
- budget management access، import/approve و نقش‌های read-only جداگانه نمایش داده شوند.
- دفتر فنی finalized state، import preview/template، PDF نامه و exportها حفظ شوند.
- daily payments batch preview, alias matching, unresolved rows, background job, progress/cancel, row edit, project code dialogs و XLSX export به صورت یک flow کامل بازطراحی شود.
- ECharts فقط theme و legend/tooltip/table companion را با توکن‌ها هماهنگ کند؛ نمودارها lazy load بمانند.

**شرط پایان**: contract tests فعلی plus tests permission/amount/date/empty; مقایسهٔ جمع‌ها و payloadها با baseline؛ PDF/XLSX و importهای واقعی staging بررسی شوند.

### فاز ۷ — Chat

چت پس از تثبیت shell و primitiveها، در یک فاز مستقل و feature branch/گام‌های کوچک انجام شود.

- دوچیدمان شخصی/گروهی و conversation sidebar؛ empty prompt state؛ پیام‌ها و Markdown؛ منابع/citations؛ agent activity/status؛ token/quota banners.
- فایل/پوشه attach و upload progress، mention dropdown، stop/regenerate، SSE stream، WebSocket group status و هم‌زمانی پاسخ‌ها.
- SQL result/artifact cards و volume table cards، copy/export DOCX، هر حالت خطای stream/reconnect.
- message list virtualization یا virtualization جدید فقط اگر پروفایل baseline آن را لازم بداند؛ behavior و ترتیب پیام حفظ شود.
- animation محدود: panel entrance، message arrival، status transition؛ هیچ motion هنگام token stream که خوانایی/scroll را مختل کند.

**شرط پایان**: chat-contract, chat-browser و آزمون WebSocket/SSE mock روی desktop و mobile؛ تمام محورهای stop, route, upload, citations, group response, artifacts و keyboard قابل استفاده باشند.

### فاز ۸ — Volume Reports، analytics suite و presentation

این بزرگ‌ترین سطح بصری/داده‌ای است؛ featureهای جزئیات را با shared cards/table یک‌جا migrate نمی‌کنیم، بلکه pattern مشترک می‌سازیم و رفتار domain-specific را حفظ می‌کنیم.

- /volume-reports: فهرست/tab/status/settings و project scope.
- /volume-reports/new: wizard، query params، draft continuation، file selector، review/start و progress.
- /volume-reports/[id]: summary, results, table/drilldown, EVM, questions/review, sources, warnings, activity, settings, publish/version.
- /volume-reports/analytics و /insights: KPI, heatmap, company scorecard, trends, prediction, reason board, report PDF/Excel.
- هفت placeholder route در analytics suite نیز باید به همان shell، page header و states برسند؛ placeholder بودن محتوای دامنه حفظ شود.
- /[id]/presentation: 16:9 canvas، scale و slide controls، zoom/pan، export HTML offline، PDF و print layout؛ این صفحه از app shell جدا می‌شود ولی tokens/typography را مصرف می‌کند.
- polling interval/visibility, after_id, stop/error thresholds، Jalali helpers، exact rial formatting، stale/missing data warnings و publish gate هیچ تغییری نکنند.
- CSS چاپ و route presentation قبل از حذف/جابه‌جایی global style در هر release تصویری regression-check شود.

**شرط پایان**: volume contract + analytics contract، fixtureهای عدد/تاریخ، print/PDF/export HTML، polling visibility و wizard deep links تأییدشده.

### فاز ۹ — حذف لایهٔ قدیمی و release hardening

- rg/dependency graph برای آخرین مصرف AntD, OrbitThemeProvider, OrbitBackground, next-themes, legacy Tailwind classes, CSS old tokens و duplicate primitives.
- حذف کد/dependency فقط در صورت نبود usage؛ حذف Three فقط وقتی presentation/other features نیز بررسی شوند.
- route map, file-catalog.md, design-system.md, architecture.md, api-map.md و guides را با حالت نهایی sync کن؛ FRONTEND_PLAN.md را به تاریخچه محدود نگه دار.
- بررسی lint boundaries/circular imports/dead exports, bundle, hydration, console, accessibility, keyboard, reduced motion, focus, contrast, responsive, print.
- اجرای full tsc --noEmit, eslint ., npm test, browser suites، production npm run build; bundle analyzer فقط اگر با Next نسخهٔ موجود سازگار باشد.
- compare screenshots با baseline در 1440, 1024, 768, 390؛ مرور route به route توسط انسان و ثبت موارد پذیرفته/باقی‌مانده.

## چک‌لیست تحویل هر route

هر مسیر تنها زمانی Done است که این موارد ثبت و بررسی شوند:

- [ ] همان URL یا redirect سازگار؛ همان API method/path/query/payload/error semantics.
- [ ] نقش‌ها، access flags، module probes و state read-only در UI حفظ شده‌اند.
- [ ] loading / skeleton / empty / zero / error / success / disabled / no-permission مشخص و مجزا هستند.
- [ ] desktop، tablet، mobile؛ RTL فارسی، بلوک‌های LTR، تاریخ/عدد و scroll بررسی شده.
- [ ] همهٔ controls hover/focus-visible/active/disabled؛ با keyboard و touch قابل استفاده‌اند.
- [ ] modal/drawer/dropdown focus entry, Escape, trap/restore و aria state بررسی شده.
- [ ] رنگ/radius/shadow/duration فقط از tokenها؛ dark-only، contrast اصلی ≥ 4.5:1.
- [ ] motion هدفمند، کوتاه، transform/opacity و reduced-motion دارد؛ عدد/داده هنگام animation گمراه‌کننده نیست.
- [ ] export, print, upload, background job, polling, URL search params و cancellation مختص همان route دوباره بررسی شده‌اند.
- [ ] component/contract/browser test متناسب اضافه/به‌روز و suite مرتبط اجرا شده.
- [ ] مستند route/feature و فایل‌فهرست به‌روز است؛ هیچ secret/env/generated file وارد تغییرات نیست.

## معیار پذیرش نهایی کل پروژه

1. تمام مسیرهای فعلی در نقشهٔ route (به‌جز prototypeی که در فاز صفر تعیین تکلیف می‌شود) با یک shell/tokens مشترک و design Hostpay بازطراحی شده‌اند.
2. palette هیچ‌جا روشن یا خارج از token نیست؛ تم light toggle و پس‌زمینهٔ Orbit/blue موجود نیست.
3. منطق business/data/API/auth/permissions با baseline برابر است؛ تفاوت‌ها مستند و جداگانه تأیید شده‌اند.
4. هر route چهار حالت کنترل، loading/error/empty/disabled و RTL/responsive مناسب دارد.
5. test suites و production build موفق‌اند؛ browser review و print/export بررسی شده‌اند.
6. وابستگی/کد قدیمی فقط پس از zero-usage حذف شده؛ docs و catalog با کد نهایی هم‌خوان‌اند.

## ترتیب شروع پس از بررسی برنامه

این برنامه نقشهٔ بستن موارد باقی‌مانده است. مرحله‌های بعد، مرور route به route با نشست واقعی، مهاجرت تدریجی Ant Design wrapperها به primitiveهای مستقل `shared/ui`، انتقال کدهای legacy به semantic tokenها، تکمیل پوشش routeهای locale و آزمون responsive/keyboard/print/export است. هیچ‌یک از این‌ها نباید API، payload، دسترسی، URL فعلی یا منطق دامنه را تغییر دهد.

## گزارش پیشرفت پیاده‌سازی

### برش پروفایل — کد مهاجرت‌شده، پذیرش بصری باز

- صفحهٔ `src/features/profile/screens/ProfileScreen.tsx` به primitiveهای semantic از `src/shared/ui` متصل شد؛ APIهای `myQuota()` و `myUsage(30)`، قالب هزینه، نقش، اطلاعات reset سهمیه و متن اعتبار مشترک حفظ شده‌اند.
- سهمیه‌ها اکنون در کارت‌های Dark Emerald نمایش داده می‌شوند و درصد مصرف با `ProgressBar` و toneهای mint/violet/danger مشخص است. حالت unlimited و enforced/monitor-only تفکیک شده‌اند.
- خلاصهٔ مصرف ماه، breakdown بر اساس purpose، هزینهٔ setup pool و نمودار ۳۰ روزه در panelهای هماهنگ قرار گرفتند. صفر و نبود رکورد پیام خالی جدا دارند.
- بارگذاری اولیه skeleton دارد؛ خطا امکان تلاش دوباره دارد؛ refresh در زمان درخواست disable/loading می‌شود. در refresh دادهٔ قبلی تا دریافت پاسخ باقی می‌ماند.
- قواعد semantic صفحه و responsive/reduced-motion در `src/core/styles/hostpay.css` افزوده شدند؛ مستند primitives در `.agents/design-system.md` و route map همگام شد.
- بازبینی keyboard، موبایل/تبلت و visual با نشست authenticated هنوز انجام نشده؛ پس route در معیار پذیرش نهایی Done محسوب نمی‌شود. build/typecheck مربوط به همین برش نیز هنوز اجرا نشده است.

### اصلاح shell طبق بازخورد کاربر

- `MainLayout` دیگر `OrbitTopBar` را رندر نمی‌کند؛ لوگو/جست‌وجو/account switcher هدر از نمای authenticated برداشته شدند. rail و منوهای permission-aware خود Sidebar باقی‌اند. در موبایل، لمس rail فعال چت پنل history/context را باز می‌کند و overlay یا دکمهٔ بستن آن را می‌بندد.
- جهت shell به‌گونه‌ای تنظیم شد که sidebar دسکتاپ در سمت راست صفحه باشد و محتوای RTL در کنار آن بماند.
- قاب محدود و margin بیرونی `.orbit-app-root` حذف شد؛ پوسته اکنون عرض و ارتفاع کامل viewport را می‌گیرد و nav موبایل پایین صفحه باقی می‌ماند.
- دکمهٔ collapse rail حذف شد و state/props وابسته به جمع‌شدن از Sidebar برداشته شد.
- آیتم‌های rail اندازهٔ مشخص و flex-centering دارند؛ svg از layout متن جداست و transform هاور از جابه‌جایی دایره جلوگیری می‌کند.
- پنل chat context از spacer خالی بالا، لینک تکراری «دستیار» و footer پروفایل/نقش/logout خالی شد؛ تاریخچه فضای عمودی بیشتری می‌گیرد. لینک settings تکراری پروفایل از rail حذف شد و آواتار پروفایل اصلی برای desktop/mobile حفظ شد.
- مرور تصویری desktop/mobile و بررسی اجرای build برای این اصلاحات هنوز انجام نشده است.

### برش فضای کاری — کد مهاجرت‌شده، پذیرش بصری باز

- `src/features/workspace/WorkspaceScreen.tsx` به `PageHeader`, `GlassPanel` و `StatusPill` منتقل شد. ایجاد تیم/پروژه، انتخاب تیم/پروژه، عضویت، حذف، نقش leader/member و permissionهای اسناد/حافظه از همان APIها و شرط‌های دسترسی استفاده می‌کنند.
- نمای خالی تیم، پروژه و عضویت از loading و access denied جداست؛ خطای داده امکان تلاش دوباره دارد. نقش و permission مؤثر leader هم به‌صورت روشن در ردیف اعضا دیده می‌شود.
- فرم‌ها، انتخاب‌گرها، ردیف اعضا و checkboxها برای عرض کم style شدند؛ قواعدشان token-based در `hostpay.css` قرار گرفت.
- هیچ API، payload، نقش یا permission تغییر نکرده است. مرور تعاملی با دادهٔ واقعی و نشست‌های نقش‌های مختلف و build/typecheck هنوز باقی است؛ route تا آن زمان Done نیست.

### برش composer چت — UI کد مهاجرت‌شده، پذیرش بصری باز

- `ChatWindow.tsx` composer را از کادر سادهٔ آبی به سطح یکپارچهٔ Dark Emerald Glass منتقل کرد؛ textarea دیگر پس‌زمینهٔ جداگانه ندارد و CSS عمومی فرم‌ها برای آن override شد.
- طبق screenshot بازخوردی، حلقهٔ عمومی `:focus-visible` که دور خود textarea می‌افتاد حذف شد؛ focus فقط از قاب بیرونی composer نمایش داده می‌شود و focus ring دکمه‌ها حفظ است.
- focus سطح اصلی border/glow زمردی و beam متحرک دارد؛ attach/send، stop، disabled، menu، hover، active و focus-visible با tokenهای برند هماهنگ شدند. `prefers-reduced-motion` رعایت می‌شود.
- ترتیب ارسال، توقف پاسخ، فایل/پوشه، انتخاب پروژه، mention، مقدار draft و محدودیت ارتفاع textarea تغییر نکرده‌اند.
- بررسی screenshot و تعامل واقعی با کیبورد/موبایل و build/typecheck این برش هنوز انجام نشده است.

### نشانگر سراسری — اصلاح بر اساس بازخورد کاربر

- لایهٔ smoke و trail حذف شد؛ دیگر canvas، شبیه‌سازی WebGL یا fallback نقاشی پشت نشانگر وجود ندارد.
- نشانگر سفید مختصات `pointermove` مرورگر را مستقیم می‌گیرد؛ interpolation زمانی که باعث عقب‌افتادن از نشانگر سیستم می‌شد حذف شده است. این مختصات پس از شتاب‌دهی و سرعت سیستم‌عامل از خود مرورگر دریافت می‌شوند.
- نشانگر داخل ورودی‌ها/textarea پنهان نمی‌شود و به یک I-beam باریک تبدیل می‌شود؛ رویدادهای کلیک و انتخاب متن دست‌نخورده‌اند.
- hover، کلیک، ورودی متن، touch و `prefers-reduced-motion` در مرورگر بررسی شدند؛ نشانگر داخل ورودی بعد از transition با اندازهٔ I-beam و opacity کامل دیده شد و canvas دود وجود ندارد. `npx tsc --noEmit`، `npm run lint`، `npm test` (۷۲/۷۲) و `npm run build` همگی موفق شدند.

### جایگزینی میدان پیکسلی با Afterlight رسمی در چت

- موتور پیکسلی قبلی کامل حذف شد؛ Orb از قبل حذف شده بود و برنمی‌گردد.
- موتور رسمی `engine.js` و Shaderهای اصلی Afterlight در `src/shared/components/layout/afterlight/` ادغام شدند؛ کنترل‌های UI و Web Audio وارد برنامه نشده‌اند.
- canvas تمام‌صفحه در route چت پشت رابط است و `pointer-events: none` دارد. رویداد pointer از `window` به API موتور داده می‌شود.
- تنظیمات پیش‌فرض ثابت: `v=1`, `scene=0`, `palette=1`, `speed=1.50`, `intensity=1.00`, `seed=72491`.
- LICENSE MIT و copyright اصلی همراه موتور حفظ شده‌اند. چرخهٔ عمر، resize/DPR، تب مخفی، reduced motion و fallback موتور استفاده می‌شوند.
- Chromium preview از کامپوننت واقعی، canvas و میدان ذرات را نشان داد. TypeScript، lint، build و `git diff --check` موفق شدند؛ رندر در route چت در نشست احراز‌شدهٔ واقعی جداگانه پذیرش شود.
