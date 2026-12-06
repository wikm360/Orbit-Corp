# ارتقای دیتای گزارش حجم (`vr_*`) از سیستم لوکال به سرور

سناریو: دیتابیس اصلی روی سرور است (کاربران چت می‌کنند و جلوتر رفته)، ولی کارِ گزارش‌های حجمی
(`volume_report`) روی یک clone لوکال (`orbit_dump_2026_11_21`) جلوتر است. این جریان فقط دیتای
`vr_*` + اسناد/فایل‌های مرتبط با گزارش‌ها را لوکال → سرور می‌برد؛ هیچ دیتای دیگری (چت، کاربر،
پروژه، بقیه‌ی اسناد) دست نمی‌خورد.

## چرا جداشدنی است (با ممیزی دیتابیس تأیید شده)
- ماژول `vr_*` خودکفاست: **هیچ جدول غیر-`vr_*`ای به `vr_*` FK ندارد**.
- FKهای بیرونی فقط به `projects` / `documents` / `users` می‌روند و همه به ردیف‌های قبل از dump
  اشاره می‌کنند (هیچ ردیف vr به project/user ساخته‌شده بعد از cutoff اشاره ندارد).
- تنها PK عددی: `vr_activity.id` (sequence؛ `pg_dump` خودش `setval` را در dump می‌آورد و import
  دوباره صریح setval می‌کند). بقیه UUID هستند.
- اسناد گزارش‌ها: ۶۶ سند (۳۶ سندِ آپلودشده بعد از dump + ۱۳ folder + فایل فیزیکی ~۷۷MB) با
  bundle سفر می‌کنند و سمت سرور با `ON CONFLICT (id) DO NOTHING` / `cp -n` اضافه می‌شوند.
- `vr_reports.supersedes_id` FK حلقوی روی خود جدول است؛ لود با `session_replication_role=replica`
  و بعد FKها با کوئری‌های صریح دوباره چک می‌شوند.

## جریان (دو اسکریپت)
1. **لوکال — خروجی:** `scripts/export_vr_bundle.sh [DB_NAME] [--with-chunks]`
   - خروجی در `vr_promotion_bundle_<ts>/`: `vr_data.sql` (COPY همه‌ی جدول‌های `vr_*` موجود،
     data-only)، `vr_documents_import.sql` (folders+documents با temp table و
     `ON CONFLICT DO NOTHING` — سطر موجود سرور می‌برد)، `files.tgz` (مسیرها نسبت به ریشه‌ی
     Backend)، `preflight.sql`، `document_ids.txt`، `manifest.tsv` (شمارش‌ها + sha256).
   - `--with-chunks`: چانک‌ها/embeddingهای اسناد گزارش (`document_chunks`؛ فقط ستون‌های
     غیر-generated — `search_tsv` هرگز در COPY/INSERT نمی‌آید) را هم می‌برد تا سمت سرور بدون
     re-ingestion در جست‌وجوی RAG ایندکس‌شده باشند. تراکنشِ جدا از documents است تا خرابی
     احتمالی (ناهم‌خوانی dimension مدل embedding سرور) اسناد را rollback نکند. شرط معنادار
     بودن: سرور همان embedding model را استفاده کند (`chunks_embedding_model` در manifest).
   - گیت‌های ایمنی: اگر ردیفی به project/user بعد از cutoff اشاره کند یا فایلی روی دیسک نباشد، abort.
2. **سرور — ورودی:** `scripts/import_vr_bundle.sh <bundle_dir>` (dry-run پیش‌فرض؛ `--apply` لازم است)
   - پیش‌نیاز: کدِ به‌روز deploy شده و `alembic ≥ 0036` (سرویس `migrate`) — dry-run چک می‌کند.
   - گیت drift: اگر بعد از cutoff روی سرور گزارش ساخته شده باشد abort (مگر `--force`).
   - مراحل `--apply`: بکاپ کامل `vr_*` + اسناد مرجع در `backup/vr_import_<ts>/` ← import
     documents/folders (افزودنی) ← `TRUNCATE` همه‌ی `vr_*` + لود `vr_data.sql` در یک تراکنش ←
     فایل‌ها: چون کانتینر backend در prod دارد `read_only: true` (و `docker compose cp` با
     rootfs فقط-خواندنی کار نمی‌کند)، `files.tgz` با یک کانتینر کمکی از ایمیجِ خود backend
     مستقیم داخل volume ی `uploads_data` با `cp -n` استخراج می‌شود ← verify شمارش‌ها با
     manifest + چک orphan-FK.
   - rollback: همان فایل‌های بکاپ با همان تکنیک (folders ← documents ← `vr_tables.sql`).

## نکات
- استراتژی «جایگزینی کامل» است، نه upsert سطری — چون `vr_lines/vr_results/vr_line_results` مشتق
  هستند و re-run لوکال ردیف‌ها را حذف/بازساخته؛ upsert سطری ردیف‌های کهنه را نگه می‌داشت.
- اگر سمت سرور گزارشِ تازه‌ای ساخته شده باشد، جایگزینی کامل آن را حذف می‌کند (گیت dry-run جلویش را می‌گیرد).
- bundle از دیتابیسی که روی migration `0036` است هم درست ساخته می‌شود (جدول‌های موجود را
  فهرست می‌کند، مثل `vr_raw_sheets` که فقط با `0038` می‌آید). برای دیتای `0038+` دوباره export بگیرید.
- لود schema-agnostic است ولی ستون‌ها باید سمت سرور موجود باشند → اول migrate، بعد import.
- هر دو اسکریپت تمرین شده‌اند: bundle روی clone کامل لوکال با همان مراحل سرور import شد و
  شمارش‌ها/FK ها سبز شدند (`--skip-files` برای محیط بدون کانتینر backend است).
