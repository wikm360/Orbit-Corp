# قابلیت پیام صوتی در چت (ضبط → تبدیل به متن → پاسخ مدل زبانی)

## Context
می‌خواهیم کاربر بتواند در چت (شخصی و گروهی) پیام صوتی ضبط کند؛ مثل تلگرام: نگه‌داشتن دکمه میک → ضبط با موج‌ویو زنده و تایمر → رها کردن = ارسال، کشیدن به بالا = قفل ضبط، آیکون لغو = دور انداختن. بعد از ارسال، حباب صوتی با shimmer «در حال تبدیل گفتار به متن…» برق می‌زند، متن زیر موج‌ویو fade-in می‌شود و سپس مدل زبانی (همان جریان موجود) پاسخ می‌دهد.

STT با مدل **Shenava-Koochik v1.5** (تست‌شده روی سرور LAN، CPU، ~2s برای 28s صوت، decoding حتماً CTC) به‌صورت **سرویس HTTP مستقل** اجرا می‌شود و Backend با کلاینت settings-driven به آن وصل می‌شود (الگوی `llm_provider.py`). تصمیم‌های تأییدشده: سرویس فعلاً روی همان سرور LAN (taha@10.54.146.1)؛ در گروه فقط با پیشوند @bot مدل جواب می‌دهد (مثل متن)؛ تعامل کامل hold+cancel+lock.

**تصمیم‌های کلیدی طراحی:**
- مرورگر صوت را با MediaRecorder ضبط، با WebAudio decode و به **WAV مونو 16kHz** تبدیل می‌کند (problems: webm/mp4 سافاری را libsndfile نمی‌خواند؛ 16k mono وave کیفیت تلفنی استاندارد برای گفتار است و سرویس STT مستقیم می‌خواند). duration و peaks (موج‌ویو، ~48 مقدار نرمال‌شده) هم سمت مرورگر حساب و به‌همراه فایل فرستاده می‌شود.
- ترنسکرایب **همگام داخل endpoint** (~2s) است — بدون صف/worker/استatus polling؛ UI با optimistic bubble + shimmer پوشیده می‌شود.
- پیام صوتی فقط یک `Message` است: `content` = متن ترنسکرایب + ۴ ستون nullable جدید. همه مسیرهای موجود (WS broadcast، catch-up، masking مالی، history) خودکار کار می‌کنند چون از `MessageRead` می‌گذرند.

## Backend

### 1. Migration — `alembic/versions/0060_voice_messages.py` (down_revision=`0059_dp_project_match`)
4 ستون nullable به `messages`: `audio_path String(512)` (مسیر نسبی به `upload_dir`، مثل `voice/<uuid>.wav`)، `audio_duration_seconds Float`، `audio_peaks JSONB`، `transcription_status String(16)` (completed|failed؛ NULL برای پیام متنی). upgrade/downgrade کامل + `tests/test_migrations.py` + به‌روزرسانی `.agents/04-data-model.md`.

### 2. Models & Schemas
- `app/features/chat/models.py`: ۴ ستون بالا روی `Message` (String ساده نه PG enum، به سبک `status`).
- `app/features/chat/schemas.py`: `MessageRead` += `audio_path/audio_duration_seconds/audio_peaks/transcription_status` (همه Optional). `messages_for_reader` (`financial.py`) خودش این فیلدها را پاس می‌دهد (model_copy فقط content/sources/artifacts را عوض می‌کند). URL پخش را فرانت از `conversation_id + id` می‌سازد.

### 3. STT Provider — `app/providers/stt_provider.py` (الگوی llm_provider.py)
`STTProvider` با `httpx.AsyncClient` (httpx 0.28.1 از قبل در requirements): `transcribe(wav_bytes) -> str` با POST multipart به `{STT_API_BASE_URL}/transcribe` + Bearer اختیاری، timeout و retry. اگر `stt_api_base_url` خالی → `BadRequestError`. `get_stt_provider()` با `@lru_cache`.

### 4. Settings — `app/core/config.py` + `.env.example` + `.agents/reference/configuration.md`
`stt_api_base_url: str = ""`، `stt_api_key: str = ""`، `stt_timeout_seconds: int = 120`، `voice_max_duration_seconds: int = 300`، `voice_max_size_mb: int = 25`.

### 5. Service — `app/features/chat/service.py`
- Refactor کوچک: هستهٔ `begin_personal_turn` به `_begin_turn(context, conversation_id, user_message, audio=None) -> (turn, user_message_id)` منتقل می‌شود؛ `begin_personal_turn` wrapper فعلی می‌ماند (سایر call siteها دست‌نخورده).
- `post_group_message(..., audio=None)`: فیلدهای صوتی روی Message ست می‌شوند؛ منطق trigger و broadcast همان قبلی (روی transcript چک می‌شود).
- تابع جدید `send_voice_message(db, context, conversation, wav_bytes, duration, peaks) -> (Message, turn_started, assistant_message_id)`: ذخیره فایل در `upload_dir/voice/<uuid>.wav` → STT → ساخت Message → شخصی: `_begin_turn` (پیام صوتی همان trigger می‌شود؛ 409 در تعارض turn همان قبلی) / گروهی: broadcast. اگر transcript خالی → `BadRequestError`. اگر STT شکست خورد → Message با `content=""` و `transcription_status="failed"` ذخیره و broadcast می‌شود ( بدون AI turn) تا UI دکمه «تلاش مجدد» بگذارد.
- تابع `retry_transcription(db, context, conversation, message)`: فقط صاحب پیام/همان قواعد ارسال؛ STT دوباره → آپدیت content/status → گروه: broadcast event `message_updated`؛ شخصی: اگر turn فعال نیست → `_begin_turn` و turn_started برگرداند.

### 6. Router — `app/features/chat/router.py` (۳ endpoint، همه با `require_conversation_access` + چک type/owner مثل کد فعلی)
- `POST /conversations/{id}/voice` — multipart (`file`, `duration`, `peaks`)، شخصی: `enforce_quota` قبل از هر چیز (مثل POST /chat)، بررسی duration/size. Response: `{"message": MessageRead, "assistant_message_id": uuid|None, "turn_started": bool}`.
- `GET /conversations/{id}/messages/{message_id}/audio` — `FileResponse` با media_type `audio/wav`؛ پیام باید متعلق به همان conversation و audio_path داشته باشد.
- `POST /conversations/{id}/messages/{message_id}/transcribe` — retry؛ همین شکل response با turn_started.
- WS event جدید `message_updated` (گروه) → ثبت در `.agents/flows/chat-group-ws.md` + `reference/api-endpoints.md`.

### 7. سرویس مستقل STT — `services/stt/` (جدید)
`app.py` (FastAPI: `/health`، `/transcribe` — همening از PoC `/tmp/asr_server.py` + `greedy_batch` + Bearer اختیاری + lock + warmup در startup)، `requirements-stt.txt` (torch CPU + nemo_toolkit[asr] + soundfile + fastapi/uvicorn)، `Dockerfile`، `README.md` (راه‌اندازی روی سرور LAN با venv موجود `~/asr-test-venv` و مدل دانلودشده، systemd unit نمونه، نکته torch==2.9.1 که با NeMo 3.1 سازگار است).
**استقرار:** سرویس روی taha@10.54.146.1 بالا می‌آید (پورت 8765) و `.env` بک‌اند `STT_API_BASE_URL=http://10.54.146.1:8765` می‌گیرد.

### 8. تست‌ها — `tests/features/chat/test_voice_messages.py`
الگوی `_ScriptedLLMProvider` (بدون LLM واقعی) + monkeypatch روی STT provider: آپلود موفق شخصی (پیام + turn با reply)، گروهی بدون/با @bot، دسترسی غیرعضو (403)، duration oversize (400)، STT ناموفق → failed + retry موفق، endpoint صوت برای غیرمجاز. به‌روزرسانی `.agents/` طبق AGENTS.md (api-endpoints، 03-access-control، 04-data-model، modules، configuration، flows/chat-group-ws).

## Frontend — `src/features/chat/`

### 9. types.ts + api/chatApi.ts
`ChatMessage` += `audio_path?, audio_duration_seconds?, audio_peaks?, transcription_status?`; `GroupEvent` += `message_updated`; `chatApi.uploadVoice(id, wav: Blob, duration, peaks)` (FormData، همان `apiRequest`)، `chatApi.fetchMessageAudio(id, messageId)` (authorizedFetch → Blob)، `chatApi.retryTranscription(id, messageId)`.

### 10. lib/voiceAudio.ts (جدید)
encodeWav16kMono(AudioBuffer) → Blob؛ computePeaks(buffer, 48) → number[]؛ formatDuration(sec) با `toFaDigits` (m:ss، سبک SqlResultCard).

### 11. hooks/useVoiceRecorder.ts (جدید)
ماشین حالت idle → recording → (locked) → processing: getUserMedia + MediaRecorder + AnalyserNode؛ نمونه‌گیری سطح ~60ms برای موج‌ویو زنده؛ pointer events با setPointerCapture، آستانه‌های کشیدن (بالا=قفل، سمت آیکون لغو=لغو)، تایمر؛ stop → blob → decodeAudioData → wav+peaks+duration؛ مدیریت خطای مجوز میک (پیام فارسی، role="alert")؛ `prefersReducedMotion` مثل useSendFlight؛ بستن stream در unmount. جلوگیری از contextmenu لانگ‌پرس موبایل (touch-action: none).

### 12. components/VoiceRecorderBar.tsx (جدید) — پنل ضبط جایگزین کامپوزر
پنل با شکل کامپوزر (`ocean-composer` radius/border tokens): تایمر (tabular-nums, `--text-muted` مثل agent-trace__elapsed)، **موج‌ویو زنده canvas** (میله‌های هم‌ارتفاع از analyser با decay نرم، رنگ `--accent`، fill از راست چون RTL)، hint «برای ارسال رها کنید»، آیکون قفل که با نزدیک‌شدن کشیدن به بالا scale/fade می‌شود (`--ease-spring`)، آیکون لغو (سطل) که با نزدیک‌شدن pointer قرمز (`--danger`) و بزرگ می‌شود؛ حالت قفل: ضبط ادامه دارد، دکمه ارسال (تیک accent) و لغو نمایان؛ جمع‌شدن/بازشدن پنل با keyframe توکن‌دار.

### 13. components/VoiceMessage.tsx (جدید) — محتوای حباب صوتی
ردیف صوت: دکمه پخش/توقف دایره‌ای (accent-soft)، موج‌ویو از `audio_peaks` (میله‌ها؛ بخش پخش‌شده accent، بقیه muted، پیشرفت از راست)، مدت با ارقام فارسی. زیرش متن ترنسکرایب: حالت pending → خطوط `hp-skeleton` + «در حال تبدیل گفتار به متن…» (همان shimmer برق‌زن)، کامل → fade-up متن، failed → «تبدیل متن ناموفق بود» + دکمه تلاش مجدد. پخش با `<audio>` + blob URL (کش per message در useVoiceMessages؛ پیام optimistic از blobURL محلی پخش می‌شود). aria-labelهای فارسی.

### 14. ChatWindow.tsx + MessageBubble.tsx
- دکمه میک بین attach و textarea (38×38، همان کلاس‌های `hp-chat-composer__attach`، SVG میک inline با strokeWidth 1.8)، aria-label «ضبط پیام صوتی»؛ disabled با همان `composerBusy`؛ حین ضبط textarea/send غیرفعال. pointerdown میک → RecorderBar جایگزین ردیف کامپوزر (انیمیشن تعویض).
- `MessageBubble`: شاخه voice در حباب کاربر (همان bg/radius/`data-user-bubble`/senderName) → `<VoiceMessage>`؛ متن ترنسکرایب همان `<p>` قبلی زیرش.
- `onSendVoice` prop → `useChat.sendVoice`.

### 15. hooks/useChat.ts
`sendVoice(wav, duration, peaks)`: optimistic حباب صوتی (blobURL + pending transcript + shimmer) → آپلود → جایگزینی با پیام واقعی (dedupe با `addMessage`)؛ شخصی: اگر `turn_started` → همان جریان attach (`attachToTurn` + `buildStreamHandlers` + pendingMessage) کهsendMessage دارد؛ گروهی: echo از WS و پاسخ AI با assistant_deltaهای موجود. `getAudioBlob(message)` با کش؛ `retryTranscription`. WS handler برای `message_updated` (replace-by-id).

### 16. CSS — `src/core/styles/hostpay.css` (سبک hp-chat، token-only)
`.hp-chat-composer__mic`، `.chat-recorder*` (پنل، تایمر، hint)، `.chat-voice*` (bubble rows) + keyframes: `chat-recorder-in/out`، `chat-voice-pop` (ظهور حباب با `--ease-spring`)، `chat-transcript-in` (fade-up)، پالس رینگ دور میک حین ضبط، decay میله‌های موج‌ویو؛ همه با duration/easing tokens + بلاک `prefers-reduced-motion` برای همه انیمیشن‌های جدید + بخش 520px موبایل. آپدیت `Frontend/.agents/design-system.md` (بخش voice).

## جریان UX نهایی (تطبیق با خواسته)
نگه‌داشتن میک → پنل ضبط با انیمیشن جای کامپوزر می‌نشیند، موج‌ویو زنده + تایمر → کشیدن بالا = قفل (ضبط دست‌آزاد با دکمه تیک/لغو)، کشیدن روی لغو = دور انداختن با انیمیشن → رها کردن = حباب صوتی با pop-in همین لحظه در چت (پخش فوری از blob محلی) زیرش shimmer برق‌زن «در حال تبدیل گفتار به متن…» → پس از ~2s متن با fade-up زیر موج‌ویو می‌نشیند → در چت شخصی بلافاصله agent trace و پاسخ استریمی مدل؛ در گروه فقط اگر متن با @bot شروع شده باشد.

## Verification
1. **Migration:** `docker compose up -d postgres redis && alembic upgrade head && pytest tests/test_migrations.py`
2. **تست‌های بک‌اند:** `pytest tests/features/chat/ -q` (شامل negative-access) و `pytest -q` کامل
3. **سرویس STT:** deploy روی LAN box، `curl -X POST --data-binary @eval/sample_16k.wav http://10.54.146.1:8765/transcribe` → متن فاکتور قبلی
4. **E2E دستی:** `uvicorn app.main:app` + فرانت `npm run dev` → ضبط از مرورگر (کروم و سافاری در صورت امکان) → بررسی: انیمیشن ضبط/قفل/لغو، shimmer، ظهور متن، پاسخ استریمی مدل شخصی، @bot در گروه، رفرش صفحه (پیام صوتی + متن از history)، پخش پیام طرف مقابل (audio endpoint)
5. **فرانت:** `npm run lint && npm run build`؛ تست‌های contract (`tests/chat-contract.test.cjs`) در صورت نیاز آپدیت
6. رعایت reduced-motion: چک با media emulation مرورگر