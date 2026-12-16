# Orbit Deep Ocean — بازطراحی کامل فرانت با هویت «زیر آب»

## Context (چرا و چه چیزی)

نتیجه بازبینی جامع (تصویر مرجع + کد + سایت زنده روی :3000): تلاش قبلی یک پالت سرمه‌ای تخت ساخته — پس‌زمینه فعلی فقط یک گرادیان ملایم با چند خط سونار است؛ **نه شفت نور حجمی، نه ذرات برف دریایی، نه عمق**. المان‌های مرجع (تیتر هیرو، کارت‌ها، چیپ‌ها، تولبار کامل کامپوزر، دکمه ارسال گرادیانی با هاله) اصلا وجود ندارند یا فقط قاب خام دارند. سیستم تم لایت/دارک هم وجود ندارد و استایل‌ها بین پنج لایه CSS ناسازگار (legacy light + compat remap + token جایگزین) پخش شده‌اند.

هدف: یک زبان طراحی یونیک «اعماق دریا» — پس‌زمینه WebGL زنده و پویا (شفت‌های نور خدایی، کاستیک، ذرات)، پنل‌های شیشه‌ای شناور، اکسنت‌های بیولومینسانت، میکرواینترکشن‌های غرق‌کننده، تم **دارک (شبِ زیر آب)** + **لایت (روزِ زیر آب)** — با چت‌پیج به‌عنوان پرچم‌دارِ تطبیق دقیق با تصویر. ساختار انتخاب‌شده: **تمام‌صفحه + پنل‌های شناور** و عناصر بدون پشتیبانی بک‌اند با **معادل واقعی** جایگزین می‌شوند.

## کتابخانه‌ها

| کتابخانه | وضعیت | نقش |
|---|---|---|
| `three` + `@types/three` | **نصب جدید** | موتور پس‌زمینه زیرآبی (شیدر WebGL + ذرات) |
| `next-themes` | **نصب جدید** | سوییچ/ذخیره تم دارک/لایت بدون FOUC |
| `motion` v15 (نصب‌شده، استفاده‌نشده) | فعال | تمام میکرواینترکشن‌ها (spring، layout، entrance) |
| React Bits / Magic UI | منبع تکنیک | الگوهای Click Spark، Spotlight، Border Beam را به‌صورت کامپوننت داخلی RTL-شده پیاده می‌کنیم، نه پکیج npm |
| lucide-react، antd 6، Tailwind 3 | موجود | دست نمی‌زنیم |

## فاز ۰ — چک‌پوینت و وابستگی‌ها
1. وضعیت کاری کومیت‌نشده (کار مدل قبلی) را به‌عنوان یک چک‌پوینت WIP روی همان شاخه کومیت می‌کنیم تا چیزی از دست نرود، بعد بازسازی روی آن.
2. `npm i three @types/three next-themes`
3. خواندن `node_modules/next/dist/docs/` (css، fonts، layout) طبق AGENTS.md — نسخه Next 16 breaking دارد.

## فاز ۱ — زیرساخت توکن و تم
**`src/app/globals.css` (بازنویسی ساختارمند):**
- توکن‌های جدید `--ocean-*` در `:root` (دارک=پیش‌فرض) و `html.light` (لایت): سطوح شیشه (`surface/strong/hover`)، حاشیه‌ها، هاله‌ها، سه لایه متن، شعاع (۱۴ پنل/999 pill)، سایه‌ها، بلور. اکسنت‌ها از متغیرهای موجود `--brand-500/--teal-500/--accent-500` تغذیه می‌شوند تا **برندینگ مستأجر حفظ شود**.
- دارک: شیشه سرمه‌ای `rgba(14,26,52,0.45)` + blur + حاشیه `rgba(100,140,210,0.28)` + متن `#EAF1FF`. لایت: شیشه آبی-یخی روشن، متن سرمه‌ای عمیق `#0B2545`، نور آفتابی.
- کلاس‌های کامپوننت گلوبال (نقطه ارث‌بری استایل همه‌جا): `.ocean-surface`، `.ocean-panel` (پنل شناور گرد با فاصله)، `.ocean-button` (—primary گرادیان+هاله، —glass، —ghost، —icon)، `.ocean-input`، `.ocean-chip`، `.ocean-dropdown`، `.ocean-item-row`، `.ocean-tile`، `.ocean-badge`، حلقه فوکاس `--ocean-ring`، ترنزیشن 0.6s بین دو تم.
- لایه compat موجود `.orbit-canvas` **حفظ** می‌شود ولی مقادیرش به توکن‌های جدید re-point می‌شود تا صفحات دست‌نخورده هم یکدست دیده شوند. CSS پرینت (قرارداد presentation) دست‌نخورده می‌ماند.

**Theme system:**
- `next-themes` با `attribute="class"`، `defaultTheme="dark"`، + `suppressHydrationWarning` در `src/app/layout.tsx`.
- `src/shared/theme/tokens.ts`: `getOrbitThemeTokens(branding, mode)` — دو ست کامل؛ `OrbitThemeProvider.tsx` با `resolvedTheme` بین `darkAlgorithm/defaultAlgorithm` + ست توکن سوییچ می‌کند.
- `src/shared/theme/echarts.ts`: تم `ocean-light` اضافه.
- `ThemeToggle` جدید (کامپوننت انیمیت‌شده در تولبار).

## فاز ۲ — موتور پس‌زمینه (ستاره پروژه)
**`src/shared/components/layout/UnderwaterBackground.tsx` (جایگزین OrbitBackground):**
- صحنه three.js خام (بدون R3F — کنترل کامل و کم‌ریسک با React 19): یک plane تمام‌صفحه با fragment shader:
  - گرادیان عمق سه‌لایه (uniform)
  - **شفت‌های نور حجمی (god rays):** پرتوهای زاویه‌ای از «خورشید» متحرک نزدیک بالا-وسط با نویز پerturbشده، screen-blend، مثل تصویر مرجع (مورب رو به پایین)
  - **کاستیک متحرک:** نویز domain-warped دو-اکتاوی + لایه تیل
  - **برف دریایی:** `THREE.Points` دو عمق (nights ~140 ذره، نرم+چشمک‌زن)
  - **بوکه:** چند اسپرایت نرم بزرگ additive برای عمق میدان
  - **پارالکس پیوآینتر:** خورشید/کاستیک نرم دنبال موس (lerp) + واکنش به اسکرول
  - **کراس‌فید تم در شیدر:** لرپ 1.2s همه رنگ‌ها بین پالت «شب» (#030814→#081a3a، پرتوهای سایان #5fd4f0) و «روز» (آب آفتابی #8fc7e8→#2a6a9c، پرتوهای طلایی-سفید) — سوییچ تم خودش یک نمایش می‌شود
- گاردها: DPR≤1.5، توقف تب مخفی، `prefers-reduced-motion` → فریم استاتیک، **fallback بدون WebGL → همان canvas-2d فعلی** (OrbitBackground به‌عنوان فالبک نگه داشته می‌شود).
- ریجیستر در layout ریشه (کنار theme provider).

## فاز ۳ — پریمیتیوهای گلوبال + میکرواینترکشن‌ها
- استایل مجدد همه wrapperهای مشترک **بدون تغییر API** (تا همه صفحات خودکار ارث ببرند): `Button, Input, Select, MultiSelect, Modal, Badge, Spinner, PageCard, StatTile, PageHeader, DataTable, EmptyState, Skeletons` در `src/shared/components/` ← کلاس‌های ocean.
- کامپوننت‌های جدید در `src/shared/components/motion/`:
  - `Spotlight.tsx` — هایلایت رادیال دنبال‌کننده موس روی کارت‌ها/ردیف‌ها (React Bits Spotlight)
  - `Magnetic.tsx` — جذب نرم CTAها به سمت موس
  - `ClickSpark.tsx` — جرقه هنگام کلیک (دکمه ارسال)
  - `ThemeToggle.tsx` — انیمیشن مورف آب/خورشید
- Hover همه‌جا: لیفت 3D + شکوفایی سایه؛ فوکوس کامپوزر: Border Beam (نور چرخان روی حاشیه).

## فاز ۴ — پوسته (Shell)
`AppSidebar.tsx`: ریل و پنل به **جزایر شیشه‌ای گرد شناور** تبدیل می‌شوند (gap از پس‌زمینه، مثل مرجع). ریل 72px با آیتم فعال گرادیان آبی+هاله. پنل: دکمه «گفتگوی جدید» گرادیانی، سیرچ pill، ردیف گفتگوها با **کاشی آواتار رنگی (hue هش از عنوان) + عنوان + تایم‌استمپ + زیرنویس**، Spotlight hover، ردیف فعال = حاشیه نور. `OrbitTopBar.tsx`: نوار شیشه‌ای باریک + ThemeToggle. موبایل: دراور overlay.

## فاز ۵ — صفحه چت (پرچم‌دار، مطابق تصویر)
فایل‌ها: `src/features/chat/components/ChatWindow.tsx`، `ChatScreen.tsx`، `MessageBubble.tsx`، `AssistantOrb.tsx`، + کامپوننت جدید `ChatEmptyState.tsx`:
- **Empty state:** اورب شیشه‌مایع ارتقایافته (چرخه سایان/بنفش + اسپکولار، float + پارالکس) ← تیتر فارسی «دستیار هوشمند شما؛ امروز چطور می‌توانم کمکتان کنم؟» ← گرید 2×2 «اقدامات سریع» (خلاصه سند/تحلیل مالی/گزارش حجمی/جستجوی اسناد — هرکدام پرامپت آماده در کامپوزر می‌ریزند = قابلیت واقعی) ← چیپ پروژه (ProjectPicker فعلی با استایل چیپ مرجع) ← خط disclaimer.
- **کامپوزر:** قاب شیشه‌ای rounded-2xl با focus-glow؛ ردیف تولبار: + پیوست (منوی موجود)، چیپ پروژه، pill «@سند» (تریگر mention موجود)، دکمه ارسال **گرادیان #2f80ff→#1f5fe0 + هاله + ClickSpark**، حالت استریم → Stop. بدون میکروفون.
- **پیام‌ها:** ورود fade-up spring؛ حباب کاربر شیشه‌ای، کارت ایجنت شیشه‌ای با تایل اورب؛ `AgentActivityBanner`، `SqlResultCard`، `MentionDropdown`، `TokenQuotaBanner` با استایل ocean.
- **رفتار کاملا دست‌نخورده:** SSE/WS، آپلود، stop، rename/group، a11y anchorها، `composerKey`. تست‌های قراردادی `tests/chat-contract.test.cjs` باید پاس بمانند.

## فاز ۶ — لاگین + باقی صفحات
- لاگین: کارت شیشه‌ای ocean روی پس‌زمینه جدید (ساختار فعلی حفظ).
- جاروی ناهماهنگی‌ها: `daily-payments/components/ui.tsx` (Dialog سفید)، `UserSwitcherHeader` (کلاس‌های light)، `SuiteShell` هدر گرادیانی ← کلاس ocean. بقیه صفحات از فاز ۳ خودکار یکدست می‌شوند.
- به‌روزرسانی مستندات `.agents/design-system.md` و `architecture.md`.

## ترتیب و وابستگی‌ها
۰→۱→۲ مستقل قابل‌ادامه؛ ۳ بعد از ۱؛ ۴ و ۵ بعد از ۳؛ ۶ آخر. هر فاز = یک کومیت + اسکرین‌شات مرورگر برای چک بصری در برابر مرجع (من مرورگر را باز نگه می‌دارم و در پایان هر فاز مقایسه می‌کنم).

## Verification
1. `npm test` — ۴ فایل قراردادی (chat/file-manager/volume-reports/volume-analytics) سبز.
2. `npm run lint` + `npm run build` موفق.
3. مرورگر روی :3000: اسکرین‌شات دارک/لایت از /chat (empty + پیام‌دار)، /documents، /budget-dashboard، /technical-office/contracts، /volume-reports — مقایسه بصری با تصویر مرجع و چک hover/فوکوس/سوییچ تم (انیمیشن کراس‌فید).
4. رگرسیون‌ها: RTL، `prefers-reduced-motion`، print preview صفحه presentation (قرارداد 16:9)، فرم‌ها و آپلود چت با بک‌اند واقعی، کنتراست متن در هر دو تم.