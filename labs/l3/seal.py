"""Seal your written guesses in the bse-hpc-run log, and check the seal. Standard library only.

    ./lab.sh guess seal

`seal.py show FILE` prints the file and then one line, `SEAL sha256=<hash of the file>`. The lab runs it through
`bse-hpc-run`, so the log keeps the hash of everything printed and the last 2 KiB of it. That record is chained to the
records after it: your guesses are fixed in the log before your first measured run, and any later edit of the file
no longer matches. No git, no push.

`seal.py check FILE LOG TAG` exits 0 only if LOG holds a successful record whose note is TAG and whose printed
output is exactly this file's contents plus its SEAL line. Used by `lab.sh` before every measured run, and by the
instructor's check scripts.
"""
import hashlib
import json
import sys


def sha(b):
    return hashlib.sha256(b).hexdigest()


def file_hash(data):
    # the hash is of the printed copy of the file (always ends with a newline), so show and check agree
    return sha(data if data.endswith(b"\n") else data + b"\n")


def expected_output(data):
    body = data if data.endswith(b"\n") else data + b"\n"
    return body + f"SEAL sha256={file_hash(data)}\n".encode()


def seal_records(log, tag):
    out = []
    try:
        lines = open(log, encoding="utf-8").read().splitlines()
    except OSError:
        return out
    for line in lines:
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if (r.get("note") or "").split(" ")[0] == tag:
            out.append(r)
    return out


def matches(r, data):
    """Does this seal record carry exactly this file? (successful run, same printed bytes)"""
    return r.get("exit_code") == 0 and r.get("output_sha256") == sha(expected_output(data))


def main():
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "show":
        data = open(a[1], "rb").read()
        sys.stdout.buffer.write(expected_output(data))
        sys.stdout.buffer.flush()
        return 0
    if len(a) == 4 and a[0] == "check":
        data = open(a[1], "rb").read()
        recs = seal_records(a[2], a[3])
        if not recs:
            print("no seal record in the log yet")
            return 1
        if any(matches(r, data) for r in recs):
            print("seal ok: " + file_hash(data)[:12])
            return 0
        print("predictions.txt has changed since it was sealed (the log keeps the sealed version)")
        return 2
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
