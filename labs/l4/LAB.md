# Lab 4: Bytes are money

*26D025 · session 4 · 60 minutes tonight: 4 setup and guesses, 24 BigQuery, 24 Spark, 8 your verdict. Files for this lab live in `labs/l4/`.*

One question, asked in two places: **where should this job run, and what does it cost?** In Part A you query a big public table in **BigQuery**, a warehouse that bills by the bytes it reads, and watch the bill fall as you add filters. In Part B you rerun your lab 3 job (per account: count, total, sum of squares) on **Spark**, a cluster engine, on your own laptop in a container, and compare it with DuckDB. In Part C you write a verdict. Your job IDs come from your Google account, your dates from your group, your Spark IDs and seconds from your laptop. They are checked in the room and on paper: at the sign-off one of you reruns with a number you have not seen and shows the job in their own console, and then someone who was not typing answers a question with the files closed. Every member also runs `uvx bse-hpc-run verify` in `~/labs`, and I write down the start of your log's fingerprint: the log you hand in must still contain it.

> **Remember:** a **warehouse** keeps data in its own format and bills for the **bytes processed**. A **partition** is a slice of a table (here, one per day); a **cluster column** keeps similar rows together. In **Spark**, the **driver** plans, **executors** run **tasks**, each task handles one **partition** of rows, and a **shuffle** moves rows between tasks so that equal keys meet. One shuffle ends a **stage**.

> **Important:** write your guesses down first (Part 0), then run. `./lab.sh` runs your commands through `bse-hpc-run`, which logs them in `hpc-runs.jsonl`: do not edit that file, it is hash-chained. Yellow note = stuck, blue note = done, check me.

> **Careful (BigQuery):** the sandbox gives you 1 TiB of queries a month, no card, no billing. Run **only** q3, q4 and q5. q0, q1, q2 are **dry runs**: read the estimate, do not press Run. Never click Upgrade or Start free. **Careful (Spark):** the container is capped at 3 GiB of memory and your Docker must have 4 GiB; ports open to your own machine only.

## Part 0. Setup and guesses (4 min)

```bash
cd ~/labs && git pull && cd labs/l4
./lab.sh setup <WORD> <GITHUB-NAME> <GROUP>
./lab.sh guess
```
`<WORD>` is on the board, `<GROUP>` is your group's name. Same word and name give the same ledger anywhere. Because the word is today's, your ledger is new, so your lab 3 DuckDB number is only the old yardstick: you rerun DuckDB on today's ledger in Part B.
> **You should see:** `setup: 10,000,000 payments ...`, `your fingerprint is sig=...` and your group's name. Not pulled the image at home? Start `./lab.sh pull` now (about 800 MB).

Fill in every `___` in `predictions.txt`, then seal it with `./lab.sh guess seal`. That runs a tiny command through `bse-hpc-run` that prints your file and its SHA-256 (a fingerprint of the text), and the record goes into `hpc-runs.jsonl` before any measured run. `./lab.sh bq`, `duckdb` and `spark` will not run until the seal exists, and they stop again if you edit `predictions.txt` afterwards. Do not use git for this: you cannot push to the labs repository, and a local commit would break your next `git pull`.

## Part A. BigQuery: read the bill before you run (24 min)

Open https://console.cloud.google.com/bigquery (sandbox banner, your project). `./lab.sh bq` prints six queries for **your group** (its seven-day window and its wiki are in the first line) and writes them to `bq-queries/` and a form, `bq_dry.txt`. The table is `bigquery-public-data.wikipedia.pageviews_2025`: 64 billion rows of Wikipedia page views, partitioned by day, clustered by wiki and title. Its **Details** tab shows size, partition field, cluster columns and "Partition filter: Required": note them.

**1. Fail on purpose.** Open a new query tab, paste `q0` (no filter) and **do not run it**. Read the red line. Copy its first words into `bq_dry.txt`. Who decided you must filter, and why?

**2. Guess, then read the estimate.** Paste `q1` (the whole of 2025 as a filter), then `q2` (your window). The green line says *This query will process X GB*. The console's "GB" are GiB (2^30 bytes) and its "MB" are MiB: write GiB (an estimate in MB: divide by 1024). Write both in `bq_dry.txt`. Delete the `LIMIT` line of `q2`: what changes? Put it back.

**3. Price it.** Find the on-demand rate on the **official pricing page** (cloud.google.com/bigquery/pricing, the analysis price per TiB for the US). Write the rate and **the date you read it** in `bq_dry.txt`. By hand: `USD = GiB / 1024 x rate`. Price q1 and q2.

**4. Run q3, q4, q5.** For each, paste it, read the estimate **first**, write it in `bq_dry.txt`, then press Run. Keep the `-- q3 ...` first line: it is how Google's records tell your queries apart.
> **You should see:** the estimate for `q3` far below `q2` although the window is the same: the wiki filter hits a cluster column. Ours, for an example window (yours differ): q1 2.38 TiB, q2 about 50 GiB, q3 2.6 GiB, q4 1.2 GiB, q5 0.3 GiB. A run that bills nothing was cached: change a space and rerun.

**5. Google's own record.** Run `jobs.sql` (free; it reads metadata). **Save results, Copy to clipboard**, paste into a new file `bq_jobs.tsv`. It holds your job IDs, the exact bytes processed and billed, and the window and wiki Google saw in your queries.

**6. Receipt.** `./lab.sh bq-record` checks the two files against each other, prints your price table and logs it. It must end `(complete)`.

## Part B. Spark on your laptop: stages, tasks, shuffle (24 min)

**1. The yardstick (2 min).** `./lab.sh duckdb`, three times. Take the median of the `wall`. `./lab.sh table` shows it.

**2. Your first Spark run (4 min).**
```bash
./lab.sh spark df
./lab.sh spark sql
```
> **You should see:** a plan with a line `Exchange hashpartitioning(acct, 200)`, then `inside the job: session start ... run 1 ... run 2 ...`, a `SPARK app=local-... tasks=[s0:N,s1:200]` line (N is the number of cores your Docker gives Spark, up to about 10) and `RESULT ... (matches your setup)`. **The RESULT is the one DuckDB prints.** Ours: about 10 s for the whole command (DuckDB: 0.24 s), on an 8-core Linux machine, 28 Dec 2026. Run 2 is faster than run 1: the JVM has warmed up. A first run after the pull can be slower: ignore it.

**3. Open the UI (6 min).** `./lab.sh spark df --hold 120`, then http://localhost:4040. **Jobs**, then **Stages**: write the id, the number of tasks and the shuffle read/write size of each stage of run 1. (Ignore the Input size column: for this file it shows about 22 KiB although the file is 39 MB, because Spark does not count the column data that the Parquet reader fetches.) **SQL**: click the query and find the Exchange in the picture. Why does the first stage have that many tasks (hint: your cores, but not beyond about 10: Spark cuts this 39 MB file into pieces of at least 4 MiB)? Why does the second have 200 for 5,000 accounts? After the run ends, `./lab.sh ui` replays every run at http://localhost:18080.

**4. Change one thing at a time (10 min).** Predict the wall in your notes, then run. Compare `wall`, `run 1`, `run 2` and the task counts in `./lab.sh table`.
```bash
./lab.sh spark df --parts 8
./lab.sh spark df --parts 2000
./lab.sh spark df --cores 1
./lab.sh spark df --cores 2
./lab.sh spark df --aqe on
```
`--parts` sets `spark.sql.shuffle.partitions`; `--cores` sets how many tasks run at once (`local[N]`); `--aqe on` lets Spark merge small shuffle partitions after seeing real sizes.

**5. Split the wall (2 min).** For the default run: `wall` minus (`session start` + `run 1`) is what the job cannot see: Docker starting the container, the JVM booting, shutting down. Work out DuckDB wall divided by Spark wall.

## Part C. Your verdict (8 min)

`./lab.sh verdict new`, fill `VERDICT.md` in **your own words**: for this job on this machine, which tool, why (two of your numbers), at what data size the answer would change, and how you got that size. Then `./lab.sh verdict stamp`: it checks the file and `bse-hpc-run` logs its fingerprint and the time.

> ### With an AI assistant
> Allowed, and today you practise checking it. It knows what Spark and BigQuery are. It cannot know **your** window, **your** job IDs or **your** laptop's seconds. Three useful asks:
> 1. **Before Part A:** paste your q3 and ask it for the bytes it will process and the price. Put its number beside your estimate. Where is it off by more than 2 times, and which of your filters did it not understand?
> 2. **After Part B:** give it your `./lab.sh table` and ask why `--parts 2000` was slower and what the crossover to a cluster is. Find one number of yours that would look different if its answer were wrong, and look.
> 3. **Part C:** ask it to draft the verdict, then **rewrite it in your words** with your numbers.
>
> **How to check:** a claim counts only if one of your measurements agrees with it. Typical failures: a rate from memory; `LIMIT` said to save money; TB, TiB and GiB mixed; "Spark is faster because it is distributed" at a size where it is not; stage and task counts that do not match your UI.
> **What to record**, in `L4_RESULTS.md`, four lines per ask: your prompt in one line, its claim in one line, your measurement, a verdict (confirmed, refuted, could not check). At the sign-off you may be asked which claim it got wrong.

## Debrief questions (in `L4_RESULTS.md`, a few lines each)

1. Which step of the q1 to q5 ladder saved the most bytes, by what factor, and what in the table's layout made it possible?
2. Your DuckDB wall and your Spark wall. Where did Spark's seconds go, and what would you need to change about the **job** (not the settings) for Spark to win?
3. With `--parts 2000` Spark got slower. Give the reason with one number of yours.

## What goes into the repository

In `evidence/l4/<your-github-name>/`: `hpc-runs.jsonl` copied from `~/labs/` (whole, unedited; `uvx bse-hpc-run verify` must say `OK`) · `predictions.txt` (the sealed one, unchanged) · `bq_dry.txt` · `bq_jobs.tsv` · `table.txt` (`./lab.sh table > table.txt`) · `VERDICT.md` · `L4_RESULTS.md` (your Part A price table, your Part B table with the guesses beside it, the three answers, the three AI asks). This goes into your **group's own repository**, not the labs clone you pulled from. Commit and push it there before you leave: push times are part of the evidence. `./lab.sh clean` only after the sign-off (it asks first).

## Side quests for the experienced half

- Predict the `q3` estimate for another wiki, then check with a dry run. Which wiki is the most expensive?
- Write the partition filter as `DATE(datehour) BETWEEN ...`, then hide the column in arithmetic: does BigQuery still prune?
- `L4_ROWS=40000000 ./lab.sh setup ...` (4 GB free): where does DuckDB overtake itself in wall time, and does Spark start to catch up?

*Not tested for you: macOS and Apple silicon (the image is multi-architecture, so it should pull the arm64 build), Windows with WSL2, Codespaces, Docker with under 4 GiB. If your numbers look odd, tell a captain which you use.*
