"""Phase-4: the number-guard result is persisted on the assistant message, not only in the live SSE frame."""

import datetime
import uuid

from app.features.chat.financial import messages_for_reader
from app.features.chat.models import Message, SenderType
from app.features.chat.schemas import MessageRead


def _message(**overrides) -> Message:
    # Not flushed: id/created_at are set explicitly so MessageRead validates without a DB round-trip.
    fields = dict(
        id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        sender_type=SenderType.ASSISTANT,
        content="تعداد 1,259 ردیف بود.",
        sources=[],
        artifacts=[{"type": "sql_result", "query_id": "q"}],
        contains_financial=True,
        unverified_numbers=["1,259"],
        created_at=datetime.datetime.now(datetime.timezone.utc),
    )
    fields.update(overrides)
    return Message(**fields)


def test_message_read_carries_unverified_numbers():
    read = MessageRead.model_validate(_message())
    assert read.unverified_numbers == ["1,259"]


def test_clean_message_has_none():
    read = MessageRead.model_validate(_message(unverified_numbers=None, content="پاسخ تمیز"))
    assert read.unverified_numbers is None


def test_reader_without_accounting_access_sees_neither_content_nor_numbers():
    read = messages_for_reader([_message()], can_use_accounting=False)[0]
    assert read.content.startswith("[محتوای مالی")
    assert read.unverified_numbers is None  # the flagged digits come from the hidden answer text


def test_reader_with_accounting_access_sees_numbers():
    read = messages_for_reader([_message()], can_use_accounting=True)[0]
    assert read.unverified_numbers == ["1,259"]
