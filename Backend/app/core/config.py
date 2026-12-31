import json
from functools import lru_cache
from typing import Annotated, Any, Literal, Union

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Central application configuration, populated from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    app_name: str = "Organization RAG Assistant"
    environment: str = "development"
    debug: bool = True
    api_prefix: str = "/api/v1"
    technical_office_enabled: bool = False
    # Commerce module (app/features/commerce): purchases, sales and warehouse stock. Off = no router registered.
    commerce_enabled: bool = False

    # Daily payments module (app/features/daily_payments): payment sheet → Rahkaran voucher draft.
    # Off = no router at all is registered (same switch pattern as technical_office/volume_report).
    daily_payments_enabled: bool = False
    # Row cap of one uploaded sheet.
    dp_max_rows: int = 1000
    # Wall-clock cap per Rahkaran query of this module (executor's own socket timeout stays 60s).
    dp_query_timeout_seconds: int = 30
    # Moein for unmatched persons / persons with no credit-code balance (R6/R7).
    dp_default_unmatched_moein: str = "111904"
    # Moein for petty-cash custodian accounts (تنخواه‌گردان): a matched person that appears in
    # ai.petty_cash_balances is a tanhoh holder — their payment books on this moein, never 211/111904.
    dp_tanhoh_moein: str = "111003"
    # Credit codes probed first; the one with a balance becomes the moein (R7).
    dp_moein_credit_codes: Annotated[list[str], NoDecode] = ["211238", "211001", "211002"]
    # LLM assists (person suggestions, sheba extraction) — names/strings only, never codes or amounts.
    dp_llm_assist_enabled: bool = True
    # The name/sheba assists are tiny classification answers: thinking is pure latency (measured ~9s per call
    # with a reasoning model), so this module disables it regardless of the global LLM_DISABLE_THINKING.
    dp_llm_disable_thinking: bool = True
    # Concurrent LLM assists inside one job (preview suggestions / sheba fallbacks run in parallel).
    dp_llm_concurrency: int = 3
    # Wall-clock cap per LLM assist call: the provider can stall for a minute+ under load; a timed-out
    # assist is just "no suggestion / no sheba" — the row stays for the user, never a run failure.
    dp_llm_timeout_seconds: int = 25
    # Daily expenses module (app/features/daily_expenses): spoken/typed expense invoices → ONE Rahkaran voucher
    # (debit expense lines + credit person lines). Off = no router is registered (same switch pattern as daily_payments).
    daily_expenses_enabled: bool = False
    # Cap of invoices one submission may produce, and of the transcript length sent to the model.
    de_max_entries: int = 300
    de_max_transcript_chars: int = 40_000
    # Credit moein used when the person has no prepayment (111904 = dp_default_unmatched_moein) AND no 211 history —
    # measured on real vouchers: 211238 for ~97% of persons with no balance and no history.
    de_default_credit_moein: str = "211238"
    # The transcript-cleaning model call returns a long JSON: allow far more time than the tiny dp assists.
    de_llm_timeout_seconds: int = 120
    de_llm_disable_thinking: bool = True
    # `reasoning_effort` sent with the cleaning call. Measured on the production gateway: `enable_thinking=false` is ignored
    # there (≈95 s of hidden reasoning before the first answer token); `none` turns it off (first token in ~4 s).
    # Empty = don't send it. A gateway that rejects the parameter is retried once without it automatically.
    de_llm_reasoning_effort: str = "none"
    # Verification agent for names the deterministic rungs could not settle (read-only Rahkaran search tools, proposals only).
    de_agent_enabled: bool = True
    de_agent_max_rounds: int = 4  # tool rounds per unresolved name (plus one forced «final»)
    de_agent_max_items: int = 12  # unresolved names examined per document
    de_agent_concurrency: int = 3
    # Optional explicit Chromium/Chrome binary for the income-letter PDF renderer;
    # empty = auto-detect (system google-chrome/chromium, else Playwright's bundled Chromium).
    technical_office_chromium_path: str = ""

    # Structured HTTP traffic logs written to the backend CLI. JSON bodies are
    # included up to the limit; credentials and token-like fields are redacted.
    request_logging_enabled: bool = True
    request_log_body_limit_bytes: int = 65_536

    # CORS
    # `NoDecode` stops pydantic-settings from JSON-decoding this env var
    # itself before our validator runs — without it, any value that isn't
    # valid JSON (e.g. a plain "http://localhost:3000" or a comma-separated
    # list) crashes at startup instead of reaching `_parse_str_list` below.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://185.58.243.123:3000",
        "http://185.58.243.123",
        "http://45.95.65.134:3000",
        "http://45.95.65.134",
    ]

    @field_validator("cors_origins", "llm_strip_content_tags", "dp_moein_credit_codes", mode="before")
    @classmethod
    def _parse_str_list(cls, v: Union[str, list[str]]) -> list[str]:
        if isinstance(v, str):
            v = v.strip()
            if not v:
                return []
            if v.startswith("[") and v.endswith("]"):
                try:
                    return json.loads(v)
                except Exception:
                    pass
            return [i.strip() for i in v.split(",") if i.strip()]
        return v

    @field_validator("debug", mode="before")
    @classmethod
    def _parse_debug(cls, v: Any) -> bool:
        if isinstance(v, str):
            low = v.strip().lower()
            if low in ("true", "1", "yes", "on", "debug"):
                return True
            if low in ("false", "0", "no", "off", "release", "prod", "production"):
                return False
        return bool(v)

    @field_validator("llm_reasoning_effort", mode="before")
    @classmethod
    def _parse_llm_reasoning_effort(cls, value: Any) -> str:
        effort = str(value or "").strip().lower()
        allowed = {"", "none", "minimal", "low", "medium", "high", "xhigh", "max"}
        if effort not in allowed:
            raise ValueError(f"llm_reasoning_effort must be one of {sorted(allowed - {''})} or empty")
        return effort

    # Database
    database_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/org_rag"
    )

    # Redis / RQ
    redis_url: str = "redis://localhost:6379/0"
    ingestion_queue_name: str = "ingestion"

    # Auth
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    # Short-lived: a leaked access token stops working on its own soon.
    access_token_expire_minutes: int = 30
    # Long-lived: refreshed silently by the client, rotated on every use.
    refresh_token_expire_days: int = 30
    # Public sign-ups: when false, only the first user (super admin) can self-register;
    # further users must be added by an admin.
    allow_public_registration: bool = True

    # File storage
    upload_dir: str = "./data/uploads"
    # Persistent host-mounted location for PostgreSQL exports. Backup dumps
    # contain the full database and must not live only in the container tmpfs.
    database_backup_dir: str = "./data/database-backups"
    # Per file. Big scans/drawings from real projects reach ~130MB; the proxy limit (infra/caddy/app.caddy) must stay above this.
    max_upload_size_mb: int = 200
    # Cap on files per batch-upload request (clients send bigger sets in several requests).
    max_batch_upload_files: int = 20
    # Archive (.zip/.rar/.7z) uploads are unpacked by the worker into the folder they were uploaded to. The caps below
    # bound what one archive may expand to (zip bombs) and how long extraction may run.
    max_archive_size_mb: int = 500
    archive_max_files: int = 5000
    archive_max_total_size_mb: int = 4096
    # Archives found inside an archive are unpacked into a sub-folder up to this depth (the uploaded archive is depth 0).
    archive_max_depth: int = 2
    archive_job_timeout_seconds: int = 3600

    # Speech-to-text provider for chat voice messages: the standalone FastConformer service (services/stt/).
    # Empty = voice messages are disabled (POST .../voice answers 503).
    stt_api_base_url: str = ""
    stt_api_key: str = ""
    stt_timeout_seconds: int = 120
    # Voice message caps: the browser client records and converts to 16 kHz mono WAV before upload.
    voice_max_duration_seconds: int = 300
    voice_max_size_mb: int = 25

    # Embedding provider (BGE-M3 via OpenAI-compatible /v1/embeddings endpoint)
    embedding_api_base_url: str = "https://api.example.com/v1"
    embedding_api_key: str = ""
    embedding_model: str = "bge-m3"
    embedding_dimensions: int = 1536
    # Send `dimensions` with every /embeddings request (needed to use text-embedding-3-large at 1536 dims).
    embedding_send_dimensions: bool = False
    # Embedding batches in flight at once per document (total load = WORKER_REPLICAS x this); lower it on 429s.
    embedding_concurrency: int = 4

    # LLM provider (OpenAI-compatible chat completions endpoint)
    llm_api_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o"
    # Non-empty values force this effort for all chat requests; empty lets chat clients choose per turn.
    llm_reasoning_effort: str = ""
    # Set true for reasoning models (e.g. Qwen3.x) that otherwise leak
    # <thought>/<details> chain-of-thought into the streamed content itself.
    # Leave false for real OpenAI models, which don't recognize this param.
    llm_disable_thinking: bool = False
    # Belt-and-suspenders for the same issue: `enable_thinking` isn't always
    # honored, so these tag names (without angle brackets) are stripped out
    # of the streamed content client-side, block and all. Empty by default.
    llm_strip_content_tags: Annotated[list[str], NoDecode] = []
    # Dedicated vision-capable model for OCR and image analysis (falls back to llm_model if None)
    llm_vision_model: str | None = None
    # Dedicated model for writing SQL for the accounting-database connector (falls back to llm_model if None)
    llm_sql_model: str | None = None

    # Agent tool `view_document_page`: the chat model itself looks at the image of one PDF page (attached to its next message).
    # Each image costs ~5k input tokens on gpt-5.6-luna and stays in the context for the rest of the turn.
    agent_page_vision_enabled: bool = True
    agent_max_page_views_per_turn: int = 3

    # Ingestion OCR
    ocr_enabled: bool = True
    ocr_max_images_per_doc: int = 50
    # Image clean-up before the vision call (see ingestion/image_preprocess.py, image_orientation.py).
    # Blank images are not sent at all.
    # The vision model sometimes answers a page with `finish_reason=content_filter` and no text, at random (seen on an office
    # letter with stamps: 1 to 5 of 8 identical requests). Retries after such a refusal, each with a slightly different image/prompt.
    ocr_content_filter_retries: int = 2
    ocr_skip_blank_images: bool = True
    # Rotate sideways/upside-down scans upright before OCR. Measured: Persian pages rotated 90/180/270 lose 20-80% of
    # their key values with the vision model. OCR_ORIENT_METHOD: `osd` = Tesseract OSD only (local, no API call);
    # `model` = one cheap probe per page-sized image (+3 confirmations when it says "rotated"); `hybrid` = OSD first, the
    # model confirms a proposed rotation and decides when OSD is unsure. OSD needs the `tesseract-ocr` + `tesseract-ocr-osd`
    # packages; without them hybrid/osd silently use the model.
    ocr_auto_orient: bool = True
    ocr_orient_method: Literal["model", "osd", "hybrid"] = "hybrid"
    ocr_orient_osd_min_confidence: float = 2.0  # OSD answers below this are treated as "unsure" (correct answers were >=2.2)
    # hybrid only: an OSD "upright" answer below this confidence is double-checked with the model. A sideways drawing
    # (numbers and lines, few letters) was called upright at 2.6; across 64 test cases, upright pages scored 2.5-18.6 and the
    # two wrong "upright" answers 3.0 and 5.3. 6 sends about a third of upright pages to the model.
    ocr_orient_osd_upright_confidence: float = 6.0
    ocr_osd_concurrency: int = 4  # Tesseract processes running at once per worker process (each is single-threaded)
    ocr_orient_min_dimension: int = 600  # smaller images (logos, stamps, icons) are never checked
    ocr_mark_drawing_pages: bool = True  # flag pages whose text is loose numbers (drawings) so the agent looks at the image
    ocr_deskew: bool = False
    ocr_crop_margins: bool = False
    ocr_min_image_dimension: int = 60
    # LibreOffice conversion of .xls/.doc/.ppt/... to their OOXML twin (one headless soffice per file).
    office_convert_timeout_seconds: int = 180
    # PDF pages whose text layer is unusable (visual-order Persian presentation forms, or symbol garbage) are rendered and
    # OCR'd instead of trusting the layer; capped per document because it is one vision call per page.
    ocr_replace_bad_text_layer: bool = True
    ocr_max_replaced_pages: int = 1000
    # Pages OCR'd at the same time inside one document (each call takes 10-30 s). Measured: 12 concurrent pages were 3.2x
    # faster than 4 with no failures. The real load is WORKER_REPLICAS x this value, so lower it if the provider rate-limits (429).
    ocr_concurrency: int = 12
    # Processes used to parse the pages of one PDF (decoding scanned images is CPU-bound). 1 = single process.
    pdf_parse_workers: int = 4
    # DPI used by pdftoppm when rendering PDF pages for OCR (300 DPI ensures crisp small numbers in tables).
    pdf_render_dpi: int = 300
    # Max dimension (width or height) to resize images before sending to Vision OCR (3500 preserves fine tabular details).
    ocr_max_image_dimension: int = 3500
    # JPEG quality for Vision OCR image optimization (95 prevents DCT quantization artifacts around small numbers).
    ocr_jpeg_quality: int = 95
    # Two-stage table detection with Mistral OCR before Gemini vision extraction
    ocr_two_stage_enabled: bool = True
    mistral_api_key: str = ""
    mistral_key: str = ""
    mistral_ocr_model: str = "mistral-ocr-latest"
    mistral_ocr_timeout_seconds: float = 25.0
    # Output budget of one vision-OCR call. A dense table page needs ~2.5-3k tokens, so the old 2048 truncated it.
    # Keep it generous but use a non-reasoning model: reasoning models spend this budget on thinking and return no text.
    ocr_max_tokens: int = 6000
    # RQ job timeout for one document (OCR of a long scanned PDF is slow).
    ingestion_job_timeout_seconds: int = 3600

    # Volume report module (app/features/volume_report). Off = no router, no agent tool, no worker job is reachable.
    volume_report_enabled: bool = False
    vr_queue_name: str = "volume_report"
    vr_job_timeout_seconds: int = 1800
    # "strict" refuses to publish while anything is unconfirmed/unresolved; "warn" publishes and records the causes.
    vr_publish_gate: str = "strict"
    # Tool-calling model of the volume-report agent (falls back to llm_model). Avoid heavy reasoning models here.
    llm_vr_model: str | None = None
    vr_agent_max_steps: int = 40
    vr_max_questions_per_pass: int = 15
    vr_agent_batch_size: int = 40
    # Agent proposals with confidence >= this are also written to the decision memory. 1.0 = never (recommended).
    vr_llm_auto_accept_confidence: float = 1.0
    # PDF income pages: read rows from the page's table cells (PyMuPDF) and keep them when nothing is lost against the pypdf
    # reading. Off = pypdf only.
    vr_pdf_table_reader: bool = True
    # Analytics pass (فاز ۱): weekly expense sheets + income-sheet unit prices + the read-only analytics endpoints.
    # Off = exactly the pre-analytics behaviour: no extra parsing, no extra tables touched, endpoints 404.
    vr_analytics_enabled: bool = False

    # Data analysis lab (آزمایشگاه آنالیز داده): reads whole report files into `lab_*` tables, in its own queue/worker.
    # Off = no routes, and volume-report uploads queue nothing for it.
    data_lab_enabled: bool = False
    data_lab_queue_name: str = "data_lab"
    data_lab_job_timeout_seconds: int = 900

    # Rahkaran accounting-database connector (read-only SQL Server, schema `ai`).
    # Off by default: when enabled the agent gets the `ask_accounting_db` tool.
    rahkaran_db_enabled: bool = False
    rahkaran_db_host: str = "mssql"
    rahkaran_db_port: int = 1433
    rahkaran_db_name: str = "MehvarGostar"
    rahkaran_db_user: str = "rahkaran_ai_reader"
    rahkaran_db_password: str = ""
    rahkaran_db_query_timeout_seconds: int = 60
    # Hard cap of rows read from SQL Server per query (SET ROWCOUNT), and how many rows are shown to the model.
    rahkaran_db_max_rows: int = 500
    rahkaran_db_rows_to_model: int = 60
    # SQL generation: attempts (initial + repairs after a validation/execution error) and hints retrieved per question.
    rahkaran_sql_max_attempts: int = 3
    rahkaran_hints_top_k: int = 8
    # Rows of a result stored on the chat message for display (the model sees rahkaran_db_rows_to_model); downloads re-run the SQL up to the export cap.
    rahkaran_artifact_max_rows: int = 100
    rahkaran_export_max_rows: int = 5000
    # Fetched result rows kept server-side (db_query_results) for model inspection and client paging; pruned on insert.
    rahkaran_result_ttl_hours: int = 24

    # Periodic copy of Rahkaran FULL/DIFF backups from the internal SMB share.
    rahkaran_smb_sync_enabled: bool = False
    rahkaran_smb_server: str = "200.20.20.156"
    rahkaran_smb_share: str = "win-o7ir3mtsni3$mssqlserver2022"
    rahkaran_smb_root: str = "MehvarGostar"
    rahkaran_smb_full_dir: str = "FULL"
    rahkaran_smb_diff_dir: str = "DIFF"
    rahkaran_smb_username: str = ""
    rahkaran_smb_password: str = ""
    rahkaran_smb_username_file: str = ""
    rahkaran_smb_password_file: str = ""
    rahkaran_smb_timeout_seconds: int = 60
    rahkaran_full_check_interval_seconds: int = 86400
    rahkaran_diff_check_interval_seconds: int = 3600
    rahkaran_backup_local_dir: str = "/backups"
    rahkaran_backup_sql_dir: str = "/backups"

    # Spreadsheet query tool (SQLite over a sheet): hard cap of rows returned per query and a per-query time limit.
    spreadsheet_query_max_rows: int = 200
    spreadsheet_query_timeout_seconds: float = 5.0

    # Chunking
    chunk_size_tokens: int = 500
    chunk_overlap_tokens: int = 50

    # Retrieval
    retrieval_top_k: int = 5
    retrieval_score_threshold: float = 0.3
    # search_knowledge_base widens the top chunks to their full pages ("small-to-big"); this caps the page text returned per
    # search. Hits beyond the budget fall back to their chunk text. 0 disables the widening.
    search_page_expansion_max_tokens: int = 6000
    # read_document_pages returns at most this many tokens of page text per call; a longer range is cut at a page boundary
    # and the result says which page to continue from. 0 disables the cap.
    read_pages_max_tokens: int = 15000
    # Hybrid document retrieval: vector + Postgres full-text (+ trigram for short queries) fused with Reciprocal Rank Fusion.
    # Off = the previous vector-only behaviour.
    retrieval_hybrid_enabled: bool = True
    # Candidates taken from each ranking before fusion.
    retrieval_candidates: int = 30
    retrieval_rrf_k: int = 60
    # A full-text candidate only counts as a lexical match if it contains at least this many distinct query words
    # (capped by the number of words in the query), so one common word cannot drag in unrelated chunks.
    retrieval_lexical_min_term_hits: int = 2
    retrieval_trigram_enabled: bool = True
    # Trigram only runs for short, keyword-like queries (long questions match nothing by trigram similarity).
    retrieval_trigram_max_terms: int = 3
    retrieval_trigram_threshold: float = 0.65
    # LLM re-ranking of the hybrid candidates (one extra, short LLM call per search). Measured on the evaluation corpus:
    # hit@1 0.65 -> 0.85, hit@5 0.89 -> 0.93-0.95, and questions with no answer return nothing. Off by default.
    retrieval_rerank_enabled: bool = False
    # Falls back to `llm_model` when unset; a small fast model (e.g. gpt-4.1-mini) is as good as a big one for this.
    llm_rerank_model: str | None = None
    retrieval_rerank_candidates: int = 20
    retrieval_rerank_passage_chars: int = 600
    retrieval_rerank_timeout_seconds: int = 30

    # Group chat: prefix that triggers an AI reply in a project group chat
    # (case-insensitive). Personal chats always reply, no trigger needed.
    ai_trigger_token: str = "@bot"

    @property
    def effective_mistral_api_key(self) -> str:
        return self.mistral_api_key or self.mistral_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
