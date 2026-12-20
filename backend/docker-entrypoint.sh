#!/bin/sh
# Runs before the backend's main command (see Dockerfile / docker-compose).
set -e

echo "Applying database migrations..."
python manage.py migrate --noinput

if [ "${SEED_DEMO:-false}" = "true" ]; then
  # Idempotent: does nothing if the demo users already exist.
  python manage.py seed_demo
fi

exec "$@"
