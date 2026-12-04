# Backend image in three stages:
#   build   — installs the Python packages into a virtualenv (pip and its caches stay here);
#   runtime — production: the virtualenv and the code, no compilers or dev tools, not root;
#   dev     — runtime plus tests and linters, for the local docker-compose.yml.

FROM python:3.12-slim AS build

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt


FROM python:3.12-slim AS runtime

# A fixed id, so the uploads volume keeps the right owner across rebuilds.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --no-create-home app \
    && mkdir -p /app/data/uploads \
    && chown -R app:app /app/data

COPY --from=build /opt/venv /opt/venv
COPY --chown=app:app . /app/backend

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
USER app
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=6 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

# One process on purpose: the Telegram bot and the scheduler run inside it.
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]


FROM runtime AS dev

USER root
COPY requirements.txt requirements-dev.txt /tmp/
# The tests write test.db into the working directory.
RUN pip install --no-cache-dir --disable-pip-version-check -r /tmp/requirements-dev.txt \
    && chown app:app /app
USER app
