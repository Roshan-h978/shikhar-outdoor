#!/bin/sh
# Runs before the API starts in Docker: wait for PostgreSQL, then bring the schema up to date.
set -e

echo "Waiting for PostgreSQL..."
i=0
until pg_isready -d "$DATABASE_URL" -q; do
  i=$((i + 1))
  if [ "$i" -ge 60 ]; then echo "PostgreSQL did not answer in 60 s." >&2; exit 1; fi
  sleep 1
done

python manage.py migrate --no-input
python manage.py createcachetable

exec "$@"
