# ریدیزاین صفحهٔ «پرداختی‌های روزانه»

## Context
صفحهٔ daily-payments قدیمی‌ترین الگوی UI سایت را دارد (کارت‌های سفید `bg-white` با `border-slate-100`، بنرهای رنگی متعدد، چیپ زیاد، متن اضافه) در حالی که بقیهٔ سایت به سیستم جدید `hp-*` مهاجرت کرده. کاربر می‌خواهد: حداقل متن، ساختار تمیز، و «جزئیات مراحل» دقیقاً با الگوی مراحل ایجنتیک چت (`agent-trace`) که باز بودن/بسته بودنش هوشمند باشد: **در جریانِ کار باز، بعد از اتمام جمع‌شده**.

## معماری: اشتراک‌گذاری کامپوننت مراحل با چت

الگوی مراحل چت = `src/features/chat/components/AgentActivityBanner.tsx` + کلاس‌های `.agent-trace*` در `globals.css:1370-1417` (تماماً token-based). این کامپوننت تقریباً feature-agnostic است؛ فقط fallback ساخت step از `AgentStatus` به مپرهای چت وابسته است.

**استخراج به shared (بدون هیچ تغییر رفتار در چت):**
1. **NEW `src/shared/ui/AgentTrace.tsx`** — نسخهٔ presentational بنر چت (ticker زنده، خط قبلی با انیمیشن out، شمارنده ثانیه، sweep bar، تایم‌لاین با bullet و stagger، collapse با `grid-template-rows 0fr→1fr`) با همان کلاس‌های CSS. Props: `steps`، `isCompleted`، `defaultExpanded`، `inline` + دو prop اختیاری جدید:
   - `collapseOnComplete?: boolean` — گذار running→done خودکار جمع شود (رفتار پیش‌فرض false → چت دست‌نخورده)
   - `headerExtra?: ReactNode` — اسلات خارج از دکمهٔ head برای دکمهٔ لغو (فقط وقتی داده شود ساختار headrow اضافه می‌شود → DOM چت حتی عوض نمی‌شود)
   - `progress?: number` — وقتی داده شود نوار پایین head به‌جای sweep، fill درصدی می‌شود (کلاس determinate)
   - تایپ step به‌صورت ساختاری (`{id, label, detail?, state: running|completed|failed, status?, timestamp}`) تعریف می‌شود؛ `AgentStep` چت آن را ارضا می‌کند.
2. **MODIFY `src/features/chat/components/AgentActivityBanner.tsx`** — همان Props و رفتار قبلی؛ فقط حالا stepها را می‌سازد (همان منطق synth فعلی با `agentStatusLabel/agentStatusDetail`) و رندر را به `<AgentTrace>` shared می‌سپارد. **MessageBubble و ChatWindow هیچ تغییری نمی‌کنند.**
3. **globals.css** — دو سه کلاس کمکی کنار بلوک `agent-trace`: `.agent-trace__headrow/__extra` و `.agent-trace__bar--determinate`.

## آداپتر پرداختی‌ها

**REWRITE `src/features/daily-payments/components/JobPanel.tsx` → `JobTrace.tsx`:** `JobState` را به steps مپ می‌کند و shared `AgentTrace` را رندر می‌کند:
- هر `job.events[]` → یک step (error→failed، بقیه→completed؛ timestamp از `created_at`)
- در حال اجرا → step زندهٔ running از `job.stage` با timestamp آخرین ایونت (ticker + شمارنده ثانیه مثل چت)
- `progress={job.progress}` ، `collapseOnComplete` ، `defaultExpanded={job_state === "running"}` → **دقیقاً خواستهٔ شما: اول کار باز، تمام/فِرِش‌شده جمع**
- دکمهٔ «لغو عملیات» در `headerExtra` (فقط running)
- `JobState.failed` بدون ایونت خطا → step failed «عملیات ناموفق بود»

## ریدیزاین صفحه

**REWRITE `src/features/daily-payments/screens/DailyPaymentsScreen.tsx`** با `<main class="hp-page">` (در page.tsx) + `PageHeader`/`StatCard`/`StatusPill` از `@/shared/ui` + فایل CSS محلی NEW `src/features/daily-payments/daily-payments.css` (الگوی `budget-dashboard.css` با `dp-*`)، همه‌چیز token-based:

```
PageHeader: eyebrow «مالی» · title «پرداختی‌های روزانه» · description یک‌خطی
            actions: [کدهای پروژه secondary] [آپلود فایل روز primary] (+input file مخفی)
error → hp-inline-alert          warnings → یک alert کوچک جمع‌وجور (به‌جای کارت زرد بزرگ)
بدون batch → hp-empty-state با CTA آپلود       loading → hp-skeleton
فایل‌ها → hp-panel با لیست ردیفی فشرده (نه جدول ۷ستونه):
   [نام فایل + تاریخ] [StatusPill وضعیت] [ردیف‌ها] [جمع] — کلیک روی ردیف انتخاب می‌کند (ستون «انتخاب» حذف)
جزئیات batch انتخابی:
   ردیف ۳ StatCard کوچک: ردیف‌ها · اقلام سند · جمع هزینه
   hp-panel عملیات: [اجرای کامل و ساخت سند primary] [دانلود فایل سند secondary] [toggle-pill «فقط نیازمند توجه (N)»]
   <JobTrace> (به‌جای JobPanel قدیمی + نوار progress جدا)
   «اجرای قبلی…» و «سند دانلود شد…» → یک خط وضعیت واحد کوچک (به‌جای ۲ بنر سبز/قرمز بزرگ)
   جدول ردیف‌ها (hp tokens، حذف ستون #، شخص/پروژه فشرده، pillهای token، دکمهٔ ویرایش آیکونی)
   جدول اقلام سند در hp-panel (به‌جای <details> خام)
دو دیالوگ (RowEdit/ProjectCodes) فقط restyle به token (منطق دست نمی‌خورد)
```

**کاهش شلوغی:** حذف نوار «فایل انتخابی…»، حذف ستون انتخاب، ادغام ۴ بنر رنگی در ۲ اسلات (inline-alert خطا + یک خط وضعیت)، `FlagChipsInline` تکراری حذف و `FlagChips`.ui.tsx یکسان‌سازی‌شده با `StatusPill`/token، چیپ‌ها با tones توکن (ready→mint، failed→danger، processing→violet، unmatched→danger، بقیه neutral).

**MODIFY `src/app/(main)/daily-payments/page.tsx`** → فقط `<main class="hp-page"><DailyPaymentsScreen/></main>` (h1/description تکراری حذف — header داخل screen است).

**MODIFY `src/features/daily-payments/components/ui.tsx`** — Dialog/StatusChip/MatchChip/FlagChips به token/hp استایل. منطق و API همان.

Out of scope: هر تغییری در فایل‌های WIP خودتان (`budget-dashboard/*`) و بک‌اند.

## فایل‌ها
| عمل | فایل |
|---|---|
| NEW | `src/shared/ui/AgentTrace.tsx` + export در `shared/ui/index.ts` |
| MODIFY | `src/features/chat/components/AgentActivityBanner.tsx` (adapter، رفتار چت بیت‌به‌بیت همان) |
| NEW/MODIFY | `src/features/daily-payments/components/JobTrace.tsx` (جایگزین JobPanel.tsx) |
| REWRITE | `src/features/daily-payments/screens/DailyPaymentsScreen.tsx` |
| NEW | `src/features/daily-payments/daily-payments.css` |
| MODIFY | `src/app/(main)/daily-payments/page.tsx` ، `components/ui.tsx` ، `globals.css` (۳ کلاس کمکی agent-trace) |

## پیاده‌سازی و تأیید
1. Extraction shared AgentTrace → چت را دستی smoke-check (باز چت، یک پیام، بنر مراحل همان قبلی).
2. ریدیزاین صفحه؛ `npm run lint` + `tsc --noEmit` روی فایل‌های feature.
3. تأیید بصری با مرورگر (اکانت mmd که دسترسی دارد): حالت خالی/لیست/جزئیات یک batch قدیمی با trace جمع‌شدهٔ اجرای قبلی، سپس هاور/کلیک روی جدول‌ها؛ حالت موبایل (کپسول پایین) هم چک شود. اجرای job واقعی روی داده‌تان نمی‌زنم — رفتار «باز هنگام اجرا» با unit-منطق mapping و props تایید می‌شود.
4. تست‌های قراردادی: `npm test` (تست daily-payments وجود ندارد، فقط مطمئن می‌شویم چیزی نشکسته).