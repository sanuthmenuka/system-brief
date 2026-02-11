# =============================================================================
# Multi-stage Dockerfile — CS Article Digest
# =============================================================================

# --- Stage 1: dependency installation --------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /build

# Only copy dependency files first for layer caching
COPY pyproject.toml ./

# Install build deps + project deps into a virtual env
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --upgrade pip setuptools && \
    /opt/venv/bin/pip install --no-cache-dir -e .

# --- Stage 2: final image --------------------------------------------------
FROM python:3.11-slim

WORKDIR /app

# Copy the venv from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application source
COPY app/ ./app/
COPY migrations/ ./migrations/
COPY pyproject.toml ./

# Create the data directory for SQLite (local dev)
RUN mkdir -p /app/data

# Expose the FastAPI port
EXPOSE 8000

# Health-check (used by docker-compose / orchestrators)
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
  CMD curl -sf http://localhost:8000/health || exit 1

# Default command — start FastAPI with uvicorn
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
