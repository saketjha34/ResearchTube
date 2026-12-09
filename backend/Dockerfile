# Minimal Debian image with `uv` preinstalled so Python can be resolved dynamically from .python-version
FROM ghcr.io/astral-sh/uv:bookworm-slim

WORKDIR /app

# Install Debian CA certificates and point standalone Python's OpenSSL to them (needed by httpx2/truststore/OpenAI)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

# Read the pinned Python version from .python-version (strip CRLF/spaces) and create /opt/venv
COPY .python-version ./
RUN PYTHON_VERSION=$(tr -d '[:space:]' < .python-version) \
    && uv python install "$PYTHON_VERSION" \
    && uv venv --python "$PYTHON_VERSION" /opt/venv

# Make the virtual environment's Python, uvicorn, alembic, and pytest the default executables
ENV PATH="/opt/venv/bin:$PATH"

# Copy dependency manifests first to leverage Docker layer caching when only app code changes
COPY requirements.txt requirements-dev.txt ./

# Install production + dev dependencies (uvicorn, alembic, pytest, etc.) for local Docker & CI
RUN uv pip install --no-cache -r requirements-dev.txt

# Copy the remaining backend source files
COPY . .

EXPOSE 8000

# Start FastAPI with auto-reload watching /app/app (bind-mounted by docker-compose.yaml)
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --reload --reload-dir /app/app"]
