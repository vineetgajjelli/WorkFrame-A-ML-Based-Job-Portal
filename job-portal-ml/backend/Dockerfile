FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ARG PIP_DEFAULT_TIMEOUT=120
ARG PIP_RETRIES=10
ARG WORKFRAME_PIP_OFFLINE=0
ARG TARGETARCH

RUN --mount=type=cache,target=/root/.cache/pip \
    --mount=type=bind,target=/src \
    if [ "$WORKFRAME_PIP_OFFLINE" = "1" ]; then \
        python -m pip install --no-compile --no-index --no-cache-dir \
            --find-links "/src/wheelhouse/$TARGETARCH" -r /src/requirements.txt; \
    else \
        python -m pip install --no-compile --timeout "$PIP_DEFAULT_TIMEOUT" \
            --retries "$PIP_RETRIES" -r /src/requirements.txt; \
    fi \
    && useradd --system --uid 10001 app \
    && mkdir -p /app/private /app/artifacts /app/static /app/mail \
    && cp -R /src/config /src/ml_engine /src/portal /src/tests \
        /src/manage.py /src/pytest.ini /src/requirements.txt /app/ \
    && chown -R app /app

WORKDIR /app
USER app
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8002", "--workers", "2", "--timeout", "35"]
