#!/bin/sh
# Apply db/ migrations (dbmate owns schema network), then Django's own, then serve.
set -eu
dbmate --wait up
python manage.py migrate --noinput
exec gunicorn pdam.wsgi:application --bind 0.0.0.0:8000 --workers "${GUNICORN_WORKERS:-3}" --access-logfile -
