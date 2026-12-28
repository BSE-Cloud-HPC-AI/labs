# Lab 2: Shrink it, fix the compose

*26D025 · session 2 · 75 minutes: 5 start, 35 shrink the image, 35 fix the compose project. Files for this lab live in `labs/l2/`.*

Two jobs. First, an image that is far too fat and slow to rebuild: make it small and quick without changing what it prints. Then a three-service project (api, worker, database) broken in four ways: find the four faults from what the machines tell you. Your numbers come from your own laptop, and your faults come from your group's card. They are checked in the room and again after class. At the checkpoint the instructor adds one new fault to your fixed project, and you find it live, with no assistant. That is on purpose.

> **Remember:** An **image** is a read-only stack of layers. A **container** is a process started from an image, with walls. **Compose** is a file that runs several containers together. Everything here has memory caps and ports open to your own machine only (`127.0.0.1`). `./lab.sh clean` at the end gives your disk back.

> **Important:** Time builds with `bse-hpc-run` exactly as shown. It records your machine and your seconds in `hpc-runs.jsonl`, which is hash-chained: do not edit it. Yellow note = stuck, blue note = done, check me. Done early? Help a neighbour.

## Part 0. Start (5 min)

```bash
cd ~/labs && git pull && cd labs/l2
./lab.sh setup <GROUP> <CODE>
```
`<GROUP>` and `<CODE>` are both on your group's **card**, handed out in the room: the group name in lower case, and a code of six characters like `7K3-M2Q`. Same group and code give the same project on every laptop in the group; other groups get other faults. A wrong pair is refused. Keep the card. Do not share your code with another group.
> **You should see:** `gen: project for group '...' written to compose/`, and a 160 to 300 MB file in `shrink/scratch/` (not committed to git). Note its name. Images not pulled at home? Start Part A step 2 now: about 600 MB first.

## Part A. Shrink it (35 min)

`shrink/` holds a small data application: `report.py` reads a table of quarterly indicators and prints a report ending in a `RESULT sha256=...` line, a fingerprint of the report. **Make the image much smaller and faster to rebuild, with the same RESULT line.**

**1. Read first (3 min).** Open `shrink/Dockerfile` (eight lines). Write down three things you think are wrong. Then `ls -lh shrink shrink/scratch`.

**2. Build it, cold (5 min).** `--no-cache` means "remember nothing".
```bash
uvx bse-hpc-run --note "L2 fat cold" -- ./lab.sh build shrink l2-fat --no-cache
```
(Installed with `uv tool install bse-hpc-run`? Drop `uvx`.)
> **You should see:** a long plain log, `transferring context: 314.73MB` (yours differs: it includes your big file) and `bse-hpc-run: ... s, ... exit 0`. A cold build takes from half a minute to a few minutes, depending on your internet.

**3. Size and output (3 min).**
```bash
docker images l2-fat
docker run --rm l2-fat
```
> **You should see:** `l2-fat  latest ...` with about 2.3 to 2.5 GB disk usage (it includes your big file) and 0.7 to 0.8 GB content size. Use **DISK USAGE** (older Docker: the one `SIZE` column). `CONTENT SIZE` is what travels over the network, compressed. The report ends `RESULT sha256=a14ed0d1f5222743` and `ran as uid=0`. Write both down: after the fix the RESULT must be identical.

**4. Warm build (3 min).** One line changes:
```bash
echo "# touched" >> shrink/report.py
uvx bse-hpc-run --note "L2 fat warm" -- ./lab.sh build shrink l2-fat
```
> **You should see:** a time close to the cold one or longer, never much shorter. A **warm** build reuses cached steps, and this one could not. Before you read on, say in one sentence which Dockerfile line made one edited comment cost the whole install.

**5. Diagnose (8 min).** Find **at least five** things wrong, with evidence:
```bash
docker history l2-fat
docker run --rm l2-fat id
docker run --rm l2-fat du -sh /root/.cache /var/lib/apt/lists
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock wagoodman/dive:v0.13.1 l2-fat --ci
```
> **Careful:** `dive` says "efficiency 99.4 %" for this image. Efficiency counts bytes repeated across layers, not bytes you never needed. A 2.5 GB image can be 99 % efficient. Your size number is `docker images`.

**6. Fix it (10 min).** Edit `shrink/Dockerfile`, add `shrink/.dockerignore`. **Target: under 450 MB, same RESULT, a warm rebuild far faster than before.**
```bash
uvx bse-hpc-run --note "L2 slim cold" -- ./lab.sh build shrink l2-slim --no-cache
echo "# touched again" >> shrink/report.py
uvx bse-hpc-run --note "L2 slim warm" -- ./lab.sh build shrink l2-slim
docker run --rm l2-slim
```
> **You should see:** a context of a few kB, under 450 MB (ours: about 380 MB), a warm build far faster than the cold one (a few seconds; up to half a minute on a busy or slow disk, with `CACHED` at the `pip install` step), the **same** RESULT, and `ran as uid=` not 0.

| If you see | Do this |
|---|---|
| RESULT differs | leave `requirements.txt` and `data/` alone |
| `ModuleNotFoundError` | the dependencies are not installed in the final image |
| warm build still slow | something above your `pip install` changes when the code does: check the order |

**7. Your numbers (3 min).** `./lab.sh numbers`. Record in the group table: size before and after, the four build times, your five faults with the command that proved each.

## Part B. Fix the compose (35 min)

`compose/` is a small system: `api` (answers on `http://127.0.0.1:8080`), `worker` (stores a reading every 2 seconds), `db` (PostgreSQL). **Four things are broken, each in a different place, and some hide others.** Your neighbour group has other faults. Nobody tells you which; the machines do. The faults come in five kinds (the table on the cheat sheet lists them), and you get four. At the checkpoint you meet the fifth.

**1. Watch it fail (5 min).**
```bash
uvx bse-hpc-run --note "L2 compose before" -- ./lab.sh check
cp compose/receipt.txt compose/receipt-before.txt
```
First run builds and starts everything: 1 to 3 minutes.
> **You should see:** four lines (the app answers, services stay up, the worker adds rows, data survives a restart) and `RESULT: n of 4 PASS`, usually 0 or 1. A FAIL says **where to look**, not what is wrong.

**2. The kit (from `compose/`).**

| You want | Type |
|---|---|
| who runs, who exited, which ports | `docker compose ps -a` |
| what a service said | `docker compose logs --no-color api` (or `worker`, `db`) |
| the file as Compose reads it, `.env` filled in | `docker compose config` |
| why a container stopped | `docker inspect -f '{{.State.ExitCode}} {{.State.OOMKilled}} {{.RestartCount}}' l2-<group>-worker-1` |
| what is mounted where | `docker inspect -f '{{range .Mounts}}{{.Type}} {{.Name}} -> {{.Destination}}{{"\n"}}{{end}}' l2-<group>-db-1`, and `docker volume ls` |
| what the host sees | `curl -v http://127.0.0.1:8080/health` |
| apply a fix | edit, then `docker compose up -d` (plain `docker compose down` first if you changed storage) |

**The rule:** for each fault, *first* copy the exact line that showed it (log line, status, number) into your notes, *then* name the cause in one line, *then* change one thing and look again. That line holds your container names, addresses and times: nobody else has it.

> **Careful:** `docker compose down -v` deletes this project's volumes: fine here, never in another project's folder. No `docker system prune` on a laptop with other work on it.

**3. Done (last 5 min).**
```bash
uvx bse-hpc-run --note "L2 compose after" -- ./lab.sh check
```
> **You should see:** `RESULT: 4 of 4 PASS`. At 3 of 4 with 5 minutes left, put up a blue note with your notes anyway: explaining a fault you could not fix counts.

## At the checkpoint (about 2 minutes with the instructor)

First copy your four fixed files and `receipt.txt` from `compose/` into your evidence folder. The instructor changes the files in `labs/l2/compose/`, so the copy stays safe.

The instructor picks one of you to drive. Have these ready, in a clean terminal in `labs/l2`:
1. `./lab.sh check`, left running, ending in `RESULT: 4 of 4 PASS`.
2. `docker images | grep '^l2-'` and `docker run --rm l2-slim` (the RESULT line and `ran as uid=` not 0).
3. `./lab.sh numbers` and `uvx bse-hpc-run verify`.

**Everyone in the group, on their own laptop:** run `uvx bse-hpc-run verify` and show the line. The instructor writes down the number of records and the first six characters of the head hash for each of you, so your log cannot lose records later. From the driver's laptop they also note the start of the slim image ID. Then they **change your fixed project** and restart it. You get 90 seconds, a terminal, and your own head: no assistant, no phone, no neighbours. Say out loud what you run, what you see, the cause in one line, and the line you would change. Then the instructor puts your files back. After that, one of you who was **not** typing gets one why-question, with the file closed.

Do not run `./lab.sh clean` until you are signed off. The sign-off needs the images on your disk.

## Debrief questions (in `L2_RESULTS.md`, a few lines each)

1. Your warm fat build took about as long as the cold one; the warm slim build was several times faster. Explain both with Dockerfile lines, not with the word "caching".
2. For each of your four faults: the exact symptom line, how you found it, the one-line cause, the line you changed. Which fault hid another?
3. Your image went from *A* to *B*. A cloud service starts a new machine and pulls it first. Estimate the time added for each on a 25 MB/s link, using the right size column.

## What goes into the group's repository

In `evidence/l2/<your-github-name>/`: `hpc-runs.jsonl` copied from `~/labs/` (whole, unedited; `uvx bse-hpc-run verify` must say `OK`) · `numbers.txt` (`./lab.sh numbers`) · `logs/` (the four build logs) · your final `Dockerfile` and `.dockerignore` · `history-fat.txt` and `history-slim.txt` (`docker history`) · `compose/` with your fixed `compose.yml`, `.env`, `app.env`, `api.env`, `receipt-before.txt` and `receipt.txt`. Once per group, `evidence/l2/L2_RESULTS.md`: sizes and times per member, the four faults, the three answers.

Check that your evidence copy of `compose/` is your fixed one. Commit and push before you leave. Then, once you are signed off, `./lab.sh clean` (it asks first).

## Side quests for the experienced half

- **Under 320 MB** (ours: 298): `--no-compile`, delete the packages' `tests/` folders in the same `RUN`, remove `pip` itself.
- A **multi-stage** build of the same image. Does it help here? When would it?
- Pin the base by **digest** (`FROM python@sha256:...`). What do you gain, what do you lose?
- `RUN --mount=type=cache,target=/root/.cache/pip`: compare the cold time after changing `requirements.txt`.
- Compose: a healthcheck for `api` and `docker compose up -d --wait`; read the worker's wall in `/sys/fs/cgroup/memory.max` inside its container and its host PID with `ps` (on a Mac or Windows: `docker run --rm --pid=host alpine:3 ps -o pid,ppid,args`).
- Why would `RUN rm -rf /root/.cache` as a last line not have shrunk the fat image?

*Not tested for you: macOS, Windows with Docker Desktop, Apple silicon (sizes will differ), Codespaces. If your numbers look odd, tell a captain which you use.*
