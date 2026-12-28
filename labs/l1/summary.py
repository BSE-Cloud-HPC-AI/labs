"""Print your bse-hpc-run log as a table. Reads the log, changes nothing.

    ./lab.sh table        (or ./box.sh table for the box)
"""
import json
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "hpc-runs.jsonl"
MIB = 2**20
GIB = 2**30
rows = []
first = None
for line in open(path):
    if not line.strip():
        continue
    r = json.loads(line)
    first = first or r
    note = r.get("note") or ""
    if not note.startswith("L1"):
        continue
    n = re.search(r"rows=(\d+)", note)
    nrows = int(n.group(1)) if n else None
    size = re.search(r"size=(\w+)", note)
    cores = re.search(r"cores=(\w+)", note)
    ncores = cores.group(1) if cores else "all"
    label = (size.group(1) if size else "box").strip() + ("" if ncores == "all" else f" {ncores} core(s)")
    swap = None
    if r.get("swap_used_peak_bytes") is not None and r.get("swap_used_start_bytes") is not None:
        swap = (r["swap_used_peak_bytes"] - r["swap_used_start_bytes"]) / MIB
    busy = r["cpu_seconds"] / r["wall_seconds"] if r.get("cpu_seconds") and r["wall_seconds"] else None
    code = r["exit_code"]
    wd = r.get("watchdog") or {}
    if wd.get("stopped"):
        res = "STOPPED " + {"memory-floor": "(memory)", "swap-growth": "(swap)", "time-limit": "(time)"}.get(wd["reason"], "")
    elif code == 0:
        res = "ok"
    elif r.get("killed_by_signal") == "SIGKILL":
        res = "KILLED"
    else:
        res = f"exit {code}"
    per_m = r["wall_seconds"] / (nrows / 1e6) if nrows and code == 0 and not wd.get("stopped") else None
    peak = max(r["peak_rss_tree_bytes"], r.get("peak_rss_kernel_bytes") or 0) / MIB
    rows.append((r["seq"], f"{label} {nrows / 1e6:g}M" if nrows else label, r["wall_seconds"], per_m, peak, swap, busy, res))

if not rows:
    sys.exit("No L1 runs in " + path + " yet. Do a run first: ./lab.sh run small")
tags = ",".join(first.get("env_tags") or []) or "none"
print(f"machine: {first['hostname']} | {first['cores_logical']} logical cores | "
      f"{first['ram_total_bytes'] / GIB:.1f} GiB RAM seen here | tags: {tags}")
print(f"{'#':>3}  {'run':<20}{'wall s':>8}{'s per M':>9}{'peak MiB':>10}{'swap +MiB':>11}{'cores busy':>12}  result")
for seq, label, wall, per_m, peak, swap, busy, res in rows:
    print(f"{seq:>3}  {label:<20}{wall:>8.1f}{('-' if per_m is None else format(per_m, '.2f')):>9}{peak:>10.0f}"
          f"{('-' if swap is None else format(swap, '.0f')):>11}"
          f"{('-' if busy is None else format(busy, '.1f')):>12}  {res}")
print("s per M = wall seconds per million rows. It is only meaningful for runs that finished (ok); stopped runs show -.")
