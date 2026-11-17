#!/usr/bin/env bash
# Render build command for the API
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py createcachetable

# One-time admin creation on hosts without a shell (Render free plan).
# Set DJANGO_SUPERUSER_USERNAME / _EMAIL / _PASSWORD in the Render dashboard (never in
# the code), deploy once, then DELETE those three variables. If the user exists, nothing changes.
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --no-input || echo "Admin already exists; skipped."
fi
