# Nava (Persian Whisper large-v3-turbo family) on whisper.cpp - drop-in alternative to services/stt.
#
# pywhispercpp is compiled from source on purpose: the prebuilt PyPI wheel is built with AVX2/FMA and dies with
# "illegal instruction" on the production host (Core i5-3470, Ivy Bridge: AVX + F16C only). The GGML_* flags below
# pin the CPU baseline to what that host supports. On a newer host set GGML_AVX2=ON GGML_FMA=ON via build args
# for a considerably faster encoder.

ARG PYTHON_IMAGE=python:3.12-slim

FROM ${PYTHON_IMAGE} AS build
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG GGML_AVX2=OFF
ARG GGML_FMA=OFF
ARG BUILD_JOBS=2
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake && rm -rf /var/lib/apt/lists/*
# pywhispercpp's setup.py forwards every environment variable to cmake as -D<KEY>=<VALUE>.
ENV GGML_NATIVE=OFF GGML_AVX=ON GGML_F16C=ON GGML_AVX512=OFF GGML_BMI2=OFF GGML_AVX2=${GGML_AVX2} GGML_FMA=${GGML_FMA} \
    CMAKE_BUILD_PARALLEL_LEVEL=${BUILD_JOBS}
RUN pip wheel --no-cache-dir --no-deps --no-binary pywhispercpp --index-url "${PIP_INDEX_URL}" \
      --timeout 60 --retries 10 -w /wheels pywhispercpp==1.5.1

FROM ${PYTHON_IMAGE}
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG HF_ENDPOINT=https://huggingface.co
# q5_0 = 0.53 GB (default); ggml-nava-q8_0.bin = 0.81 GB; ggml-nava.bin = 1.5 GB (f16). All from Nimruz/Nava-ggml.
ARG NAVA_FILE=ggml-nava-q5_0.bin
ENV HF_ENDPOINT=${HF_ENDPOINT}

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libsndfile1 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/stt
COPY requirements.txt .
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir --index-url "${PIP_INDEX_URL}" --timeout 60 --retries 10 \
      /wheels/pywhispercpp-*.whl -r requirements.txt

# Bake the model at build time: the runtime container runs as non-root on a read-only rootfs with no internet.
RUN mkdir -p /models && python -c "from huggingface_hub import hf_hub_download; import shutil; shutil.copy(hf_hub_download('Nimruz/Nava-ggml', '${NAVA_FILE}'), '/models/model.bin')"
ENV STT_MODEL_PATH=/models/model.bin
# The source-built wheel ships libwhisper/libggml next to the extension module without an rpath (the PyPI wheel
# gets one from auditwheel), so tell the loader where they are.
ENV LD_LIBRARY_PATH=/usr/local/lib/python3.12/site-packages
COPY app.py .

EXPOSE 8765
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8765"]
