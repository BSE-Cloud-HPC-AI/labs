"""L4 Part C: check your verdict file has the required parts, and print its fingerprint. Standard library only.

    ./lab.sh verdict new      create VERDICT.md from a template
    ./lab.sh verdict stamp    check it and record it with bse-hpc-run (the record holds the file's SHA-256 and the time)
"""
import hashlib
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
F = HERE / "VERDICT.md"
TEMPLATE = """# L4 verdict (replace every ___ and delete the instructions in brackets)

TOOL: ___            [one of: duckdb, spark, bigquery]
JOB: aggregate 10,000,000 payments by account, on this machine
MY NUMBERS: duckdb ___ s (today), spark ___ s (run 1) and ___ s (run 2), wall ___ s | bigquery q3 ___ GiB, USD ___
CHANGES AT: ___ GB of data      [the size at which you would choose something else, as a number]
CHANGES TO: ___                 [which tool, and what it buys at that size]

[Your paragraph, 80 to 200 words, in your own words. For THIS job on THIS machine: which tool, and why, with two of your
own numbers. Then: at what data size would the answer change, how did you get that size (a calculation, not a feeling),
and what would still be wrong with using a cluster at that size?]
"""


def main():
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c == "new":
        if F.exists():
            sys.exit(f"verdict: {F.name} exists already, edit it")
        F.write_text(TEMPLATE)
        print(f"verdict: wrote {F.name}. Fill it in, then ./lab.sh verdict stamp")
        return
    if c != "stamp":
        sys.exit(__doc__)
    if not F.exists():
        sys.exit("verdict: no VERDICT.md. Run ./lab.sh verdict new")
    t = F.read_text()
    problems = []
    if any("___" in l for l in t.splitlines() if not l.startswith("#") and not l.strip().startswith("[")):
        problems.append("there is still a ___ in the file")
    tm = re.search(r"^TOOL:\s*(\w+)", t, re.M)
    if not tm or tm.group(1).lower() not in ("duckdb", "spark", "bigquery"):
        problems.append("TOOL must be duckdb, spark or bigquery")
    m = re.search(r"^CHANGES AT:\s*([\d.,]+)\s*GB", t, re.M)
    if not m:
        problems.append("CHANGES AT must be a number followed by GB")
    body = "\n".join(l for l in t.splitlines() if not re.match(r"^(#|TOOL|JOB|MY NUMBERS|CHANGES|\[)", l) and not l.strip().startswith("["))
    words = len(re.findall(r"\w+", body))
    if not 80 <= words <= 220:
        problems.append(f"the paragraph has {words} words; it should have 80 to 200")
    digits = len(re.findall(r"\d+(?:\.\d+)?", body))
    if digits < 2:
        problems.append("use at least two of your own numbers in the paragraph")
    h = hashlib.sha256(t.encode()).hexdigest()
    print(f"verdict: {words} words, tool {tm.group(1) if tm else '?'}")
    for p in problems:
        print("  -", p)
    print(f"RESULT verdict sha256={h[:16]} {'(complete)' if not problems else '(INCOMPLETE)'}")
    sys.exit(0 if not problems else 3)


main()
