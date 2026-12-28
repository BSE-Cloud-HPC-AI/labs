# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy==2.5.5",
#   "pandas==3.1.2",
#   "polars==2.2.0",
#   "duckdb==2.0.1",
#   "pyarrow==26.0.1",
#   "psutil==7.2.2",
# ]
# ///
"""L3: one data job, five ways, plus a parallel variant.

The job: a ledger of payments (account, amount in cents). For every account, report the number
of payments, the total, and the sum of squares (the mean and the spread come from those three).

    uv run job.py setup WORD NAME [--rows N]     make your ledger from a seed (the word on the board + your name)
    uv run job.py run METHOD [--workers W]       python | pandas | numpy | polars | duckdb | parallel
    uv run job.py info                           what this machine offers
    uv run job.py expect WORD NAME [--rows N]    the fingerprint a correct run must print (for the instructor)

Amounts are whole cents (integers), so every method must give the SAME answer to the last digit.
The run ends with a RESULT fingerprint; a method that disagrees with the setup fingerprint exits with code 3.
Normally you start it through ./lab.sh, which wraps it in bse-hpc-run.
"""
import argparse
import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("L3_DATA", HERE / "l3-data"))
PARQUET = DATA / "ledger.parquet"
STATE = DATA / "state.json"
K = 5000            # accounts
DEFAULT_ROWS = 10_000_000
MB_PER_MROWS = {"python": 130, "pandas": 100, "numpy": 100, "polars": 90, "duckdb": 40, "parallel": 160}  # measured peaks, rounded up


def cores():
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:
        return os.cpu_count() or 1


def seed_for(word, name):
    return int(hashlib.sha256(f"{word.strip().lower()}|{name.strip().lower()}".encode()).hexdigest()[:8], 16)


def make_ledger(word, name, rows):
    """Integer-only generation, so the same word and name give the same bytes on every machine."""
    import numpy as np
    rng = np.random.default_rng(seed_for(word, name))
    acct = rng.integers(0, K, rows, dtype=np.int32)
    u = rng.integers(1, 1000, rows, dtype=np.int64)
    v = rng.integers(1, 1000, rows, dtype=np.int64)
    amt = (u * v) // 10 + 1           # cents, skewed: many small payments, a few large
    return acct, amt


def reference(acct, amt):
    """The answer, computed one fixed way (exact: every partial sum is an integer below 2**53)."""
    import numpy as np
    n = np.bincount(acct, minlength=K).astype(np.int64)
    s = np.rint(np.bincount(acct, weights=amt, minlength=K)).astype(np.int64)
    q = np.rint(np.bincount(acct, weights=amt.astype(np.float64) ** 2, minlength=K)).astype(np.int64)
    return n, s, q


def digest(n, s, q):
    import numpy as np
    return hashlib.sha256(np.stack([n, s, q]).astype("<i8").tobytes()).hexdigest()


def fmt_top(n, s, q, k=3):
    import numpy as np
    out = []
    for a in np.argsort(-s)[:k]:
        mean = s[a] / n[a]
        sd = max(q[a] / n[a] - mean * mean, 0) ** 0.5
        out.append(f"  account {a:>4}: {n[a]:>6} payments, total {s[a] / 100:>12,.2f}, mean {mean / 100:>7.2f}, sd {sd / 100:>7.2f}")
    return "\n".join(out)


# ---------------------------------------------------------------- the five ways

def load_lists():
    import pyarrow.parquet as pq
    t = pq.read_table(PARQUET)
    return t.column("acct").to_pylist(), t.column("amt").to_pylist()


def m_python():
    t0 = time.perf_counter()
    acct, amt = load_lists()
    t1 = time.perf_counter()
    d = {}
    for a, x in zip(acct, amt):
        r = d.get(a)
        if r is None:
            d[a] = [1, x, x * x]
        else:
            r[0] += 1
            r[1] += x
            r[2] += x * x
    import numpy as np
    n = np.zeros(K, np.int64); s = np.zeros(K, np.int64); q = np.zeros(K, np.int64)
    for a, (c, t, sq) in d.items():
        n[a], s[a], q[a] = c, t, sq
    return (n, s, q), t1 - t0, time.perf_counter() - t1


def m_pandas():
    import numpy as np
    import pandas as pd
    t0 = time.perf_counter()
    df = pd.read_parquet(PARQUET)
    t1 = time.perf_counter()
    df["sq"] = df["amt"] * df["amt"]
    g = df.groupby("acct").agg(n=("amt", "size"), s=("amt", "sum"), q=("sq", "sum")).reindex(range(K), fill_value=0)
    res = tuple(g[c].to_numpy(np.int64) for c in ("n", "s", "q"))
    return res, t1 - t0, time.perf_counter() - t1


def m_numpy():
    import numpy as np
    import pyarrow.parquet as pq
    t0 = time.perf_counter()
    t = pq.read_table(PARQUET)
    acct = t.column("acct").to_numpy()
    amt = t.column("amt").to_numpy()
    t1 = time.perf_counter()
    res = reference(acct, amt)
    return res, t1 - t0, time.perf_counter() - t1


def m_polars():
    import numpy as np
    import polars as pl
    t0 = time.perf_counter()
    lf = pl.scan_parquet(PARQUET)
    t1 = time.perf_counter()      # lazy: nothing is read until collect(), so load is ~0 and the work shows below
    g = (lf.group_by("acct")
           .agg(pl.len().alias("n"), pl.col("amt").sum().alias("s"), (pl.col("amt") * pl.col("amt")).sum().alias("q"))
           .sort("acct").collect())
    full = np.zeros((3, K), np.int64)
    idx = g["acct"].to_numpy()
    for i, c in enumerate(("n", "s", "q")):
        full[i, idx] = g[c].to_numpy()
    return tuple(full), t1 - t0, time.perf_counter() - t1


def m_duckdb():
    import duckdb
    import numpy as np
    t0 = time.perf_counter()
    con = duckdb.connect()
    t1 = time.perf_counter()
    rows = con.execute(f"SELECT acct, count(*) n, sum(amt)::BIGINT s, sum(amt*amt)::BIGINT q "
                       f"FROM read_parquet('{PARQUET.as_posix()}') GROUP BY acct").fetchnumpy()
    full = np.zeros((3, K), np.int64)
    idx = rows["acct"].astype(np.int64)
    for i, c in enumerate(("n", "s", "q")):
        full[i, idx] = rows[c]
    return tuple(full), t1 - t0, time.perf_counter() - t1


# ---------------------------------------------------------------- the parallel variant (processes)

def _work(args):
    """Runs in a worker process: attach to the shared columns, aggregate a slice, return three small arrays."""
    names, rows, lo, hi, kernel = args
    import numpy as np
    from multiprocessing import shared_memory
    sa = shared_memory.SharedMemory(name=names[0])
    sb = shared_memory.SharedMemory(name=names[1])
    try:
        acct = np.ndarray((rows,), np.int32, buffer=sa.buf)[lo:hi]
        amt = np.ndarray((rows,), np.int64, buffer=sb.buf)[lo:hi]
        if kernel == "numpy":
            n, s, q = reference(acct, amt)
        else:
            n = [0] * K; s = [0] * K; q = [0] * K
            for a, x in zip(acct.tolist(), amt.tolist()):
                n[a] += 1; s[a] += x; q[a] += x * x
            n, s, q = (np.array(v, np.int64) for v in (n, s, q))
        return n, s, q
    finally:
        sa.close(); sb.close()


def m_parallel(workers, kernel):
    import multiprocessing as mp
    from multiprocessing import shared_memory
    import numpy as np
    import pyarrow.parquet as pq
    if os.path.isdir("/dev/shm"):      # Linux: shared memory lives here; a small /dev/shm (Docker default 64 MB) kills the run
        st = os.statvfs("/dev/shm")
        have = st.f_bavail * st.f_frsize
        if have < json.loads(STATE.read_text())["rows"] * 12 * 1.1:
            sys.exit(f"job: /dev/shm has only {have / 2**20:.0f} MB free, the parallel variant needs about "
                     f"{json.loads(STATE.read_text())['rows'] * 12 * 1.1 / 2**20:.0f} MB. In Docker add --shm-size 1g; on a laptop, tell a captain.")
    t0 = time.perf_counter()
    t = pq.read_table(PARQUET)
    acct = t.column("acct").to_numpy()
    amt = t.column("amt").to_numpy()
    rows = len(acct)
    sa = shared_memory.SharedMemory(create=True, size=acct.nbytes)
    sb = shared_memory.SharedMemory(create=True, size=amt.nbytes)
    try:
        np.ndarray(acct.shape, acct.dtype, buffer=sa.buf)[:] = acct
        np.ndarray(amt.shape, amt.dtype, buffer=sb.buf)[:] = amt
        del acct, amt, t
        t1 = time.perf_counter()
        cuts = [rows * i // workers for i in range(workers + 1)]
        jobs = [((sa.name, sb.name), rows, cuts[i], cuts[i + 1], kernel) for i in range(workers)]
        with mp.get_context("spawn").Pool(workers) as pool:
            parts = pool.map(_work, jobs)
        t2 = time.perf_counter()
        res = tuple(sum(p[i] for p in parts) for i in range(3))
        t3 = time.perf_counter()
    finally:
        sa.close(); sa.unlink(); sb.close(); sb.unlink()
    print(f"phases: serial before {t1 - t0:.2f} s (read + copy to shared memory) | "
          f"parallel region {t2 - t1:.2f} s (start {workers} workers + compute) | serial after {t3 - t2:.3f} s (merge)")
    return res, t1 - t0, t3 - t1


# ---------------------------------------------------------------- driver

def watchdog(seconds):
    def stop():
        print(f"\njob: time limit of {seconds} s reached, stopping (exit 124). A valid result: record it, use fewer rows.", flush=True)
        os._exit(124)
    t = threading.Timer(seconds, stop)
    t.daemon = True
    t.start()


def state():
    if not STATE.exists():
        sys.exit("job: no ledger yet. Run:  ./lab.sh setup WORD YOURNAME   (WORD is on the board)")
    return json.loads(STATE.read_text())


def cmd_info(_):
    import psutil
    vm = psutil.virtual_memory()
    print(f"python {sys.version.split()[0]} | cores usable {cores()} (logical {os.cpu_count()}, physical {psutil.cpu_count(logical=False)}) | "
          f"RAM {vm.total / 2**30:.1f} GiB, available {vm.available / 2**30:.1f} GiB")


def cmd_setup(a):
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq
    acct, amt = make_ledger(a.word, a.name, a.rows)
    n, s, q = reference(acct, amt)
    dg = digest(n, s, q)
    DATA.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"acct": acct, "amt": amt}), PARQUET)
    STATE.write_text(json.dumps({"word": a.word.lower(), "name": a.name.lower(), "rows": a.rows, "accounts": K,
                                 "digest": dg, "sig": dg[:8]}))
    print(f"setup: {a.rows:,} payments for '{a.name.lower()}' (word '{a.word.lower()}') written to {PARQUET.relative_to(HERE) if PARQUET.is_relative_to(HERE) else PARQUET} "
          f"({PARQUET.stat().st_size / 2**20:.0f} MB)")
    print(f"setup: your fingerprint is sig={dg[:8]}")
    cmd_info(a)


def cmd_expect(a):
    acct, amt = make_ledger(a.word, a.name, a.rows)
    print(digest(*reference(acct, amt))[:8])


def cmd_run(a):
    import psutil
    st = state()
    method = a.method
    per = 80 if (method == "parallel" and a.kernel == "numpy") else MB_PER_MROWS[method]
    need = per * st["rows"] / 1e6
    avail = psutil.virtual_memory().available / 2**20
    if need > avail * 0.8 and not a.force:
        sys.exit(f"job: {method} at {st['rows']:,} rows needs about {need:.0f} MB and only {avail:.0f} MB is available. "
                 f"Close other programs, or use fewer rows (./lab.sh setup ... with L3_ROWS=2000000). Override: --force")
    watchdog(a.time_limit)
    workers = a.workers or cores()
    print(f"job: {method}" + (f" ({workers} workers, {a.kernel} kernel)" if method == "parallel" else "") +
          f" | {st['rows']:,} payments, {K:,} accounts | sig {st['sig']}", flush=True)
    t0 = time.perf_counter()
    if method == "parallel":
        res, load, comp = m_parallel(workers, a.kernel)
    else:
        res, load, comp = {"python": m_python, "pandas": m_pandas, "numpy": m_numpy,
                           "polars": m_polars, "duckdb": m_duckdb}[method]()
    total = time.perf_counter() - t0
    dg = digest(*res)
    print(f"inside the job: load {load:.2f} s | compute {comp:.2f} s | total {total:.2f} s (total also counts importing the libraries; uv and Python start-up are outside it)")
    print("busiest accounts:\n" + fmt_top(*res))
    ok = dg == st["digest"]
    print(f"RESULT sha256={dg[:16]} {'(matches your setup)' if ok else '(DOES NOT match your setup)'}")
    sys.exit(0 if ok else 3)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup"); s.add_argument("word"); s.add_argument("name")
    s.add_argument("--rows", type=int, default=DEFAULT_ROWS); s.set_defaults(f=cmd_setup)
    e = sub.add_parser("expect"); e.add_argument("word"); e.add_argument("name")
    e.add_argument("--rows", type=int, default=DEFAULT_ROWS); e.set_defaults(f=cmd_expect)
    i = sub.add_parser("info"); i.set_defaults(f=cmd_info)
    r = sub.add_parser("run"); r.add_argument("method", choices=list(MB_PER_MROWS))
    r.add_argument("--workers", type=int, default=0, help="parallel only: worker processes (default: all cores)")
    r.add_argument("--kernel", choices=["python", "numpy"], default="python", help="parallel only: what each worker runs")
    r.add_argument("--time-limit", type=int, default=240)
    r.add_argument("--force", action="store_true"); r.set_defaults(f=cmd_run)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
