"""Command line entry point. Every failure ends in a sentence a human can act on."""
from __future__ import annotations

import os
import platform
import sys

import json

from . import SCHEMA, __version__, chain, memory
from .doctor import check_proof, doctor
from .facts import git_state, git_toplevel, gib, machine_facts
from .runner import CommandNotFound, command_string, run
from .watchdog import GIB, SpecError, parse_limits

DEFAULT_LOG_NAME = "hpc-runs.jsonl"

USAGE = f"""bse-hpc-run {__version__}: run a command and log what your machine did.

  bse-hpc-run [--log FILE] [--note TEXT] -- COMMAND [ARGS...]    run COMMAND, append one record to the log
  bse-hpc-run doctor [--json]                                    describe this machine, check Docker, git, uv
  bse-hpc-run memory [--json]                                    how much memory this run may use, and the watchdog's floor
  bse-hpc-run verify [FILE]                                      check the log has not been edited
  bse-hpc-run check-proof "LINE"                                 check a pasted proof line from doctor
  bse-hpc-run --version

Watchdog (stops the command and everything it started before it can freeze the machine):
  --watch                 switch it on with the defaults: stop if available memory falls below
                          max(15% of RAM, 1 GiB), if swap grows by more than 1 GiB, or after 300 s
  --mem-floor SPEC        the floor: 15%, 2GiB, 15%/1GiB (the larger of the two), or off
  --swap-limit SPEC       allowed swap growth: 1GiB, 10%, or off
  --time-limit SECONDS    time cap, or off
  --no-capture            do not keep the command's output (hash and last 2 KiB are kept by default)
  Any of the first four switches it on. A stop is written into the record. Exit code 124 = time cap, 125 = memory or swap.

The log is {DEFAULT_LOG_NAME} at the top of the git repo you are standing in
(or the file in $HPC_LOG, or --log FILE).

Example:  bse-hpc-run --note "L1 small" -- python ml_pipeline.py"""


def nice(n: int) -> str:
    return f"{n / 2**20:.0f} MiB" if n < 2**30 else gib(n)


def say(msg: str) -> None:
    print(f"bse-hpc-run: {msg}", file=sys.stderr)


def resolve_log(explicit: str | None) -> tuple[str, bool]:
    """Returns (path, inside_a_repo)."""
    if explicit:
        return os.path.abspath(explicit), git_toplevel() is not None
    if os.environ.get("HPC_LOG"):
        return os.path.abspath(os.environ["HPC_LOG"]), git_toplevel() is not None
    top = git_toplevel()
    if top:
        return os.path.join(top, DEFAULT_LOG_NAME), True
    return os.path.abspath(DEFAULT_LOG_NAME), False


def cmd_verify(args: list[str]) -> int:
    path = args[0] if args else resolve_log(None)[0]
    v = chain.verify(path)
    if v.ok:
        print(f"OK   {path}: {v.records} records, chain intact. Head hash {v.head[:16]}")
        return 0
    print(f"FAIL {path}: {len(v.problems)} problem(s) found in {v.records} records.")
    for p in v.problems:
        print(f"  - {p}")
    print("This file no longer matches what bse-hpc-run wrote. If you did not edit it, restore it from git.")
    return 1


def cmd_memory(args: list[str]) -> int:
    """Report the memory a run faces and the watchdog floor. `--json` is for scripts (the labs call it)."""
    opts = {}
    j = 0
    while j < len(args):
        if args[j] in ("--mem-floor", "--swap-limit") and j + 1 < len(args):
            opts[args[j][2:].replace("-", "_")] = args[j + 1]
            j += 2
        else:
            j += 1
    try:
        limits = parse_limits(opts.get("mem_floor"), opts.get("swap_limit"), None)
    except SpecError as e:
        say(str(e))
        return 2
    v = memory.read_view(with_wsl_host=True)
    floor = limits.floor_bytes(v.total)
    budget = max(0, v.available - (floor or 0))
    d = {**v.as_dict(), "floor_bytes": floor, "swap_bound_bytes": limits.swap_bound(v.total), "budget_bytes": budget,
         "harness_version": __version__}
    if "--json" in args:
        print(json.dumps(d))
        return 0
    print(f"memory this run may use : {gib(v.total)} ({v.source})")
    print(f"available now           : {gib(v.available)}")
    print(f"swap                    : {gib(v.swap_used)} used of {gib(v.swap_total)}")
    if v.wsl_host_ram:
        print(f"laptop RAM (Windows)    : {gib(v.wsl_host_ram)}")
    print(f"watchdog floor          : {gib(floor)}   (stop below this much available memory)")
    print(f"room before the floor   : {gib(budget)}   (what the lab sizes its runs from)")
    if v.note:
        print(f"note                    : {v.note}")
    return 0


def cmd_run(args: list[str]) -> int:
    log_opt = note = None
    wd_opts: dict = {}
    watch = False
    capture = True
    i = 0
    valued = {"--log", "--note", "--mem-floor", "--swap-limit", "--time-limit"}
    while i < len(args) and args[i] != "--":
        a = args[i]
        if a in valued and i + 1 < len(args):
            v = args[i + 1]
            if a == "--log":
                log_opt = v
            elif a == "--note":
                note = v
            else:
                wd_opts[a[2:].replace("-", "_")] = v
                watch = True
            i += 2
        elif a == "--watch":
            watch = True
            i += 1
        elif a == "--no-capture":
            capture = False
            i += 1
        elif a.startswith("-"):
            say(f"I do not know the option {a}. Put options before the '--', like this: bse-hpc-run --note hi -- python x.py")
            return 2
        else:  # forgiving: `bse-hpc-run python x.py` without the dashes
            break
    argv = args[i + 1:] if i < len(args) and args[i] == "--" else args[i:]
    if not argv:
        print(USAGE)
        say("nothing to run. Type your command after the '--', like this: bse-hpc-run -- python x.py")
        return 2

    limits = None
    if watch:
        try:
            limits = parse_limits(wd_opts.get("mem_floor"), wd_opts.get("swap_limit"), wd_opts.get("time_limit"))
        except SpecError as e:
            say(str(e))
            return 2
        v0 = memory.read_view()
        floor = limits.floor_bytes(v0.total)
        if floor is not None and v0.available < floor:
            say(f"this machine is already short of memory: {v0.available / GIB:.1f} GiB available, and the watchdog's floor is {floor / GIB:.1f} GiB. "
                "Nothing was run and nothing was logged. Close browsers and other heavy programs, then run it again (check with: bse-hpc-run memory).")
            return 3

    log, in_repo = resolve_log(log_opt)
    chain.check_writable(log)
    if not in_repo:
        say(f"warning: you are not inside a git repo, so the log goes to {log} and no git SHA is recorded. Next time, cd into your group repo first.")
    if os.path.getsize(log) > 0:
        v = chain.verify(log)
        if not v.ok:
            say(f"warning: the existing log {log} fails its integrity check ({v.problems[0]}). Running anyway. Afterwards, run: bse-hpc-run verify")

    facts = machine_facts()
    git = git_state(ignore=log)
    try:
        m = run(argv, limits=limits, capture=capture)
    except CommandNotFound as e:
        say(f"I cannot find the program '{e}'. Nothing was run and nothing was logged. Check the spelling of the command, then run it again.")
        return 127
    except OSError as e:
        say(f"I could not start '{argv[0]}': {e.strerror or e}. Nothing was logged. Check that the file is executable (chmod +x FILE), then run it again.")
        return 126

    record = {
        "harness_version": __version__,
        "schema": SCHEMA,
        **facts,
        "command": command_string(argv),
        "argv": argv,
        "cwd": os.getcwd(),
        "note": note,
        **git,
        **m,
    }
    stored = chain.append(log, record)

    peak = max(m["peak_rss_tree_bytes"], m["peak_rss_kernel_bytes"] or 0)
    wd = m.get("watchdog")
    line = f"{m['wall_seconds']:.1f} s, peak memory {nice(peak)}, exit {m['exit_code']}"
    if m["killed_by_signal"] == "SIGKILL":
        line += " (killed by SIGKILL: on Linux this is usually the out-of-memory killer)"
    elif m["killed_by_signal"]:
        line += f" (killed by {m['killed_by_signal']})"
    if wd and wd["stopped"]:
        line += f" (STOPPED BY THE WATCHDOG: {wd['detail']}; this is a result, not a failure)"
    elif wd:
        line += f" (watchdog on, never tripped; lowest available memory {wd['min_available_bytes'] / GIB:.1f} GiB)"
    if git["git_dirty"]:
        line += "; git tree has uncommitted changes"
    print(f"\nbse-hpc-run: record #{stored['seq']} -> {log}\nbse-hpc-run: {line}", file=sys.stderr)
    code = m["exit_code"]
    if wd and wd["stopped"]:
        return 124 if wd["reason"] == "time-limit" else 125
    if code < 0:
        return 128 - code
    return code


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if not args or args[0] in ("-h", "--help", "help"):
            print(USAGE)
            return 0 if args else 2
        if args[0] in ("--version", "-V"):
            print(f"bse-hpc-run {__version__}")
            return 0
        if args[0] == "doctor":
            return doctor(as_json="--json" in args[1:])
        if args[0] == "check-proof":
            ok, msg = check_proof(" ".join(args[1:]))
            print(msg)
            return 0 if ok else 1
        if args[0] == "memory":
            return cmd_memory(args[1:])
        if args[0] == "verify":
            return cmd_verify(args[1:])
        return cmd_run(args)
    except chain.LogError as e:
        say(str(e))
        return 2
    except KeyboardInterrupt:
        say("interrupted.")
        return 130
    except Exception as e:  # last resort: still a sentence, not a wall of traceback
        if os.environ.get("HPC_DEBUG"):
            raise
        say(f"something unexpected went wrong ({type(e).__name__}: {e}). Paste this whole message into your AI assistant and ask what to do. "
            f"(Python {platform.python_version()} on {platform.system()}; set HPC_DEBUG=1 and run again for details.)")
        return 2


if __name__ == "__main__":
    sys.exit(main())
