"""Print your L4 runs from the bse-hpc-run log as a table. Reads the log, changes nothing.

    ./lab.sh table

Columns: wall (bse-hpc-run's clock for the whole command: the number that compares with DuckDB), then what the job printed
about itself (read back from the log's output tail): session start, run 1, run 2, the container's peak memory, Spark's
stage and task counts, and the answer's fingerprint. CPU seconds are not shown for Spark: bse-hpc-run only sees the docker
command, and the Spark work happens inside the container (the job prints the container's own CPU seconds).
"""
import json
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "hpc-runs.jsonl"
rows, first = [], None
for line in open(path):
    line = line.strip()
    if not line:
        continue
    r = json.loads(line)
    first = first or r
    note = r.get("note") or ""
    if not note.startswith("L4 "):
        continue
    kind = note.split()[1]
    if kind not in ("spark", "duckdb"):
        continue
    f = dict(p.split("=", 1) for p in note.split()[2:] if "=" in p)
    tail = r.get("output_tail") or ""
    m = re.search(r"session start ([\d.]+) s \| run 1 ([\d.]+) s(?: \| run 2 ([\d.]+) s)?", tail)
    sess, r1, r2 = (m.groups() if m else (None, None, None))
    m = re.search(r"peak memory (\d+) MiB", tail)
    peak = m.group(1) if m else None
    m = re.search(r"tasks=\[([^\]]*)\]", tail)
    tasks = m.group(1) if m else ""
    m = re.search(r"RESULT sha256=(\w+)", tail)
    res = m.group(1)[:8] if m else "-"
    if kind == "duckdb":
        m = re.search(r"load ([\d.]+) s \| compute ([\d.]+) s", tail)
        r1 = m.group(2) if m else None
    label = "duckdb" if kind == "duckdb" else f"spark {f.get('form', '?')} c={'all' if f.get('cores','0') == '0' else f.get('cores','?')} p={f.get('parts', '?')} aqe={f.get('aqe', '?')}" + (" HOLD" if f.get("hold", "0") != "0" else "")
    code = r["exit_code"]
    ok = "ok" if code == 0 else ("WRONG ANSWER" if code == 3 else ("too slow" if code == 124 else f"exit {code}"))
    rows.append((r["seq"], label, r["wall_seconds"], sess, r1, r2, peak, tasks, res, ok))

if not rows:
    sys.exit("No L4 runs in " + path + " yet. Try: ./lab.sh duckdb")
print(f"machine: {first['hostname']} | {first['cores_logical']} logical cores | {first['ram_total_bytes'] / 2**30:.1f} GiB RAM | tags: {','.join(first.get('env_tags') or []) or 'none'}")
print(f"{'#':>3}  {'run':<30}{'wall s':>8}{'session':>9}{'run 1':>7}{'run 2':>7}{'MiB':>6}  {'tasks per stage':<18}{'sig':<10}result")
for seq, label, wall, sess, r1, r2, peak, tasks, res, ok in rows:
    print(f"{seq:>3}  {label:<30}{wall:>8.2f}{(sess or '-'):>9}{(r1 or '-'):>7}{(r2 or '-'):>7}{(peak or '-'):>6}  {tasks:<18}{res:<10}{ok}")
print("wall = the whole command, docker start-up and JVM included. A HOLD run waited for you to look at the UI: do not use its wall.")
