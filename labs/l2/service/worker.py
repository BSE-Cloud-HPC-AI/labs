"""tally worker: every 2 seconds, builds a batch in memory and stores one reading."""
import os
import platform
import random
import time

import psycopg

HOST = os.environ["DB_HOST"]
BATCH_MB = int(os.environ.get("BATCH_MB", "64"))
DSN = (f"host={HOST} dbname={os.environ['DB_NAME']} user={os.environ['DB_USER']} "
       f"password={os.environ['DB_PASSWORD']} connect_timeout=3")

print(f"worker: starting on {platform.machine()} with {os.cpu_count()} cpus, "
      f"database host is {HOST!r}, batch is {BATCH_MB} MB", flush=True)
db = psycopg.connect(DSN, autocommit=True)
try:
    db.execute("CREATE TABLE IF NOT EXISTS readings "
               "(id serial PRIMARY KEY, ts timestamptz DEFAULT now(), value int)")
except psycopg.Error:
    pass  # the api and the worker start together; the other one created it first
n = 0
while True:
    batch = bytearray(b"\x01") * (BATCH_MB * 1024 * 1024)  # really touches the memory
    value = sum(batch[::4096]) + random.randint(0, 9)
    db.execute("INSERT INTO readings (value) VALUES (%s)", (value,))
    n += 1
    print(f"worker: batch {n} stored", flush=True)
    del batch
    time.sleep(2)
