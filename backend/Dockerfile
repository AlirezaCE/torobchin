FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# production dependencies only (pytest etc. live in requirements-dev.txt)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# unprivileged runtime user; the code stays root-owned (read-only for the app)
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin app

COPY . .

USER app

EXPOSE 8000

# 3 worker processes x 8 threads. Each worker keeps its own in-memory catalog;
# the shared cache (a PostgreSQL table, see `manage.py createcachetable`) holds
# a version number so every worker rebuilds it when prices change.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--threads", "8", "--timeout", "60"]
