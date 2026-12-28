"""L4 Part B: the L3 job (count, total and sum of squares per account) on LOCAL Spark, in a container.

Runs inside the pinned Spark image, started by ./lab.sh (do not run it by hand). No numpy in the image, so the
fingerprint is computed in plain Python; it is the same digest L3 prints, so the answers can be compared.

  spark-submit spark_job.py --form df|sql [--cores N] [--parts P] [--aqe on|off] [--runs R] [--hold S]

The job does the same thing twice in one session (--runs 2): the first run pays for the JVM warming up, the second
does not. Spark writes an event log, so ./lab.sh ui can show the stages of a run after it has finished.
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import time

DATA = "/data"
K = 5000


def cgroup_cpu_seconds():
    """CPU seconds used by everything in this container so far (cgroup v2, then v1); None if unreadable."""
    try:
        for line in open("/sys/fs/cgroup/cpu.stat"):
            if line.startswith("usage_usec"):
                return int(line.split()[1]) / 1e6
    except OSError:
        pass
    try:
        return int(open("/sys/fs/cgroup/cpuacct/cpuacct.usage").read()) / 1e9
    except OSError:
        return None


def cgroup_peak_mib():
    for p in ("/sys/fs/cgroup/memory.peak", "/sys/fs/cgroup/memory/memory.max_usage_in_bytes"):
        try:
            return int(open(p).read()) / 2**20
        except OSError:
            pass
    return None


def digest(rows):
    n = [0] * K
    s = [0] * K
    q = [0] * K
    for r in rows:
        a = r["acct"]
        n[a], s[a], q[a] = r["n"], r["s"], r["q"]
    return hashlib.sha256(struct.pack("<%dq" % (3 * K), *n, *s, *q)).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--form", choices=["df", "sql"], default="df")
    ap.add_argument("--cores", type=int, default=0, help="task slots (local[N]); 0 = every core the container sees")
    ap.add_argument("--parts", type=int, default=200, help="spark.sql.shuffle.partitions (Spark's own default is 200)")
    ap.add_argument("--aqe", choices=["on", "off"], default="off", help="adaptive query execution (Spark 4 default is on; the lab starts with it off)")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--hold", type=int, default=0, help="seconds to keep the Spark UI up on port 4040 at the end")
    a = ap.parse_args()

    state = json.load(open(f"{DATA}/state.json"))
    master = f"local[{a.cores}]" if a.cores else "local[*]"

    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F

    cpu0 = cgroup_cpu_seconds()
    t0 = time.perf_counter()
    spark = (SparkSession.builder.master(master).appName(f"l4-{a.form}")
             .config("spark.sql.shuffle.partitions", a.parts)
             .config("spark.sql.adaptive.enabled", "true" if a.aqe == "on" else "false")
             .config("spark.ui.showConsoleProgress", "false")
             .config("spark.eventLog.enabled", "true").config("spark.eventLog.dir", "/events")
             .getOrCreate())
    sc = spark.sparkContext
    sc.setLogLevel("ERROR")
    t_session = time.perf_counter() - t0

    print(f"job: spark {spark.version} | {a.form} | master {sc.master} | shuffle.partitions {a.parts} | aqe {a.aqe} | "
          f"{state['rows']:,} payments | sig {state['sig']}", flush=True)

    def build():
        """The query as a fresh DataFrame each time, so run 2 cannot reuse the shuffle files of run 1."""
        df = spark.read.schema("acct int, amt bigint").parquet(f"{DATA}/ledger.parquet")
        if a.form == "df":
            return df, df.groupBy("acct").agg(F.count("*").alias("n"), F.sum("amt").alias("s"),
                                              F.sum(F.col("amt") * F.col("amt")).alias("q"))
        df.createOrReplaceTempView("ledger")
        return df, spark.sql("SELECT acct, count(*) AS n, sum(amt) AS s, sum(amt * amt) AS q FROM ledger GROUP BY acct")

    df, q = build()
    in_parts = df.rdd.getNumPartitions()
    print("plan (the line starting Exchange is the shuffle):")
    plan = q._jdf.queryExecution().explainString(spark._jvm.org.apache.spark.sql.execution.ExplainMode.fromString("simple"))
    for line in plan.splitlines():
        if line.strip() and not line.startswith("=="):
            print("   " + line.rstrip())

    times = []
    rows = None
    for i in range(a.runs):
        sc.setJobGroup(f"run{i + 1}", f"{a.form} run {i + 1}")
        t = time.perf_counter()
        rows = build()[1].collect()
        times.append(time.perf_counter() - t)

    # what Spark itself says it did, for the first run: stages and tasks
    tr = sc.statusTracker()
    stages = []
    for jid in tr.getJobIdsForGroup("run1"):
        for sid in tr.getJobInfo(jid).stageIds:
            si = tr.getStageInfo(sid)
            stages.append((sid, si.numTasks))
    cpu1 = cgroup_cpu_seconds()
    peak = cgroup_peak_mib()
    dg = digest(rows)
    ok = dg == state["digest"]

    print(f"inside the job: session start {t_session:.2f} s | " +
          " | ".join(f"run {i + 1} {t:.2f} s" for i, t in enumerate(times)) +
          " (run 1 runs on a cold JVM; run 2 is the same query again on a warm one)")
    cores_busy = ""
    if cpu0 is not None and cpu1 is not None:
        cores_busy = f" | container CPU {cpu1:.1f} s"
    print(f"container: peak memory {peak:.0f} MiB{cores_busy}" if peak else f"container:{cores_busy}")
    print(f"SPARK app={sc.applicationId} input_partitions={in_parts} stages={len(stages)} "
          f"tasks=[{','.join(f's{sid}:{n}' for sid, n in stages)}] cores={sc.defaultParallelism} parts={a.parts} aqe={a.aqe}")
    print(f"RESULT sha256={dg[:16]} {'(matches your setup)' if ok else '(DOES NOT match your setup)'}", flush=True)

    if a.hold > 0:
        print(f"job: Spark UI is open at http://localhost:4040 for {a.hold} s (Ctrl-C ends it). This run does not count as a timing run.", flush=True)
        try:
            time.sleep(a.hold)
        except KeyboardInterrupt:
            pass
    spark.stop()
    sys.exit(0 if ok else 3)


if __name__ == "__main__":
    main()
