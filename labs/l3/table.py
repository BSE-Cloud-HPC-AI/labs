"""Print the L3 runs from a bse-hpc-run log as a table. Reads the log, changes nothing.

    ./lab.sh table
"""
import json
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "hpc-runs.jsonl"
MIB = 2**20
rows = []
first = None
for line in open(path):
    line = line.strip()
    if not line:
        continue
    r = json.loads(line)
    first = first or r
    note = r.get("note") or ""
    if not note.startswith("L3 "):
        continue
    f = dict(p.split("=", 1) for p in note.split()[2:] if "=" in p)
    label = note.split()[1] + (f" w={f['w']} {f['kernel']}" if "w" in f else "")
    busy = r["cpu_seconds"] / r["wall_seconds"] if r.get("cpu_seconds") and r["wall_seconds"] else None
    code = r["exit_code"]
    res = "ok" if code == 0 else ("WRONG ANSWER" if code == 3 else ("too slow" if code == 124 else f"exit {code}"))
    rows.append((r["seq"], label, r["wall_seconds"], r.get("cpu_seconds"), busy, r["peak_rss_tree_bytes"] / MIB, f.get("sig", "-"), res))

if not rows:
    sys.exit("No L3 runs in " + path + " yet. Do a run first: ./lab.sh run duckdb")
print(f"machine: {first['hostname']} | {first['cores_logical']} logical cores | "
      f"{first['ram_total_bytes'] / 2**30:.1f} GiB RAM | tags: {','.join(first.get('env_tags') or []) or 'none'}")
print(f"{'#':>3}  {'run':<24}{'wall s':>8}{'cpu s':>8}{'cores busy':>11}{'peak MiB':>10}  {'sig':<9}result")
for seq, label, wall, cpu, busy, peak, sig, res in rows:
    print(f"{seq:>3}  {label:<24}{wall:>8.2f}{('-' if cpu is None else format(cpu, '.2f')):>8}"
          f"{('-' if busy is None else format(busy, '.1f')):>11}{peak:>10.0f}  {sig:<9}{res}")
