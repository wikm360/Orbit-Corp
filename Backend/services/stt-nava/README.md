# STT جایگزین: Nava (whisper.cpp / GGML)

جایگزین drop-in برای [`services/stt`](../stt/README.md) (Shenava-Koochik). **همان قرارداد HTTP** (`GET /health`، `POST /transcribe`)، پس `app/providers/stt_provider.py` و Backend بدون تغییر کار می‌کنند. مدل: [`Nimruz/Nava-ggml`](https://huggingface.co/Nimruz/Nava-ggml) (معماری Whisper large-v3: encoder ۳۲ لایه + decoder ۴ لایه، ۱۲۸ mel).

## ⚠️ نتیجهٔ تست روی سرور (HP Z220، Core i5-3470، ۴ هسته، فقط AVX — بدون AVX2/FMA، ۷.۶GB RAM) — ۲۰۲۶-۱۲-۲۴
| مورد | نتیجه |
|---|---|
| بالا آمدن | بله. RAM حدود ۸۴۰MB (Q5_0)، سقف ۳g کافی است |
| دقت | عالی؛ کلیپ ۲۸ ثانیه‌ای (سند/مبلغ/تاریخ) کامل و درست (اعداد حروفی: «یک میلیارد و پانصد و سی و چهار میلیون…») |
| **سرعت** | **~۴۸–۵۰ ثانیه برای هر کلیپ** (حتی ۸ ثانیه‌ای؛ encoder همیشه کل پنجرهٔ ۳۰ ثانیه را پردازش می‌کند). Shenava-Koochik: ~۲ ثانیه |
| warm-up استارت | ~۵۰ ثانیه تا uvicorn listen کند |
| `audio_ctx` کوتاه‌تر | تست شد؛ بی‌فایده (متن خراب می‌شود، سرعت بهتر نمی‌شود) |

علت: wheel آمادهٔ PyPI با AVX2/FMA ساخته شده و روی این CPU کرش می‌کند (illegal instruction)؛ پس Dockerfile پکیج را از سورس با `GGML_AVX2=OFF GGML_FMA=OFF` می‌سازد و کرنل‌های AVX-only بسیار کند هستند. روی CPU با AVX2 (build arg‌های `GGML_AVX2=ON GGML_FMA=ON`) یا GPU انتظار سرعت بسیار بهتر است — روی این سرور اندازه‌گیری نشده.
خروجی Nava بدون نقطه‌گذاری و با اعداد حروفی است (فرمت‌کنندهٔ ارقام در repo مدل هست، اینجا اعمال نمی‌شود). صوت >۳۰ ثانیه در نقاط ساکت به تکه‌های ≤۳۰ ثانیه شکسته می‌شود (هر تکه یک پنجرهٔ کامل = زمان خطی).

## سوییچ بین دو موتور (روی سرور، در `.env`)
```env
# Nava
STT_BUILD_CONTEXT=./services/stt-nava
STT_IMAGE=orbit-stt-nava
```
```bash
docker compose build stt          # یا image را docker load کنید
docker compose up -d --no-deps stt
```
**Rollback به Shenava-Koochik:** دو خط بالا را از `.env` حذف کنید و `docker compose up -d --no-deps stt`. image قبلی روی سرور با tag ماندگار `orbit-stt:shenava-koochik` نگه داشته شده (دانلود دوباره لازم نیست).

## Build args
`NAVA_FILE` (`ggml-nava-q5_0.bin` پیش‌فرض | `ggml-nava-q8_0.bin` | `ggml-nava.bin`)، `GGML_AVX2`/`GGML_FMA` (پیش‌فرض OFF برای سرور فعلی)، `BUILD_JOBS` (۲). env سرویس: `STT_THREADS` (۴)، `STT_API_KEY`.
