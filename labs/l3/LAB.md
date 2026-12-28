# Lab 3: Same job five ways

*26D025 · session 3 · 70 minutes tonight (the written check takes the first 25): 8 setup and guesses, 20 five ways, 25 cores, 12 your table and your surprise, 5 spare for evidence. Files for this lab live in `labs/l3/`.*

One job, five programs, one answer. The job is a ledger of 10,000,000 payments (account, amount in cents) generated on your laptop from a seed. For each of 5,000 accounts you report the number of payments, the total and the sum of squares (the average and the spread follow from those). You will run it as a plain Python loop, with pandas, with numpy, with Polars and with DuckDB, then with several processes, and time every run on **your** machine. Your ledger, your fingerprint and your timings come from your own laptop. The log is checked by a program, your numbers are checked again in the room and on paper, and the written check uses your own figures. That is on purpose.

> **Remember:** **Wall time** is the clock on the wall, what you wait. **CPU time** is the seconds of core work added up over all cores. **Cores busy** = CPU time / wall time. **Speedup** = old time / new time. All three come from `bse-hpc-run`.

> **Important:** Write your guesses down first (Part 0), then run. `./lab.sh run` calls `bse-hpc-run` for you and logs every run in `hpc-runs.jsonl`: do not edit that file, it is hash-chained. Yellow note = stuck, blue note = done, check me.

> **Careful:** unlike lab 1 this lab runs straight on your laptop, not in a container. The question is what *your* machine does, and Docker Desktop on Mac and Windows lends a box only part of your cores and memory. It is safe by size: the biggest run peaks near 1.7 GiB, the program refuses to start if memory is short, and stops itself after 4 minutes. Plug in the charger and close heavy programs and browser tabs; a laptop on battery saver lies.

## Part 0. Setup and guesses (8 min)

```bash
cd ~/labs && git pull && cd labs/l3
./lab.sh setup <WORD> <GITHUB-NAME>
./lab.sh guess
```
`<WORD>` is on the board; `<GITHUB-NAME>` is your username. Same word and name give the same ledger anywhere; any other pair gives another.
> **You should see:** `setup: 10,000,000 payments for 'your-github-name' (word 'example-word') ...`, `your fingerprint is sig=d90e97f3` (yours differs, as it must; this one is for the word EXAMPLE-WORD), and a line with `cores usable` (ours said 6; yours is your own). Write down your **cores N**. The first run downloads about 200 MB of libraries; do it at home if you can.

Open `predictions.txt`. Replace every `___` with the whole-job seconds you expect (the number `bse-hpc-run` prints), for all five methods and for the parallel run with 1 and with N workers. Then seal it:
```bash
./lab.sh guess seal
```
Sealing runs a tiny command through `bse-hpc-run` that prints your file and its SHA-256 (a fingerprint of the text: change one character and it changes). That record goes into `hpc-runs.jsonl`, before any measured run, so your guesses are fixed in the log. `./lab.sh run` will not start until the seal exists, and it stops again if you edit `predictions.txt` afterwards. Do not use git here: you cannot push to the labs repository, and a local commit would break your next `git pull`. The point is to be wrong on paper before the machine tells you.

## Part A. Five ways (20 min)

```bash
./lab.sh run python
./lab.sh run pandas
./lab.sh run numpy
./lab.sh run polars
./lab.sh run duckdb
```
> **You should see**, each time: `inside the job: load ... compute ... total ...`, then `RESULT sha256=... (matches your setup)`, then `bse-hpc-run: 3.3 s, peak memory 1.1 GiB, exit 0` (ours, for the Python loop; the other four took 0.2 to 0.5 s). **The RESULT is identical for all five.** Amounts are whole cents, so every method must agree to the last digit. A faster method that prints `DOES NOT match` exits with code 3: it is not faster, it is wrong.

`./lab.sh table` shows your runs: wall seconds, CPU seconds, cores busy, peak memory. Copy them into `L3_RESULTS.md`. Then compute **speedup versus the Python loop** and **versus pandas** for each, and put next to each guess its error (guess / real).

Three questions to answer in your notes as you go:
1. Where does the time that is not arithmetic go? `total` minus (`load` + `compute`) is the time importing the libraries; `bse-hpc-run` wall minus `total` is `uv` and Python starting. Work both out for the Python loop and for DuckDB. For which method is the start-up and import bill the biggest share of the wall?
2. Two of your five times are within 20 % of each other. Run both again, three times each. Can you still tell them apart? (Within 20 % you have not shown a difference.)
3. Cores busy is above 1 for pandas and numpy although you wrote no parallel code. Where could the second core come from? (Hint: how is the file read?)

## Part B. Cores (25 min)

The parallel variant: one process reads the file and copies it into shared memory, starts W worker **processes** (separate Python interpreters, each with its own lock, so they truly run side by side), each runs the Python loop on its slice, and the parent adds up the small partial answers.

**1. Two points (6 min).** N is your cores from Part 0.
```bash
./lab.sh run parallel 1
./lab.sh run parallel <N>
```
Read the `phases:` line of each. Compute **S = T1 / TN** and the **serial fraction f**: the share of the one-worker time that does not shrink when you add workers.

> `f = (1/S - 1/N) / (1 - 1/N)`, and the best any number of cores can ever do is `1/f`. That is **Amdahl's law**. A worked number is on the cheat sheet.

> **Careful:** compare parallel N with parallel 1, **not** with the plain Python variant. That is a different program (it loads the data another way), and a wrong pair gives a wrong f.

**2. Predict, then run (6 min).** With *your* f, write down the time you expect with N/2 workers: `T(W) = T1 × (f + (1 - f) / W)`. Then `./lab.sh run parallel <N/2>`. Error in percent? Where in the `phases:` line does your f live?

**3. The wall (8 min).** Now each worker does the fast numpy pass instead of the slow loop:
```bash
./lab.sh run parallel 1 numpy
./lab.sh run parallel <N> numpy
```
> **You should see:** cores busy goes **up**, wall time barely moves, and may go up too (ours: 0.61 s with 1 worker, 0.63 s with 6; CPU seconds 1.4 and 2.0). More cores are busy and nothing finishes sooner. Write one sentence on why. Use the `phases:` lines: how long does the work itself take, and how long does everything around it?

**4. Fill the group table (5 min).** On the board: cores, Python loop seconds, DuckDB seconds, your f.

## Part C. Your surprise (12 min)

Pick the **one** result that surprised you most (a guess that was far off, numpy about equal to pandas, the parallel numpy run that did not speed up). In `L3_RESULTS.md`, four lines: the guess, the number, your cause, and the measurement that supports it (a column of the table, a `phases:` figure, a repeat). A cause with no number behind it does not count.

> ### With an AI assistant
> Allowed, and today is the day to practise. An assistant knows what pandas and Amdahl's law are. It cannot know **your** numbers. Three useful asks:
> 1. **Before Part A:** describe the five methods and ask it to rank them and give seconds for 10 million rows on "a laptop with N cores". Put its numbers beside your guesses. Where it was off by more than 2 times, write why.
> 2. **After Part B:** give it T1, TN and N; ask for f and the ceiling. Redo the arithmetic yourself with the formula. Then ask it to predict the time with N/2 workers and run it. Whose prediction was closer?
> 3. **Your surprise:** ask it to explain. Treat the answer as a hypothesis: find one number of yours that would look different if it were wrong, and go and look.
>
> **How to check:** an answer counts only if a measurement of yours agrees with it. Typical failures: timings stated as facts that nobody measured; mixing up threads and processes; computing f from the wrong pair of runs; an "optimised" rewrite that prints a different RESULT.
> **What to record**, in `L3_RESULTS.md`, four lines per ask: your prompt in one line, its claim in one line, your measurement, and a verdict (confirmed, refuted, could not check). At the sign-off you will be asked which claim it got wrong.

## Debrief questions (in `L3_RESULTS.md`, a few lines each)

1. The Python loop was *X* times slower than DuckDB. Name what the loop does for every row that the others do once for a whole column. Why is its cores-busy figure near 1?
2. Your f and your ceiling `1/f`. A cloud machine has twice your cores: what speedup do you expect from it, with the formula and the number? Would you pay for it?
3. The parallel numpy run had more cores busy and no better time. Give two reasons, each backed by one number from your runs.

## What goes into the repository

In `evidence/l3/<your-github-name>/`: `hpc-runs.jsonl` copied from `~/labs/` (whole, unedited; `uvx bse-hpc-run verify` must say `OK`) · `predictions.txt` (the sealed one, unchanged) · `table.txt` (`./lab.sh table > table.txt`) · `L3_RESULTS.md` (your table with speedups and guess errors, f and the ceiling, the surprise, the three AI asks, the three answers). Once per group, `evidence/l3/GROUP_TABLE.md`: one row per member. This goes into your **group's own repository**, not the labs clone you pulled from. Commit and push it there before you leave; push times are part of the evidence. Then `./lab.sh clean` (asks first).

## At the sign-off

The instructor comes to your blue note. One member (the instructor picks who) reruns a method live, then predicts the time with half the cores and runs it. Then **every member**, on their own laptop, runs in `labs/l3`:

```bash
uvx bse-hpc-run verify
```
(`bse-hpc-run verify` if you installed it.) It prints `OK ... N records, chain intact. Head hash ...`. The instructor writes down the first six characters and the number of records for each of you. Later runs only add records after these, so do not delete or edit the log. One question goes to a member who was **not** typing, with the file closed.

## Side quests for the experienced half

- `L3_ROWS=40000000 ./lab.sh setup ...` (needs 3 GB free), then the numpy runs again: where does the parallel numpy curve flatten, and at how many workers?
- How much of Polars' and DuckDB's lead is parallelism? Linux: `POLARS_MAX_THREADS=1 ./lab.sh run polars` and `taskset -c 0 ./lab.sh run duckdb`. Mac and Windows: say what you would change instead.
- Run parallel with more workers than cores (2N). Predict first.
- `L3_PYTHON=3.13 ./lab.sh run python`: how much does the interpreter version move the loop?

*Not tested for you: macOS, Apple silicon (its efficiency cores will make f look worse), Windows with WSL2, Codespaces. If your numbers look odd, tell a captain which you use.*
