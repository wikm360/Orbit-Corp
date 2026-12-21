"""Standalone Persian speech-to-text service (Shenava-Koochic, NVIDIA NeMo FastConformer).

Runs outside the main Backend so its torch/NeMo footprint (~1.7 GB RAM, CPU) never shares a
process with the API. The Backend calls `POST /transcribe` with a WAV clip and gets the
transcript; see `app/providers/stt_provider.py` on the Backend side.

Run:
    python -m uvicorn app:app --host 0.0.0.0 --port 8765   # from this directory

Env:
    STT_MODEL_PATH    path to the .nemo checkpoint (default: HF cache of Shenava-Koochik-v1.5)
    STT_API_KEY       when set, requests must send `Authorization: Bearer <key>`
    STT_PORT          uvicorn port (default 8765)
"""

import io
import os
import threading
import time

from fastapi import FastAPI, Header, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse
import numpy as np
import soundfile as sf

MODEL_ID = "Reza2kn/Shenava-Koochik-v1.5"
MODEL_PATH = os.environ.get("STT_MODEL_PATH", "")
API_KEY = os.environ.get("STT_API_KEY", "")
MAX_CLIP_MB = 30

app = FastAPI(title="orbit-stt", version="1.0.0")
_model = None
_lock = threading.Lock()  # the NeMo model is not thread-safe; requests are serialised


def _load_model():
    """Loads the FastConformer checkpoint once at startup and forces CTC decoding.

    The RNNT head of this checkpoint produces degenerate repetition loops on CPU; the CTC head
    is what the published deployment exports use and what our evaluation validated."""
    global _model
    import nemo.collections.asr as nemo_asr  # heavy import: only inside the service process

    t0 = time.time()
    if MODEL_PATH:
        model = nemo_asr.models.ASRModel.restore_from(MODEL_PATH, map_location="cpu")
    else:
        from huggingface_hub import hf_hub_download
        path = hf_hub_download(MODEL_ID, "shenava-koochik-v1.5.nemo")
        model = nemo_asr.models.ASRModel.restore_from(path, map_location="cpu")
    model.eval()
    model.change_decoding_strategy(None, decoder_type="ctc")
    _model = model
    print(f"[stt] model ready in {time.time() - t0:.1f}s", flush=True)


@app.on_event("startup")
def startup() -> None:
    _load_model()
    # Warmup so the first real request doesn't pay the lazy graph-init cost.
    silence = np.zeros(16000, dtype=np.float32)
    with _lock:
        _model.transcribe([_as_wav_bytes(silence, 16000)])


def _as_wav_bytes(samples: np.ndarray, sample_rate: int) -> str:
    import tempfile

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    sf.write(tmp.name, samples, sample_rate)
    tmp.close()
    return tmp.name


def _check_auth(authorization: str | None) -> None:
    if API_KEY and authorization != f"Bearer {API_KEY}":
        raise HTTPException(status_code=401, detail="invalid or missing bearer token")


@app.get("/health")
def health():
    return {"status": "ok" if _model is not None else "loading"}


@app.post("/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    authorization: str | None = Header(None),
):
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
    if samples.shape[1] > 1:
        samples = samples.mean(axis=1, keepdims=True)
    samples = samples[:, 0]

    import tempfile

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    sf.write(tmp.name, samples, sample_rate)
    tmp.close()
    try:
        t0 = time.time()
        with _lock:
            out = _model.transcribe([tmp.name])
        elapsed = time.time() - t0
    finally:
        os.unlink(tmp.name)

    text = out[0] if isinstance(out, list) else out
    if hasattr(text, "text"):
        text = text.text
    return JSONResponse(
        {
            "text": str(text or "").strip(),
            "audio_seconds": round(len(samples) / sample_rate, 1),
            "transcribe_seconds": round(elapsed, 2),
        }
    )
