#!/usr/bin/env sh
set -e

python scripts/wait_for_db.py

flask --app app.app:app db upgrade
python -c "from app import create_app, seed_defaults; app=create_app(); app.app_context().push(); seed_defaults(); print('seed ok')"

exec gunicorn -b 0.0.0.0:8000 "app.app:app"
