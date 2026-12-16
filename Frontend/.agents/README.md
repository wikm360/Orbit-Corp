# نقشهٔ فرانت‌اند Orbit

این پوشه راهنمای کم‌حجم پروژه برای عامل کدنویس است تا قبل از شروع ریفکتور، لازم نباشد همهٔ سورس را از ابتدا بخواند. نقشه بر اساس وضعیت فعلی src/ و پیکربندی ریشه تهیه شده است؛ برای جزئیات دقیق رفتار یا قرارداد، فایل پیاده‌سازی معرفی‌شده را بررسی کن.

## از کجا شروع کنم؟

1. architecture.md — معماری، مرزهای Server/Client، احراز هویت، API و قواعد بین‌ماژولی.
2. routes-and-features.md — نقشهٔ URLها و مسئولیت صفحه‌ها/featureها.
3. design-system.md — وضعیت فعلی رابط، استایل، رنگ، فونت، اجزای مشترک و نکات ریفکتور طراحی.
4. api-map.md — مسیرهای API و فایل مسئول هر دامنه.
5. file-catalog.md — فهرست کامل فعلی فایل‌های سورس برای جست‌وجوی سریع.

برنامهٔ بازطراحی کامل رابط با هویت Hostpay در [../HOSTPAY_REDESIGN_PLAN.md](../HOSTPAY_REDESIGN_PLAN.md) است؛ این برنامه اختلاف‌های سند طراحی با پشته و قراردادهای فعلی را هم ثبت می‌کند.

## نمای سریع ساختار

    src/
    ├── app/                 # App Router: routeها، layoutها و globals.css
    ├── features/            # منطق و رابط هر قابلیت؛ هر feature مالک API/types/hooks/components/screens خود است
    └── shared/              # UI عمومی، layout مشترک، API client، مدل‌های مشترک
    public/                  # فونت و تصویرهای ثابت
    .agents/                 # این راهنمای عامل

الگوی غالب: app/.../page.tsx → features/<domain>/screens/*Screen.tsx → اجزای feature، hooks و api/*Api.ts → shared/lib/apiClient.ts. بعضی routeهای فرعی فقط redirect یا placeholder هستند. AppSidebar منوی مسیرها و آیتم‌های وابسته به دسترسی/فعال‌بودن ماژول را کنترل می‌کند.

## پشتهٔ فنی

- Next.js 16.3.4، React 19.2.8، TypeScript strict، Tailwind CSS 4.3 و alias @/* به src/*.
- Ant Design 6 با AntdRegistry و OrbitThemeProvider؛ wrapperهای عمومی UI فعلاً API قبلی را حفظ می‌کنند.
- Zustand برای نشست؛ ECharts با theme orbit-dark؛ lucide-react برای OrbitIcon؛ motion نصب شده و در مهاجرت‌های بعدی قابل استفاده است.
- React Markdown برای چت؛ html-to-image و jspdf برای خروجی‌ها.
- npm run dev، npm run build (با --webpack)، npm run lint، npm test. تست‌ها عمدتاً قراردادهای فرانت با مرز HTTP ساختگی‌اند و چند تست مرورگری دارند. Dark Emerald Glass در root theme/shell راه‌اندازی شده؛ جزئیات و مرزهای migration در design-system.md است.

## نکتهٔ مهم پیش از تغییر

AGENTS.md ریشه الزام کرده راهنمای نسخهٔ موجود Next را پیش از نوشتن کد از node_modules/next/dist/docs/ بخوانی. برای routing/layout از 01-app/01-getting-started/02-project-structure.md و 03-layouts-and-pages.md؛ برای مرز کلاینت/سرور از 05-server-and-client-components.md؛ برای CSS از 11-css.md شروع کن. نسخهٔ نصب‌شده 16.3.4 است، نه نسخه‌ای که مدل از قبل می‌شناسد.

این نقشه مستند وضعیت فعلی است، نه تأیید کامل بودن یا بی‌نقص بودن UX. جزئیات رفتاری پراکنده را پیش از حذف یا جابه‌جایی، در کد همان بخش و تست قراردادی‌اش بررسی کن. فایل ریشهٔ FRONTEND_PLAN.md تاریخچه/طرح کارهای قبلی است و مرجع وضعیت روز هر feature محسوب نمی‌شود.
