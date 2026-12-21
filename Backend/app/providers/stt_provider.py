"""Speech-to-text provider for chat voice messages: talks to the standalone
FastConformer service (services/stt/) over HTTP, the same settings-driven way
the LLM provider talks to its gateway.

The service receives 16 kHz mono WAV clips (the browser client converts every
recording before upload) and returns the Persian transcript.
"""

import asyncio
import logging

import httpx

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, ServiceUnavailableError

logger = logging.getLogger(__name__)

# Transient network hiccups are retried; a rejecting service is surfaced as-is.
_TRANSIENT_ATTEMPTS = 2


class STTProvider:
    """Thin async client for the STT microservice (`POST /transcribe`)."""

    def __init__(self, base_url: str, api_key: str = "", timeout_seconds: int = 120) -> None:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=timeout_seconds, headers=headers)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def transcribe(self, wav_bytes: bytes, filename: str = "voice.wav") -> str:
        """Runs the clip through the STT service; returns the transcript. Raises on any failure."""
        for attempt in range(1, _TRANSIENT_ATTEMPTS + 1):
            try:
                response = await self._client.post(
                    "/transcribe",
                    files={"file": (filename, wav_bytes, "audio/wav")},
                )
                response.raise_for_status()
                return str(response.json().get("text", "")).strip()
            except httpx.HTTPStatusError as exc:
                logger.error("STT service returned %s: %s", exc.response.status_code, exc.response.text[:200])
                raise ServiceUnavailableError("Speech-to-text service rejected the recording") from exc
            except (httpx.HTTPError, ValueError) as exc:
                # ValueError covers a non-JSON body from a misconfigured URL.
                if attempt == _TRANSIENT_ATTEMPTS:
                    logger.error("STT service unreachable: %s", exc)
                    raise ServiceUnavailableError("Speech-to-text service is unreachable") from exc
                logger.warning("STT request failed (attempt %d/%d): %s", attempt, _TRANSIENT_ATTEMPTS, exc)
                await asyncio.sleep(1.0 * attempt)
        raise ServiceUnavailableError("Speech-to-text service is unreachable")  # pragma: no cover - loop always returns/raises


def get_stt_provider() -> STTProvider:
    settings = get_settings()
    if not settings.stt_api_base_url:
        raise BadRequestError("Speech-to-text is not configured on this server")
    return STTProvider(
        base_url=settings.stt_api_base_url,
        api_key=settings.stt_api_key,
        timeout_seconds=settings.stt_timeout_seconds,
    )
