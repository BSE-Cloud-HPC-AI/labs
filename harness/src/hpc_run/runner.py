"""Run a command and watch it: wall time, exit code, peak memory of the whole process tree."""
from __future__ import annotations

import hashlib
import os
import platform
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import psutil

from . import memory
from .watchdog import Judge, Limits, SAMPLE_INTERVAL

TAIL_BYTES = 2048

IS_WINDOWS = platform.system() == "Windows"


class CommandNotFound(Exception):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def command_string(argv: list[str]) -> str:
    return subprocess.list2cmdline(argv) if IS_WINDOWS else shlex.join(argv)


@dataclass
class Peaks:
    rss_tree: int = 0          # largest sum of RSS over the child and all its descendants, sampled
    swap_used: int = 0         # largest system-wide swap in use seen during the run
    procs: int = 0             # most processes seen at once in the tree
    stop: threading.Event = field(default_factory=threading.Event)


def _tree_rss(root: psutil.Process) -> tuple[int, int]:
    total, count = 0, 0
    try:
        procs = [root] + root.children(recursive=True)
    except psutil.Error:
        return 0, 0
    for p in procs:
        try:
            mi = p.memory_info()
            rss = mi.rss
            if IS_WINDOWS:
                rss = max(rss, getattr(mi, "peak_wset", 0))
            total += rss
            count += 1
        except psutil.Error:
            continue
    return total, count


def _sample(pid: int, peaks: Peaks, interval: float) -> None:
    try:
        root = psutil.Process(pid)
    except psutil.Error:
        return
    last_swap = 0.0
    while not peaks.stop.is_set():
        rss, n = _tree_rss(root)
        peaks.rss_tree = max(peaks.rss_tree, rss)
        peaks.procs = max(peaks.procs, n)
        now = time.monotonic()
        if now - last_swap >= 0.25:
            last_swap = now
            try:
                peaks.swap_used = max(peaks.swap_used, psutil.swap_memory().used)
            except Exception:
                pass
        peaks.stop.wait(interval)


def _kernel_children_usage() -> tuple[int | None, float | None]:
    """Peak RSS of the biggest descendant and total CPU seconds, as counted by the kernel (POSIX only)."""
    if IS_WINDOWS:
        return None, None
    import resource

    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    scale = 1 if platform.system() == "Darwin" else 1024  # macOS reports bytes, Linux KiB
    return int(ru.ru_maxrss * scale), round(ru.ru_utime + ru.ru_stime, 3)


def stop_tree(pid: int, grace: float = 3.0) -> None:
    """Stop a process and everything it started: ask politely (SIGTERM), wait `grace` seconds, then SIGKILL.
    On Windows terminate() is already forceful."""
    try:
        root = psutil.Process(pid)
    except psutil.Error:
        return
    for _ in range(3):  # a second pass catches children started while we were stopping the first batch
        try:
            procs = [root] + root.children(recursive=True)
        except psutil.Error:
            procs = [root]
        for p in procs:
            try:
                p.terminate()
            except psutil.Error:
                pass
        _, alive = psutil.wait_procs(procs, timeout=grace)
        for p in alive:
            try:
                p.kill()
            except psutil.Error:
                pass
        psutil.wait_procs(alive, timeout=2)
        try:
            if not root.children(recursive=True):
                return
        except psutil.Error:
            return


class _Capture:
    """Copy the child's output (stdout and stderr together) to our terminal, and keep a hash and the last bytes."""

    def __init__(self, stream):
        self.stream = stream
        self.sha = hashlib.sha256()
        self.total = 0
        self.tail = b""
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()

    def _pump(self):
        out = getattr(sys.stdout, "buffer", None)
        while True:
            try:
                chunk = os.read(self.stream.fileno(), 65536)
            except OSError:
                break
            if not chunk:
                break
            self.sha.update(chunk)
            self.total += len(chunk)
            self.tail = (self.tail + chunk)[-TAIL_BYTES:]
            try:
                if out is not None:
                    out.write(chunk)
                    out.flush()
                else:
                    sys.stdout.write(chunk.decode("utf-8", "replace"))
                    sys.stdout.flush()
            except (OSError, ValueError):
                pass

    def finish(self) -> dict:
        self.thread.join(timeout=3)
        return {
            "output_sha256": self.sha.hexdigest(),
            "output_bytes": self.total,
            "output_tail": self.tail.decode("utf-8", "replace"),
        }


class _Watcher:
    def __init__(self, pid: int, judge: Judge, t0: float):
        self.pid, self.judge, self.t0 = pid, judge, t0
        self.halt = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _loop(self):
        while not self.halt.is_set():
            try:
                v = memory.read_view()
                stop = self.judge.feed(time.perf_counter() - self.t0, v.available, v.swap_used)
            except Exception:
                stop = None
            if stop:
                print(f"\nbse-hpc-run: WATCHDOG stopping the run ({stop.reason}): {stop.detail}.", file=sys.stderr, flush=True)
                stop_tree(self.pid)
                return
            self.halt.wait(SAMPLE_INTERVAL)

    def finish(self):
        self.halt.set()
        self.thread.join(timeout=10)


def run(argv: list[str], interval: float = 0.1, limits: Limits | None = None, capture: bool = True) -> dict:
    """Run argv with the terminal attached. Returns the measured fields of the record.

    limits: turn the watchdog on with these rules (see watchdog.py). capture: tee the output and keep its hash and tail.
    """
    exe = shutil.which(argv[0])
    if exe is None:
        raise CommandNotFound(argv[0])
    full = [exe] + argv[1:]

    swap_start = psutil.swap_memory().used
    view0 = memory.read_view()
    started = utc_now()
    t0 = time.perf_counter()
    interrupted = False
    kwargs = {}
    if capture:
        kwargs = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT,
                  "env": {**os.environ, "PYTHONUNBUFFERED": "1"}}
    proc = subprocess.Popen(full, **kwargs)
    cap = _Capture(proc.stdout) if capture else None
    peaks = Peaks()
    th = threading.Thread(target=_sample, args=(proc.pid, peaks, interval), daemon=True)
    th.start()
    judge = watcher = None
    if limits is not None:
        judge = Judge(limits, view0.total, view0.swap_used, view0.available)
        watcher = _Watcher(proc.pid, judge, t0)
    while True:
        try:
            code = proc.wait()
            break
        except KeyboardInterrupt:
            # Ctrl-C already reached the child too. Wait for it to wrap up; do not abandon it.
            interrupted = True
    wall = time.perf_counter() - t0
    ended = utc_now()
    peaks.stop.set()
    th.join(timeout=2)
    if watcher:
        watcher.finish()
    out = cap.finish() if cap else {"output_sha256": None, "output_bytes": None, "output_tail": None}

    kernel_peak, cpu_seconds = _kernel_children_usage()
    signame = None
    if code < 0 and not IS_WINDOWS:
        try:
            signame = signal.Signals(-code).name
        except ValueError:
            signame = f"signal {-code}"
    wd = None
    if judge:
        wd = {
            "enabled": True,
            "rules": {
                "mem_floor_bytes": judge.floor,
                "swap_growth_bytes": judge.swap_bound,
                "time_limit_seconds": limits.time_limit,
                "consecutive_samples": limits.consecutive,
            },
            "stopped": judge.stop is not None,
            "reason": judge.stop.reason if judge.stop else None,
            "detail": judge.stop.detail if judge.stop else None,
            "stopped_at_seconds": round(judge.stop.at_seconds, 2) if judge.stop else None,
            **judge.summary(),
            "available_at_start_bytes": view0.available,
            "ram_seen_bytes": view0.total,
            "memory_source": view0.source,
        }
    return {
        "started_utc": started,
        "ended_utc": ended,
        "wall_seconds": round(wall, 3),
        "exit_code": code,
        "killed_by_signal": signame,
        "interrupted": interrupted,
        "peak_rss_tree_bytes": peaks.rss_tree,
        "peak_rss_kernel_bytes": kernel_peak,
        "peak_processes": peaks.procs,
        "cpu_seconds": cpu_seconds,
        "swap_used_start_bytes": swap_start,
        "swap_used_peak_bytes": max(peaks.swap_used, swap_start),
        "watchdog": wd,
        **out,
    }
