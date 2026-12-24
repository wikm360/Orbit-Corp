"""Transcript → structured invoices.

Division of labour (the whole point of the design):
  * the MODEL cleans the speech-to-text errors and splits the text into invoices; for every number it returns the
    WORDS as spoken (cleaned), plus an optional digits guess that is only a cross-check;
  * `numbers_fa` (deterministic) turns those words into the real amount / jalali date / ناسین document number;
  * the model also proposes an expense moein, but ONLY from the closed catalog it is shown — the service re-validates it.
A model answer can therefore never put an invented number or code on a voucher: disagreements become flags.
"""

import asyncio
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app.core.config import get_settings
from app.core.exceptions import BadRequestError

from . import numbers_fa
from .catalog import MoeinSeed

CHUNK_CHARS = 6000

SYSTEM_PROMPT = """تو دستیار حسابداری هستی. ورودی، متن پیاده‌سازی‌شده‌ی صدای (یا تایپ) یک کاربر است که فاکتورهای هزینه‌ی روزانه‌اش را می‌گوید.
متن ممکن است غلط‌های تشخیص گفتار داشته باشد (کلمه‌های جابه‌جا/نزدیک به هم، نام‌های اشتباه، ارقام به حروف). کار تو:
۱) متن را تمیز و به «فاکتورها» تقسیم کن. هر فاکتور یک مبلغ دارد. اگر گوینده چند فاکتور را با «یک مبلغ کل» گفته، یک ردیف با count=تعداد بساز.
   اگر برای هر فاکتور مبلغ جدا گفته شده («دو فقره … یکی به مبلغ … یکی دیگه به مبلغ …») برای هر مبلغ یک ردیف جدا (count=1) بساز؛ amount_words هر ردیف فقط یک مبلغ است.
۲) هیچ عدد و هیچ نامی را از خودت نساز. نام اشخاص را فقط املایی اصلاح کن. نام تنخواه‌دار دو نفره را با خط تیره بنویس (مثل کریمی-شهابی).
۳) برای مبلغ، تاریخ و شماره‌ها «کلمات گفته‌شده» را عیناً (با اصلاح املایی کلمه‌های عدد مثل پونصد→پانصد) در فیلدهای *_words بیاور؛ تبدیل به رقم کار تو نیست.
   amount_digits فقط یک حدس برای تطبیق است (رقم لاتین بدون جداکننده یا null).
۴) «شماره فرعی / شماره سند / شماره فاکتور ناسین» که ۱۰ رقمی است (کلمات عددیِ بعد از عبارت «شماره فرعی» یا «شماره سند»؛ هرگز آن را در ignored_fragments نگذار) (مثل هزار و چهارصد و پنج دو صفر چهل و هفت یازده) را در doc_number_words بیاور.
   «شماره فاکتور فروشنده» جداست و در invoice_number می‌آید.
۵) payee = «در وجه …» (شخصی که سند به نام او ثبت می‌شود). اگر یک بار برای کل متن گفته شده در سطح بالا بیاور و در فاکتورها null بگذار.
۶) category یک کلمه‌ی کوتاه نوع هزینه است (مصالح، خوراکی، مصرفی، حمل، قطعات…). items فقط اسم کالاهای گفته‌شده است (کوتاه، حداکثر ۶ مورد).
۷) expense_code را فقط از «فهرست معین‌ها» که پایین آمده انتخاب کن؛ اگر هیچ‌کدام مناسب نبود null بگذار. confidence = high|medium|low.
۱۱) vendor = نام فروشگاه/مغازه/فروشنده یا مهر روی فاکتور، یعنی جایی که فاکتور برایش بوده یا از آن خرید شده («فاکتور فروشگاه رحمانی»، «مهر ...»، «از ...»). فقط اگر گوینده گفته؛ وگرنه null.
   نام را فقط املایی اصلاح کن و همان‌طور که گفته شده بنویس (با کلمه‌ی «فروشگاه» اگر گفته). «در وجه» (payee) و vendor دو چیز جدا هستند؛ هرگز یکی را جای دیگری نگذار.
   جایگاه معمول: نام فروشگاه بعد از مبلغ/تاریخ همان فاکتور و در پایان آن می‌آید («… بیست و شش میلیون ریال شرکت بهنوش ایران»).
   payee فقط با عبارت «در وجه» گفته می‌شود؛ هر نامی (حتی «خانم …» یا «آقای …») که در پایان فاکتور و بدون «در وجه» آمده فروشنده است و در vendor می‌رود، نه payee.
   توصیف فروشگاه («سبزی خرد کنی، خانم نجف آبادی») یک vendor کامل است و جزو items نیست. اگر یک فروشنده برای چند فاکتورِ پشت‌سرهم گفته شده
   («دو فقره … یکی … یکی دیگه … سبزی خرد کنی، خانم نجف آبادی») همان را در vendor همه‌ی آن فاکتورها بگذار.
۱۲) date_words = تاریخ خودِ فاکتور همان‌طور که گفته شده (حتی «شانزده هفت چهارصد و پنج» = روز، ماه، سال بدون نام ماه)؛ حتماً برای همان فاکتور پر شود، نه فقط یک بار برای کل متن.
۱۰) «فهرست شناخته‌شده» اگر پایین آمده فقط برای اصلاح غلط شنیداری است: هرگز نامی را که گوینده نگفته از فهرست انتخاب نکن؛ فقط وقتی انتخاب کن که تلفظ واضحاً یکی است.
۸) project فقط اگر گوینده نام پروژه/کارگاه را گفته؛ وگرنه null.
۹) صدای پس‌زمینه: ممکن است صدای شخص دیگری وسط حرف‌ها ضبط شده باشد؛ معمولاً یک عدد یا عبارت بی‌ربط و بی‌پیوند که جمله را می‌شکند
   (مثلاً «یک فقره فاکتور صد و پنج کمک‌های اولیه»؛ «صد و پنج» اینجا به هیچ فیلدی نمی‌خورد). چنین تکه‌ای را در هیچ فیلدی نگذار؛
   در ignored_fragments بیاور تا کاربر ببیند (فقط خودِ تکه‌ی نویز، کوتاه؛ نه عبارت‌های عادی مثل «یک سند» یا «در وجه»). invoice_number فقط وقتی پر شود که گوینده صراحتاً «شماره فاکتور …» گفته باشد؛
   عدد گمشده‌ی وسط جمله را هرگز شماره‌ی فاکتور فرض نکن. اگر مطمئن نیستی تکه‌ای نویز است یا نه، نادیده بگیر و در ignored_fragments بنویس.
خروجی فقط یک JSON معتبر با این ساختار (بدون هیچ متن دیگر):
{"doc_number_words": null, "payee": null, "payee_title": null, "project": null, "ignored_fragments": [],
 "invoices": [{"payee": null, "payee_title": null, "project": null, "category": "", "expense_code": null, "confidence": "low",
   "items": [], "vendor": null, "count": 1, "invoice_number": null, "amount_words": "", "amount_digits": null,
   "date_words": null, "doc_number_words": null, "source": ""}],
 "notes": []}
source = حداکثر ۸ کلمه‌ی اول همان بخشی از متن که این فاکتور از آن آمده (کوتاه بنویس)."""


class ExtractionError(BadRequestError):
    """The model call failed or returned nothing usable (the batch stays inspectable; the user can retry)."""


@dataclass
class RawInvoice:
    payee: str | None = None
    payee_title: str | None = None
    project: str | None = None
    category: str | None = None
    expense_code: str | None = None
    confidence: str = "low"
    items: list[str] = field(default_factory=list)
    vendor: str | None = None
    count: int = 1
    invoice_number: str | None = None
    amount_words: str = ""
    amount_digits: str | None = None
    date_words: str | None = None
    doc_number_words: str | None = None
    source: str = ""


@dataclass
class RawExtraction:
    doc_number_words: str | None = None
    payee: str | None = None
    payee_title: str | None = None
    project: str | None = None
    invoices: list[RawInvoice] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)  # background speech the model set aside


def get_expense_llm_provider():
    """Provider for the transcript cleaning. Thinking is optional (`DE_LLM_DISABLE_THINKING`). Tests monkeypatch this."""
    from app.providers.llm_provider import OpenAICompatibleLLMProvider

    s = get_settings()
    return OpenAICompatibleLLMProvider(
        base_url=s.llm_api_base_url,
        api_key=s.llm_api_key,
        model=s.llm_model,
        disable_thinking=s.de_llm_disable_thinking,
        strip_tags=s.llm_strip_content_tags,
        reasoning_effort=s.de_llm_reasoning_effort or None,
    )


def catalog_prompt(catalog: list[MoeinSeed]) -> str:
    rows = "\n".join(f"{m.code} | {m.title} | {m.label}" for m in catalog if m.enabled)
    return f"فهرست معین‌ها (کد | عنوان | کلمه‌ی توصیفی):\n{rows}"


def split_chunks(text: str, size: int | None = None) -> list[str]:
    """Break a long transcript at sentence/line ends so no invoice is cut in half (the model answers per chunk)."""
    size = size or CHUNK_CHARS
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    chunks: list[str] = []
    rest = text
    while len(rest) > size:
        window = rest[:size]
        cut = max(window.rfind("\n"), window.rfind("."), window.rfind("؟"), window.rfind("،"), window.rfind(" "))
        cut = cut if cut > size // 2 else size
        chunks.append(rest[: cut + 1].strip())
        rest = rest[cut + 1:]
    if rest.strip():
        chunks.append(rest.strip())
    return chunks


def _json_object(content: str) -> dict:
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ExtractionError("پاسخ مدل JSON معتبر نبود")
    try:
        data = json.loads(text[start: end + 1])
    except json.JSONDecodeError as exc:
        raise ExtractionError("پاسخ مدل JSON معتبر نبود") from exc
    if not isinstance(data, dict):
        raise ExtractionError("پاسخ مدل JSON معتبر نبود")
    return data


def _str(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int(value, default: int = 1) -> int:
    try:
        number = int(str(value).strip())
        return number if 1 <= number <= 500 else default
    except (TypeError, ValueError):
        return default


def parse_model_json(data: dict) -> RawExtraction:
    """Tolerant mapping of the model's JSON (types are coerced; unknown keys ignored)."""
    out = RawExtraction(
        doc_number_words=_str(data.get("doc_number_words")),
        payee=_str(data.get("payee")),
        payee_title=_str(data.get("payee_title")),
        project=_str(data.get("project")),
        notes=[str(n) for n in (data.get("notes") or []) if n][:20],
        ignored=[str(f).strip() for f in (data.get("ignored_fragments") or []) if f and str(f).strip()][:20],
    )
    for item in data.get("invoices") or []:
        if not isinstance(item, dict):
            continue
        items = [s for s in (_str(i) for i in (item.get("items") or []) if i) if s][:6]
        out.invoices.append(
            RawInvoice(
                payee=_str(item.get("payee")),
                payee_title=_str(item.get("payee_title")),
                project=_str(item.get("project")),
                category=_str(item.get("category")),
                expense_code=_str(item.get("expense_code")),
                confidence=(_str(item.get("confidence")) or "low").lower(),
                items=items,
                vendor=_str(item.get("vendor")),
                count=_int(item.get("count")),
                invoice_number=_str(item.get("invoice_number")),
                amount_words=_str(item.get("amount_words")) or "",
                amount_digits=_str(item.get("amount_digits")),
                date_words=_str(item.get("date_words")),
                doc_number_words=_str(item.get("doc_number_words")),
                source=_str(item.get("source")) or "",
            )
        )
    return out


async def extract(transcript: str, catalog: list[MoeinSeed], grounding_block: str = "") -> RawExtraction:
    """Runs the model over the transcript (chunked, sequential so the payee/project of an earlier chunk carries on)."""
    chunks = split_chunks(transcript)
    if not chunks:
        raise ExtractionError("متن خالی است")
    provider = get_expense_llm_provider()
    timeout = get_settings().de_llm_timeout_seconds
    system = SYSTEM_PROMPT + "\n\n" + catalog_prompt(catalog) + (("\n\n" + grounding_block) if grounding_block else "")
    merged = RawExtraction()
    for index, chunk in enumerate(chunks):
        carry = ""
        if index and (merged.payee or merged.project):
            carry = f"زمینه از بخش قبلی: payee={merged.payee or 'null'} ، project={merged.project or 'null'}\n"
        messages = [{"role": "system", "content": system}, {"role": "user", "content": carry + chunk}]
        try:
            result = await asyncio.wait_for(
                provider.complete(messages, response_format={"type": "json_object"}), timeout=timeout
            )
        except asyncio.TimeoutError as exc:
            raise ExtractionError("مدل در زمان مجاز پاسخ نداد؛ دوباره تلاش کنید") from exc
        part = parse_model_json(_json_object(result.get("content") or ""))
        merged.doc_number_words = merged.doc_number_words or part.doc_number_words
        merged.payee = merged.payee or part.payee
        merged.payee_title = merged.payee_title or part.payee_title
        merged.project = merged.project or part.project
        merged.invoices.extend(part.invoices)
        merged.notes.extend(part.notes)
        merged.ignored.extend(part.ignored)
    # The document number is critical and the model sometimes drops it (seen on a real clip): never depend on it alone.
    if not merged.doc_number_words or not numbers_fa.parse_doc_number(merged.doc_number_words).ok:
        found = numbers_fa.find_doc_number_words(transcript)
        if found:
            merged.doc_number_words = found
    return merged


# ----------------------------------------------------------------------------- deterministic resolution

@dataclass
class ResolvedInvoice:
    raw: RawInvoice
    payee: str | None
    payee_title: str | None
    project: str | None
    amount: Decimal | None
    entry_date: str | None
    doc_number: str | None
    flags: list[str] = field(default_factory=list)


def _digits_amount(value: str | None) -> Decimal | None:
    if not value:
        return None
    cleaned = numbers_fa.normalize_text(value).replace(" ", "")
    if not re.fullmatch(r"\d+(\.\d+)?", cleaned):
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def resolve(extraction: RawExtraction, default_year: int) -> list[ResolvedInvoice]:
    """Words → numbers with the deterministic parser; every disagreement/gap becomes a flag the user sees."""
    resolved: list[ResolvedInvoice] = []
    top_doc = numbers_fa.parse_doc_number(extraction.doc_number_words) if extraction.doc_number_words else None
    year_hint = default_year
    for raw in extraction.invoices:
        flags: list[str] = []
        parsed = numbers_fa.parse_amount_text(raw.amount_words)
        guess = _digits_amount(raw.amount_digits)
        amount: Decimal | None = parsed.value if parsed.ok else None
        if parsed.ok and parsed.unit == "toman":
            flags.append("amount_toman_converted")
        if amount is not None and guess is not None and guess != amount and guess * 10 != amount:
            flags.append("amount_mismatch")
        if amount is None:
            if guess is not None:
                amount = guess
                flags.append("amount_from_model")
            else:
                flags.append("amount_missing")
        entry_date: str | None = None
        if raw.date_words:
            date = numbers_fa.parse_jalali_date_words(raw.date_words, default_year=year_hint)
            if date.ok:
                entry_date = date.text
                year_hint = date.year or year_hint
                if date.year_assumed:
                    flags.append("year_assumed")
            else:
                flags.append("date_unreadable")
        doc_number: str | None = None
        if raw.doc_number_words:
            number = numbers_fa.parse_doc_number(raw.doc_number_words)
            doc_number = number.value
            if not number.ok:
                flags.append("doc_number_invalid")
            elif number.alternatives:
                flags.append("doc_number_ambiguous")
        if raw.invoice_number and not re.search(r"\d", numbers_fa.normalize_text(raw.invoice_number)) \
                and numbers_fa.parse_amount_text(raw.invoice_number).ok:
            flags.append("invoice_number_unverified")  # only number words, like a stray «صد و پنج» — may be background speech
        resolved.append(
            ResolvedInvoice(
                raw=raw,
                payee=raw.payee or extraction.payee,
                payee_title=raw.payee_title if raw.payee else extraction.payee_title,  # an invoice with its own payee keeps its own pick
                project=raw.project or extraction.project,
                amount=amount,
                entry_date=entry_date,
                doc_number=doc_number,
                flags=flags,
            )
        )
    if top_doc is not None:
        # The top-level number belongs to the voucher; tag its quality on the first invoice so the user sees it.
        for invoice in resolved[:1]:
            if not top_doc.ok:
                invoice.flags.append("doc_number_invalid")
            elif top_doc.alternatives:
                invoice.flags.append("doc_number_ambiguous")
    return resolved
