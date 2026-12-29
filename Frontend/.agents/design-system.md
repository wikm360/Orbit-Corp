# وضعیت رابط و راهنمای ریفکتور طراحی

## وضعیت مهاجرت

پوسته و پایهٔ رنگی در حال مهاجرت به Dark Emerald Glass است. `src/core/styles/tokens.css` منبع توکن‌های رنگ، شعاع، فاصله، سایه و حرکت است و `hostpay.css` قاب، نور پس‌زمینه، sidebar دوکپسولی، header، سرچ، account pill، قواعد responsive و bridge کلاس‌های قدیمی را تعریف می‌کند. مسیرهای محصول، permissionها، auth، APIها، چت، آپلود، polling و exportها حفظ شده‌اند. پالت سازمان فقط نام/لوگو/متن را شخصی می‌کند؛ فرم Branding هنگام ذخیره رنگ‌های ثابت این سیستم را می‌فرستد.

پوستهٔ دسکتاپ تمام‌صفحه است: header سراسری حذف شده، rail ناوبری در سمت راست است و محتوای صفحه RTL می‌ماند؛ تاریخچهٔ گفتگو فقط در مسیر `/chat` به‌عنوان context panel دیده می‌شود. در موبایل nav به کپسول پایین تبدیل می‌شود و لمس rail فعال چت پنل history را باز می‌کند. پنل چت spacer بالایی و لینک تکراری «دستیار» ندارد؛ footer نقش/پروفایل/logout نیز حذف شده. آواتار پروفایل، تنها میانبر پروفایل در rail اصلی و desktop/mobile است. `OrbitTopBar` عمداً از MainLayout برداشته شده؛ جست‌وجوی سراسری و account switcher آن در shell نمایش داده نمی‌شوند. هویت/impersonation نشست همچنان در auth store است، ولی کنترل switcher در UI فعلی در دسترس نیست.

Tailwind 4.3 با PostCSS plugin رسمی و `@theme inline` راه‌اندازی شده؛ `tailwind.config.mjs` به‌طور صریح با `@config` برای حفظ کلاس‌های فعلی بارگذاری می‌شود. Ant Design 6 و wrapperهای UI هنوز برای کنترل‌های دامنه‌ای در پروژه‌اند و پوستهٔ آن‌ها با توکن‌های تیره همسان شده است. این یک مهاجرت تدریجیِ قابل‌ساخت است؛ همهٔ کامپوننت‌ها هنوز به API جدید `shared/ui` منتقل نشده‌اند.

## ویژگی‌های پایهٔ هدف و موجود

- زبان اصلی فارسی و جهت کلی RTL است (`html dir=rtl`). ایمیل، شناسه و کد را LTR نگه دار؛ جهت shell برای قرارگیری rail جدا از جهت محتواست.
- فونت‌های self-hosted: Plus Jakarta Sans برای لاتین و Vazirmatn برای فارسی؛ هر دو با `next/font/local` ثبت می‌شوند.
- هدر برند در کارت ورود از لوگوی ۸۸px داخل قاب روشن و نام شرکت با کنتراست بالا استفاده می‌کند؛ در موبایل لوگو به ۷۲px کاهش می‌یابد.
- `core/styles/tokens.css` پالت ثابت روشن و تیره را تعریف می‌کند؛ تم اولیه روشن است و branding سازمان palette را تزریق نمی‌کند. متغیرهای `--ocean-*` فقط alias انتقالی‌اند.
- Tailwind CSS 4.3 با `@tailwindcss/postcss` و `@theme inline` است؛ `tailwind.config.mjs` در گذار با `@config` بارگذاری می‌شود. Ant Design 6 و OrbitThemeProvider موقتاً برای کنترل‌های موجود حفظ شده‌اند و همگی باید از توکن‌های همین پالت استفاده کنند.
- پوسته در `(main)/layout.tsx` و `AppSidebar.tsx` است: تمام‌صفحه، rail دسکتاپ دوکپسولی در راست، پنل context بخش فعال و nav capsule موبایل. `OrbitTopBar` در کد باقی است اما در layout استفاده نمی‌شود؛ دکمهٔ collapse rail حذف شده است.
- قواعد پایه و reduced motion در `globals.css` و `core/styles/hostpay.css` است. رنگ، radius، spacing، shadow و duration جدید را فقط از tokenها بگیر.

## توکن‌ها و کامپوننت‌های قابل استفاده

- utilityهای legacy `text-ground`, `bg-ground`, `text-brand-*`, `bg-teal-*`, `text-accent-*` در گذار حفظ شده و از ramp ثابت سبز/بنفش `globals.css` و `tailwind.config.mjs` می‌آیند.
- UI shared قدیمی: Button (primary/secondary/danger/ghost و سه اندازه)، Input، Select، MultiSelect، Modal، Badge، Spinner، Markdown و OrbitIcon در `src/shared/components/ui/`. primitiveهای semantic جدید در `src/shared/ui/` شامل `GlassPanel`, `PageHeader`, `ProgressBar`, `StatCard` و `StatusPill` هستند؛ استایل این‌ها فقط از کلاس‌های `hp-*` در `src/core/styles/hostpay.css` و توکن‌های `tokens.css` می‌آید. `/profile` و `/workspace` نخستین صفحه‌های منتقل‌شده به این APIها هستند. این دو لایه فعلاً هم‌زمان‌اند و مصرف legacy را نباید ناگهانی حذف کرد.
- Layout shared: AppSidebar, UserSwitcherHeader؛ branding مشترک: BrandLogo, BrandingProvider.
- بعضی featureها components/ui.tsx محلی دارند؛ خصوصاً daily-payments (technical-office دیگر ui.tsx محلی ندارد و روی کیت مشترک AntD + توکن‌ها ساخته شده). این‌ها را بدون مقایسهٔ API/ظاهر با shared یکی نکن، چون ممکن است کنترل‌های دامنه‌ای خاص داشته باشند.

## Asset map

- public/fonts/Vazirmatn-Variable.woff2: فونت اصلی فارسی.
- public/fonts/PlusJakartaSans-Latin.woff2 و مجوز OFL: فونت لاتین self-hosted.
- public/logo.jpg و public/mehvar gostar nasr LOGO2-0۱ (2).png: لوگوهای ثابت موجود؛ برند runtime می‌تواند logo URL سازمانی داشته باشد.
- public/volume-reports/*: تصویر شرکت‌ها/لوگوها برای اسلاید و گزارش حجم. فهرست فعلی شامل کارت/لوگوی Abadgaran, Faragir, Golomak, Mehvar, Sistan, Tezheh و تصویری برای Jihad Nasr Kerman است. نام فایل‌ها را در usages چک کن پیش از rename.

## خروجی، نمودار و CSS خاص

- ECharts در تحلیل بودجه، گزارش حجم و dashboard استفاده می‌شود؛ نمودارها lazy-load می‌مانند و با theme مشترک src/shared/theme/echarts.ts مقداردهی می‌شوند. جدول/عدد دقیق را حفظ کن.
- management-presentation canvas پایهٔ 1536×864 و اسلاید 16:9 را با scale نمایش می‌دهد (slide-canvas, presentation-slide-print). globals.css در چاپ 16in×9in تنظیم می‌کند، header/nav/sidebar را مخفی می‌کند و هر اسلاید را صفحهٔ جدا می‌سازد. تغییر global overflow/layout می‌تواند PDF/Print را خراب کند.
- deck پرزنتیشن مدیریتی theme-independent است (کاغذ کرم/سرمه‌ای/طلایی ثابت، مثل خروجی PDF). Compatibility pass انتهای hostpay.css کلاس‌های legacy آن (bg-white، slate-*، shadow-*، radius-* و رنگ‌های #252850/#fed836/#9b7a05/#1e2246) را به توکن تم مپ می‌کند؛ بلوک escape-hatch در انتهای همان فایل فقط داخل `.presentation-page` همان کلاس‌ها را به مقدار literal بازمی‌گرداند و قانون element-level `table thead :is(th,td)` در globals.css را هم خنثی می‌کند. این مقادیر عمداً literal و بدون توکن‌اند؛ حذف یا token‌کردنشان دوباره رنگ اسلاید را به هم می‌ریزد. همان بلوک `p { margin: 0 }` را هم داخل deck برقرار می‌کند چون reset یکلایهٔ antd (`p { margin-bottom: 1em }`) بر preflight لایه‌ای Tailwind غلبه می‌کند و حاشیهٔ شبح باعث چسبیدن عددهای بزرگ خلاصه به عنوان‌ها شده بود؛ اعداد خلاصه در `SummarySlideViews.tsx` با سقف‌های 52/58px متناسب PDF اندازه گرفته می‌شوند.
- export HTML مستقل پرزنتیشن style و assetها را embed می‌کند؛ html-to-image/jspdf نیز در خروجی تصویری/PDF استفاده می‌شوند. دکمهٔ export بخشی از تجربهٔ feature است.
- چت Markdown با react-markdown و پلاگین‌های GFM/raw/sanitize رندر می‌شود؛ خروجی docx سفارشی در مرورگر ایجاد می‌شود.
- composer چت در `ChatWindow.tsx` با `.ocean-composer.hp-chat-composer` یک سطح پیوسته دارد؛ textarea شفاف است، border داخلی ندارد و focus ring عمومی آن خاموش است تا فقط قاب اصلی focus دیده شود. focus beam، attach، send/stop و menu در `hostpay.css` token-based هستند و reduced-motion رعایت می‌شود.
- نشانگر سراسری در `src/shared/components/interaction/InteractiveFluidCursor.tsx` قرار دارد: روی pointer دقیق، مختصات مرورگر را بدون smoothing/lag اضافه دنبال می‌کند، روی لینک/دکمه تغییر اندازه می‌دهد و داخل فیلد متنی به شکل I-beam باریک دیده می‌شود. هیچ smoke/trail رندر نمی‌شود؛ نشانگر در touch یا `prefers-reduced-motion` خاموش است و رویدادهای pointer را مسدود نمی‌کند.
- orb حالت خالی چت در `features/chat/components/AssistantOrb.tsx` با Three.js ساخته می‌شود: حجم مرکزی تیره و چهار مش روبانی پارامتریِ بسته با مسیرهای موج‌دار و عرض متغیر. روبان‌ها متریال `MeshPhysicalMaterial` زمردی/بنفش، thin-film iridescence و محیط PMREM دارند؛ shader رئوسشان را اندکی متحرک می‌کند. فقط در empty state شخصی mount می‌شود؛ قاب desktop برابر ۱۶۰px و mobile برابر ۱۲۰px است. pointer parallax آرام، DPR/هندسهٔ محدود برای touch، fallback بدون WebGL و reduced-motion ثابت دارد؛ هنگام unmount منابع GPU آزاد می‌شوند.
- تجربهٔ گفتگو در `features/chat/components/ChatWindow.tsx` است؛ نمایش پیام/منابع/نتایج در MessageBubble.tsx است. تغییر ظاهر این فایل‌ها باید حفظ آپلود فایل/پوشه، منشن @، stop/stream، فعالیت تیم، استناد و artifactهای SQL/احجام را در نظر بگیرد. کلیک کارت دستیار فقط متن پیش‌نویس را آماده می‌کند و آن را خودکار نمی‌فرستد.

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

Storybook در repo وجود ندارد. ظاهر shell با tokenها و compatibility bridge یکپارچه شده؛ `/profile` و `/workspace` از primitiveهای `shared/ui` استفاده می‌کنند. مهاجرت API کامپوننت‌ها از wrapperهای Ant Design و utilityهای legacy هنوز ادامه دارد. این دو route هنوز بازبینی واقعیِ responsive/keyboard با نشست authenticated و پذیرش نهایی نگرفته‌اند. هنگام افزودن primitive یا تغییر route این سند را همگام نگه دار.


## پس‌زمینهٔ سراسری Interactive Dot Grid

- افکت Nebula (Afterlight) و پیاده‌سازی پس‌زمینهٔ underwater/OrbitBackground قدیمی حذف شده‌اند. پس‌زمینهٔ حالا `InteractiveDotGrid` در `src/shared/components/layout/InteractiveDotGrid.tsx` است: گرید نقاط روی Canvas 2D که هر نقطه یک فنر میرای کوچک است؛ نقاط نزدیک نشانگر بزرگ‌تر و به رنگ Accent می‌شوند، از موس فاصله می‌گیرند و با موج فنری به جا برمی‌گردند. کلیک روی هر نقطهٔ سایت یک موج دایره‌ای در گرید می‌فرستد.
- یک نمونهٔ سراسری در root layout (`src/app/layout.tsx`) داخل `.orbit-app-root` mount شده؛ به همین دلیل با جابه‌جایی مسیرها remount نمی‌شود و flicker ندارد. `.orbit-login` برای دیده‌شدن آن شفاف شده است.
- تنظیمات پایه مثل مرجع ثابت است: `gap=26`، `dotSize=1.4`، `radius=140`، `push=14`. رنگ نقاط ساکن از `--divider`، رنگ واکنشی از `--accent` و پس‌زمینه شفاف روی `--bg-base` است؛ بدون prop همان‌ها resolve می‌شوند و رنگ بنفش پیش‌فرض مرجع استفاده نمی‌شود.
- canvas با `pointer-events: none` در پایین‌ترین لایه (`z-index: 0` داخل `.orbit-app-root`) است؛ رویدادهای pointer از `window` خوانده می‌شوند، پس موس روی محتوای سایت هم نقاط را تحت تأثیر می‌گذارد و کلیک‌ها عملکرد دکمه‌ها را نمی‌شکنند.
- صرف‌انجامی (sleep): حلقهٔ RAF فقط تا جا‌افتادن فنرها/موج‌ها فعال است و بعد متوقف می‌شود؛ در تب مخفی، خروج pointer و `prefers-reduced-motion` (فقط glow بدون جابه‌جایی) رسم یک‌باره انجام می‌شود. resize/DPR و reduced-motion با listener مدیریت می‌شوند و در unmount همهٔ listenerها پاک‌سازی می‌شوند.

## تعدیل سطح‌ها و کامپوزر چت (آخرین بازبینی)

- سطح‌ها (`--bg-panel*`, `--bg-input`, hover) در `core/styles/tokens.css` خنثی و مات (خاکستری گرافیتی) هستند؛ زمردی/بنفش فقط برای کنش اصلی، حالت فعال، لینک و وضعیت‌ها به کار می‌رود، نه برای رنگ خود سطح‌ها.
- شعاع‌ها: frame 16، panel 14، card 12، md 10، sm 8. سایه و `backdrop-filter` روی پنل‌ها حذف شده (`--shadow-panel: none`, `--blur-glass: none`)؛ جداسازی با border نازک است. فقط منوها/مودال‌ها سایهٔ `--shadow-pop` دارند.
- «اتصال به پروژه» دیگر وسط صفحهٔ خالی شناور نیست: chip کاملاً مات `.chat-context` بالای composer در `ChatWindow.tsx` (aria-label «محدودهٔ دانش») در هر دو حالت خالی و فعال.
- «تفکر مدل» (`reasoning_effort`): chip دوم کنار «محدودهٔ دانش» در همان `.chat-context` (aria-label «میزان تفکر مدل»، همان کامپوننت `ProjectPicker` داخلی `ChatWindow.tsx` با `prefix`/`icon`/`description` برای هر گزینه). مقدارهای «پیش‌فرض مدل» (چیزی ارسال نمی‌شود؛ در localStorage با `default`) و `none…max`؛ پیش‌فرض اولیه `none` (خاموش). popup به لبهٔ trigger لنگر می‌شود (top یا bottom) تا فاصله نیفتد. اگر `GET /chat/runtime-settings` مقدار `forced_reasoning_effort` برگرداند (env `LLM_REASONING_EFFORT` در بکند) یا هنوز بارگذاری نشده/ناموفق باشد، chip اصلاً رندر نمی‌شود و درخواست effort نمی‌فرستد؛ انتخاب کاربر در localStorage (`orbit-chat-reasoning-effort`) می‌ماند.
- پاسخ دستیار حباب ندارد (`.assistant-answer-card` فقط یک خط کنارِ شروع)؛ پیام کاربر بلوک ساده با `--bg-panel-2`. رنگ همهٔ عناصر `prose` در `Markdown.tsx` با متغیرهای `--tw-prose-*` به توکن‌ها وصل شده (پیش‌فرض خاکستری تیره باعث نامرئی شدن bold/نقل‌قول روی زمینهٔ تیره می‌شد).
- ورودی چت در عرض حداکثر ۵۲۰px متناسب با متن بلند می‌شود و اسکرول داخلی ندارد؛ placeholder پیش‌فرض کوتاه «بنویسید...» است.
- گرید آرام در چت: وقتی گفتگو پیام دارد، `useCalmGrid` روی `<html>` مقدار `data-grid-calm="true"` می‌گذارد؛ `.dot-grid-background` تا ~۱۴٪ کم‌رنگ می‌شود و `InteractiveDotGrid` به حرکت موس و کلیک واکنش نمی‌دهد (نقطه‌ها آرام سر جای خود برمی‌گردند). در چت خالی و صفحه‌های دیگر گرید کامل و تعاملی است.
- مراحل ایجنت (`AgentActivityBanner.tsx` + کلاس‌های `.agent-trace*` در `globals.css`): هنگام کار یک خط زنده (ticker) با hairline متحرک و شمارندهٔ ثانیه بعد از ۳ ثانیه؛ بعد از اتمام یک خلاصهٔ تک‌خطی «n مرحله · t ثانیه» نمایش داده می‌شود. جزئیات timeline به‌طور پیش‌فرض باز است و کاربر می‌تواند آن را ببندد یا دوباره باز کند. فقط transform/opacity انیمیت می‌شود؛ prop `inline` برای داخل پاسخ است (خود پاسخ خط کناری را دارد).
- انیمیشن ارسال (`features/chat/hooks/useSendFlight.ts`): هنگام ارسال، یک **کلون** از حباب واقعی پیام کاربر از جای متن در composer شروع می‌کند، فشرده می‌شود (squeeze)، با کشیدگی عمودی بالا می‌رود و روی حباب واقعی فرود می‌آید (~۵۶۰ms، WAAPI روی `transform`/رنگ). حباب واقعی تا فرود `visibility:hidden` است (بدون چشمک)، پایه‌ی بصری یکسان چون کلون خود حباب است؛ با `prefers-reduced-motion` فعال نمی‌شود. حباب با `data-user-bubble` و `data-message-id` پیدا می‌شود. اگر پیام ظرف ۴ ثانیه رندر نشود پرواز لغو می‌شود.
- مراحل ایجنت وقتی متن پاسخ شروع به نوشته شدن می‌کند (`status=generating`) از خط زنده به خلاصه جمع می‌شوند؛ لیست جزئیات در حالت پیش‌فرض باز و در DOM است و با بستن کاربر از DOM خارج می‌شود.

## پیوست‌های چت
- یک کارت فایل (`.hp-attachment`, کامپوننت `AttachmentTile`) در سه جا: ردیف داخل composer (`.hp-composer-tray`، بالای textarea)، بالای حباب پیام کاربر (`.hp-message-attachments`) و پنجرهٔ «فایل‌های گفتگو» (دکمهٔ شناور `.hp-chat-files-button` بالای چت). رنگ آیکن بر اساس نوع، فقط از توکن‌ها؛ وضعیت پردازش = خط متحرک پایین کارت (`agent-sweep`).
- حرکت: ورود کارت‌ها پلکانی با `--ease-spring`، خروج هنگام حذف، چرخش دکمهٔ × در hover. بیش از ۶ فایل با «n فایل دیگر» جمع می‌شود. در موبایل ردیف composer افقی اسکرول می‌شود. همه در `prefers-reduced-motion` خاموش‌اند.
- ارسال: `useSendFlight` علاوه بر حباب متن، کارت‌های composer را با فاصلهٔ ۴۵ms روی کارت‌های پیام فرود می‌آورد (FLIP با کلون)؛ پیام فقط‌فایل حباب ندارد. کارت‌ها با `data-tray-attachment` / `data-attachment-id` و ردیف پیام با `data-user-message` پیدا می‌شوند. روی کارت پیام انیمیشن ورود CSS نگذار (کلون آن را دوباره اجرا می‌کند).
- کارت فایل ساخته‌شده (`.hp-generated-file`): کل کارت دکمه‌ی دانلود است؛ ورود با `hp-attachment-in`، فلشِ متحرک در hover و هنگام دریافت (`hp-file-arrow` + نوار `agent-sweep`)، تیکِ رسم‌شونده پس از موفقیت؛ خطا داخل همان‌جا. متادیتا با خط جداکننده است نه «·» (کنار رقم فارسی «۰» خوانده می‌شود). `prefers-reduced-motion` همه را خاموش می‌کند.

## تم روشن («کاغذ») و کلید تم
- پیش‌فرض **روشن** است؛ کاربر با `ThemeToggle` (ریل آیکون سایدبار، دو حالت: روشن ↔ تاریک؛ گزینهٔ «پیروی از سیستم» فعلاً حذف شده و `enableSystem={false}` است) انتخاب می‌کند. `next-themes` (`AppThemeProviders`، `storageKey="orbit-theme"`، `attribute="class"`) کلاس `light` / `dark` را روی `<html>` می‌گذارد و انتخاب ذخیره‌شدهٔ کاربر را حفظ می‌کند.
- توکن‌های روشن در انتهای `src/core/styles/tokens.css` زیر `html.light` هستند (سطوح خنثی و مات، همان خط مویی، بدون سایه). رنگ تأکید در روشن تیره‌تر است (`#1a7f61` / بنفش `#6556dd`) تا متن روی آن‌ها AA شود. توکن‌های تازه: `--cursor-ink`، `--grid-dot` (رنگ نقطه‌های گرید).
- پالت قدیمی «اقیانوسی» `html.light` در `globals.css` حذف شده است؛ فقط aliasهای `--ocean-*` در tokens.css مانده‌اند.
- سمت JS: `src/shared/theme/tokens.ts` دو پالت دارد (`getHostpayColors(mode)`, `getChartSeriesColors(mode)`, `getOrbitThemeTokens(mode)`)؛ `useThemeMode()` حالت مؤثر را می‌دهد. AntD (`OrbitThemeProvider`) و ECharts (`buildEchartsTheme`, نام‌های `orbit-dark`/`orbit-light`, هوک `useOceanEchartsTheme`) با آن عوض می‌شوند؛ رنگ سری‌ها را در کامپوننت نمودار ثابت ننویس.
- کلاس‌های Tailwind «روشن‌نوشت» (`bg-white`, `text-slate-*`) در `.orbit-canvas` و کلاس‌های «تاریک‌نوشتِ» سایدبار (`text-slate-300`, `border-white/10`) در انتهای `hostpay.css` به توکن‌ها نگاشت می‌شوند؛ کد جدید مستقیم از توکن‌ها (`var(--text-primary)` …) استفاده کند. لینک `<a class="text-white">` در `.orbit-canvas` رنگ `--text-on-accent` می‌گیرد (رنگ لینک AntD بدون layer بر Tailwind غلبه می‌کند).
- `InteractiveDotGrid` با تغییر کلاس `<html>` پالت را دوباره می‌خواند.

- Badgeهای وضعیت (`Badge` مشترک: success/warning/error) در هر دو تم با توکن‌های پالت رنگ می‌گیرند (انتهای `hostpay.css`)، نه رنگ‌های مشتق AntD که در تم روشن گل‌آلود می‌شد.

- جلوه‌های تصویری قابل خاموش‌شدن (پروفایل ← «جلوه‌های تصویری»): `shared/lib/uiEffects.ts` سه کلید `cursor` (نشانگر سفارشی)، `grid` (گرید نقطه‌ای؛ کامپوننت `null` برمی‌گرداند و canvas/listenerها حذف می‌شوند) و `glow` (دو لکهٔ blur شدهٔ `body::before/::after`) را در localStorage کلید `orbit-fx` نگه می‌دارد و روی `<html>` به‌صورت `data-fx-<name>="off"` منعکس می‌کند؛ اسکریپت inline در `<head>` ریشه قبل از اولین paint همین attributeها را می‌گذارد. انتخاب **per-browser** است (کندی به دستگاه وابسته است). جلوهٔ جدید سنگین بسازی، همین‌جا یک کلید برایش اضافه کن.

- فونت فارسی: **Peyda** (`public/fonts/Peyda-{Regular,Bold,Black}.ttf` با `next/font/local` در `app/layout.tsx`، متغیر `--font-peyda`)؛ همهٔ مصرف‌کننده‌ها (Tailwind `font-sans`، AntD، ECharts، دکمه/ورودی‌ها) از توکن واحد `--font-fa` در `globals.css` می‌خوانند — برای امتحان فونت دیگر فقط همان یک خط را عوض کن. Vazirmatn فقط fallback است (`preload: false`)؛ Peyda وزن medium ندارد (۵۰۰–۵۹۹ → Regular). Kalameh و Vazir.ttf هم در `public/fonts` هستند ولی وصل نشده‌اند. خروجی‌های Word/ارائه همچنان Vazirmatn را صریح استفاده می‌کنند.
- وزن Peyda: Regular در اندازهٔ UI نازک است؛ `body.orbit-body` یک `-webkit-text-stroke` مویی (توکن‌های `--text-stroke` / `--text-stroke-medium` در tokens.css؛ در تم روشن ضخیم‌تر) می‌گیرد تا وزن «medium» شبیه‌سازی شود. `.font-medium` و `.to-link-strong` استروک بیشتر دارند؛ تیترهای پاسخ چت Bold‌اند. اگر فونت عوض شد (مثلاً Vazirmatn) این استروک را صفر کن.

## پیام صوتی چت (hold-to-record + حباب وویس)
- تعامل تلگرامی: دکمهٔ میک در کامپوزر (`hp-chat-composer__mic`، 38×38 مثل `__attach`) با **نگه‌داشتن** ضبط را شروع می‌کند (`useVoiceRecorder`) و ردیف کامپوزر با `.chat-recorder` (border accent + ring `--accent-soft`، انیمیشن `chat-recorder-in` با `--ease-spring`) جایگزین می‌شود: نقطهٔ ضبط قرمز چشمک‌زن، تایمر `tabular-nums`، **موج‌ویو زندهٔ canvas** (`VoiceRecorderBar`) که میله‌هایش از سمت راست وارد می‌شوند (RTL) و با analyser نرم بالا/پایین می‌روند. دکمهٔ ارسال accent در انتهای چپ نوار در حالت ضبط و قفل قابل استفاده است. کشیدن به بالا → hint قفل (`chat-recorder__lock-hint` scale/fade با پیشرفت درگ) و رها کردن روی آن = ضبط قفل (دست‌آزاد). کشیدن روی دکمهٔ سطل (`chat-recorder__cancel`) → قرمز (`--danger`) و scale 1.18 و رها کردن = لغو. رها کردن معمولی = ارسال. `touch-action:none` + `onContextMenu` prevent برای موبایل.
- حباب وویس (`VoiceMessage.tsx` داخل همان حباب کاربر با `data-user-bubble`/`data-message-id` و انیمیشن ورود `chat-voice-pop`): دکمهٔ پخش دایره‌ای accent-soft، موج‌ویو از `audio_peaks` سرور (~48 مقدار؛ فال‌بک شکل ثابت) با fill پیشرفت از راست (accent = پخش‌شده)، مدت با ارقام فارسی (`formatVoiceDuration`)، کلیک روی موج = seek.
- زیر موج، **ترنسکرایب**: حین تبدیل سه خط `hp-skeleton` (همان shimmer برق‌زن) + لیبل «در حال تبدیل گفتار به متن…»؛ آماده = fade-up (`chat-transcript-in`)؛ شکست = «تبدیل گفتار به متن ناموفق بود» + دکمهٔ «تلاش مجدد» (endpoint transcribe). حباب optimistic تا رسیدن پیام واقعی از blob محلی پخش می‌شود (`localAudioUrl`)؛ بعد از آن کلیپ از `GET …/messages/{mid}/audio` گرفته و per-message کش object-URL می‌شود (revoke در `reset`).
- همهٔ کلاس‌ها در `hostpay.css` (بخش «Chat voice messages») فقط با توکن‌ها؛ انیمیشن‌های جدید در بلاک `prefers-reduced-motion` غیرفعال می‌شوند؛ canvas موج‌ویو هم وقتی reduced-motion، تراز ثابت ۰٫۲ می‌کشد.

## پنل مدیریت (`/admin`)

ساختار: `PageHeader` + نوار آمار کوتاه + تب‌ها (`role=tablist`، تب فعال در `location.hash`) و فقط تب فعال mount می‌شود. تب کاربران/تیم‌ها الگوی master–detail (`.ad-split`) دارد: لیست جست‌وجوپذیر + جزئیات؛ زیر ۹۶۰px فقط یکی دیده می‌شود (`data-view`، دکمهٔ «بازگشت به فهرست»). به‌جای dropdownهای کوچک: `Segmented` (۲–۴ گزینه) و `SwitchRow` (دسترسی‌ها)؛ Select فقط برای انتخاب کاربر از فهرست بلند (جست‌وجوپذیر). متن‌های راهنمای بلند به یک‌خط توضیح زیر هر سوییچ و `Disclosure` منتقل شده‌اند. کامپوننت‌های پایه در `features/admin/components/ui.tsx` و استایل در `features/admin/admin.css` (توکن‌محور، پیشوند `ad-`). پنل‌های قدیمی‌تر (راهکاران/برند/backup) فقط کلاس `ad-card` گرفته‌اند.

## فضای کاری (`/workspace`)

صفحه با `PageHeader` و خلاصهٔ تعداد تیم‌ها/پروژه‌ها شروع می‌شود. در دسکتاپ، فهرست انتخاب تیم کنار پنل جزئیات قرار دارد؛ جزئیات با تب‌های `اعضای تیم` و `پروژه‌ها` تفکیک می‌شود. ساخت تیم با اقدام سربرگ باز و بسته می‌شود؛ ساخت پروژه و افزودن عضو در همان تب مربوط قرار دارد. در viewport کوچک، فهرست تیم‌ها افقی و پنل جزئیات زیر آن می‌آید. حذف تیم یا پروژه فقط به leader تیم/admin نشان داده می‌شود و dialog حذف، نگهداری اسناد در کتابخانه را پیش‌فرض می‌گیرد؛ کاربر می‌تواند حذف کامل اسناد را انتخاب کند. کلاس‌های صفحه `hp-workspace-*` در `core/styles/hostpay.css` هستند و باید از tokenهای مشترک استفاده کنند. تغییرات بصری نباید قرارداد API، قواعد `workspace_access`، نقش سرپرست، حریم پروژه یا مجوزهای اعضا را عوض کند.
