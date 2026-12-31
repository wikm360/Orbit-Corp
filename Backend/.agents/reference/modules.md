# نقشه‌ی ماژول‌ها (فایل‌به‌فایل)

برای هر فایل: چه می‌کند، توابع/کلاس‌های کلیدی، چه کسی صدایش می‌زند. (اندازه‌ها تقریبی.)

## `app/main.py`، `workers/`
| فایل | کار |
|---|---|
| `app/main.py` | ساخت app، middleware، روترها، `/health` |
| `workers/ingestion_worker.py` | `rq.Worker` روی صف `ingestion`؛ `python -m workers.ingestion_worker` |
| `workers/rahkaran_backup_sync.py` | poll دوره‌ای FULL/DIFF از SMB، کپی فایل کامل، اجرای refresh و ثبت تاریخچه در Postgres |

## `app/core/`
| فایل | کلیدها |
|---|---|
| `config.py` | `Settings`, `get_settings()`، validator `_parse_str_list` برای `CORS_ORIGINS` و `LLM_STRIP_CONTENT_TAGS` (CSV یا JSON؛ با `NoDecode`) |
| `database.py` | `engine`, `async_session_factory` (`expire_on_commit=False`), `Base`, `get_db` |
| `dependencies.py` | `UserContext`, `get_current_user[_context]`, `require_role/admin/super_admin`, `require_team_manager`, `require_project_manager`, `require_project_access` |
| `security.py` | `hash_password/verify_password` (bcrypt), `create_access_token/decode_access_token`, `generate_refresh_token`, `hash_token`, `refresh_token_expiry` |
| `text_normalization.py` | `normalize`, `words`, `STOPWORDS` — نرمال‌سازی فارسی مشترک بین BM25 hint ها و جست‌وجوی واژگانی اسناد (یک تعریف) |
| `exceptions.py` | `NotFoundError, ForbiddenError, UnauthorizedError(+WWW-Authenticate), ConflictError, BadRequestError` |
| `model_registry.py` | import مدل‌ها (از جمله `rahkaran_backup_sync`) برای Alembic و `Base.metadata` |
| `request_logging.py` | `RequestResponseLoggingMiddleware`, `configure_request_logger` |

## `app/providers/`
`llm_provider.py` (`LLMProvider`, `OpenAICompatibleLLMProvider`, `get_llm_provider`, `get_sql_llm_provider`, `_strip_tag_blocks`, تایپ‌ها `ChatMessage/ToolCall/StreamEvent`) · `embedding_provider.py` (`EmbeddingProvider`, `BGEM3EmbeddingProvider`, `get_embedding_provider`).

## `app/features/`
### auth
`models.py` (User, UserRole, RefreshToken) · `schemas.py` · `service.py` (`register_user`, `login_user`, `refresh_tokens`, `logout_user`, `_issue_tokens`) · `router.py`.
### access_control (تیم)
`models.py` (Team, TeamMembership, TeamRole) · `service.py` (`get_user_team_roles`, `get_user_team_ids`, `get_user_led_team_ids`, `is_team_member`, `list_teams`, `get_user_teams`, `create_team`, `list_team_members`, `add_user_to_team`, `remove_user_from_team`) · `router.py` (schemaها داخل router).
### projects
`models.py` (Project, ProjectMembership) · `service.py` (`get_project`, `list_team_projects`, `list_user_projects`, `get_user_project_ids`, `is_project_member`, `create_project`, `list/add/remove_project_member`) · `router.py`.
### admin
`router.py` (همه‌ی روت‌ها پشت `require_admin`) · `service.py` (`list_users`, `set_user_role`, `list_all_documents`).
### documents
| فایل | کار |
|---|---|
| `models.py` | Document, DocumentChunk, DocumentStatus, DocumentFolder, ArchiveImport(+Status), OcrCache |
| `folder_service.py` · `file_ops.py` | فایل‌منیجر: درخت پوشه، نام‌گذاری، لیست/جست‌وجو؛ آپلود پروژه، move/copy/delete/retry/cancel دسته‌ای |
| `archive_service.py` | آپلود و استخراج `.zip/.rar/.7z` در worker (محافظ‌های zip-slip/bomb، فیلتر زباله) |
| `cancellation.py` | لغو هم‌کارانه‌ی ingestion (کلید Redis + `IngestionCancelled`) |
| `schemas.py` | DocumentRead, DocumentUploadResponse, BatchUpload* |
| `router.py` | endpointهای پروژه‌ای (list/upload/batch/retry/delete) |
| `service.py` (531 خط) | آپلود و dedup، enqueue، batch، retry، delete؛ و خواندن ساخت‌یافته برای agent (info/page-range/full) |
| `spreadsheet.py` | مدل جدول شیت: `read_xlsx_tables`/`read_csv_tables`، `load_tables` (با cache کنار فایل `<file>.tables.json`، پاک‌شدن با حذف سند)، `normalize_text` (ي→ی، ك→ک، ارقام فارسی/عربی، نیم‌فاصله)، `record_pages` (متن ingestion)، `describe_tables`، `run_query` (sandbox SQLite فقط‌خواندنی) |
| `chunk_paths.py` | مسیر سند روی chunkها (`path` در metadata + پیشوند `search_text`): `path_for_new_chunks` (PersistStep)، `refresh_chunk_paths` (بعد از move/rename/copy)؛ `backfill_chunk_paths.py` = اسکریپت یک‌باره برای اسناد قدیمی |
| `ingestion/converter.py` | `converted_copy`: تبدیل فرمت‌های قدیمی با `soffice` headless (profile موقت هر فایل، تایم‌اوت، بررسی magic) |
| `ingestion/docx_pagination.py` | صفحه‌بندی Word-style: `Block`، `paragraph_blocks`، `paginate` (word/estimated)، `docx_declared_pages`، `legacy_declared_pages` |
| `ingestion/parser.py` | `parse_document_pages` و parserهای هر فرمت، `SUPPORTED_EXTENSIONS`, `DocumentPage`, `ExtractedImage` |
| `ingestion/ocr.py` | `extract_text_from_image`, `prepare_image_for_ocr`, `optimize_image_for_ocr`, `preprocess_signature`, `SYSTEM_OCR_PROMPT` |
| `ingestion/image_preprocess.py` | توابع Pillow/numpy: `is_blank`، `estimate_skew`/`deskew`، `crop_margins`، `enhance_contrast`، `normalize_background`، `split_vertical` (فقط blank در pipeline فعال است؛ بقیه برای ارزیابی/خاموش) |
| `ingestion/page_kind.py` | `looks_like_drawing`، `mark_drawing_page`، `DRAWING_NOTE` (علامت صفحه‌ی نقشه/نمودار) |
| `ingestion/image_orientation.py` | `choose_rotation` (روش‌های `osd`/`model`/`hybrid`)، `detect_rotation_osd` (Tesseract)، `find_upright_rotation` (probe مدل + تأیید) |
| `ingestion/reconstructor.py` | ذخیره/بارگذاری/پاکسازی `.reconstructed.txt/json` |
| `ingestion/chunker.py` | `chunk_text`, `chunk_document_pages`, `PageChunk` |
| `ingestion/embedder.py` | `embed_chunks` (دسته‌های ۶۴) |
| `ingestion/text_layer.py` | `assess_text_layer` (ok/visual_persian/garbled), `fix_visual_persian` |
| `reembed.py` | CLI re-embed اسناد و حافظه پس از تغییر مدل embedding |
| `ingestion/pipeline.py` | `IngestionStep`ها، `DEFAULT_PIPELINE`, `run_ingestion_pipeline(_sync)`, `_notify_conversation` |
### retrieval
`access_filter.py` (`accessible_documents_filter`, `project_documents_filter`) · `content_search.py` (`parse_query`, `verify_chunk`, `search_content`؛ جست‌وجوی متن داخل فایل‌های پروژه برای File Manager) · `service.py` (`Retriever`, `VectorRetriever`, `HybridRetriever`, `RerankingRetriever`, `parse_rerank_indexes`, `RetrievedChunk`, `query_terms`, `reciprocal_rank_fusion`, `get_retriever`).
### memory
`models.py` · `schemas.py` · `service.py` (`remember`, `recall`, `list_project_memories`, `get_memory`, `update_memory`, `delete_memory`) · `router.py`.
### chat
| فایل | کار |
|---|---|
| `models.py` | Conversation, ConversationType, Message, MessageStatus, SenderType |
| `schemas.py` | MessageRead, Conversation*, ChatRequest, GroupMessageCreate (re-export `SourceCitation`) |
| `dependencies.py` | `require_conversation_access` |
| `router.py` | `/chat/*` و WebSocket؛ `_authenticate_websocket` |
| `service.py` | مدیریت گفتگو، turn شخصی پس‌زمینه (`begin_personal_turn`, `_run_personal_turn`, `stop_personal_turn`, `attach_personal_turn`)، گروه (`post_group_message`, `_generate_group_ai_reply`), `_agent_engine` سراسری، عنوان خودکار، `_failed_turn_result` |
| `turns.py` | `ActiveTurn` (registry درون‌حافظه، fan-out زنده، وضعیت تجمیعی)، `follow` (SSE)، `checkpoint_loop`، `fail_stale_turns`، `conversations_with_active_turn`، `shutdown` |
| `ws.py` | `ConnectionManager` (Redis pub/sub) + `publish_event` |
### agent
`engine.py` (`AgentEngine`, `SYSTEM_PROMPT`, `MAX_STEPS`=10) · `tools/folder_tools.py` (`BrowseFolderTool`, `project_tree_summary`) · `schemas.py` (`SourceCitation`, `AgentActivityEvent`, `ToolExecutionResult`, `AgentTurnResult`) · `scope.py` (`resolve_retrieval_scope`) · `citations.py` · `tool_trace.py` (خط «ابزارهای این پاسخ» در history و فیلتر تقلید آن) · `tools/{base,registry,excel_tools,document_tools,project_tools,memory_tools,accounting_tools}.py`.
### budget_dashboard
| فایل | کار |
|---|---|
| `schemas.py` | Dashboard/P&L، ماهیت‌ها، نسخه و خطوط بودجه |
| `parser.py` | خواندن قطعی workbook بودجه، کنترل جمع‌ها و نگاشت ماهیت‌ها |
| `models.py` | `BudgetVersion` و `BudgetLine` در PostgreSQL |
| `service.py` | SQL های ثابت روی `ai.*`، ضریب تحقق درآمد عملیاتی، نسخه‌بندی و تأیید بودجه |
| `router.py` | عملکرد/سال‌های مالی و مسیرهای list/import/approve با permissionهای مالی و مدیریت بودجه |
| `chat_tool.py` | ابزار agent به نام `budget_performance`: همان `build_dashboard` به‌صورت متن برای چت (فقط `can_use_accounting`، نه چت گروهی) |

← جریان کامل و فرمول‌ها: [flows/budget-dashboard.md](../flows/budget-dashboard.md)
### project_dashboard
| فایل | کار |
|---|---|
| `schemas.py` | پاسخ فهرست پروژه‌ها (جمع‌ها، ردیف‌های تطبیق) و جزئیات پروژه |
| `service.py` | SQL های ثابت روی `ai.ledger_lines` با ثابت‌های **import‌شده** از `budget_dashboard.service`؛ تجمیع در پایتون |
| `router.py` | `GET /project-dashboard` و `GET /project-dashboard/{code}` با دسترسی مالی |

← جریان کامل: [flows/project-dashboard.md](../flows/project-dashboard.md)
### db_connector
| فایل | کار |
|---|---|
| `models.py` | SchemaHint, DbQueryLog, QueryStatus |
| `hints.py` | corpus، `ingest_hints`، `retrieve_hints` (hybrid RRF)، cacheها، `load_core_prompt` |
| `lexical.py` | `Bm25Index`, `normalize`, `tokens` |
| `generator.py` | `SqlGenerator`, `LLMSqlGenerator`, `build_messages`, `extract_sql`, `CannotAnswer`, `Attempt` |
| `sql_validator.py` | `validate_sql`, `SqlValidationError`, `strip_comments` |
| `executor.py` | `execute_query`, `QueryResult`, `DbExecutionError`, `data_freshness` |
| `summary.py` | `compute_totals`, `build_totals_sql`, `empty_result_feedback` |
| `formatter.py` | `format_query_result`, `format_cell`, `format_currency_value`, `is_money_column` |
| `artifacts.py` | `build_sql_result_artifact`, `column_kind` |
| `money_columns.py` | `MONEY_COLUMNS` (تولیدی) |
| `service.py` | `run_accounting_query` (هماهنگ‌کننده)، `query_accounting_db`, `record_feedback`, `list_query_logs`, `get_query_stats` |
| `router.py` | `/accounting-db/*` + ساخت xlsx/csv |
| `ingest.py` | CLI ingest hints |
| `schemas.py` | schemaهای router |

## `tools/retrieval_eval/`
ابزار ارزیابی بازیابی روی فایل‌های واقعی (`ingest.py`، `evaluate.py`، `questions.py`، `corpus.py`، `common.py`) — راهنما: [../../tools/retrieval_eval/README.md](../../tools/retrieval_eval/README.md)، نتایج: [../ops/retrieval-evaluation.md](../ops/retrieval-evaluation.md).

## `alembic/`, `infra/`, Docker
`alembic/env.py`, `versions/0001..0007` · `infra/caddy/{Dockerfile,Caddyfile,Caddyfile.http,app.caddy}` · `Dockerfile` · `docker-compose{,.override,.prod}.yml` ← [../ops/infra-and-deploy.md](../ops/infra-and-deploy.md).

## `sql/rahkaran/`
| مسیر | کار |
|---|---|
| `00..80_*.sql` | تعریف view های `ai` |
| `apply.py` | اعمال SQLها + descriptions + ساخت reader |
| `refresh.py` | ریستور + swap |
| `descriptions.py` | توضیح فارسی view/ستون (`COLS_TEXT`, `OVERRIDES`, `VIEWS`) |
| `examples/{questions,run}.py` | نمونه سؤال/SQL و اجرای آن‌ها |
| `hints/{notes,build_hints,eval_retrieval,eval_set}.py` | دانش و ساخت corpus |
| `hints/out/` | خروجی ساخته‌شده؛ داخل git است (commit با `git add -f`، چون `.gitignore` الگوی `out/` دارد) |

## `docs/rahkaran/`
مستندات دامنه (README, GLOSSARY_*, enums, schema/*, QUESTIONS, TAXONOMY_REVIEW, ACCOUNTANT_QUESTIONS) و `tools/` (اسکریپت‌های تولید مستند؛ `db.py`, `peek.py`, `table_usage.py`, `gen_*`) و `data/mehvargostar_code.xlsx` (فایل طبقه‌بندی حسابدار).

## `app/features/volume_report/`
`models,schemas,service,router,pipeline,compute,convert,export,seed,seed_data.py` · `extraction/{units,normalize,workbook,probe,income_parser,runner,expense,line_prices,evm_parser,income_totals,pv_plan,period_range,plan_month,continuation,validator}.py` · `analytics.py`, `metrics.py`, `causes.py`, `weekly_pack.py` + `templates/weekly_report.html` · `tools/vr_eval/audit_corpus.py` · `workers/volume_report_worker.py` · migration `0014_volume_report`…`0046_vr_phase1_completion` ← [../flows/volume-report.md](../flows/volume-report.md).

## `app/features/data_lab/` (فقط با `DATA_LAB_ENABLED=true`)
`models.py` (`lab_*`)، `service.py`، `router.py`، `pipeline.py`، `detect.py` (شرکت/دوره)، `queue.py`، `hooks.py` (اعلان از volume_report)، `stats.py` (آمار خالص برای فازهای بعد) · `extraction/{grid,model,engine,expense,income,evm,reference,classify,coverage}.py` · `workers/data_lab_worker.py` · migration `0066_data_lab` ← [../flows/data-lab.md](../flows/data-lab.md).

## `app/features/commerce/`
خرید (محموله)، فروش با انتخاب محموله، موجودی و کاردکس، خروجی XLSX؛ `models.py`, `schemas.py`, `service.py`, `router.py`, `export.py` · migration `0074_commerce` ← [../flows/commerce.md](../flows/commerce.md). تبدیل تاریخ شمسی مشترک اکنون در `app/core/jalali.py` است.

## `app/features/technical_office/`
زنجیرهٔ قرارداد → صورت‌وضعیت → ثبت درآمد (با import/excel و خروجی CSV/XLSX/PDF برای هر سه)؛ پیوست اختیاری یکتا برای هر درآمد با PUT/GET/DELETE و ذخیره در upload dir؛ `models.py`, `schemas.py`, `service.py` (منطق و commit؛ اسنپ‌شات تجمعی و کسرهای overrideشدنی), `router.py` (باریک), `calculation.py` (محاسبهٔ خالص Decimal/ROUND_HALF_UP), `extraction.py` (پارسر خالص CSV/XLSX ایمپورت), `export.py` (CSV با BOM / XLSX RTL هم‌قالب ایمپورت), `jalali.py` (re-export از `core/jalali.py`), `letter.py` + `letter_template/` (قالب Jinja2 RTL کاربرگ ثبت درآمد با فونت Vazirmatn در `letter_template/fonts/`) · migration `0039_technical_office` + `0040_technical_office_seed` + `0068_to_income_attachments` · endpointهای admin واگذاری دسترسی در `admin/router.py` · فرانت `Frontend/src/features/technical-office/` با سه زیرمنو ← [../flows/technical-office.md](../flows/technical-office.md).

## `app/features/daily_expenses/` (فقط با `DAILY_EXPENSES_ENABLED=true`)
صوت/متن فاکتورهای هزینه → یک سند راهکاران (بدهکار هزینه + بستانکار شخص؛ هیچ چیزی در راهکاران نوشته نمی‌شود). `numbers_fa.py` (parser قطعی کلمات→مبلغ/تاریخ/شماره‌ی سند) · `grounding.py` (فهرست تنخواه‌دار/پروژه برای پرامپت) · `skeleton.py` (جستجوی قطعی نام‌های گفتاری) · `agent.py` (agent محدود راستی‌آزمایی) · `extraction.py` (پرامپت و JSON مدل، chunk، تبدیل با parser) · `catalog.py` (seed معین‌های 1117xx) · `matching.py` (شخص/فروشگاه/پروژه/نوع هزینه؛ بازاستفاده از `daily_payments`) · `reader.py` (کوئری‌های اضافه‌ی راهکاران، از جمله آخرین تاریخ سند) · `decision.py` (خالص؛ قواعد بستانکار) · `descriptions.py` · `export.py` · `service.py` (jobها) · `router.py` · migration `0061`, `0065`. جریان: [../flows/daily-expenses.md](../flows/daily-expenses.md)

## `app/features/daily_payments/` (فقط با `DAILY_PAYMENTS_ENABLED=true`)
آپلود پرداختی‌های روز → تطبیق شخص/پروژه → سند حسابداری راهکاران (فایل ۵۰ ستونی؛ هیچ چیزی در راهکاران نوشته نمی‌شود). `models.py` (۵ جدول `dp_*`، migration `0047_daily_payments`) · `parser.py` (پارسر خالص اکسل، تشخیص ستون برچسب‌محور) · `rahkaran.py` (سه SELECT ثابت روی viewهای `ai` با اتصال مشترک `executor` + نردبان تطبیق نام + regex/LLM شبا) · `decision.py` (موتور معین، تابع خالص با `rules_version`) · `export.py` (قالب سند، formula-injection guard) · `service.py`/`router.py` (الگوی استاندارد feature؛ دسترسی `can_use_accounting` + مالکیت سازنده/ادمین) · `seed_data.py` (seed نگاشت پروژه از codes.txt) ← [../flows/daily-payments.md](../flows/daily-payments.md).

- `core/capabilities.py` — registry قابلیت‌های عمومی (`projects.read_all`)؛ `core/dependencies.build_user_context` تنها سازندهٔ `UserContext` (REST+WebSocket) و `can_read_project`؛ `agent/scope.py`: `resolve_retrieval_scope` (خواندن) و `resolve_member_scope` (فقط عضو، حافظه). جزئیات: [../03-access-control.md](../03-access-control.md).
- `core/policy.py` — تصمیم‌های دسترسی پروژه (participate/read/write/manage)؛ تست ماتریسی: `tests/features/access_control/test_permission_matrix.py`.
