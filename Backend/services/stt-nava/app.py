"""Standalone Persian speech-to-text service (Nava, Whisper large-v3-turbo family, whisper.cpp / GGML).

Drop-in replacement for services/stt (Shenava-Koochik): same HTTP contract, so the Backend's
`app/providers/stt_provider.py` needs no change.

    GET  /health      -> {"status": "ok"|"loading"}
    POST /transcribe  -> multipart `file` (WAV) [+ `Authorization: Bearer <STT_API_KEY>`]
                         -> {"text", "audio_seconds", "transcribe_seconds"}

Env:
    STT_MODEL_PATH   path to the ggml model (default /models/model.bin, baked at build time)
    STT_API_KEY      when set, requests must send `Authorization: Bearer <key>`
    STT_THREADS      CPU threads for whisper.cpp (default 4)

Notes from the model card (Nimruz/Nava-ggml): always decode with language `fa`; audio longer than 30 s
must be split at quiet points into pieces of at most 30 s (done below); the output has no punctuation
and spells numbers out ("هزار و چهارصد و پنج") - digit formatting is not done here.
"""

import io
import os
import threading
import time

import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse

MODEL_PATH = os.environ.get("STT_MODEL_PATH", "/models/model.bin")
API_KEY = os.environ.get("STT_API_KEY", "")
THREADS = int(os.environ.get("STT_THREADS", "4"))
MAX_CLIP_MB = 30
SAMPLE_RATE = 16000
MAX_CHUNK_S = 30.0
SEARCH_WINDOW_S = 5.0  # look for a quiet split point in the last 5 s of each 30 s window

app = FastAPI(title="orbit-stt-nava", version="1.0.0")
_model = None
_lock = threading.Lock()  # one whisper context is not thread-safe; requests are serialised


def _load_model() -> None:
    global _model
    from pywhispercpp.model import Model  # heavy import: only inside the service process

    t0 = time.time()
    _model = Model(MODEL_PATH, n_threads=THREADS, print_realtime=False, print_progress=False, print_timestamps=False)
    print(f"[stt-nava] model ready in {time.time() - t0:.1f}s (threads={THREADS})", flush=True)


@app.on_event("startup")
def startup() -> None:
    _load_model()
    with _lock:  # warm-up: first call pays lazy buffer allocation
        _model.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), language="fa")


def _check_auth(authorization: str | None) -> None:
    if API_KEY and authorization != f"Bearer {API_KEY}":
        raise HTTPException(status_code=401, detail="invalid or missing bearer token")


def _split_at_quiet_points(samples: np.ndarray) -> list[np.ndarray]:
    """Cuts audio into <=30 s pieces, each cut at the quietest 100 ms inside the last 5 s of its window."""
    max_n, search_n, frame = int(MAX_CHUNK_S * SAMPLE_RATE), int(SEARCH_WINDOW_S * SAMPLE_RATE), SAMPLE_RATE // 10
    chunks, start = [], 0
    while len(samples) - start > max_n:
        lo, hi = start + max_n - search_n, start + max_n
        frames = samples[lo:hi][: (search_n // frame) * frame].reshape(-1, frame)
        quietest = int(np.argmin(np.abs(frames).mean(axis=1)))
        cut = lo + quietest * frame + frame // 2
        chunks.append(samples[start:cut])
        start = cut
    chunks.append(samples[start:])
    return chunks


@app.get("/health")
def health():
    return {"status": "ok" if _model is not None else "loading"}


@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...), authorization: str | None = Header(None)):
    _check_auth(authorization)
    if _model is None:
        raise HTTPException(status_code=503, detail="model still loading")
    payload = await file.read()
    if len(payload) > MAX_CLIP_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail="clip too large")

    try:
        samples, sample_rate = sf.read(io.BytesIO(payload), dtype="float32", always_2d=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"unreadable audio: {exc}")
    samples = samples.mean(axis=1) if samples.shape[1] > 1 else samples[:, 0]
    if sample_rate != SAMPLE_RATE:
        import soxr  # band-limited resampler (plain interpolation aliases; see git log "anti-aliased 16kHz")

        samples = soxr.resample(samples, sample_rate, SAMPLE_RATE)
    samples = np.ascontiguousarray(samples, dtype=np.float32)

    t0 = time.time()
    parts: list[str] = []
    with _lock:
        for chunk in _split_at_quiet_points(samples):
            segments = _model.transcribe(chunk, language="fa")
            parts.append(" ".join(s.text.strip() for s in segments).strip())
    elapsed = time.time() - t0

    return JSONResponse(
        {
            "text": " ".join(p for p in parts if p).strip(),
            "audio_seconds": round(len(samples) / SAMPLE_RATE, 1),
            "transcribe_seconds": round(elapsed, 2),
        }
    )
