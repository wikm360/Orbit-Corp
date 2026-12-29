# جریان: یک turn از agent (موتور و tool-calling)

فایل‌ها: `features/agent/{engine,schemas,scope}.py`, `features/agent/tools/*`, `providers/llm_provider.py`.
فراخواننده‌ها: `chat/service.py` (چت شخصی: task مستقل `_run_personal_turn` که با Stop کاربر **لغو می‌شود** — موتور باید `asyncio.CancelledError` را عبور بدهد؛ و چت گروهی). ابزارها: [../reference/agent-tools.md](../reference/agent-tools.md).

## ورودی/خروجی
`AgentEngine.run_agent_loop(db, conversation, context, callback) -> AgentTurnResult{content, citations, artifacts}`
- پیش‌شرط: پیام کاربر **قبلاً** در جدول `messages` ذخیره شده؛ engine آن را به‌عنوان آخرین ردیف تاریخچه می‌خواند.
- `callback(event, data)` مستقل از transport است:
  | event | داده | مصرف |
  |---|---|---|
  | `agent_activity` | `{status, tool?, args?}` | status ∈ `generating`, `searching`, `reading_documents`, `querying_database` |
  | `delta` | `{content}` | توکن متن پاسخ نهایی |
  | `artifact` | `{artifact}` | بلافاصله پس از اجرای ابزار (مثلاً نتیجه‌ی SQL) |

## ساخت prompt (`_build_messages`)
0. **ترتیب برای prefix cache:** بخش‌های ثابت اول، کم‌تغییر بعد، پرتغییر آخر (provider روی prefix یکسان تخفیف می‌دهد؛ اندازه‌گیری: ورودی ≈۱۰ برابر ارزان‌تر). پس ترتیب واقعی: `SYSTEM_PROMPT` ← group ← accounting ← **درخت سطح اول پروژه** ← پیوست‌های گفتگو ← تاریخچه. ابزارها هم قبل از پیام‌ها در prefix هستند: فهرستشان بین گام‌های یک turn عوض نمی‌شود (گام آخر ابزارها را حذف نمی‌کند، `tool_choice="none"` می‌دهد).
1. `system` = `SYSTEM_PROMPT` (انگلیسی: دستیار داخلی سازمان؛ از ابزارها استفاده کن؛ فقط دو نوع فایل می‌بینی؛ هرگز ادعای خواندن فایلی که با ابزار باز نکردی نکن) + **روال اسناد و تصاویر**: اسناد و تصاویر آپلودشده قبلاً توسط پایپ‌لاین OCR استخراج متن شده‌اند. برای درخواست کل متن/رونویسی یک فایل یا تصویر، بلافاصله `read_entire_document` (یا `read_document_pages`) با `document_id` از فهرست فایل‌های آپلودشده چت فراخوانی شود (نام فایل در RAG سرچ نشود و از `view_document_page` برای متن استفاده نشود). برای سؤالات موضوعی و جزئی از `search_knowledge_base` استفاده شود. ابزار دیداری `view_document_page` فقط مخصوص نقشه‌های فنی، کروکی و دیاگرام‌های غیرمتنی است.
1b. اگر گفتگو scope پروژه دارد: بند «Project knowledge base - top level» = پوشه‌های سطح اول با تعداد فایل‌های بازگشتی (و not ready) + فایل‌های سطح اول (حداکثر ۴۰ پوشه/۱۵ فایل، `folder_tools.project_tree_summary`) و قاعده‌ی agentic: اگر پرسش به پوشه/نوع سند/نام فایل اشاره دارد، با `browse_folder` بگرد، با `read_*` باز کن؛ قبل از پیمایش نتیجه نگیر که چیزی نیست؛ فایل غیر ready را «هست ولی هنوز خوانده نشده» گزارش کن.
2. اگر گفتگو سند دارد: فهرست **متادیتا** (نام، `document_id`، status؛ حداکثر ۵۰) با راهنمایی صریح که متن استخراج‌شده از طریق `read_entire_document` در دسترس است.
3. اگر `project_group`: توضیح گروه‌بودن + پیشوند `@bot` + اینکه پیام انسان‌ها با نام فرستنده شروع می‌شود.
4. اگر `RAHKARAN_DB_ENABLED` **و** کاربر `can_use_accounting` دارد **و** چت گروهی نیست: بند طولانی درباره‌ی `ask_accounting_db` (یک‌بار صدا بزن؛ پرسش خودبسنده‌ی فارسی؛ UI خودش SQL/جدول را نشان می‌دهد پس کوتاه جواب بده؛ اعداد را عیناً نقل کن؛ واحد ریال/تومان؛ تعداد ردیف را از «total rows» ابزار بگو؛ نتیجه‌ی صفر ردیف ≠ نبودن داده).
4b. پیام کاربری که فایل همراه داشته، در تاریخچه یک خط «[فایل‌های پیوست این پیام: نام (document_id)…]» می‌گیرد (`_attachments_line`؛ حداکثر ۵۰؛ بدون status تا prefix cache ثابت بماند). فهرست کلی فایل‌های گفتگو (بند ۲) همچنان می‌آید.
5. تاریخچه: **۳۰ پیام آخر** (`_load_history`؛ پیام‌های `status="generating"` حذف می‌شوند)؛ نقش `assistant` برای پاسخ‌های AI، `user` برای بقیه. در گروه، پیام کاربر با `"<نام یا ایمیل>: "` شروع می‌شود (نام‌ها با یک query).
⚠️ فقط `content` پیام‌ها بازپخش می‌شود؛ `sources`/`artifacts` و نتایج ابزارهای turnهای قبلی نه. پس مدل در turn بعد جدول SQL قبلی را «نمی‌بیند» جز آنچه در متن پاسخ قبلی‌اش آمده.

## حلقه (`MAX_STEPS = 10`)
```
for step in 0..9:
    tools = registry.to_openai_tools()
    stream = llm.stream_chat(messages, tools, tool_choice="none" if step == 9 else "auto")   # آخرین گام: همان ابزارها ولی ممنوع → مجبور به پاسخ، بدون خراب‌کردن prefix cache
      - content delta → callback("agent_activity",{generating}) (یک‌بار) + callback("delta")
      - tool_calls    → ذخیره
    اگر tool_calls نبود: full_response = متن گام؛ break
    اگر گام آخر بود (provider به tool_choice="none" توجه نکرده): callها اجرا نمی‌شوند؛ _force_final_answer = یک فراخوانی بدون tools با پیام «همین حالا پاسخ بده»؛ break
    messages += assistant(tool_calls)
    برای هر call:
        کلید (name, آرگومان canonical) تکراری؟ → نتیجه‌ی قبلی بدون اجرای دوباره
        status = reading_documents | querying_database | searching ؛ callback(agent_activity, {status,tool,args})
        result = registry.dispatch(...)   # هرگز استثنا بالا نمی‌دهد
        citations/artifacts جمع؛ callback("artifact") برای هر artifact
        messages += tool(tool_call_id, result.text + _budget_note(step))   # «[Step n/8: k tool step(s) remain ...]»
اگر full_response هنوز خالی بود: _NO_ANSWER_TEXT (متن ثابت فارسی) به‌عنوان delta و پاسخ
return AgentTurnResult(full_response, citations, artifacts)
```
- **منابع (`sources`)**: مدل در آخر پاسخ بلوک `<sources>نام فایل|صفحه; ...</sources>` می‌نویسد (دستور در `SYSTEM_PROMPT`). `SourcesTagFilter` (`agent/citations.py`) آن را از stream حذف می‌کند (تگ حتی اگر بین چند delta بشکند هرگز به کلاینت نمی‌رسد). `select_citations` هر مورد را با citationهایی که ابزارهای همین turn واقعاً برگرداندند تطبیق می‌دهد (نام فایل + صفحه داخل `page..page_end`)؛ موردِ ساختگی حذف می‌شود. اگر چیز قابل‌استفاده‌ای نبود: ۳ صفحه‌ی متمایزِ برتر بر اساس `score`. فقط همین لیست کوتاه در `Message.sources` و `done.sources` می‌رود (قبلاً همه‌ی hitهای همه‌ی ابزارها، گاهی ۴۰ مورد).
- **history و منابع**: `_build_messages` به متن هر پیام assistant خط `[منابع این پاسخ: سند (صفحه N)، ...]` را از `sources` ذخیره‌شده اضافه می‌کند (پیام‌های قدیمیِ پرمنبع → ۳ مورد برتر). نتیجه‌ی خود ابزارها همچنان بازپخش نمی‌شود؛ به‌جای آن خط `[ابزارهای این پاسخ: …]` (بند بعد) می‌آید. `SourceCitation.page_end` = آخر بازه‌ای که `read_document_pages`/`read_entire_document` خوانده.
- **حافظه‌ی ابزارها** (`agent/tool_trace.py`): از `messages.steps` برای هر پاسخ قبلی خط `[ابزارهای این پاسخ: ابزار(آرگومان‌ها) · …]` ساخته می‌شود تا مدل در پیگیری همان query را اصلاح/تکرار کند. فقط ابزارهای داده‌خوان (`_DATA_TOOLS`؛ ابزار داده‌خوان جدید را آنجا اضافه کنید)، حداکثر ۸ فراخوانی آخر، `sql` تا ۶۰۰ و بقیه‌ی آرگومان‌ها تا ۲۰۰ کاراکتر، کل خط حدود ۲۰۰۰. اگر متن پیام پشت placeholder مالی است خط اضافه نمی‌شود. `ToolLineFilter` تقلید این خط توسط مدل را از stream و پاسخ نهایی حذف می‌کند. `steps` موفق/ناموفق بودن فراخوانی را نگه نمی‌دارد، پس query خطادار هم ممکن است در خط باشد.
- **ساخت فایل Excel** (`agent/tools/excel_tools.py`): `create_excel_file` هر شیت را یا از `document_id`+`sql` می‌سازد (سرور خودش داده را از همان sandbox `run_query` کپی می‌کند؛ تا ۲۰٬۰۰۰ ردیف؛ متن‌ها نرمال‌شده‌اند) یا از `columns`+`rows` نوشته‌شده توسط مدل (تا ۵٬۰۰۰ ردیف). فایل در `<upload_dir>/generated/<id>.xlsx` و ردیف `generated_files` با `spec` ذخیره و artifact `generated_file` روی پاسخ می‌آید. history خط `[فایل‌های اکسل این پاسخ: …]` دارد و `read_excel_file` spec را برای ساخت نسخه‌ی تغییریافته برمی‌گرداند. دانلود: اگر گفتگو هنگام ساخت داده‌ی مالی داشته یا پاسخِ حامل فایل مالی باشد، مجوز حسابداری لازم است (`chat/generated_files.needs_accounting`).
- **بودجه‌ی گام**: مدل با دو راه از سقف خبر دارد: جمله‌ی «Step budget» در `SYSTEM_PROMPT` و خط `_budget_note` در انتهای هر نتیجه‌ی ابزار (به tool message اضافه می‌شود، نه prefix، پس prefix cache سالم می‌ماند). گام آخر هیچ‌وقت turn را بدون پاسخ تمام نمی‌کند (retry بدون ابزار، بعد متن ثابت).
- **dedup داخل turn**: اگر مدل همان ابزار با همان آرگومان را دوباره بزند (موازی یا گام بعد) فقط یک‌بار اجرا می‌شود (برای `ask_accounting_db` مهم است: دو LLM call + دو query صرفه‌جویی).
- `_DOCUMENT_READ_TOOLS` = info/read pages/read entire/get_current_chat_attachments/browse_folder → status `reading_documents`.
- متنی که مدل *قبل از* tool call می‌گوید هم stream (delta) می‌شود ولی در `full_response` (و پیام ذخیره‌شده) نمی‌آید؛ فقط متن گام نهایی ذخیره می‌شود. ⚠️ ممکن است کلاینت متنی را در حین stream ببیند که بعد از بارگذاری مجدد گفتگو نیست.
- اگر LLM وسط turn قطع شود، engine استثنا می‌دهد؛ **فراخواننده** آن را می‌گیرد (`_failed_turn_result`): متن نیمه‌کاره + پیام فارسی «ارتباط با مدل قطع شد» (یا نسخه‌ای که می‌گوید جدول دیتابیس در artifact هست)، با artifactsی که تا آن لحظه ساخته شده.

## `ToolRegistry` (`tools/registry.py`)
- `build_default_registry()`: ۹ ابزار ثابت + `AskAccountingDbTool` اگر `rahkaran_db_enabled`. (ثبت در **زمان ساخت engine** — `_agent_engine = AgentEngine()` در سطح ماژول `chat/service.py` — پس تغییر env بدون restart اثر نمی‌کند.)
- `dispatch(name, arguments_json, db, context, conversation)` همه‌ی خطاها را به **متن** تبدیل می‌کند تا turn نمیرد:
  | خطا | متن به مدل |
  |---|---|
  | ابزار ناشناخته | `Unknown tool: '<name>'` |
  | JSON نامعتبر | `Invalid arguments for tool '<name>': not valid JSON` |
  | `ForbiddenError` | `Permission Denied` |
  | `NotFoundError` | `exc.detail` |
  | `BadRequestError` | `Invalid request: <detail>` |
  | `TypeError` (آرگومان ناسازگار) | `Invalid arguments for tool …: <msg>` |
  | سایر | لاگ + `Tool '<name>' failed unexpectedly. Try a different approach.` |

## `ToolExecutionResult`
`text` (برای مدل) · `citations: list[SourceCitation]` (برای `sources` نهایی؛ توسط `search_knowledge_base`، `read_entire_document`، `read_document_pages` و `view_document_page` پر می‌شود) · `artifacts: list[dict]` (برای کلاینت؛ فقط ابزار مالی).
`SourceCitation{document_id, document_filename, chunk_index, snippet(≤300), score, page?}`.

## تست
`tests/features/agent/test_engine.py` با `_ScriptedLLMProvider` (دنباله‌ی ثابت event) و `_AlwaysToolCallLLMProvider` (برای اثبات سقف `MAX_STEPS` گام و `tool_choice="none"` در گام آخر)؛ `tests/features/chat/test_tool_calling.py`.


## تصویر صفحه (`view_document_page`)
ابزار `ToolExecutionResult.images` برمی‌گرداند؛ چون پیام `tool` فقط متن می‌پذیرد، engine بعد از **همه‌ی** پیام‌های tool همان step یک پیام `user` با partهای `text` + `image_url` می‌گذارد (متن: پیام سیستمی، نه از کاربر). تصویر فقط در همان turn در `messages` هست و ذخیره‌ی DB نمی‌شود. سقف `AGENT_MAX_PAGE_VIEWS_PER_TURN`. تماس تکراری با همان آرگومان دوباره تصویر نمی‌فرستد (dedup). prompt سیستم می‌گوید برای ابعاد/برچسب نقشه از روی اعداد پراکنده یا صفحه‌ی دیگر حدس نزن و ابزار را بزن.
