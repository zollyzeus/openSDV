# syntax=docker/dockerfile:1
# Multi-stage build: separate builder (with dev tools) from the lean runtime image.

# ── Stage 1: builder ─────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build
COPY pyproject.toml .
COPY opensdv/ opensdv/

RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir build \
 && python -m build --wheel --outdir /dist .


# ── Stage 2: runtime ─────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

# Non-root user for security hardening
RUN addgroup --system --gid 1001 opensdv \
 && adduser  --system --uid 1001 --ingroup opensdv --no-create-home opensdv

WORKDIR /app

# Install the wheel built in stage 1, then drop pip
COPY --from=builder /dist/*.whl /tmp/wheels/
RUN pip install --no-cache-dir /tmp/wheels/*.whl \
 && rm -rf /tmp/wheels

# Runtime data directory owned by the service account
RUN mkdir -p /data && chown opensdv:opensdv /data

USER opensdv

ENV OPENSDV_RUNTIME=/data
ENV PYTHONUNBUFFERED=1

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/api/v1/health')" || exit 1

ENTRYPOINT ["python3", "-m", "opensdv", "serve"]
CMD ["--port", "8080", "--host", "0.0.0.0"]
