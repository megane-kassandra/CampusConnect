#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py collectstatic --noinput -v0
if [ -n "$ADMIN_EMAIL" ] && [ -n "$ADMIN_PASSWORD" ]; then python manage.py seed_admin; fi
exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8081} --workers ${WEB_CONCURRENCY:-2} --timeout 60 --access-logfile - --log-level warning
