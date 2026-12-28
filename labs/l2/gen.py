"""Lab 2 generator: writes one group's broken compose project and the "accidental" big file.

    python gen.py GROUP CODE [--out compose] [--scratch shrink/scratch]

GROUP is your group's name and CODE is the project code on your group's card (six characters,
for example 7K3-M2Q). The same GROUP and CODE always give the same project. The code is issued
by the instructor in the room, one per group; a code that does not belong to the group name is
refused. This script writes compose.yml, .env, app.env and api.env, and one large random file of
a group-specific name and size. It does not say what is broken: finding that is the lab.

Standard library only; ./lab.sh setup runs it inside a Python container.
"""
import argparse
import hashlib
import os
import re

FAULTS = ["port", "order", "volume", "hostname", "memory"]
PG_IMAGE = "postgres:16.15-alpine"
JUNK_NAMES = ["model_checkpoint_v3.bin", "old_export_2023.csv.bak", "embeddings_full.npy",
              "dump_prod_backup.sql.gz", "survey_raw_2022.parquet.old", "notebook_outputs.tar"]
APP_PORTS = [3000, 5000, 8000]
MEM_BAD = [40, 48, 56]
JUNK_MB = list(range(160, 310, 10))
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PAYLOAD_BITS = 18


def norm(group):
    g = re.sub(r"[^a-z0-9-]+", "-", group.strip().lower()).strip("-")
    if not g:
        raise SystemExit("gen: the group name needs at least one letter or digit")
    return g


def _check(group, payload):
    h = hashlib.sha256(f"l2|{group}|{payload}".encode()).digest()
    return int.from_bytes(h[:2], "big") & 0xFFF


def decode(group, code):
    """Turn a project code into the knobs of the project. Raises SystemExit on a bad code."""
    g = norm(group)
    c = re.sub(r"[-\s]", "", code).upper().translate(str.maketrans("OIL", "011"))
    if len(c) != 6 or any(ch not in ALPHABET for ch in c):
        raise SystemExit("gen: the project code is six characters, like 7K3-M2Q (check the card)")
    n = 0
    for ch in c:
        n = n * 32 + ALPHABET.index(ch)
    payload, chk = n & ((1 << PAYLOAD_BITS) - 1), n >> PAYLOAD_BITS
    if chk != _check(g, payload):
        raise SystemExit(f"gen: code {code} does not match group name '{g}'. "
                         "Check both against the card (the name is written in lower case).")
    out, shift = [], 0
    for bits in (3, 1, 1, 1, 1, 2, 2, 3, 4):
        out.append((payload >> shift) & ((1 << bits) - 1))
        shift += bits
    omit, pv, ov, vv, hv, api, mem, jn, jm = out
    if omit > 4 or api > 2 or mem > 2 or jn > 5 or jm > 14:
        raise SystemExit("gen: that code is not valid for this lab")
    app_port = APP_PORTS[api]
    return {
        "group": g, "code": f"{c[:3]}-{c[3:]}", "omit": omit, "app_port": app_port,
        "port": "reversed" if (pv == 0 or app_port == 8000) else "stale",
        "order": ["nohealth", "nocondition"][ov],
        "volume": ["anonymous", "parent"][vv],
        "hostname": ["api", "worker"][hv],
        "worker_mem_bad": MEM_BAD[mem],
        "junk_name": JUNK_NAMES[jn], "junk_mb": JUNK_MB[jm],
    }


def files(p):
    """Return {filename: text}: the project as the group receives it."""
    on = lambda f: FAULTS.index(f) != p["omit"]  # noqa: E731
    g, ap = p["group"], p["app_port"]

    # --- ports
    if on("port") and p["port"] == "reversed":
        port_map = f"127.0.0.1:{ap}:8080"
    elif on("port"):
        port_map = "127.0.0.1:8080:8000"
    else:
        port_map = f"127.0.0.1:8080:{ap}"

    # --- database: volume and healthcheck
    healthcheck = (
        "    healthcheck:\n"
        '      test: ["CMD-SHELL", "pg_isready -U lab -d tally"]\n'
        "      interval: 2s\n"
        "      timeout: 3s\n"
        "      retries: 15\n")
    use_health = not (on("order") and p["order"] == "nohealth")
    db_volumes = ""
    if on("volume") and p["volume"] == "anonymous":
        top_volumes = ""
    else:
        target = "/var/lib/postgresql" if on("volume") else "/var/lib/postgresql/data"
        db_volumes = f"    volumes:\n      - pgdata:{target}\n"
        top_volumes = "\nvolumes:\n  pgdata:\n"

    # --- api start order
    if on("order"):
        api_depends = "    depends_on:\n      - db\n"
    else:
        api_depends = "    depends_on:\n      db:\n        condition: service_healthy\n"
    worker_depends = (api_depends if not use_health else
                      "    depends_on:\n      db:\n        condition: service_healthy\n")

    # --- worker hostname override
    worker_host = "localhost" if on("hostname") and p["hostname"] == "worker" else "db"
    worker_env = f"    environment:\n      DB_HOST: {worker_host}\n"

    compose = f"""# tally: a small api, a worker that stores a reading every 2 s, and a postgres database.
name: l2-{g}

services:
  db:
    image: {PG_IMAGE}
    environment:
      POSTGRES_USER: lab
      POSTGRES_PASSWORD: lab-only-not-a-secret
      POSTGRES_DB: tally
{db_volumes}{healthcheck if use_health else ""}    mem_limit: 256m

  api:
    build: ../service
    image: tally-svc:l2
    env_file:
      - app.env
      - api.env
    environment:
      APP_PORT: ${{APP_PORT}}
    ports:
      - "{port_map}"
{api_depends}    mem_limit: 128m

  worker:
    build: ../service
    image: tally-svc:l2
    command: python worker.py
    env_file: app.env
{worker_env}{worker_depends}    restart: on-failure:5
    mem_limit: ${{WORKER_MEM}}
    memswap_limit: ${{WORKER_MEM}}
{top_volumes}"""

    worker_mem = f"{p['worker_mem_bad']}m" if on("memory") else "192m"
    dotenv = f"APP_PORT={ap}\nWORKER_MEM={worker_mem}\n"
    db_host = "database" if on("hostname") and p["hostname"] == "api" else "db"
    app_env = (f"DB_NAME=tally\nDB_USER=lab\n"
               f"DB_PASSWORD=lab-only-not-a-secret\nBATCH_MB=64\nGROUP={g}\nPLAN={p['code']}\n")
    return {"compose.yml": compose, ".env": dotenv, "app.env": app_env,
            "api.env": f"DB_HOST={db_host}\n"}


def write_junk(p, scratch):
    os.makedirs(scratch, exist_ok=True)
    path = os.path.join(scratch, p["junk_name"])
    left = p["junk_mb"] * 1024 * 1024
    with open(path, "wb") as f:
        while left > 0:
            n = min(left, 8 * 1024 * 1024)
            f.write(os.urandom(n))
            left -= n
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("group")
    ap.add_argument("code")
    ap.add_argument("--out", default="compose")
    ap.add_argument("--scratch", default="shrink/scratch")
    ap.add_argument("--no-junk", action="store_true")
    a = ap.parse_args()
    p = decode(a.group, a.code)
    os.makedirs(a.out, exist_ok=True)
    for name, text in files(p).items():
        with open(os.path.join(a.out, name), "w") as f:
            f.write(text)
    if not a.no_junk:
        write_junk(p, a.scratch)
    print(f"gen: project for group '{p['group']}' written to {a.out}/")


if __name__ == "__main__":
    main()
