"""Voice messages: upload + STT + persistence, access control, and retry."""

import asyncio
import io
import math
import struct
import uuid
import wave

import pytest

from app.features.chat import service as chat_service


# --- helpers ---------------------------------------------------------------------------


def _wav_bytes(seconds: float = 0.4, rate: int = 16000) -> bytes:
    """A minimal 16 kHz mono WAV (quiet sine) - no audio library needed."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        frames = b"".join(
            struct.pack("<h", int(4000 * math.sin(i * 0.05))) for i in range(int(rate * seconds))
        )
        wav.writeframes(frames)
    return buffer.getvalue()


class _StubSTT:
    """Speaks the STTProvider protocol: transcribe() -> transcript."""

    def __init__(self, transcript: str = "سلام این یک تست است", fail_times: int = 0):
        self.transcript = transcript
        self.fail_times = fail_times
        self.calls = 0

    async def transcribe(self, wav_bytes: bytes, filename: str = "voice.wav") -> str:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("stt down")
        return self.transcript


async def _register(client, email: str) -> tuple[dict, str]:
    response = await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})
    body = response.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


async def _setup_group(client, suffix: str):
    admin_headers, admin_id = await _register(client, f"v-admin-{suffix}@example.com")
    member_headers, member_id = await _register(client, f"v-member-{suffix}@example.com")
    outsider_headers, _ = await _register(client, f"v-outsider-{suffix}@example.com")

    team = await client.post("/api/v1/teams", json={"name": f"v-team-{suffix}"}, headers=admin_headers)
    team_id = team.json()["id"]
    await client.post(
        f"/api/v1/teams/{team_id}/members", json={"user_id": member_id, "role": "member"}, headers=admin_headers
    )
    project = await client.post(
        f"/api/v1/teams/{team_id}/projects", json={"name": f"v-project-{suffix}"}, headers=admin_headers
    )
    project_id = project.json()["id"]
    await client.post(f"/api/v1/projects/{project_id}/members", json={"user_id": member_id}, headers=admin_headers)

    conversation = await client.post(
        "/api/v1/chat/conversations",
        json={"type": "project_group", "project_id": project_id},
        headers=admin_headers,
    )
    return admin_headers, member_headers, outsider_headers, conversation.json()["id"]


async def _voice_post(client, conversation_id: str, headers: dict, wav: bytes | None = None, duration: float = 1.0, peaks: str = "[0.5, 0.8]"):
    return await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/voice",
        files={"file": ("voice.wav", wav or _wav_bytes(), "audio/wav")},
        data={"duration_seconds": str(duration), "peaks": peaks},
        headers=headers,
    )


async def _wait_for_assistant(client, conversation_id: str, headers: dict, timeout_seconds: float = 5.0) -> list[dict]:
    messages: list[dict] = []
    for _ in range(int(timeout_seconds / 0.1)):
        await asyncio.sleep(0.1)
        detail = await client.get(f"/api/v1/chat/conversations/{conversation_id}", headers=headers)
        messages = detail.json()["messages"]
        if any(m["sender_type"] == "assistant" for m in messages):
            break
    return messages


@pytest.fixture
def stub_stt(monkeypatch):
    stub = _StubSTT()
    monkeypatch.setattr(chat_service, "get_stt_provider", lambda: stub)
    return stub


# --- personal chat ----------------------------------------------------------------------


async def test_personal_voice_message_transcribes_and_starts_turn(client, stub_stt):
    headers, _ = await _register(client, "v-personal@example.com")
    conversation = await client.post(
        "/api/v1/chat/conversations", json={"type": "personal"}, headers=headers
    )
    conversation_id = conversation.json()["id"]

    response = await _voice_post(client, conversation_id, headers)
    assert response.status_code == 200
    body = response.json()
    assert body["turn_started"] is True
    assert body["assistant_message_id"]
    message = body["message"]
    assert message["content"] == stub_stt.transcript
    assert message["transcription_status"] == "completed"
    assert message["audio_duration_seconds"] == pytest.approx(1.0)
    assert message["audio_peaks"] == [0.5, 0.8]
    assert message["audio_path"].startswith("voice/")

    # The personal turn answers through the stubbed LLM like any text message.
    messages = await _wait_for_assistant(client, conversation_id, headers)
    assert any(m["sender_type"] == "assistant" for m in messages)

    # History keeps the voice fields after reload.
    voice_rows = [m for m in messages if m.get("audio_path")]
    assert voice_rows and voice_rows[0]["content"] == stub_stt.transcript

    # The clip itself is served back.
    audio = await client.get(
        f"/api/v1/chat/conversations/{conversation_id}/messages/{message['id']}/audio", headers=headers
    )
    assert audio.status_code == 200
    assert audio.headers["content-type"].startswith("audio/wav")
    assert len(audio.content) > 0


async def test_personal_voice_without_existing_conversation_is_rejected(client, stub_stt):
    """The voice endpoint only posts into an existing conversation; a random id is a 404."""
    headers, _ = await _register(client, "v-norambler@example.com")
    post = await _voice_post(client, str(uuid.uuid4()), headers)
    assert post.status_code in (403, 404)


# --- group chat --------------------------------------------------------------------------


async def test_group_voice_message_visible_to_members_without_ai_reply(client, stub_stt):
    admin_headers, member_headers, outsider_headers, conversation_id = await _setup_group(client, "novoice")

    response = await _voice_post(client, conversation_id, member_headers, peaks="[0.1, 0.9, 0.4]")
    assert response.status_code == 200
    assert response.json()["turn_started"] is False
    assert response.json()["assistant_message_id"] is None
    await asyncio.sleep(0.3)

    detail = await client.get(f"/api/v1/chat/conversations/{conversation_id}", headers=admin_headers)
    messages = detail.json()["messages"]
    assert [m["sender_type"] for m in messages] == ["user"]
    assert messages[0]["audio_peaks"] == [0.1, 0.9, 0.4]

    outsider_view = await client.get(
        f"/api/v1/chat/conversations/{conversation_id}", headers=outsider_headers
    )
    assert outsider_view.status_code == 403


async def test_group_voice_with_trigger_gets_ai_reply(client, stub_stt):
    admin_headers, member_headers, _outsider_headers, conversation_id = await _setup_group(client, "vtrigger")

    await _voice_post(client, conversation_id, member_headers, peaks="[]")
    # The transcript is fixed by the stub, so re-post with the trigger is impossible - assert via a
    # second voice message whose stubbed transcript starts with the trigger token.
    stub_stt.transcript = "@bot سلام"
    await _voice_post(client, conversation_id, member_headers)

    messages = await _wait_for_assistant(client, conversation_id, admin_headers)
    assistant_rows = [m for m in messages if m["sender_type"] == "assistant"]
    assert len(assistant_rows) == 1
    assert assistant_rows[0]["reply_to_message_id"] is not None


# --- access control / validation ---------------------------------------------------------


async def test_outsider_cannot_post_voice_or_fetch_audio(client, stub_stt):
    admin_headers, _member, outsider_headers, conversation_id = await _setup_group(client, "vaccess")

    post = await _voice_post(client, conversation_id, outsider_headers)
    assert post.status_code == 403

    # The owner's message audio is still not readable by the outsider.
    own = await _voice_post(client, conversation_id, admin_headers)
    message_id = own.json()["message"]["id"]
    audio = await client.get(
        f"/api/v1/chat/conversations/{conversation_id}/messages/{message_id}/audio", headers=outsider_headers
    )
    assert audio.status_code == 403


async def test_voice_rejects_oversize_duration_and_bad_peaks(client, stub_stt):
    headers, _ = await _register(client, "v-validate@example.com")
    conversation = await client.post("/api/v1/chat/conversations", json={"type": "personal"}, headers=headers)
    conversation_id = conversation.json()["id"]

    too_long = await _voice_post(client, conversation_id, headers, duration=99999)
    assert too_long.status_code == 400

    zero = await _voice_post(client, conversation_id, headers, duration=0)
    assert zero.status_code == 400

    bad_peaks = await _voice_post(client, conversation_id, headers, peaks="not json")
    assert bad_peaks.status_code == 400

    too_many_peaks = await _voice_post(client, conversation_id, headers, peaks=str([0.5] * 129))
    assert too_many_peaks.status_code == 400

    out_of_range = await _voice_post(client, conversation_id, headers, peaks="[2.0]")
    assert out_of_range.status_code == 400


async def test_voice_empty_transcript_is_rejected_without_saving(client, monkeypatch):
    headers, _ = await _register(client, "v-silence@example.com")
    conversation = await client.post("/api/v1/chat/conversations", json={"type": "personal"}, headers=headers)
    conversation_id = conversation.json()["id"]
    monkeypatch.setattr(chat_service, "get_stt_provider", lambda: _StubSTT(transcript="   "))

    response = await _voice_post(client, conversation_id, headers)
    assert response.status_code == 400

    detail = await client.get(f"/api/v1/chat/conversations/{conversation_id}", headers=headers)
    assert detail.json()["messages"] == []


async def test_voice_when_stt_not_configured_returns_error(client, monkeypatch):
    from app.providers import stt_provider

    headers, _ = await _register(client, "v-noconfig@example.com")
    conversation = await client.post("/api/v1/chat/conversations", json={"type": "personal"}, headers=headers)
    conversation_id = conversation.json()["id"]

    class _EmptySettings:
        stt_api_base_url = ""
        stt_api_key = ""
        stt_timeout_seconds = 120

    monkeypatch.setattr(stt_provider, "get_settings", lambda: _EmptySettings())
    response = await _voice_post(client, conversation_id, headers)
    assert response.status_code == 400


# --- STT failure + retry ------------------------------------------------------------------


async def test_voice_stt_failure_saves_clip_and_retry_recovers(client, monkeypatch):
    headers, _ = await _register(client, "v-retry@example.com")
    conversation = await client.post("/api/v1/chat/conversations", json={"type": "personal"}, headers=headers)
    conversation_id = conversation.json()["id"]

    stub = _StubSTT(transcript="متن بازیابی‌شده", fail_times=1)
    monkeypatch.setattr(chat_service, "get_stt_provider", lambda: stub)

    failed = await _voice_post(client, conversation_id, headers)
    assert failed.status_code == 200
    message = failed.json()["message"]
    assert message["transcription_status"] == "failed"
    assert message["content"] == ""
    assert failed.json()["turn_started"] is False

    retry = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages/{message['id']}/transcribe",
        headers=headers,
    )
    assert retry.status_code == 200
    assert retry.json()["message"]["content"] == "متن بازیابی‌شده"
    assert retry.json()["message"]["transcription_status"] == "completed"
    assert retry.json()["turn_started"] is True

    messages = await _wait_for_assistant(client, conversation_id, headers)
    assert any(m["sender_type"] == "assistant" for m in messages)


async def test_retry_is_sender_only(client, stub_stt):
    admin_headers, member_headers, _outsider, conversation_id = await _setup_group(client, "vretry")
    stub_stt.fail_times = 1

    own = await _voice_post(client, conversation_id, admin_headers)
    message_id = own.json()["message"]["id"]

    # Another group member may see the message but may not retry its transcription.
    forbidden = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages/{message_id}/transcribe",
        headers=member_headers,
    )
    assert forbidden.status_code == 403

    ok = await client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages/{message_id}/transcribe",
        headers=admin_headers,
    )
    assert ok.status_code == 200
    assert ok.json()["message"]["transcription_status"] == "completed"
