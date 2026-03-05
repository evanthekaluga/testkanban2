import os
import time
import psycopg2
from urllib.parse import urlparse

raw = os.environ["DATABASE_URL"]
timeout = int(os.environ.get("DB_WAIT_TIMEOUT", "60"))

u = urlparse(raw)
dsn = f"dbname={u.path.lstrip('/')} user={u.username} password={u.password} host={u.hostname} port={u.port or 5432}"

start = time.time()
while True:
    try:
        conn = psycopg2.connect(dsn)
        conn.close()
        break
    except Exception:
        if time.time() - start > timeout:
            raise
        time.sleep(1)
