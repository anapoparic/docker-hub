#!/bin/sh
set -e

echo "Applying database migrations..."
python manage.py migrate --noinput

echo "Creating superadmin if needed..."
python manage.py setup_superadmin

echo "Collecting static files..."
python manage.py collectstatic --noinput

echo "Setup is ready!"

exec "$@"
