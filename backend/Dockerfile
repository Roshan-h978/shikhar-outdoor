# Shikhar Outdoor API (Django + gunicorn). Used by docker-compose.yml at the repo root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# psycopg2-binary, argon2-cffi and pillow ship wheels: no compiler needed.
# postgresql-client gives pg_isready for the start-up wait.
RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql-client \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Static files (Django admin CSS/JS) are baked into the image and served by WhiteNoise.
# collectstatic needs settings to load, so it gets throwaway values here only.
RUN SECRET_KEY=$(head -c 48 /dev/urandom | base64 | tr -d "\n") DATABASE_URL=postgresql://build@localhost/build \
    python manage.py collectstatic --no-input

# Never run as root.
RUN useradd --create-home --uid 10001 shikhar && chown -R shikhar /app
USER shikhar

EXPOSE 8000
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD ["gunicorn", "shikharOutdoor.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "--timeout", "60", "--access-logfile", "-"]
