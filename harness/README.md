# bse-hpc-run

Run any command, and write down what your machine did while it ran. One line of JSON per run, appended to a log in your group repo. This is how we measure things in 26D025: the numbers come from your laptop, not from a slide.

Status: v0.3.1. Python 3.10 to 3.14 (tests pass on 3.10 to 3.14 on Linux; the CI workflow runs them on Linux, macOS and Windows); uv fetches a suitable Python itself if the machine has none.

## Install

You need `uv` (the setup guide covers it). Then either:

```
uvx bse-hpc-run doctor               # no install, runs from a cache
uv tool install bse-hpc-run          # or install it; then just: bse-hpc-run doctor
```

From the source instead of PyPI: `uvx --from "git+https://github.com/BSE-Cloud-HPC-AI/labs#subdirectory=harness" bse-hpc-run doctor`. From a checkout of this repo: `uv tool install ./harness`, or `uv run --project harness bse-hpc-run doctor`. If the install says an executable already exists, run `uv tool uninstall hpc-run` first and install again.

`uv` downloads its own Python if the machine has none. Nothing here needs admin rights, and `uv tool install` writes only to your home folder.

## Use

```
bse-hpc-run doctor                                  # machine facts + PASS/WARN/FAIL for Docker, git, uv, disk; ends in a proof line
bse-hpc-run check-proof "HPC-PROOF v1 | ..."        # does a pasted proof line still match its code?
bse-hpc-run -- python ml_pipeline.py                # run it, log one record
bse-hpc-run --note "L1 small" -- python ml_pipeline.py
bse-hpc-run verify                                  # has the log been edited?
bse-hpc-run memory [--json]                         # the memory a run may use here, and the watchdog's floor
bse-hpc-run --watch --time-limit 240 -- python big.py   # same run, under the watchdog
```

Run it from inside your group repo. The log is `hpc-runs.jsonl` at the repo root (override with `--log FILE` or `$HPC_LOG`). Commit and push it; the push times (GitHub records them on its own clock) are part of the evidence. Your command keeps the terminal for input, and its output streams live and is also kept (see below); Ctrl-C works. Pass `--no-capture` for programs that need a real terminal for output (full-screen tools). The exit code of your command is the exit code of `bse-hpc-run`.

## The self-check and its proof line

`bse-hpc-run doctor` runs on the student's machine and checks git (and that it knows who you are), uv, Docker (installed and the engine answering) and free disk space. Disk: PASS at 20 GiB or more free, WARN from 10 to 20 (exit code 0, still ready), FAIL below 10 (exit code 1). On plain Windows (PowerShell) it fails on purpose and says to open the Ubuntu window, because the labs run in WSL2. Every FAIL prints one action to take, and a failing run ends with that action.

A run with no FAIL ends with one line to paste into Google Classroom:

```
HPC-PROOF v1 | PASS | 2026-11-24T08:22Z | your-laptop | Debian GNU/Linux 12 (bookworm) x86_64 | 6 cores, 15.6 GiB RAM | docker 29.4.1 | 22.3 GiB free | bse-hpc-run 0.3.1 | code CB60-D9D7
```

The code is the first 8 hex characters of the SHA-256 of everything before ` | code `, shown as `XXXX-XXXX`. `bse-hpc-run check-proof "<line>"` recomputes it.

What that does prove: the line is internally consistent, so a changed word, an edited number, a cut line or a mangled copy no longer matches. The minute and the host name make each run's line different, so one student's line pasted by a second student shows the first student's host name.

What it does not prove: that the machine is the one named (nothing signs the line; the code is public arithmetic, and anyone who reads this repo can produce a matching code for invented fields, which `tests/` pins as a limit), that Docker did anything beyond answering `docker info`, or that the person who pasted it ran it. It is a receipt, not an identity check. The weight comes from the first class, where the numbers are measured again in the room.

## The watchdog

A run can be wrapped in a watchdog that samples the system about twenty times a second and stops the command, **and every process it started**, before it can freeze the machine. It first asks politely (SIGTERM), waits 3 seconds, then forces (SIGKILL); on Windows the stop is forceful at once. It never needs admin rights and adds no dependency.

| Option | Meaning | Default when the watchdog is on |
|---|---|---|
| `--watch` | switch it on with all defaults | |
| `--mem-floor SPEC` | stop when available memory is below the floor. `15%`, `2GiB`, or `15%/1GiB` (the larger of the two); `off` | `15%/1GiB`, never more than 40% of RAM |
| `--swap-limit SPEC` | stop when swap in use has grown by more than this since the start. `1GiB`, `10%`, `off` | `1GiB` |
| `--time-limit SECONDS` | stop after this long; `off` | `300` |

Any of the first three, or `--time-limit`, switches it on; the rest take their defaults. Memory and swap rules need 3 samples in a row (about 0.15 s) over the line, so one noisy sample cannot kill a healthy run; a sample below half the floor stops at once. If the machine is already below the floor when you start, `bse-hpc-run` refuses to start (exit 3, nothing logged) and says to close programs. `bse-hpc-run` exits 124 when the time cap stopped the run and 125 when memory or swap did; the record has the details.

**What "available memory" means, per platform** (`bse-hpc-run memory` prints it; the choice is deliberate and written in `memory.py`):

| Platform | Number used | Caveat |
|---|---|---|
| Linux | psutil `available` (the kernel's MemAvailable: free plus what it can drop for free, such as file cache) | `free` is the wrong column |
| Linux in a container or other cgroup with a limit | the smaller of the above and what is left under the cgroup limit (limit minus usage, inactive file cache not counted, as `docker stats` does); swap from the cgroup | `/proc/meminfo` inside a container shows the host |
| WSL2 | what the WSL2 virtual machine has. Windows caps it, by default at a fraction of the laptop's RAM (`memory=` in `%UserProfile%\.wslconfig`). The report says "wsl" and, when Windows interop allows, also prints the laptop's RAM | the run faces the VM's number, not the laptop's. Untested on real WSL2 |
| macOS | psutil `available` (free plus inactive pages) | macOS compresses memory before it swaps, so "available" can look fine while the Mac is working hard. Untested on a Mac |
| Windows outside WSL | psutil `available`; swap is the page file | the labs run inside WSL2 |

The record gets a `watchdog` object: the rules in force in bytes and seconds, `stopped` (true or false), `reason` (`memory-floor`, `swap-growth` or `time-limit`), a `detail` sentence, `stopped_at_seconds`, the **lowest available memory and the largest swap growth seen** while it ran, the available memory at the start, the RAM the run faced (`ram_seen_bytes`) and where that number came from (`memory_source`: `host`, `cgroup` or `wsl`). Without the watchdog the field is null.

`bse-hpc-run memory --json` prints total, available, swap, source, the floor and the "budget" (available minus floor); lab 1 uses it to choose its three sizes.

## The output fingerprint

Unless you pass `--no-capture`, `bse-hpc-run` copies the command's output (stdout and stderr together) to your terminal and also keeps: `output_sha256` (SHA-256 of everything it printed), `output_bytes` (how much) and `output_tail` (the last 2 KiB). Lab 1 ends with a `RESULT word=... sig=...` line that depends on the class word, so the tail shows that this size and this word were really run. Because the child's output goes through a pipe, programs that check for a terminal print without colours or progress bars; `PYTHONUNBUFFERED=1` is set for the child so lines appear at once.

## What one record holds

| Field | Meaning |
|---|---|
| `seq`, `prev_hash`, `hash` | position in the chain, see below |
| `harness_version`, `schema` | which harness wrote it |
| `hostname` (inside a container this is a new container id every run: it identifies nothing), `os`, `os_detail`, `arch`, `cpu_model` | the machine. `env_tags` says if it ran in `wsl`, a `container`, `codespaces`, or `rosetta` (an x86 Python on an Apple Silicon Mac) |
| `cores_physical`, `cores_logical` | as the OS reports them |
| `ram_total_bytes`, `swap_total_bytes` | inside WSL2 or a container this is what the VM or limit gives you, not the laptop's RAM. `mem_limit_bytes` is the cgroup cap if there is one |
| `started_utc`, `ended_utc`, `wall_seconds` | UTC, ISO 8601. Wall time uses a monotonic clock |
| `exit_code`, `killed_by_signal`, `interrupted` | negative code plus `SIGKILL` on Linux/macOS usually means the out-of-memory killer |
| `peak_rss_tree_bytes` | the largest total resident memory of the command and every process it started, sampled every 100 ms |
| `peak_rss_kernel_bytes` | cross-check from the kernel (Linux, macOS): peak of the single biggest process. Null on Windows |
| `swap_used_start_bytes`, `swap_used_peak_bytes` | system-wide swap in use, before and during. The swap knee in L1 shows up here |
| `cpu_seconds` | user plus system CPU time of the command tree (Linux, macOS). Divide by `wall_seconds` to get how many cores were really busy |
| `watchdog` | rules, whether it stopped the run and why, the lowest available memory and largest swap growth seen. Null if the watchdog was off |
| `output_sha256`, `output_bytes`, `output_tail` | hash and size of all output, and its last 2 KiB. Null with `--no-capture` |
| `command`, `argv`, `cwd`, `note` | exactly what was run |
| `git_sha`, `git_dirty`, `git_branch`, `git_remote` | state of the repo you ran **from**, which in the labs is the public labs checkout, not the group's repo. A SHA only says which version of the labs repository was used. The log file itself is ignored when deciding "dirty". Credentials in a remote URL are stripped |

## What the chain hash does, and does not, prove

Each record stores `hash`, the SHA-256 of its own contents (canonical JSON: keys sorted, no spaces, UTF-8, `hash` field left out), and `prev_hash`, the hash of the record before it. `bse-hpc-run verify` recomputes all of it.

It detects: a number changed by hand, a record deleted from the middle, records swapped, a line pasted in, a half-written file.

It does **not** prove:

- That the numbers are true. Someone who edits a record and then recomputes every hash after it (about ten lines of Python) gets a log that verifies. There is no secret key; students own the machine and the code.
- That nothing was dropped from the end. Cutting the newest records leaves a valid, shorter chain.
- That the run happened on the machine the record names. The harness reports what it is told.
- That the command was honest. A script that sleeps or lies about its result will be logged faithfully.

So: tamper-evident, not tamper-proof. It makes casual editing visible and makes cheating take deliberate effort.

### What the log proves, honestly

- **It proves:** the file is what `bse-hpc-run` wrote, unless someone recomputed it. Within that, which command ran, how long it took, the memory and swap it used, whether the watchdog stopped it, and, from `output_tail`, what the program's last 2 KiB said.
- **It adds, because of the class word:** the `RESULT` line in the tail depends on a word announced in class and on the size, so a log cannot be prepared before class, and a log with a RESULT line that matches the instructor's expected value for that word and size came from a run of that program (or from someone who computed the value some other way, which is the same effort as running it).
- **It does not prove:** that the run happened on the machine named in the record (the harness reports what it is told; students own the machine and the code), that nobody else ran it for the student, that the hashes were not recomputed, or that the number of records is complete. A friend's machine, a cloud machine and a wrapped Python all produce honest-looking logs.
- **What gives it weight is outside the file:** the time GitHub records for each **push** (the commit date is written by the student's own git and can be set to anything, so do not read it), the checkpoints where numbers are reproduced in the room, and the written checks. Treat a failed `verify` as a conversation starter, not a verdict (a merge conflict in the log will also trip it).

Cheap upgrade if needed later: students paste the head hash (`bse-hpc-run verify` prints it) into the checkpoint sheet, which pins the log's length at that moment.

## Design notes

- Python 3.10 is the floor: the syntax and standard library used are 3.10-safe, and the tests run there. 3.9 is refused by `requires-python`; `uv` then picks a newer Python by itself.
- One dependency, `psutil`: the only portable way to read the memory of a process tree and the system's memory on Windows, macOS and Linux. Everything else is the standard library (CPU model on Windows comes from the registry via `winreg`, on macOS from `sysctl`).
- Peak memory is sampled, so a spike shorter than the interval can be missed; the kernel cross-check catches those on Linux and macOS. Summing RSS counts shared pages once per process, so the tree figure can overstate for programs using forked workers. Compare runs of the same kind with each other.
- The run's log record is written when the command ends, under a lock, so parallel runs chain in finish order.
- The harness refuses to start only if it cannot write its log. A broken existing chain produces a warning, not a refusal: losing a measurement is worse.

## Tests

```
cd harness
uv run pytest
```

Includes tests of the watchdog's decision function (synthetic samples), of stopping a whole process tree, of the output fields, and, only when `HPC_DOCKER_TESTS=1` on a Linux machine with Docker, one test that runs a memory-hungry child under a tight floor inside a container with a hard memory limit (it skips everywhere else, including the macOS and Windows runners). It also pins the limits above (tail truncation and full rewrite are asserted as not detected; a forged but self-consistent proof line is asserted as accepted). GitHub Actions (`.github/workflows/ci.yml` at the repo root) runs them on Ubuntu, macOS and Windows.
