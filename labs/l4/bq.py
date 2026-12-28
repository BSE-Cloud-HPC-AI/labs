"""L4 Part A helper: your group's BigQuery queries, and the receipt for what you ran. Standard library only.

    ./lab.sh bq            write your group's queries to bq-queries/ and print them
    ./lab.sh bq-record     read bq_dry.txt and bq_jobs.tsv, check them against each other, print your price table

Your group's parameters (the 7-day window and the wiki) come from the group's seed, written once by ./lab.sh setup
into l4-data/seed.json. Same seed, same parameters, on every laptop of the group. Another group gets another pair.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("L4_DATA", HERE / "l4-data"))
TABLE = "bigquery-public-data.wikipedia.pageviews_2025"
WIKIS = ["de", "es", "fr", "it", "ja", "ru", "zh"]
MISSING_DAY = dt.date(2025, 6, 29)       # the one day of 2025 that has no partition (checked 2026-12-13)
TIB = 2**40
GIB = 2**30
MIB = 2**20
# Google's documented forms (JOBS view, job_id column; JobReference): letters, digits, "_" and "-", up to 1,024 characters.
# Console jobs are bquxjob_<...>, the bq tool makes bqjob_<...>, client libraries often job_<...>, and when no job was
# created the column holds a query ID (it can contain "%"). The console also shows "project:LOCATION.jobid".
JOB_ID = re.compile(r"[A-Za-z0-9_%.:-]{8,1024}")


def params(a, b):
    """(window start, window end exclusive, first day end, wiki) from two seed strings. Pure function: the instructor's
    check imports it."""
    h = hashlib.sha256(f"{a.strip().lower()}|{b.strip().lower()}".encode()).hexdigest()
    first, last = dt.date(2025, 2, 1), dt.date(2025, 11, 20)
    starts = []
    d = first
    while d <= last:
        if not (d <= MISSING_DAY < d + dt.timedelta(days=7)):
            starts.append(d)
        d += dt.timedelta(days=1)
    start = starts[int(h[:8], 16) % len(starts)]
    wiki = WIKIS[int(h[8:16], 16) % len(WIKIS)]
    return start, start + dt.timedelta(days=7), start + dt.timedelta(days=1), wiki


def seed():
    f = DATA / "seed.json"
    if not f.exists():
        sys.exit("bq: no seed yet. Run ./lab.sh setup WORD NAME GROUP first.")
    return json.loads(f.read_text())


def render(text, p):
    s, e, d1, w = p
    return (text.replace("{{TABLE}}", TABLE).replace("{{START}}", s.isoformat()).replace("{{END}}", e.isoformat())
            .replace("{{DAY_END}}", d1.isoformat()).replace("{{WIKI}}", w))


def cmd_render():
    sd = seed()
    p = params(*sd["bq"])
    out = HERE / "bq-queries"
    out.mkdir(exist_ok=True)
    print(f"bq: group '{sd['group']}': window {p[0]} to {p[1]} (7 days, end excluded), wiki '{p[3]}', first day {p[0]}")
    for f in sorted((HERE / "queries").glob("*.sql"), key=lambda f: (f.name == "jobs.sql", f.name)):
        txt = render(f.read_text(), p)
        (out / f.name).write_text(txt)
        print(f"\n--- bq-queries/{f.name}\n{txt.rstrip()}")
    dry = HERE / "bq_dry.txt"
    if not dry.exists():
        dry.write_text("""# bq_dry.txt: what you read in the console BEFORE running (the green line "This query will process X GB when run").
# The console's GB are GiB (2^30 bytes) and its MB are MiB: write every number as GiB (if it shows MB, divide by 1024).
rate_usd_per_tib=        # from the official pricing page, on-demand analysis, US
rate_page_read_on=       # the date you read it, like 2027-02-03
q0_error=                # the first words of the error q0 gave
q1_estimate_gib=
q2_estimate_gib=
q2_nolimit_estimate_gib=   # q2 with the LIMIT line deleted (dry run only)
q3_estimate_gib=
q4_estimate_gib=
q5_estimate_gib=
""")
        print("\nbq: wrote bq_dry.txt, to fill in as you go.")
    print("\nbq: copy a query from bq-queries/ into the BigQuery console. The first line (-- q3 ...) must stay: "
          "jobs.sql reads it back from Google's records.")


def read_kv(path):
    d = {}
    for line in Path(path).read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if "=" in line:
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip()
    return d


def num(x):
    try:
        return float(str(x).replace(",", "").replace("_", ""))
    except ValueError:
        return None


def read_jobs(path):
    lines = [l for l in Path(path).read_text().splitlines() if l.strip()]
    if not lines:
        return []
    head = [h.strip().lower() for h in re.split(r"\t|,", lines[0])]
    rows = []
    for l in lines[1:]:
        cells = [c.strip().strip('"') for c in (l.split("\t") if "\t" in l else l.split(","))]
        rows.append(dict(zip(head, cells)))
    return rows


def cmd_record():
    sd = seed()
    p = params(*sd["bq"])
    dry_f, jobs_f = HERE / "bq_dry.txt", HERE / "bq_jobs.tsv"
    problems = []
    for f in (dry_f, jobs_f):
        if not f.exists():
            sys.exit(f"bq-record: {f.name} not found in {HERE}. Make it as the guide says (Part A, steps 5 and 6).")
    dry = read_kv(dry_f)
    jobs = read_jobs(jobs_f)

    rate = num(dry.get("rate_usd_per_tib"))
    if rate is None or not dry.get("rate_page_read_on"):
        problems.append("rate_usd_per_tib and rate_page_read_on are required: look the rate up on the pricing page, with the date you read it")
        rate = 6.25
    elif abs(rate - 6.25) > 1e-9:
        print(f"bq-record: note, you wrote a rate of {rate}; the instructor read 6.25 per TiB on 2026-12-13. Say where yours comes from.")

    est = {}
    for k in ("q1", "q2", "q2_nolimit", "q3", "q4", "q5"):
        v = num(dry.get(f"{k}_estimate_gib"))
        if v is None:
            problems.append(f"{k}_estimate_gib missing or not a number in bq_dry.txt")
        est[k] = v
    if not dry.get("q0_error"):
        problems.append("q0_error missing: paste the first words of the error q0 gave")

    run = {}
    for r in jobs:
        tag = r.get("tag", "")
        if tag in ("q3", "q4", "q5"):
            run.setdefault(tag, []).append(r)
    ids, project = [], None
    for tag in ("q3", "q4", "q5"):
        if tag not in run:
            problems.append(f"no {tag} run in bq_jobs.tsv (run it in the console, then run jobs.sql again and paste the new result)")
            continue
        r = run[tag][-1]                      # the latest run of that version
        project = project or r.get("project_id")
        if r.get("project_id") != project:
            problems.append(f"{tag}: project {r.get('project_id')} differs from {project}")
        if (r.get("start_date"), r.get("wiki")) != (p[0].isoformat(), p[3]):
            problems.append(f"{tag}: the query in Google's record has window start {r.get('start_date')} / wiki {r.get('wiki')}, "
                            f"your group's are {p[0]} / {p[3]}. Run the query from bq-queries/")
        pr, bl = num(r.get("processed")), num(r.get("billed"))
        if pr is None or bl is None:
            problems.append(f"{tag}: processed or billed is not a number")
            continue
        if str(r.get("cache_hit", "")).lower() == "true":
            problems.append(f"{tag}: cache_hit is true, so that run billed nothing and is not a measurement. Change a space in the query and rerun")
        if bl < pr or bl % MIB != 0 or bl < 10 * MIB:
            problems.append(f"{tag}: billed {bl:.0f} is not processed rounded up to a whole MiB with a 10 MiB floor")
        e = est.get(tag)
        if e is not None and abs(e * GIB - pr) > 0.006 * GIB + 0.005 * pr:
            problems.append(f"{tag}: your estimate {e} GiB and Google's processed bytes {pr / GIB:.2f} GiB disagree. Which did you copy?")
        if not JOB_ID.fullmatch(str(r.get("job_id", ""))):
            problems.append(f"{tag}: job_id does not look like a BigQuery job ID or query ID (bquxjob_..., job_..., bqjob_... or a query ID)")
        ids.append(r.get("job_id"))
        est[tag + "_billed"] = bl
        est[tag + "_processed"] = pr
    if len(set(ids)) != len(ids):
        problems.append("two versions share a job id")
    chain = [est.get(k) for k in ("q1", "q2", "q3", "q4")]
    if all(v is not None for v in chain) and not (chain[0] > chain[1] > chain[2] > chain[3]):
        problems.append("the estimates must fall q1 > q2 > q3 > q4: check what you copied")
    if est.get("q2") and est.get("q2_nolimit") and abs(est["q2"] - est["q2_nolimit"]) > 0.011:
        problems.append("q2 with and without LIMIT should show the same estimate; check which one you read")

    print(f"bq-record: group '{sd['group']}' | project {project} | window {p[0]} to {p[1]} | wiki {p[3]} | rate USD {rate} per TiB")
    print(f"{'version':<26}{'GiB':>10}{'bytes billed':>16}{'USD':>12}{'x cheaper than q1':>20}  how")
    names = {"q1": "q1 whole year", "q2": "q2 7-day window", "q3": "q3 window + wiki", "q4": "q4 + one column only", "q5": "q5 one day"}
    base = None
    for k in ("q1", "q2", "q3", "q4", "q5"):
        g = est.get(k)
        if g is None:
            continue
        b = est.get(k + "_billed")
        nbytes = b if b else g * GIB
        usd = nbytes / TIB * rate
        base = base or usd
        print(f"{names[k]:<26}{g:>10.2f}{(format(b, ',.0f') if b else '-'):>16}{usd:>12.5f}{(base / usd if usd else 0):>20.1f}  {'RUN, job ' + str(run[k][-1].get('job_id'))[:24] if b else 'dry run'}")
    if problems:
        print("\nbq-record: PROBLEMS")
        for x in problems:
            print("  -", x)
    fp = hashlib.sha256(json.dumps({"p": project, "jobs": ids, "est": {k: est[k] for k in sorted(est)}}, sort_keys=True).encode()).hexdigest()
    print(f"RESULT bq sha256={fp[:16]} {'(complete)' if not problems else '(INCOMPLETE: ' + str(len(problems)) + ' problems)'}")
    sys.exit(0 if not problems else 3)


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c == "render":
        cmd_render()
    elif c == "record":
        cmd_record()
    else:
        sys.exit(__doc__)
