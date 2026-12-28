"""Append-only JSON Lines log with a hash chain.

Each record carries `seq`, `prev_hash` and `hash`. `hash` is SHA-256 over the
record's canonical JSON (keys sorted, no spaces, UTF-8) with the `hash` field
left out. `prev_hash` is the previous record's `hash` (64 zeros for the first).
Change any record and its hash stops matching; remove or reorder records and
the links stop matching. Anyone who rewrites the whole file can recompute
everything, which is why this is tamper-evident and not tamper-proof.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, field

GENESIS = "0" * 64


class LogError(Exception):
    """A problem with the log, phrased for a human."""


def canonical(record: dict) -> bytes:
    body = {k: v for k, v in record.items() if k != "hash"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def record_hash(record: dict) -> str:
    return hashlib.sha256(canonical(record)).hexdigest()


@dataclass
class Verdict:
    ok: bool
    records: int = 0
    problems: list[str] = field(default_factory=list)
    head: str = GENESIS


def verify(path: str) -> Verdict:
    v = Verdict(ok=True)
    try:
        with open(path, "rb") as f:
            lines = f.read().split(b"\n")
    except FileNotFoundError:
        raise LogError(f"There is no log at {path}. Run a command with bse-hpc-run first (bse-hpc-run -- COMMAND), or give the path of your log.") from None
    except OSError as e:
        raise LogError(f"Cannot read {path}: {e.strerror or e}. Check the path and the file permissions, then try again.") from None
    prev = GENESIS
    for n, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw.decode("utf-8"))
            if not isinstance(rec, dict):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            v.problems.append(f"line {n}: not valid JSON (the file was edited by hand, or half-written)")
            continue
        v.records += 1
        if rec.get("seq") != v.records:
            v.problems.append(f"line {n}: sequence number is {rec.get('seq')}, expected {v.records} (a record was removed, added or reordered)")
        if rec.get("prev_hash") != prev:
            v.problems.append(f"line {n}: does not follow the record before it (a record before it was changed, removed or reordered)")
        if rec.get("hash") != record_hash(rec):
            v.problems.append(f"line {n}: contents do not match its own hash (this record was edited)")
        prev = rec.get("hash") or prev
    v.head = prev
    v.ok = not v.problems
    return v


def _last_record(path: str) -> dict | None:
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return None
    for raw in reversed(data.split(b"\n")):
        if raw.strip():
            try:
                rec = json.loads(raw.decode("utf-8"))
                return rec if isinstance(rec, dict) else {}
            except (ValueError, UnicodeDecodeError):
                return {}
    return None


@contextmanager
def _lock(path: str, timeout: float = 10.0):
    """Cross-platform lock: an exclusive-create sidecar file. Held only while appending."""
    lock = path + ".lock"
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            try:  # a crashed run can leave a stale lock behind
                if time.time() - os.path.getmtime(lock) > 30:
                    os.remove(lock)
                    continue
            except OSError:
                pass
            if time.monotonic() > deadline:
                raise LogError(f"Another bse-hpc-run seems to be writing {path} right now. If nothing else is running, delete {lock}, then run your command again.")
            time.sleep(0.05)
        except OSError as e:
            raise LogError(f"Cannot write next to {path}: {e.strerror or e}. Run it from a folder you own, such as your group repo.") from None
    try:
        yield
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass


def check_writable(path: str) -> None:
    d = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(d):
        raise LogError(f"The folder for the log does not exist: {d}. Create it, or pass a different --log FILE.")
    try:
        with open(path, "ab"):
            pass
    except OSError as e:
        raise LogError(f"Cannot write the log {path}: {e.strerror or e}. Close it in any other program and make it writable, then run again.") from None


def append(path: str, record: dict) -> dict:
    """Stamp seq/prev_hash/hash onto `record` and append it as one line. Returns the stored record."""
    with _lock(path):
        last = _last_record(path)
        if last is None:
            seq, prev = 1, GENESIS
        else:
            seq = (last.get("seq") if isinstance(last.get("seq"), int) else 0) + 1
            prev = last.get("hash") if isinstance(last.get("hash"), str) else "UNREADABLE"
        stamped = {"seq": seq, "prev_hash": prev, **record}
        stamped["hash"] = record_hash(stamped)
        line = json.dumps(stamped, ensure_ascii=False).encode("utf-8") + b"\n"
        try:
            with open(path, "ab") as f:
                if f.tell() > 0:
                    with open(path, "rb") as r:
                        r.seek(-1, os.SEEK_END)
                        if r.read(1) != b"\n":  # file was hand-edited and lost its final newline
                            line = b"\n" + line
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
        except OSError as e:
            raise LogError(f"Cannot write the log {path}: {e.strerror or e}. Free some disk space or fix the folder permissions, then run again.") from None
    return stamped
