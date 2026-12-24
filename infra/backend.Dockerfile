# syntax=docker/dockerfile:1
# Build context: repository root. Multi-stage, locked dependencies, non-root runtime user.
FROM python:3.12-slim AS build
WORKDIR /build
COPY backend/requirements.lock ./requirements.lock
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r requirements.lock

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/opt/venv/bin:$PATH" \
    UNAR_SAMPLES_DIR=/app/samples
# /data/mail: where capture-mode email is written (a volume in Compose). Owned by the runtime user so a fresh named
# volume inherits a directory the non-root process can write.
RUN useradd --create-home --uid 10001 unar && mkdir -p /data/mail && chown unar:unar /data/mail
COPY --from=build /opt/venv /opt/venv
WORKDIR /app/backend
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./alembic.ini
COPY samples/unar-synthetic-200.csv samples/unar-scenario-*.csv /app/samples/
USER unar
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=6 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live',timeout=2).status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
