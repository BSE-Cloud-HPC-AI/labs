# Lab 1: The machine and the shell

*26D025 · session 1 · 75 minutes: 20 setup clinic, 20 shell kit, 35 measuring. Files for this lab live in `labs/l1/`.*

Today your laptop is the instrument. By the end you will know how many cores and how much memory your machine really gives a program, at what size a program stops getting slower in a straight line, and what happens when it runs out of memory. The sizes are worked out from **your** machine, so your wall will not be your neighbour's. Your numbers are checked in the room and on paper, which is why they have to be yours.

> **Remember:** This lab fills your laptop's memory on purpose, on your own machine, no container. Here is what to expect. The first run is small. The second comes near the edge, and you may see the fan spin up and other programs stutter for a few seconds. The third goes past what your memory can hold, and the run **stops itself**: a watchdog inside `bse-hpc-run` checks memory ten times a second and stops the program, and everything it started, when available memory falls too low, when swap grows too much, or after 4 minutes. Stopped is a result, not an error. We tested this on Linux only; if your laptop stutters badly, press Ctrl+C, tell us, and use the box (last section). Plug in the charger and close browsers first.

## Part 0. Setup clinic (20 min)

Done already? Do steps 1 to 4, then **help a neighbour** (that makes you a **captain**: you help with setup errors and never type on another keyboard). Yellow note on your laptop means "I am stuck", blue means "I am done, check me".

1. Open your terminal (Ubuntu window on Windows, Terminal on Mac). Run `uvx bse-hpc-run doctor`. You should see `RESULT: 6 of 6 PASS`. A FAIL line comes with a fix; follow it.
2. Get the lab files and go into the folder: `git clone https://github.com/BSE-Cloud-HPC-AI/labs ~/labs && cd ~/labs/labs/l1` (the address is on the board). Then `ls`: you should see `lab.sh`, `box.sh`, `ml_pipeline.py`, `plan.py`, `summary.py`.
3. Save the **class word** from the board: `./lab.sh word WORD`. It seeds your data. A run made with another word, or before the word was announced, will not match at the checkpoint.
4. Download the libraries once: `./lab.sh warm`. About 300 MB, one or two minutes. The last lines show `RESULT word=... sig=...`. Done at home? It finishes in seconds.

| If you see | Do this |
|---|---|
| `Permission denied` on `./lab.sh` | `chmod +x lab.sh`, or run `bash lab.sh ...` |
| `bad interpreter` or `^M` | the file has Windows line endings. Clone again from inside Ubuntu, not from Windows |
| `your bse-hpc-run is too old` | `uv tool upgrade bse-hpc-run`, or put `uvx bse-hpc-run@latest` in front of your command |
| Download stuck on the network | flag a captain; do the next part and warm up later |
| Nothing works | tell us. The box (last section) or Codespaces also run this lab |

## Part 1. Shell survival kit (20 min)

Open `SHELL_KIT.md` and work through it. It is seven small tasks. Each one ends in something you can check.

## Part 2. Measure your laptop (35 min)

**Goal:** run one workload at three sizes chosen from your machine's memory, find where it stops behaving, and log everything with `bse-hpc-run`.

The workload, `ml_pipeline.py`, builds a table of random economic indicators, compares rows with each other and trains a model. More rows mean more memory and more time. `lab.sh` does the rest, and calls `bse-hpc-run` for you, so every run goes to `hpc-runs.jsonl` with your cores, memory, time and peak memory.

> **Important:** Type `./lab.sh run ...` exactly as shown, and do not edit `hpc-runs.jsonl`. It is hash-chained, and `bse-hpc-run verify` will notice. Each record also keeps the end of the program's output, which carries the class word's `RESULT` line.

### Step 1. What does your machine have? (3 min)

```bash
./lab.sh plan
```
> **You should see:** the memory a program may use, how much is available right now, the watchdog's floor (the run is stopped below it), the room in between, and three sizes: `small`, `medium`, `large`. The sizes are saved, so they stay put while you work.

Write down **cores** (`nproc`, or the `cores` figure in your table later) and **memory a program may use**. On Windows this is what WSL2 was given, usually half the laptop's RAM, not the laptop's RAM. Normal. No room? Close programs, `./lab.sh forget`, `./lab.sh plan`.

### Step 2. Small and medium (6 min)

```bash
./lab.sh run small
./lab.sh run medium
```
> **You should see:** lines starting `[+]`, three `step took` lines, `RESULT word=... sig=...`, then `bse-hpc-run: 6.2 s, peak memory 1.4 GiB, exit 0 (watchdog on, never tripped; lowest available memory 2.0 GiB)`. (Ours, on a test machine limited to 3 GiB: small 1,000,000 rows, 3.2 s, 496 MiB; medium 2,100,000 rows, 6.2 s. Yours differ, because your sizes differ.)

Write down **rows**, **wall seconds** and **peak** for each.

### Step 3. Large: the run that stops (3 min)

```bash
./lab.sh run large
```
> **You should see:** the run starts, then `bse-hpc-run: WATCHDOG stopping the run (memory-floor): available memory fell to ...`, and a last line that says `STOPPED BY THE WATCHDOG`. It stops within seconds, because the size is past your room. If it **finished**, your machine had more room than we estimated: good, that is your result; go on.

That is the watchdog doing its job. Without it, the operating system would first push cold data to **swap** (disk space used as slow overflow memory) and, once that is full too, kill the biggest program (SIGKILL, exit -9).

| If a run says | It means |
|---|---|
| `already short of memory` | something else is using your RAM. Close it and run again. Nothing was run or logged |
| `STOPPED (time)` | the run lasted 4 minutes: your machine is slow at this size. A valid result |
| `STOPPED (swap)` | swap grew past 1 GiB: your machine is paging. A valid result |
| `exit -9`, `KILLED` | the operating system's out-of-memory killer got there before the watchdog. Valid; tell us |
| `XGBoost did not load` (Mac) | `brew install libomp` fixes it; or carry on, the run uses another library and says so |

### Step 4. Find your wall (8 min)

Take the largest size that finished (A) and the smallest that was stopped (B). Run a number between them, and repeat until A and B are within 10 percent:

```bash
./lab.sh run 4200000
```
Write down the largest size that finished: **your wall**, in rows. It should be near where your memory ends, not near your neighbour's.

### Step 5. Your table (3 min)

```bash
./lab.sh table
```
> **You should see:** one line per run: wall seconds, **s per M** (seconds per million rows, for runs that finished), peak MiB, **swap +MiB** (swap that run used), **cores busy** (CPU seconds divided by wall seconds), and `ok` or `STOPPED`.

Is seconds per million rows flat from small to medium, or higher? Part of the rise is the program (the distance step grows with the square of its size) and part is memory running short. The `swap +MiB` column tells you which.

### Step 6. Cores (6 min)

```bash
L1_CORES=1 ./lab.sh run small
./lab.sh run small
```
The first limits the program to one core, the second uses all. Compute **speedup = seconds with 1 core / seconds with all cores**, and compare with your core count. Put your group's row on the board: cores, memory, rows and seconds at small, your wall, speedup.

### Step 7. Watch it live (4 min, if time)

Two terminals. In the first: `./lab.sh run medium`. At once, in the second: `htop` (Mac: `top`). Watch **RES** climb and **CPU%** pass 100. `q` quits.

## Debrief questions (answer in your group's `L1_RESULTS.md`, a few lines each)

1. Your wall and your neighbour's differ. What in `./lab.sh plan` explains it? Did seconds per million rows rise before your wall? (If not, say what that tells you.) Why did the large run stop instead of crawling on?
2. You had *N* cores. Why was the speedup not *N*? Use the cores-busy column and the 1-core time.
3. A colleague says "just rent a machine with more cores". Using your table, would you buy cores or memory for this job, and what would you measure before paying?

## What goes into the group's repository

In the group repo, folder `evidence/l1/<your-github-name>/`:

- `hpc-runs.jsonl` copied from `~/labs/hpc-runs.jsonl` (the whole file, unedited)
- `table.txt`: the output of `./lab.sh table`
- once per group, `evidence/l1/L1_RESULTS.md`: one table with a row per member, plus the three answers

Run `uvx bse-hpc-run verify` first. It must say `OK`. Commit and push before you leave. If your group repository does not exist yet, keep the files and push before class 2. GitHub records the time of each push, and that time is part of the evidence.

**Sign-off (in the room, from 20:00):**

- **Every member** runs `uvx bse-hpc-run verify` and leaves the line on screen. The instructor writes down the first six characters of the head hash and the number of records. Do not edit the log after that; later runs are fine, they are added after it.
- The instructor picks one of you to rerun `./lab.sh run small` from a clean terminal.
- One why-question goes to a member who was not typing, with the files closed.

## The box: for Codespaces, for a laptop that misbehaves

The box runs the same workload in a Docker container with a hard wall of 1 GiB of memory (plus 1 GiB of swap) and a 90 second limit, so nothing can hurt your machine, but everyone's wall is nearly the same. Use it in a Codespace, or if the native run froze or stuttered. Run `./box.sh word WORD`, then `./box.sh build` once (about 300 MB), then `./box.sh run 1000000`, `./box.sh run 2000000` and `./box.sh run 3000000` (the last is killed, exit -9: that is the experiment). `./box.sh table` and `BOX_CORES=1 ./box.sh run 2000000` work as before. Tell us which one you used.

*Side quest: predict your wall before you run it, from the memory model in `ml_pipeline.py`.*
