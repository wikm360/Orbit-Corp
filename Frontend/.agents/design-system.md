# وضعیت رابط و راهنمای ریفکتور طراحی

## وضعیت مهاجرت

M1 زیرساخت را آماده کرده است: Ant Design 6, AntdRegistry, OrbitThemeProvider, توکن‌ها، پس‌زمینه، theme نمودار و wrapperهای مشترک UI اضافه شده‌اند. در M2 پوستهٔ سه‌ناحیه‌ای راست‌چین، rail و panel زمینه‌ای، top bar و رنگ‌بندی آبی اضافه شد. در M3 صفحهٔ چت به‌عنوان تجربهٔ اصلی تیره شد: orb CSS واکنش‌پذیر و سازگار با reduced-motion، چهار کارت دستیار تخصصی، context chipهای پروژه/سال مالی، composer شیشه‌ای و کارت‌های پاسخ مستند. در M4 صفحات داخل canvas با قواعد سازگاری تیره از سفید/خاکستری قدیمی به سطوح navy شیشه‌ای منتقل شدند؛ بودجه و دفتر فنی `StatTile` مشترک و کارت/حالت خالی گزارش احجام `PageCard` و `EmptyState` مشترک مصرف می‌کنند. در M5 ورود هم با کارت تیرهٔ شیشه‌ای همسو شد، حالت‌های انتظار چت/اسناد/نمودار skeleton دارند و Selectهای AntD فهرست مجازی را خاموش می‌کنند تا گزینه‌ها برای صفحه‌خوان و تست‌های مرورگر قابل مشاهده باشند. قواعد legacy فقط داخل `.orbit-canvas` فعال‌اند.

## ویژگی‌های پایهٔ هدف و موجود

- زبان اصلی فارسی و جهت کلی RTL (html dir=rtl و html { direction: rtl; }). ایمیل، شناسه و کد باید در صورت نیاز با کلاس .ltr از جهت متن فارسی جدا شوند.
- فونت self-hosted در public/fonts/Vazirmatn-Variable.woff2 در root layout بارگذاری می‌شود؛ از next/font/local و متغیر --font-vazirmatn به Tailwind وصل است. فونت شبکه‌ای/Google وابستگی ایجاد نکن.
- بک‌گراند عمومی خاکستری خیلی روشن #f6f8fa؛ متغیرهای رنگ brand, accent, teal, ground به شکل RGB CSS custom properties در globals.css تعریف شده‌اند. BrandingProvider palette سازمان را قابل تزریق می‌کند؛ رنگ‌ها را در جاهای مختلف به مقادیر ثابت پراکنده نکن.
- Tailwind v3 برای layout و استایل‌های سفارشی باقی می‌ماند؛ کنترل‌های عمومی زیرساختی با Ant Design 6 ساخته می‌شوند. OrbitThemeProvider در src/shared/theme/ از darkAlgorithm، RTL، fa_IR و توکن‌های branding استفاده می‌کند. توکن‌ها و رنگ‌ها در src/shared/theme/tokens.ts هستند.
- پوستهٔ اصلی: sidebar تیره با گرادیان ملایم، header و ناحیهٔ محتوای responsive. در موبایل sidebar drawer و overlay باز می‌شود؛ desktop امکان جمع‌کردن sidebar دارد. مدیریت آن در (main)/layout.tsx و AppSidebar.tsx است.
- globals.css focus-visible فیروزه‌ای، selection، scrollbar باریک، reduced-motion و سطوح خاص چت/صفحه دارد.

## توکن‌ها و کامپوننت‌های قابل استفاده

- توکن‌های Tailwind: text-ground, bg-ground, text-brand-*, bg-teal-*, text-accent-* و opacity variants. مقادیر پایه در src/app/globals.css و mapping در tailwind.config.ts هستند.
- UI shared: Button (primary/secondary/danger/ghost و سه اندازه)، Input، Select، MultiSelect، Modal، Badge، Spinner، Markdown و OrbitIcon در src/shared/components/ui/. آیکن‌ها از lucide-react هستند؛ OrbitIcon نام‌های معنایی این پروژه را نگاشت می‌کند. PageHeader، PageCard، StatTile، DataTable، EmptyState و Skeletons در src/shared/components/ primitives سطح صفحه‌اند.
- Layout shared: AppSidebar, UserSwitcherHeader؛ branding مشترک: BrandLogo, BrandingProvider.
- بعضی featureها components/ui.tsx محلی دارند؛ خصوصاً daily-payments و technical-office. این‌ها را بدون مقایسهٔ API/ظاهر با shared یکی نکن، چون ممکن است کنترل‌های دامنه‌ای خاص داشته باشند.

## Asset map

- public/fonts/Vazirmatn-Variable.woff2: فونت اصلی فارسی.
- public/logo.jpg و public/mehvar gostar nasr LOGO2-0۱ (2).png: لوگوهای ثابت موجود؛ برند runtime می‌تواند logo URL سازمانی داشته باشد.
- public/volume-reports/*: تصویر شرکت‌ها/لوگوها برای اسلاید و گزارش حجم. فهرست فعلی شامل کارت/لوگوی Abadgaran, Faragir, Golomak, Mehvar, Sistan, Tezheh و تصویری برای Jihad Nasr Kerman است. نام فایل‌ها را در usages چک کن پیش از rename.

## خروجی، نمودار و CSS خاص

- ECharts در تحلیل بودجه، گزارش حجم و dashboard استفاده می‌شود؛ نمودارها lazy-load می‌مانند و با theme مشترک src/shared/theme/echarts.ts مقداردهی می‌شوند. جدول/عدد دقیق را حفظ کن.
- management-presentation canvas پایهٔ 1536×864 و اسلاید 16:9 را با scale نمایش می‌دهد (slide-canvas, presentation-slide-print). globals.css در چاپ 16in×9in تنظیم می‌کند، header/nav/sidebar را مخفی می‌کند و هر اسلاید را صفحهٔ جدا می‌سازد. تغییر global overflow/layout می‌تواند PDF/Print را خراب کند.
- export HTML مستقل پرزنتیشن style و assetها را embed می‌کند؛ html-to-image/jspdf نیز در خروجی تصویری/PDF استفاده می‌شوند. دکمهٔ export بخشی از تجربهٔ feature است.
- چت Markdown با react-markdown و پلاگین‌های GFM/raw/sanitize رندر می‌شود؛ خروجی docx سفارشی در مرورگر ایجاد می‌شود.
- حالت آغازین چت و تجربهٔ گفتگو در features/chat/components/ChatWindow.tsx است؛ orb آن در AssistantOrb.tsx و نمایش پیام/منابع/نتایج در MessageBubble.tsx است. تغییر ظاهر این فایل‌ها باید حفظ آپلود فایل/پوشه، منشن @، stop/stream، فعالیت تیم، استناد و artifactهای SQL/احجام را در نظر بگیرد. کلیک کارت دستیار فقط متن پیش‌نویس را آماده می‌کند و آن را خودکار نمی‌فرستد.

## چک‌لیست حفظ رفتار در بازطراحی

1. پیش از تغییر ظاهر، route و Screen و API/hooks همان feature را در routes-and-features.md پیدا کن.
2. RTL، ورودی تاریخ شمسی، ارقام فارسی و بلوک‌های LTR مثل ایمیل/کد را بررسی کن.
3. اندازهٔ viewport کوچک، drawer، جدول عریض، modal و صفحهٔ scroll تو در تو را جداگانه در نظر بگیر.
4. تمام stateها را حفظ کن: loading/empty/error/success/disabled, selection, permission, pagination, background processing, confirmation و export.
5. برای «صفر» و «داده نداریم» تفاوت بصری روشن نگه دار؛ مخصوصاً KPI و هزینه/برنامه/EVM.
6. focus keyboard، aria-label، فوکوس modal و prefers-reduced-motion را حذف نکن.
7. برای نمودار، اطلاعات جایگزین/جدول و مقادیر دقیق را نگه دار؛ ارقام مالی را برای نمایش به float تبدیل نکن.
8. قبل از تغییر globals.css، اسلاید پرزنتیشن در screen و print را در نظر بگیر. نام کلاس‌های چاپ در CSS قرارداد داخلی feature است.
9. طرح نو می‌تواند ظاهر را عوض کند؛ منطق و مدل داده را از Screen/API تفکیک و تغییر ساختاری را کوچک و قابل مرور انجام بده.

## مرزهای فعلی

Design system رسمی با مستندات Figma یا storybook در repo پیدا نشد؛ UI عمدتاً Tailwind utilityهای درون JSX است. در M1 wrapperها و shared primitives برای مهاجرت تدریجی آماده شده‌اند؛ صفحه‌ها هنوز یک‌دست نشده‌اند. بنابراین این فایل توکن‌های واقعی و اجزای مشترک موجود را ثبت می‌کند، نه یک کتابخانهٔ کامل و یکپارچهٔ طراحی. اگر ریفکتور هدف ساخت design system جدید است، این اجزا نقطهٔ شروع‌اند و مستندات همین فایل باید با توکن‌ها و قرارداد تازه به‌روز شود.
