#!/bin/sh
set -e

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "Applying database migrations..."
  python manage.py migrate --noinput
fi

if [ "${RUN_COLLECTSTATIC:-true}" = "true" ]; then
  echo "Collecting static files..."
  python manage.py collectstatic --noinput
fi

if [ "${RUN_SEED:-true}" = "true" ]; then
  echo "Seeding initial Dawa Village data..."
  python manage.py seed_dawa
fi

exec "$@"
