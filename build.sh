#!/usr/bin/env bash
# Render build command for the OyaWork API.
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt
python manage.py collectstatic --no-input
# Prints the database host/user it will use (password hidden) and fails with the real reason if it can't connect.
python manage.py check_db
python manage.py migrate --no-input

# Optional admin account (Render's free plan has no shell for createsuperuser).
# Set ADMIN_PHONE_NUMBER + ADMIN_PASSWORD, deploy once, then you can remove them.
python manage.py ensure_admin
