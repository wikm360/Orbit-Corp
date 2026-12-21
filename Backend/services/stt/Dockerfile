FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/stt
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Bake the model at build time (~460MB) under a fixed path: the runtime container runs as a
# non-root user on a read-only rootfs with no internet, so it must never download or write.
RUN mkdir -p /models && python -c " \
from huggingface_hub import hf_hub_download; import shutil; \
shutil.copy(hf_hub_download('Reza2kn/Shenava-Koochik-v1.5', 'shenava-koochik-v1.5.nemo'), '/models/model.nemo')"
ENV STT_MODEL_PATH=/models/model.nemo
COPY app.py .

EXPOSE 8765
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8765"]
