"""Choose the three sizes of lab 1 from this machine's memory. Standard library only.

    bse-hpc-run memory --json | python plan.py [--out FILE]     choose and print the sizes
    python plan.py --show FILE                              print a saved plan
    python plan.py --get FILE small|medium|large rows|pair_n

`bse-hpc-run memory` reports the RAM this machine really gives a program (a laptop, a WSL2 virtual machine, a
container, a Codespace), what is available right now, and the watchdog's floor. The room between the two,
"budget", is what the workload may use before the watchdog stops it. The three sizes are chosen so that the
estimated peak memory is a fixed share of the budget:

    small   30 percent   comfortably inside
    medium  75 percent   near the edge
    large  150 percent   just beyond: expected to run into the floor (or into swap) and be stopped

Everything is derived from the machine, so the size where the run stops scaling differs from laptop to laptop.
The budget is capped at CEILING_GIB so that a 64 GiB machine does not need minutes per run.
"""
import json
import math
import sys

from ml_pipeline import BASE_MIB, BYTES_PER_CELL, BYTES_PER_ROW, estimated_peak_bytes

GIB = 2**30
CEILING_GIB = 16
MIN_BUDGET_GIB = 0.8
SHARES = (("small", 0.30), ("medium", 0.75), ("large", 1.5))
PAIR_DIVISOR = 250      # pair_n = rows / 250, as in box.sh


def rows_for(target_bytes: float) -> int:
    """Invert the memory model: the number of rows whose estimated peak is target_bytes (rounded to 100,000)."""
    a = BYTES_PER_CELL / PAIR_DIVISOR**2
    b = BYTES_PER_ROW
    c = BASE_MIB * 2**20 - target_bytes
    r = (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a) if c < 0 else 0
    return max(200_000, int(round(r / 100_000)) * 100_000)


def plan(mem: dict) -> dict:
    budget = mem["budget_bytes"]
    capped = min(budget, CEILING_GIB * GIB)
    if budget < MIN_BUDGET_GIB * GIB:
        return {"ok": False, "reason": (
            f"only {budget / GIB:.1f} GiB of room before the watchdog floor "
            f"({mem['available'] / GIB:.1f} GiB available, floor {mem['floor_bytes'] / GIB:.1f} GiB). "
            "Close browsers and other heavy programs and try again, or use the box (./box.sh)."), "mem": mem}
    sizes = []
    for name, share in SHARES:
        rows = rows_for(share * capped)
        pair_n = rows // PAIR_DIVISOR
        sizes.append({"name": name, "share": share, "rows": rows, "pair_n": pair_n,
                      "estimated_peak_bytes": estimated_peak_bytes(rows, pair_n)})
    return {"ok": True, "capped": capped < budget, "budget_bytes": budget, "used_budget_bytes": int(capped),
            "sizes": sizes, "mem": mem}


def show(p: dict) -> str:
    m = p["mem"]
    out = [f"This machine, as bse-hpc-run sees it ({m['source']}"
           + (f", {m['os']}" if m.get('os') else "") + "):",
           f"  memory a program may use  {m['total'] / GIB:6.1f} GiB",
           f"  available right now       {m['available'] / GIB:6.1f} GiB",
           f"  watchdog floor            {m['floor_bytes'] / GIB:6.1f} GiB   (the run is stopped below this)",
           f"  room before the floor     {m['budget_bytes'] / GIB:6.1f} GiB"]
    if m.get("wsl_host_ram"):
        out.append(f"  laptop RAM (Windows)      {m['wsl_host_ram'] / GIB:6.1f} GiB   (WSL2 gets only part of it)")
    if not p["ok"]:
        out.append("\n" + p["reason"])
        return "\n".join(out)
    if p["capped"]:
        out.append(f"  (sizes use at most {CEILING_GIB} GiB of that, so a run stays within a few minutes)")
    out.append("\nYour three sizes:")
    for s in p["sizes"]:
        out.append(f"  {s['name']:<7}{s['rows']:>11,} rows   estimated peak {s['estimated_peak_bytes'] / GIB:5.1f} GiB"
                   f"   ({int(s['share'] * 100)}% of the room)")
    return "\n".join(out)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--show"]:                      # --show FILE
        print(show(json.load(open(args[1]))))
        sys.exit(0)
    if args[:1] == ["--get"]:                       # --get FILE small|medium|large rows|pair_n
        saved = json.load(open(args[1]))
        print(next(s for s in saved["sizes"] if s["name"] == args[2])[args[3]])
        sys.exit(0)
    data = json.load(sys.stdin)
    p = plan(data)
    print(show(p))
    if "--out" in sys.argv:
        with open(sys.argv[sys.argv.index("--out") + 1], "w") as f:
            json.dump(p, f)
    sys.exit(0 if p["ok"] else 1)
