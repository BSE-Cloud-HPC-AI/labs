# Cheat sheet 4: where companies keep data, and what a query costs

*Keep this page. 26D025 · session 4.*

## Storage and compute are two bills

Data sits in cheap files in object storage (Parquet, or Google's own format). Compute is rented separately, by the second or by the byte. Storing a terabyte for a month costs a few dollars; **scanning** it every hour costs a lot more. A **warehouse** (BigQuery, Snowflake) keeps the data in a format only its own engine reads. A **lakehouse** (Spark with Delta or Iceberg) keeps open Parquet files plus a transaction log, so many engines can read the same data.

## Bytes scanned times price (BigQuery on-demand)

`cost = bytes processed / 2^40 x rate`, with the rate in USD per **TiB** (2^40 bytes = 1,099,511,627,776). We read **USD 6.25 per TiB** on the pricing page on 13 Dec 2026 (the first TiB each month is free; look it up again before you quote it). The console's "GB" are GiB (2^30). Billing rounds up to a whole MiB and charges at least 10 MB per table (the pricing page).

| You do | Bytes scanned | Why |
|---|---|---|
| select fewer **columns** | fall | each column is stored apart; you pay for the columns you touch |
| add `LIMIT 10` | **same** | the engine reads first, then cuts |
| filter the **partition** column | fall a lot, known **before** you run | whole partitions (here, one per day) are skipped |
| filter a **cluster** column | fall, often shown in the estimate too | rows are sorted by it, so blocks are skipped |
| `SELECT *` on a wide table | rise | every column |

A **partition** is a slice of the table (here: a day). **Clustering** sorts the rows inside by up to four columns. Cluster instead of partitioning when a partition would be under about 10 GB. A table can **require** a partition filter (ours does): a filter that covers the whole year still passes, and still prunes nothing.

## A Spark job in one drawing

```
  your code (driver) ──plan──>  executor (a JVM; one task slot per core)
                                ┌────────────────────────────────────────┐
   Parquet file ──split──>      │ STAGE 1: one task per input partition  │
   (partitions of rows)         │  read, then a PARTIAL sum per account  │
                                └───────────────┬────────────────────────┘
                              SHUFFLE: rows with the same key travel to the same
                              bucket: hash(account) % spark.sql.shuffle.partitions
                                ┌───────────────┴────────────────────────┐
                                │ STAGE 2: one task per shuffle partition│
                                │  add the partials, send the answer up  │
                                └────────────────────────────────────────┘
   rule: tasks in a stage = partitions;  tasks running at once = cores;  a shuffle ends a stage.
```

Input pieces: Spark aims for one per core but never cuts a piece below 4 MiB, so this 39 MB file gives one per core up to 9 cores and about 10 on any bigger machine.

**Narrow** step (`filter`, `select`): each output partition needs one input partition, no shuffle. **Wide** step (`groupBy`, join, `orderBy`): a shuffle, a stage boundary, disk and network. The partial sum before the shuffle is why this job moves so little. **AQE** (adaptive execution) merges tiny shuffle partitions after it sees real sizes. In the UI: stages, tasks, shuffle read and write; in `explain()`: the line `Exchange`.

## When a cluster pays

| Situation | Reach for |
|---|---|
| data fits one machine's disk and you are one user | **one machine, DuckDB or Polars on Parquet** |
| many people query the same big tables, need shared rules and history | a warehouse or lakehouse |
| one scan or join needs more memory or disk than a big VM has | a cluster (Spark) |
| a job runs many hours and must survive a lost machine | a cluster |
| tables stay big but each query touches a small part | partition and cluster first, then reconsider |

Before you rent a cluster, ask its **COST**: how many cores it needs to beat one competent thread. A 64-core, 256 GB machine is one cloud instance. Tigani's counts (his claims, from BigQuery customers; he now sells a single-node product): most customers held under a terabyte, and 90 % of queries read under 100 MB.

## Data versioning, two lines

- **Delta time travel:** the table's transaction log records every change, so `SELECT * FROM t VERSION AS OF 3` reads an older state; `VACUUM` deletes old files and the ability to go back.
- **DVC:** git for big files: git stores a small pointer file, the data sits in object storage, and `dvc checkout` brings back the version a commit points to.

## Three numbers to know about your machine

1. **DuckDB:** ______ s. **Spark** (same job, run 1 / run 2 / whole command): ______ / ______ / ______ s.
2. **Spark tasks** in the stage before and after the shuffle: ______ and ______. **Bytes** of your q3: ______ GiB, USD ______.
3. **Your crossover:** the data size where you would stop using one machine: ______ GB.

## Mentioned, not taught

Delta, Iceberg, Hudi · Capacitor, Dremel, Colossus (BigQuery's insides) · slots and editions (pay per slot-hour instead of per byte) · skew (one key holds most rows: one task is slow and the stage waits for it) · broadcast joins · spill to disk · Photon · materialized views and BI Engine · Snowflake, Redshift, Athena.
