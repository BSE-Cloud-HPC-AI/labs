"""Print the L2 runs from a bse-hpc-run log as a table. Usage: numbers.py hpc-runs.jsonl"""
import json
import sys

rows = []
for line in open(sys.argv[1]):
    line = line.strip()
    if not line:
        continue
    r = json.loads(line)
    note = r.get("note") or ""
    if note.startswith("L2"):
        rows.append(r)
if not rows:
    print("  (no runs with a note starting L2 yet)")
for r in rows:
    print(f"  {r['note']:<28} {r['wall_seconds']:>7.1f} s   exit {r['exit_code']:<4} {r['started_utc'][:19]}Z  {r['hostname']}")
