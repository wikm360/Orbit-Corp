"""Model answer handling: the model's words become numbers only through the deterministic parser; every
disagreement or gap is a visible flag, never a silent guess."""

from decimal import Decimal

import pytest

from app.features.daily_expenses import extraction
from app.features.daily_expenses.catalog import SEED
from app.features.daily_expenses.extraction import ExtractionError, RawExtraction, RawInvoice


def raw(**kw):
    base = dict(amount_words="سی میلیون", date_words="بیست و یک مهر هزار و چهارصد و پنج")
    base.update(kw)
    return RawInvoice(**base)


def test_numbers_come_from_words_and_a_model_digit_guess_only_cross_checks():
    ok = extraction.resolve(RawExtraction(invoices=[raw(amount_digits="30000000")]), 1405)[0]
    assert ok.amount == Decimal(30_000_000) and ok.flags == []
    mismatch = extraction.resolve(RawExtraction(invoices=[raw(amount_digits="31000000")]), 1405)[0]
    assert mismatch.amount == Decimal(30_000_000)  # the parser wins …
    assert "amount_mismatch" in mismatch.flags  # … and the disagreement is shown


def test_toman_words_convert_and_flag_but_do_not_count_as_mismatch():
    item = extraction.resolve(RawExtraction(invoices=[raw(amount_words="سه میلیون تومان", amount_digits="3000000")]), 1405)[0]
    assert item.amount == Decimal(30_000_000)
    assert item.flags == ["amount_toman_converted"]


def test_unreadable_words_fall_back_to_model_digits_but_stay_flagged_or_missing():
    guessed = extraction.resolve(RawExtraction(invoices=[raw(amount_words="ابراکادابرا", amount_digits="42000")]), 1405)[0]
    assert guessed.amount == Decimal(42000) and "amount_from_model" in guessed.flags
    missing = extraction.resolve(RawExtraction(invoices=[raw(amount_words="", amount_digits=None)]), 1405)[0]
    assert missing.amount is None and "amount_missing" in missing.flags


def test_dates_year_hint_and_unreadable_dates():
    items = extraction.resolve(RawExtraction(invoices=[
        raw(date_words="بیست و یک مهر هزار و چهارصد و پنج"), raw(date_words="سی ام آبان"), raw(date_words="روز خوبی بود"),
    ]), 1399)
    assert items[0].entry_date == "1405/07/21"
    assert items[1].entry_date == "1405/08/30"  # the year of the previous invoice, not today's — flagged
    assert "year_assumed" in items[1].flags
    assert items[2].entry_date is None and "date_unreadable" in items[2].flags


def test_payee_and_project_fall_back_to_the_voucher_level_values():
    top = RawExtraction(payee="ابوذر عبدی", project="چنگوله", invoices=[raw(), raw(payee="دیگری", project="زرند-سیریز")])
    first, second = extraction.resolve(top, 1405)
    assert (first.payee, first.project) == ("ابوذر عبدی", "چنگوله")
    assert (second.payee, second.project) == ("دیگری", "زرند-سیریز")


def test_invoice_level_doc_number_flags():
    items = extraction.resolve(RawExtraction(invoices=[raw(doc_number_words="هزار و چهارصد و پنج صفر صفر چهل و هفت یازده"),
                                                       raw(doc_number_words="پنج شش")]), 1405)
    assert items[0].doc_number == "1405004711" and items[0].flags == []
    assert "doc_number_invalid" in items[1].flags


def test_tolerant_json_parsing():
    data = extraction._json_object('```json\n{"invoices": [{"amount_words": "ده", "count": "3", "items": ["الف", null, "ب"]}]}\n```')
    parsed = extraction.parse_model_json(data)
    assert parsed.invoices[0].count == 3 and parsed.invoices[0].items == ["الف", "ب"]
    assert extraction.parse_model_json({"invoices": [{"count": 9999}, "junk"]}).invoices[0].count == 1  # absurd counts reset
    for bad in ("", "no json here", "[1, 2]", "{broken"):
        with pytest.raises(ExtractionError):
            extraction._json_object(bad)


def test_long_transcripts_are_split_at_sentence_ends():
    sentence = "یک فقره فاکتور مصرفی به مبلغ ده میلیون ریال. "
    chunks = extraction.split_chunks(sentence * 400, size=1000)
    assert len(chunks) > 5 and all(len(c) <= 1000 for c in chunks)
    assert "".join(c.replace(" ", "") for c in chunks) == (sentence * 400).replace(" ", "")  # nothing lost or cut mid-word
    assert extraction.split_chunks("   ") == []


def test_catalog_prompt_only_offers_enabled_vendor_moeins():
    text = extraction.catalog_prompt(list(SEED))
    assert "111778" in text and "111751" in text
    assert "111704" not in text and "111794" not in text  # payroll / depreciation are never a vendor invoice


async def test_chunks_are_answered_sequentially_and_carry_the_payee(monkeypatch):
    calls: list[str] = []

    class Provider:
        async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
            calls.append(messages[1]["content"])
            body = ('{"payee": "ابوذر عبدی", "invoices": [{"amount_words": "ده"}]}' if len(calls) == 1
                    else '{"invoices": [{"amount_words": "بیست"}]}')
            return {"content": body, "tool_calls": [], "usage": {}}

    monkeypatch.setattr(extraction, "get_expense_llm_provider", lambda: Provider())
    monkeypatch.setattr(extraction, "CHUNK_CHARS", 30)
    result = await extraction.extract("الف الف الف الف الف. ب ب ب ب ب ب ب ب. ", list(SEED))
    assert [i.amount_words for i in result.invoices] == ["ده", "بیست"]
    assert "ابوذر عبدی" in calls[1]  # the second chunk is told who the voucher is for


def test_background_speech_is_set_aside_and_a_stray_number_is_never_an_invoice_number():
    data = {"ignored_fragments": ["صد و پنج", " "], "invoices": [{"amount_words": "ده", "invoice_number": "صد و پنج"},
                                                                  {"amount_words": "ده", "invoice_number": "4471"}]}
    parsed = extraction.parse_model_json(data)
    assert parsed.ignored == ["صد و پنج"]
    first, second = extraction.resolve(parsed, 1405)
    assert "invoice_number_unverified" in first.flags  # number words only → suspicious, the user is told
    assert "invoice_number_unverified" not in second.flags  # a real digit invoice number is fine


async def test_missing_doc_number_is_recovered_from_the_transcript(monkeypatch):
    class Provider:
        async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
            return {"content": '{"doc_number_words": null, "invoices": [{"amount_words": "ده"}]}', "tool_calls": [], "usage": {}}

    monkeypatch.setattr(extraction, "get_expense_llm_provider", lambda: Provider())
    text = "کی می سند به شمار فرعی هزار و چهارصد و پنج دو صفر چهل و سه صفر سه پروژه زرنسیریز"
    result = await extraction.extract(text, list(SEED))
    assert result.doc_number_words == "هزار و چهارصد و پنج دو صفر چهل و سه صفر سه"
