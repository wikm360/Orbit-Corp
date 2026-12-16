# همگام‌سازی بکاپ راهکاران از SMB

## مسیر و سرویس‌ها

`workers/rahkaran_backup_sync.py` سرویس دوره‌ای واحد است. ابتدا یک بررسی فوری انجام می‌دهد و بعد FULL و DIFF را با intervalهای مستقل می‌سنجد. اتصال SMB با `smbprotocol` انجام می‌شود. فایل‌ها در مسیر محلی `RAHKARAN_BACKUP_DIR` و زیرپوشه‌های FULL/DIFF ذخیره می‌شوند؛ poller دسترسی خواندن/نوشتن دارد و SQL Server و `refresh.py` همان مسیر را فقط‌خواندنی mount می‌کنند.

مقادیر پیش‌فرض share:

```text
\\200.20.20.156\win-o7ir3mtsni3$mssqlserver2022\MehvarGostar
```

نام پوشه‌ها `FULL` و `DIFF` است و با `RAHKARAN_SMB_FULL_DIR` و `RAHKARAN_SMB_DIFF_DIR` قابل تغییر است. نام فایل باید شامل `_FULL_YYYYMMDD_HHMMSS.bak` یا `_DIFF_YYYYMMDD_HHMMSS.bak` باشد.

## رفتار sync و restore

1. در هر بررسی، فایل‌های قابل‌قبول از share فهرست می‌شوند. جدیدترین FULL انتخاب می‌شود. در بررسی DIFF، diffهای بعد از timestamp همان FULL کپی می‌شوند تا `refresh.py` بتواند LSN واقعی همه‌ی candidateها را بررسی کند.
2. انتقال streaming به فایل `.part` است. اندازه و mtime منبع پس از انتقال دوباره بررسی می‌شود؛ تنها فایل کامل با rename اتمیک منتشر می‌شود. sidecar محلی اندازه/mtime منبع را نگه می‌دارد تا فایل تکراری منتقل نشود.
3. پس از انتقال فایل تازه، و نیز در هر poll که cache محلی FULL دارد، `sql/rahkaran/refresh.py` اجرا می‌شود تا startup از SQL Server خالی یا وضعیتی که بکاپ قبلاً cache شده را هم بازیابی کند. انتخاب DIFF فقط با تطابق `DifferentialBaseLSN` و `CheckpointLSN` است. خطا پیش از swap دیتابیس زنده را تغییر نمی‌دهد.
4. `sp_getapplock` روی SQL Server مانع اجرای هم‌زمان refresh دستی و خودکار می‌شود.
5. پس از restore موفق یا تأیید «هم‌اکنون به‌روز»، cache محلی کوچک می‌شود: دو FULL اخیر و DIFFهای بعد از FULL فعال باقی می‌مانند تا در pollهای بعدی دوباره دانلود نشوند. پوشه‌ی share اصلی هرگز تغییر نمی‌کند.

## تاریخچه و API ادمین

هر poll در جدول Postgres `rahkaran_backup_sync_runs` ثبت می‌شود. وضعیت‌ها: `running`, `restored`, `up_to_date`, `no_backups`, `failed`. رکورد شامل نام FULL/DIFF کشف‌شده و انتخاب‌شده، `backup_timestamp` استخراج‌شده از نام فایل، فایل‌های دریافت‌شده، زمان/مدت اجرا، خطای پاک‌سازی‌شده و `restored_at` است. `restored_at` تنها در صورت swap واقعی مقدار می‌گیرد؛ `backup_timestamp` زمان محلی نوشته‌شده در نام بکاپ است و timezone مستقل ندارد.

- `GET /api/v1/admin/rahkaran-backups/sync-status` آخرین poll و آخرین restore موفق را برمی‌گرداند.
- `GET /api/v1/admin/rahkaran-backups/sync-runs?limit=50&offset=0` تاریخچه‌ی صفحه‌بندی‌شده است.

هر دو endpoint فقط `admin`/`super_admin` هستند. این API برای اتصال پنل ادمین آماده است؛ پنل فرانت در این تغییر ساخته نشده.

## تنظیم و استقرار

- `RAHKARAN_SMB_SYNC_ENABLED=true` لازم است.
- `RAHKARAN_SMB_USERNAME` و `RAHKARAN_SMB_PASSWORD` فقط به سرویس sync داده می‌شوند؛ در overlay production از Docker secrets خوانده می‌شوند.
- `RAHKARAN_FULL_CHECK_INTERVAL_SECONDS` پیش‌فرض 86400 و `RAHKARAN_DIFF_CHECK_INTERVAL_SECONDS` پیش‌فرض 3600 است.
- مسیر host در `RAHKARAN_BACKUP_DIR` باید برای uid/gid `10001` قابل‌نوشتن و برای کانتینر SQL Server قابل‌خواندن باشد.
- Docker host باید به `200.20.20.156:445` route داشته باشد. سرویس sync در production به شبکه‌های `data` و `egress` وصل است؛ SQL Server فقط در `data` می‌ماند.
- `rahkaran-refresh` در Compose روی profile دستی `manual` است؛ refresh خودکار فقط توسط poller انجام می‌شود. دستور دستی همچنان `docker compose run --rm rahkaran-refresh` است.

جزئیات env در [configuration.md](../reference/configuration.md)، قرارداد دسترسی در [03-access-control.md](../03-access-control.md) و مراحل deploy در [DEPLOY.md](../../DEPLOY.md) است.
