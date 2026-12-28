# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy",
#   "pandas",
#   "scikit-learn",
#   "xgboost-cpu; sys_platform != 'darwin'",
#   "xgboost; sys_platform == 'darwin'",
#   "psutil",
#   "memory_profiler",
# ]
# ///
"""A resource stress test: one workload that eats memory and cores on purpose.

Based on the 2025 BSE workshop script. The science is unchanged, the interface is new.

What it does, in order:
  1. builds a table of ROWS x 6 random "economic indicators" (about 56 bytes per row)
  2. computes the distance between every pair of the first PAIR_N rows (PAIR_N squared numbers)
  3. trains an XGBoost model with TREES trees on all cores
  4. reports peak memory and time

How to set the size. Each setting can come from a flag, an environment variable, or the
built-in default, in that order of priority (flag wins):

  flag         environment variable   default      what it controls
  --rows       N_SAMPLES              7,000,000    rows of the table (memory and time grow in a straight line)
  --pair-n     PAIR_N                 15,000       rows in the distance matrix (memory grows with the SQUARE)
  --trees      N_TREES                10,000       trees in the model (time grows in a straight line)
  --max-bin    MAX_BIN                256          resolution of the tree splits
  --threads    L1_THREADS             0 (all)     cores to use; 1 shows what one core does
  --word       L1_WORD                (none)       the class word from the board: it seeds the random numbers, so
                                                    the RESULT line at the end depends on the word and the size

Run it with:   uv run ml_pipeline.py --rows 1000000 --pair-n 3000 --trees 100

Two safety nets, because the defaults would use several GB and run for hours:
  --force        start even if the size looks too big for the memory this process may use
  --time-limit   stop after this many seconds (exit code 124) instead of grinding on
"""
import argparse
import hashlib
import os
import sys
import threading
import time


def env_int(name: str, default: int) -> int:
    """Read an integer environment variable. Accepts 7_000_000 and 7,000,000 as well as 7000000."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw.replace("_", "").replace(",", ""))


def num(text: str) -> int:
    return int(text.replace("_", "").replace(",", ""))


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="Stress-test workload for L1. Flags override environment variables, which override defaults.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--rows", type=num, default=env_int("N_SAMPLES", 7_000_000),
                   help="rows in the table (env: N_SAMPLES)")
    p.add_argument("--pair-n", type=num, default=env_int("PAIR_N", 15_000),
                   help="rows used for the pairwise distance matrix (env: PAIR_N)")
    p.add_argument("--trees", type=num, default=env_int("N_TREES", 10_000),
                   help="trees in the XGBoost model (env: N_TREES)")
    p.add_argument("--max-bin", type=num, default=env_int("MAX_BIN", 256),
                   help="XGBoost histogram bins (env: MAX_BIN)")
    p.add_argument("--word", default=os.environ.get("L1_WORD", ""),
                   help="the class word from the board; seeds the data (env: L1_WORD)")
    p.add_argument("--threads", type=int, default=env_int("L1_THREADS", 0), metavar="N",
                   help="use at most N cores in the distance step and the model; 0 means all (env: L1_THREADS)")
    p.add_argument("--time-limit", type=num, default=0, metavar="SECONDS",
                   help="stop with exit code 124 after this many seconds; 0 means no limit")
    p.add_argument("--force", action="store_true",
                   help="run even if the estimated memory is more than the process may use")
    return p.parse_args(argv)


# Rough memory model, measured on the course machine in December 2026 (peak resident memory, 1M to 5M rows,
# pair_n = rows / 250, 100 trees). Peak memory is about
#     BASE + rows * BYTES_PER_ROW + pair_n**2 * BYTES_PER_CELL
# (the distance matrix is 8 bytes per cell and scikit-learn briefly needs about as much again).
# It is a guide for choosing sizes, not a promise: it overshoots a little below 3M rows and is close above.
BASE_MIB = 250
BYTES_PER_ROW = 160
BYTES_PER_CELL = 14


def estimated_peak_bytes(rows: int, pair_n: int) -> int:
    return BASE_MIB * 2**20 + rows * BYTES_PER_ROW + pair_n * pair_n * BYTES_PER_CELL


def memory_budget_bytes():
    """The memory this process may really use: the smaller of free RAM and any container limit."""
    import psutil
    budget = psutil.virtual_memory().available
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            raw = open(path).read().strip()
        except OSError:
            continue
        if raw.isdigit() and int(raw) < 2**60:
            budget = min(budget, int(raw))
    return budget


def word_seed(word: str) -> int:
    """The random seed for a class word. No word keeps the original seed, 42."""
    word = word.strip().lower()
    return int(hashlib.sha256(f"l1|{word}".encode()).hexdigest()[:8], 16) if word else 42


SCALE = 10_000   # table values are rounded to 1/10,000 before they are summed, so the sums are exact integers
CHUNK = 1_000_000


def column_sum(values) -> int:
    """Exact integer sum of round(values * SCALE), in chunks so it adds no noticeable memory."""
    import numpy as np
    total = 0
    for i in range(0, len(values), CHUNK):
        total += int(np.rint(np.asarray(values[i:i + CHUNK]) * SCALE).astype(np.int64).sum())
    return total


def fingerprint(word: str, rows: int, pair_n: int, sums, max_distance: float) -> str:
    """The RESULT signature: depends on the word, the size, the table and the distance step, not on the machine.
    Not on R2: XGBoost's last digits can differ between CPUs, and R2 is printed on its own line instead."""
    text = f"{word.strip().lower()}|{rows}|{pair_n}|{','.join(str(x) for x in sums)}|{max_distance:.1f}"
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def start_watchdog(seconds: int):
    def stop():
        print(f"\n[!] Time limit of {seconds} s reached. Stopping on purpose (exit code 124).", flush=True)
        os._exit(124)
    t = threading.Timer(seconds, stop)
    t.daemon = True
    t.start()


def main(args):
    import numpy as np
    import pandas as pd
    import psutil
    from sklearn.metrics import r2_score
    from sklearn.metrics.pairwise import pairwise_distances
    from sklearn.model_selection import train_test_split

    N_SAMPLES, PAIR_N, N_TREES, MAX_BIN = args.rows, args.pair_n, args.trees, args.max_bin
    NJOBS = args.threads if args.threads > 0 else -1

    np.random.seed(word_seed(args.word))
    t0 = time.time()
    cores = psutil.cpu_count(logical=True)
    ram = psutil.virtual_memory().total / 2**30
    usable = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else cores
    print(f"[‼] {cores} logical cores ({usable} usable by this process) | {ram:.1f} GB RAM")
    print(f"[=] rows={N_SAMPLES:,}  pair_n={PAIR_N:,}  trees={N_TREES:,}  max_bin={MAX_BIN}")

    # 1) Big-ish DataFrame ----------------------------------------------------
    t = time.time()
    print(f"[+] Generating {N_SAMPLES:,}x6 DataFrame (~{N_SAMPLES * 6 * 8 / 2**30:.2f} GB)…", flush=True)
    df = pd.DataFrame({
        'interest':     np.random.uniform(0.5, 5.0,  N_SAMPLES),
        'inflation':    np.random.uniform(1.0, 4.0,  N_SAMPLES),
        'unemployment': np.random.uniform(3.0, 10.0, N_SAMPLES),
        'rand1':        np.random.randn(N_SAMPLES),
        'rand2':        np.random.randn(N_SAMPLES),
        'rand3':        np.random.randn(N_SAMPLES),
    })

    # 2) Vectorised target column (no Python loop) ----------------------------
    df['gdp'] = (3
                 - 0.5*df['interest']
                 - 0.4*df['inflation']
                 - 0.6*df['unemployment']
                 + np.random.normal(0, 0.5, size=N_SAMPLES))
    sums = [column_sum(df[c].to_numpy()) for c in df.columns]
    print(f"    step took {time.time()-t:.1f} s", flush=True)

    # 3) Brutal pairwise distance chunk (embarrassingly parallel) ------------
    t = time.time()
    print(f"[+] pairwise_distances on {PAIR_N:,} rows (~{PAIR_N * PAIR_N * 8 / 2**30:.2f} GB work)…", flush=True)
    d = pairwise_distances(
        df[['interest', 'inflation', 'unemployment']].iloc[:PAIR_N],
        metric='euclidean',
        n_jobs=NJOBS
    )
    max_distance = float(d.max())
    print(f"    max distance = {max_distance:.2f}")
    del d
    print(f"    step took {time.time()-t:.1f} s", flush=True)

    # 4) Heavy XGBoost that scales with threads -------------------------------
    t = time.time()
    X = df[['interest', 'inflation', 'unemployment']]
    y = df['gdp']
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42)

    print(f"[+] Training XGBRegressor({N_TREES} trees, 'hist', n_jobs=-1)…", flush=True)
    try:
        from xgboost import XGBRegressor
        model = XGBRegressor(
            n_estimators=N_TREES,
            tree_method='hist',      # flip to 'gpu_hist' if GPU present
            max_bin=MAX_BIN,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            n_jobs=NJOBS,
            verbosity=0
        )
    except Exception as e:  # on a Mac without OpenMP the XGBoost wheel does not load; the job stays the same
        print(f"[!] XGBoost did not load ({type(e).__name__}); on a Mac, 'brew install libomp' fixes it. "
              "Using scikit-learn's gradient boosting instead: same job, different library, so seconds differ.", flush=True)
        from sklearn.ensemble import HistGradientBoostingRegressor
        model = HistGradientBoostingRegressor(max_iter=N_TREES, learning_rate=0.1, max_bins=min(MAX_BIN, 255))
    model.fit(X_tr, y_tr)
    print(f"    R² = {r2_score(y_te, model.predict(X_te)):.4f}")
    print(f"    step took {time.time()-t:.1f} s")

    print(f"[✓] Main workload finished in {time.time()-t0:.1f} s")
    print(f"RESULT word={args.word.strip().lower() or '-'} rows={N_SAMPLES} pair_n={PAIR_N} "
          f"sig={fingerprint(args.word, N_SAMPLES, PAIR_N, sums, max_distance)}", flush=True)


if __name__ == "__main__":
    args = parse_args()
    if args.threads > 0:  # must be set before numpy and scikit-learn load their thread pools
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[var] = str(args.threads)

    est = estimated_peak_bytes(args.rows, args.pair_n)
    budget = memory_budget_bytes()
    print(f"[=] memory this run may use: {budget / 2**30:.1f} GiB | estimated need: {est / 2**30:.1f} GiB")
    if est > 0.7 * budget:
        if not args.force:
            print("[x] Too big for this machine right now, so I did not start. Nothing was changed.\n"
                  "    Use a smaller --rows or --pair-n, or add --force if you are inside a memory-limited box.")
            sys.exit(2)
        print("[!] --force given: running past the safe size on purpose.")

    if args.time_limit > 0:
        start_watchdog(args.time_limit)

    from memory_profiler import memory_usage
    t_start = time.time()
    peak = memory_usage(proc=(main, (args,)), max_usage=True)
    print(f"[+] Peak RSS {peak:.0f} MiB")
    print(f"[+] Total script time {time.time()-t_start:.1f} s")
