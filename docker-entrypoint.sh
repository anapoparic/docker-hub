#!/bin/sh
set -e

echo "Creating registry token keys if needed..."
python manage.py generate_registry_keys

echo "Applying database migrations..."
python manage.py migrate --noinput

echo "Creating superadmin if needed..."
python manage.py setup_superadmin

echo "Collecting static files..."
python manage.py collectstatic --noinput

echo "Setup is ready!"

exec "$@"
