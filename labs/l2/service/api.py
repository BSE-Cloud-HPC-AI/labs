"""tally api: connects to the database once at start, serves /health and /stats."""
import json
import os
import platform
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import psycopg

HOST = os.environ["DB_HOST"]
PORT = int(os.environ.get("APP_PORT", "8000"))
GROUP = os.environ.get("GROUP", "?")
DSN = (f"host={HOST} dbname={os.environ['DB_NAME']} user={os.environ['DB_USER']} "
       f"password={os.environ['DB_PASSWORD']} connect_timeout=3")
started = time.time()

print(f"api: starting on {platform.machine()} with {os.cpu_count()} cpus, database host is {HOST!r}", flush=True)
db = psycopg.connect(DSN, autocommit=True)  # no retry, on purpose: fail fast
try:
    db.execute("CREATE TABLE IF NOT EXISTS readings "
               "(id serial PRIMARY KEY, ts timestamptz DEFAULT now(), value int)")
except psycopg.Error:
    pass  # the api and the worker start together; the other one created it first
print(f"api: connected, listening on :{PORT}", flush=True)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body = {"ok": True}
        elif self.path == "/stats":
            rows, last = db.execute("SELECT count(*), max(ts) FROM readings").fetchone()
            body = {"group": GROUP, "rows": rows, "last": str(last),
                    "api_uptime_s": round(time.time() - started, 1)}
        else:
            self.send_error(404)
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        print("api: " + fmt % args, flush=True)


HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
