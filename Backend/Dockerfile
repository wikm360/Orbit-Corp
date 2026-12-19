FROM python:3.12.12-slim-bookworm

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

RUN sed -i 's/Components: main/Components: main non-free/' /etc/apt/sources.list.d/debian.sources 2>/dev/null || sed -i 's/main/main non-free/' /etc/apt/sources.list \
    && apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    ca-certificates \
    curl \
    gnupg \
    poppler-utils \
    p7zip-full \
    p7zip-rar \
    unrar \
    unar \
    libreoffice-core \
    libreoffice-writer \
    libreoffice-calc \
    libreoffice-impress \
    fonts-dejavu-core \
    fonts-noto-core \
    tesseract-ocr \
    tesseract-ocr-osd \
    # Chromium renders the technical-office income worksheet PDF (letter.py auto-detects /usr/bin/chromium).
    chromium \
    chromium-sandbox \
    && rm -rf /var/lib/apt/lists/*

# Debian Bookworm ships PostgreSQL 15 clients, but the database image runs
# PostgreSQL 16. Install the matching client tools for backup/restore.
RUN install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
        | gpg --dearmor -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.gpg \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.gpg] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && rm -rf /var/lib/apt/lists/*

# Per-deployment package mirror: set PIP_INDEX_URL in .env (compose passes it as a build arg); default = PyPI.
ARG PIP_INDEX_URL=https://pypi.org/simple
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url "$PIP_INDEX_URL" -r requirements.txt

# tiktoken downloads its BPE file on first use; with a read-only rootfs (tmpfs /tmp) that would happen on every
# container start (and needs outbound internet). Bake it into the image instead.
ENV TIKTOKEN_CACHE_DIR=/opt/tiktoken
RUN mkdir -p /opt/tiktoken && python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')" \
    && chmod -R a+rX /opt/tiktoken

# Non-root runtime user (uid 10001). The upload dir is created and owned here so a fresh
# named volume mounted at /app/data/uploads inherits the right ownership.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/data/uploads \
    && chown -R app:app /app/data

COPY --chown=app:app . .

USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
