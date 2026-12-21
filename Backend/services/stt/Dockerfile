FROM python:3.12-slim

# Mirrors for slow networks (see infra doc: PIP_INDEX_URL in .env). torch CPU wheels only exist on
# download.pytorch.org - kept as a separate extra index. huggingface.co can be swapped (HF_ENDPOINT,
# e.g. https://hf-mirror.com) where it is unreachable.
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
ARG HF_ENDPOINT=https://huggingface.co
ENV HF_ENDPOINT=${HF_ENDPOINT}

RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/stt
COPY requirements.txt .
# Generous timeout/retries: the wheel set is ~1GB and build hosts are often on slow links.
RUN pip install --no-cache-dir \
      --index-url "${PIP_INDEX_URL}" \
      --extra-index-url "${PIP_TORCH_INDEX_URL}" \
      --timeout 60 --retries 10 \
      -r requirements.txt

# Bake the model at build time (~460MB) under a fixed path: the runtime container runs as a
# non-root user on a read-only rootfs with no internet, so it must never download or write.
RUN mkdir -p /models && python -c "from huggingface_hub import hf_hub_download; import shutil; shutil.copy(hf_hub_download('Reza2kn/Shenava-Koochik-v1.5', 'shenava-koochik-v1.5.nemo'), '/models/model.nemo')"
ENV STT_MODEL_PATH=/models/model.nemo
COPY app.py .

EXPOSE 8765
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8765"]
