#!/bin/sh
set -e

wait_for_db() {
  python - <<'PY'
import os, sys, time
import psycopg
for i in range(60):
    try:
        psycopg.connect(host=os.environ["POSTGRES_HOST"], port=os.environ.get("POSTGRES_PORT", "5432"),
                        dbname=os.environ.get("POSTGRES_DB", "unrealiq"), user=os.environ.get("POSTGRES_USER", "unrealiq"),
                        password=os.environ.get("POSTGRES_PASSWORD", ""), connect_timeout=3).close()
        sys.exit(0)
    except Exception as exc:
        print(f"waiting for database ({exc.__class__.__name__})", flush=True)
        time.sleep(2)
sys.exit("database not reachable")
PY
}

case "$1" in
  web)
    wait_for_db
    python manage.py migrate --noinput
    exec gunicorn config.wsgi:application \
      --bind 0.0.0.0:8000 \
      --workers "${GUNICORN_WORKERS:-3}" \
      --threads "${GUNICORN_THREADS:-2}" \
      --timeout 120 \
      --access-logfile - \
      --forwarded-allow-ips="*"
    ;;
  worker)
    wait_for_db
    exec celery -A config worker --loglevel=INFO --concurrency="${CELERY_CONCURRENCY:-2}" --max-tasks-per-child=200
    ;;
  manage)
    shift
    wait_for_db
    exec python manage.py "$@"
    ;;
  *)
    exec "$@"
    ;;
esac
