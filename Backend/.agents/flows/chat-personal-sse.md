# جریان: چت شخصی با AI (turn پس‌زمینه + SSE)

فایل‌ها: `features/chat/router.py` (`POST /chat`, `GET …/stream`, `POST …/stop`), `features/chat/service.py` (`begin_personal_turn`, `_run_personal_turn`, `stop_personal_turn`, `attach_personal_turn`), `features/chat/turns.py` (`ActiveTurn`، fan-out، checkpoint، sweep یتیم‌ها), `features/agent/engine.py`.

## اصل طراحی (از migration `0054`)
**turn مستقل از اتصال HTTP است.** قبلاً generator پاسخ SSE همه‌چیز را داشت: اگر مرورگر قطع می‌شد (رفتن به صفحهٔ دیگر، reload، بستن تب) Starlette آن را لغو می‌کرد و پیام assistant هیچ‌وقت ذخیره نمی‌شد (و task موتور یتیم می‌ماند). حالا:
- `POST /chat` فقط turn را **شروع** می‌کند و پاسخ SSE آن را **دنبال** می‌کند؛ قطع اتصال turn را نمی‌کُشد.
- پیام assistant از همان ابتدا در DB هست (`status=generating`) و حین کار چک‌پوینت می‌شود؛ پس هر کلاینتی (حتی بعد از reload یا از تب دیگر) پاسخ نیمه‌کاره را با REST می‌بیند و می‌تواند دوباره به turn وصل شود.

## شروع turn (`begin_personal_turn`، قبل از برگشتن پاسخ HTTP)
1. **گفتگو**: `get_or_create_personal_conversation` (اگر `conversation_id` معتبر و `personal` و مال همین کاربر نبود **بی‌صدا گفتگوی جدید ساخته می‌شود**؛ ← known-issues). عنوان = ۸۰ نویسه‌ی اول پیام (بدون `@bot`).
2. `fail_stale_turns` برای همین گفتگو؛ سپس اگر turn فعال در این process هست **یا** ردیف `generating` با heartbeat تازه در DB هست → **409** (`ConflictError`). یعنی در هر گفتگو حداکثر یک turn هم‌زمان.
3. پیوست‌ها (`_pending_attachments`: `attachment_ids` باید فایل ارسال‌نشده‌ی خود کاربر در همین گفتگو باشند)، عنوان خودکار (`_auto_title_on_first_message`؛ پیام بدون متن → نام اولین فایل)، ذخیره و commit پیام کاربر همراه `Document.message_id` (`_save_user_message`)، **سپس در commit جدا** ردیف assistant با `content=""`, `status=generating`, `steps=[]`, `updated_at=now`. (دو commit عمدی: وگرنه هر دو یک `now()` می‌گیرند و ترتیب `(created_at,id)` ممکن است پاسخ را قبل از پرسش بگذارد.)
4. `ActiveTurn` در registry درون‌حافظه ثبت و event `start` (`{conversation_id,title,message_id}`) منتشر می‌شود؛ task با `turns.spawn` ساخته می‌شود (ارجاع قوی در `_tasks`؛ event loop فقط ارجاع ضعیف نگه می‌دارد).

## اجرای turn (`_run_personal_turn`، task مستقل با session خودش)
- موتور با `on_agent_event` اجرا می‌شود: هر event هم در حالت تجمیعی `ActiveTurn` ثبت می‌شود (`record`: متن جزئی، artifactها، `steps` خام) و هم به همه‌ی دنبال‌کننده‌ها منتشر می‌شود (`agent_activity` → event `status`).
- `checkpoint_loop` هر ~۱ ثانیه (اگر چیزی عوض شده) و حداقل هر ۵ ثانیه (heartbeat برای ابزارهای طولانی و ساکت) `content/artifacts/steps/contains_financial/updated_at` ردیف را با یک session جدا می‌نویسد. `UPDATE … WHERE status='generating'` تا هرگز نتیجهٔ نهایی را بازنویسی نکند.
- پایان:
  | وضعیت | وقتی | محتوا |
  |---|---|---|
  | `completed` | موتور برگشت | `result.content` |
  | `failed` | استثنا (معمولاً قطع gateway) | متن جزئی + `_failed_turn_result` (و یک `delta` اضافی با متن خطا) |
  | `stopped` | کاربر Stop زد | متن جزئی + «⏹ پاسخ به درخواست شما متوقف شد.» |
  | `failed` (interrupted) | shutdown سرور | متن جزئی + `INTERRUPTED_NOTE` |
- ذخیره‌ی نهایی با session تازه: `content, sources, artifacts, contains_financial, unverified_numbers, steps (همه بسته), status, updated_at`. بعد event `done` (`{sources, artifacts, message_id, unverified_numbers, status}`)، `turn.finish()` و حذف از registry (در `finally`).
- `usage_scope` (سهمیه‌ی توکن) داخل خود موتور است؛ تغییری نکرده و turn رهاشده هم به نام همان کاربر حساب می‌شود.

## دنبال‌کردن
| endpoint | رفتار |
|---|---|
| `POST /chat` `{conversation_id?, message}` | turn را شروع می‌کند؛ SSE از event اول (`turns.follow`). 429 سهمیه، 409 اگر هنوز پاسخ می‌دهد |
| `GET /chat/conversations/{id}/stream?message_id=` | **اتصال دوباره**: اول `snapshot` (متن/steps/artifacts تا حالا)، بعد ادامه‌ی زنده تا `done`. فقط مالک گفتگوی شخصی (403 برای بقیه، حتی ادمین). اگر turn در این process نیست: از ردیف DB می‌خواند و هر ثانیه `snapshot` تغییریافته می‌فرستد تا `done` (برای instance دیگر)؛ ردیف نهایی → `snapshot`+`done`؛ چیزی نبود → `idle` |
| `POST /chat/conversations/{id}/stop` | `{stopped: bool}`؛ فقط مالک. turn را لغو می‌کند **فقط وقتی موتور در حال اجراست** (`engine_running`)؛ هرگز در میانه‌ی ذخیره‌ی نهایی. متن جزئی حفظ می‌شود. `false` = در این process چیزی نبود/تمام‌شدنی بود |
| `GET /chat/conversations` | هر گفتگو `has_active_turn` (ردیف `generating` با heartbeat تازه) |
| `GET /chat/conversations/{id}` | پیام‌ها با `status` و `steps`؛ قبل از خواندن `fail_stale_turns` |

## قرارداد رویدادها
فرمت فریم همان قبل است: `event: <name>\ndata: <json>\n\n` (هر فریم با `event:` شروع می‌شود).
| event | data |
|---|---|
| `start` | `{"conversation_id", "title", "message_id"}` (`message_id` = ردیف assistant) |
| `snapshot` | `{"message_id","content","artifacts","steps","status"}` — فقط در اتصال دوباره |
| `status` | `{"status": "preparing|generating|searching|reading_documents|querying_database", "tool"?, "args"?}` |
| `delta` | `{"content"}` |
| `artifact` | `{"artifact": {…sql_result…}}` |
| `done` | `{"sources","artifacts","message_id","unverified_numbers","status"}` |
| `idle` | `{}` — چیزی در حال اجرا نیست |
`: ping` هر ۱۰ ثانیه (heartbeat برای proxyها؛ کلاینت نادیده می‌گیرد). اتصال دوباره با `snapshot` انجام می‌شود، نه با `Last-Event-ID`.

## `steps` ذخیره‌شده
`[{id, status, tool?, args?, state: running|completed|failed, timestamp(ms)}]` — خام؛ برچسب فارسی و جزئیات را کلاینت از `status/tool/args` می‌سازد (`hydrateAgentSteps`). در `done` همه بسته (`completed`، یا `failed` برای turn شکست‌خورده). پیام‌های قدیمی `steps=NULL` دارند.

## یتیم‌ها (`turns.fail_stale_turns`)
ردیف `generating` که heartbeat آن از ۶۰ ثانیه قدیمی‌تر است (process مرده/restart) → `failed` + `INTERRUPTED_NOTE`. اجرا: **startup** (آستانه‌ی ۲۰ ثانیه)، **خواندن گفتگو/شروع turn/اتصال دوباره** (به‌صورت lazy). ردیفی که turn زنده‌اش در همین process است هرگز یتیم حساب نمی‌شود. shutdown تمیز (`lifespan`) turnها را لغو می‌کند تا هر کدام خودش را `failed` ثبت کند.

## تاریخچه‌ی مدل
`engine._load_history` ردیف‌های `generating` را **کنار می‌گذارد** (وگرنه پاسخ ناتمام همین turn به‌عنوان آخرین پیام assistant به مدل برمی‌گشت).

## دسترسی مالی
`messages_for_reader` روی ردیف `generating` هم اعمال می‌شود. چک‌پوینت `contains_financial` را از artifactهای جمع‌شده می‌گذارد؛ چون artifact مالی قبل از متن خلاصه می‌آید، متن جزئیِ حاوی عدد مالی برای خوانندهٔ بدون دسترسی مالی پنهان می‌ماند. (دیدن stream زنده فقط برای مالک است.)

## محدودیت‌ها
- registry و Stop **درون‌حافظه‌اند**: در استقرار فعلی (یک process uvicorn) کافی است. با چند instance، `stop` فقط روی instance صاحب task اثر دارد و `attach` از مسیر poll ردیف DB می‌رود.
- turn رهاشده تا پایان ادامه می‌یابد و توکن مصرف می‌کند (سقف سهمیه‌ی کاربر همچنان اعمال می‌شود).
- چت گروهی هنوز با WebSocket و بدون replay متن جزئی است (← [chat-group-ws.md](chat-group-ws.md)).

## session
`begin_personal_turn` و `_run_personal_turn` هر کدام session خودشان را با `async_session_factory()` باز می‌کنند (FastAPI < 0.118 وابستگی request را قبل از شروع body می‌بندد و turn از request هم طولانی‌تر است).

## بازیابی/RAG
در این مسیر retrieval اجباری انجام نمی‌شود؛ agent اگر لازم دید `search_knowledge_base` را صدا می‌زند. scope: اسناد خود گفتگو + پروژه‌ی متصل‌شده (اگر `linked_project_id` و کاربر هنوز عضو). اتصال پروژه: `PATCH /chat/conversations/{id}` با `linked_project_id` (الزامی اما nullable؛ `null` = جداکردن).

## مدیریت گفتگو
| endpoint | کار |
|---|---|
| `POST /chat/conversations` | ساخت (`type`, `project_id` برای group, `linked_project_id` برای personal, `title?`) — اعتبارسنجی با `model_validator` |
| `GET /chat/conversations` | گفتگوهای خودم + گروه‌های پروژه‌های عضو (`created_by==me OR project_id IN my_projects`)؛ ادمین چت شخصی دیگران را اینجا نمی‌بیند (فقط با id مستقیم) |
| `GET /chat/conversations/{id}` | جزئیات + همه‌ی پیام‌ها |
| `PATCH /chat/conversations/{id}` | `title` (هر نوع) و `linked_project_id` (فقط personal؛ برای group باید `null` فرستاد وگرنه 400) |
| `GET …/messages?after=<id>` | catch-up |
| `GET/POST …/documents[/batch]` | اسناد گفتگو |
حذف گفتگو/پیام API ندارد.

## تست
`tests/features/chat/test_detached_turns.py` (ذخیره بدون دنبال‌کننده، پاسخ جزئی روی REST + اتصال دوباره، 409، تاریخچه، Stop، شکست موتور، یتیم، دسترسی مالک، attach بدون turn زنده) + تست‌های قدیمی SSE در `test_chat.py`. موتور با `_FakeEngine` جایگزین می‌شود؛ `httpx.ASGITransport` استریم را بافر می‌کند، پس قطع اتصال واقعی را با فراخوانی مستقیم سرویس (بدون follow) شبیه‌سازی می‌کنیم.
