#!/usr/bin/env bash
# Lab 4 helper. Works in bash on Linux, macOS (bash 3.2) and WSL2. Needs uv and Docker (and bse-hpc-run, which it fetches itself).
#
#   ./lab.sh setup WORD NAME GROUP     make your ledger (the same one as lab 3 if the word and name are the same) and save your seed
#   ./lab.sh pull                      download the Spark image (about 800 MB; do it at home)
#   ./lab.sh guess                     create predictions.txt, the sheet you fill in BEFORE the first run
#   ./lab.sh guess seal                once it is filled in: seal it in your bse-hpc-run log (no git); measured commands need the seal
#   ./lab.sh bq                        Part A: your group's queries, written to bq-queries/
#   ./lab.sh bq-record                 Part A: check bq_dry.txt and bq_jobs.tsv, print your price table, log it
#   ./lab.sh duckdb                    Part B: your L3 job, DuckDB, on this ledger, logged
#   ./lab.sh spark df|sql [options]    Part B: the same job on local Spark in a container, logged
#                                        --cores N   task slots (default: all)       --parts P  spark.sql.shuffle.partitions (default 200)
#                                        --aqe on|off  adaptive execution (default off)   --runs R  repeats in one session (default 2)
#                                        --hold S    keep the live UI on http://localhost:4040 for S seconds (not a timing run)
#   ./lab.sh ui [stop]                 browse the stages of finished runs at http://localhost:18080
#   ./lab.sh table                     your L4 runs from the bse-hpc-run log
#   ./lab.sh verdict new|stamp         Part C: create VERDICT.md, then check it and record it
#   ./lab.sh clean [--image]           remove your data, the volume and the containers (--image: the Spark image too). Asks first
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE"
ROWS=${L4_ROWS:-10000000}
PYV=${L4_PYTHON:-3.12}
DATA=${L4_DATA:-$HERE/l4-data}
export L4_DATA="$DATA"
if ROOT=$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null); then LOGDIR=$ROOT; else LOGDIR=$HERE; fi
LOGFILE=${HPC_LOG:-$LOGDIR/hpc-runs.jsonl}
COMPOSE="docker compose -f $HERE/compose.yml"
IMAGE_REF=$(sed -n 's/^ *image: *\(spark:[^ ]*\).*/\1/p' "$HERE/compose.yml" | head -1)
RUN="uv run --python $PYV --quiet --no-project"

# =============================================================================================================
# THE SEED, IN ONE PLACE. Nothing else in this lab decides what makes your data and your queries different.
#   ledger seed (A, B)  the same mechanism as lab 3: job.py hashes "A|B". With the lab 3 word and your GitHub name
#                       you get exactly the ledger you timed last week.
#   query seed (A, B)   chooses your group's BigQuery window and wiki (bq.py hashes "A|B" the same way).
# Today: A is the class word, B is your GitHub name (ledger) or your group name (queries).
# To switch to per-group cards, change only the four assignments below; setup stores them in l4-data/seed.json and
# every other script reads that file.
seed_inputs() {
  LEDGER_A=$WORD;  LEDGER_B=$NAME
  BQ_A=$WORD;      BQ_B=$GROUP
}
# =============================================================================================================

die() { echo "lab: $*" >&2; exit 1; }
command -v uv >/dev/null || die "uv is not installed (setup guide, session 1)"
if [ -n "${L4_HPC:-}" ]; then HPC=$L4_HPC
elif command -v bse-hpc-run >/dev/null; then HPC="bse-hpc-run"
elif command -v hpc-run >/dev/null; then HPC="hpc-run"
else HPC='uvx bse-hpc-run>=0.3.0'; fi

need_docker() { docker info >/dev/null 2>&1 || die "Docker is not answering. Start Docker Desktop (or the Docker service) and try again."; }
need_ledger() { [ -f "$DATA/state.json" ] && [ -f "$DATA/seed.json" ] || die "no ledger yet. Run ./lab.sh setup WORD NAME GROUP first"; }
SEALTAG=L4-guess-seal
# The guesses must be sealed in the log, and the file must still match the seal, before any measured command.
need_guesses() {
  if [ ! -f predictions.txt ] || grep -v '^#' predictions.txt | grep -q '___'; then
    die "write your guesses first: ./lab.sh guess, fill in every ___, then ./lab.sh guess seal. Be wrong on paper before the machine tells you."
  fi
  MSG=$($RUN ../l3/seal.py check predictions.txt "$LOGFILE" "$SEALTAG") || \
    die "your guesses are not sealed (${MSG:-no answer}). Run ./lab.sh guess seal. If you changed predictions.txt after sealing, put back the sealed text, or tell the instructor."
}
sig() { sed -n 's/.*"sig": "\([0-9a-f]*\)".*/\1/p' "$DATA/state.json"; }
init_volume() {   # the Spark event-log volume must be writable by the image's own user
  mkdir -p "$DATA"   # first, as you: otherwise Docker creates it for the mount, owned by root, and setup cannot write
  $COMPOSE run --rm -T --user root --entrypoint chmod spark 1777 /events >/dev/null 2>&1 || true
}

case "${1:-}" in
  setup)
    WORD=${2:-}; NAME=${3:-}; GROUP=${4:-}
    [ -n "$WORD" ] && [ -n "$NAME" ] && [ -n "$GROUP" ] || die "usage: ./lab.sh setup WORD NAME GROUP   (WORD is on the board, NAME is your GitHub username, GROUP is your group's name, for example: ./lab.sh setup EXAMPLE-WORD your-github-name your-group)"
    [ -f ../l3/job.py ] || die "../l3/job.py not found: lab 4 reuses lab 3's ledger code. Run git pull in ~/labs."
    need_docker
    seed_inputs
    mkdir -p "$DATA"
    echo "lab: making the ledger with lab 3's code (needs the lab 3 libraries, about 200 MB if you never ran lab 3)."
    L3_DATA="$DATA" uv run --python "$PYV" --quiet ../l3/job.py setup "$LEDGER_A" "$LEDGER_B" --rows "$ROWS" || die "setup failed"
    # state.json is written by job.py (the ledger seed and its digest); the next one records the query seed
    printf '{"word": "%s", "name": "%s", "group": "%s", "ledger": ["%s", "%s"], "bq": ["%s", "%s"]}\n' \
      "$(echo "$WORD" | tr 'A-Z' 'a-z')" "$(echo "$NAME" | tr 'A-Z' 'a-z')" "$(echo "$GROUP" | tr 'A-Z' 'a-z')" \
      "$LEDGER_A" "$LEDGER_B" "$BQ_A" "$BQ_B" > "$DATA/seed.json"
    echo "lab: your queries: group '$(echo "$GROUP" | tr 'A-Z' 'a-z')'. Run ./lab.sh bq to see them."
    MEM=$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)
    if [ "${MEM:-0}" -lt 4294967296 ] 2>/dev/null; then
      echo "lab: WARNING Docker has only $((MEM / 1048576)) MiB. The Spark container wants 3 GiB: raise it in Docker Desktop (Settings, Resources) or tell a captain."
    fi
    ;;

  pull)
    need_docker
    echo "lab: pulling $IMAGE_REF (about 800 MB)"
    $COMPOSE pull spark && init_volume && echo "lab: image ready."
    ;;

  guess)
    if [ "${2:-}" = seal ]; then
      [ -f predictions.txt ] || die "no predictions.txt yet. Run ./lab.sh guess first."
      grep -v '^#' predictions.txt | grep -q '___' && die "predictions.txt still has ___ in it. Fill in every one, then seal."
      if $RUN ../l3/seal.py check predictions.txt "$LOGFILE" "$SEALTAG" >/dev/null 2>&1; then
        echo "lab: these guesses are already sealed in your log. Start."; exit 0
      fi
      # a tiny command that prints the file and its SHA-256; bse-hpc-run logs the hash of that output and its tail
      # shellcheck disable=SC2086
      $HPC --note "$SEALTAG" -- $RUN ../l3/seal.py show predictions.txt || die "the seal failed"
      echo "lab: sealed. Your guesses are now fixed in $LOGFILE. Do not edit predictions.txt again."
      exit 0
    fi
    [ -f predictions.txt ] && { echo "lab: predictions.txt exists already:"; cat predictions.txt; exit 0; }
    cat > predictions.txt <<EOT
# L4 predictions. Written $(date -u +%Y-%m-%dT%H:%MZ) BEFORE the first run. Replace every ___ with a number,
# then seal it:  ./lab.sh guess seal
# Part A (BigQuery estimates in GiB, as the console shows them)
q2 estimate, your 7-day window, all wikis:        ___ GiB
q3 estimate, same window, one wiki:               ___ GiB
q5 estimate, one day, one wiki:                   ___ GiB
# Part B (local Spark)
./lab.sh duckdb, whole-command wall:              ___ s
./lab.sh spark df, whole-command wall:            ___ s
number of stages Spark will show for one run:     ___
tasks in the stage after the shuffle (default):   ___
spark df with --parts 8 instead of 200, wall:     ___ s   (faster, slower, or the same? write the number)
Which is faster for this job on your laptop: duckdb or spark?   ___   By how many times?   ___
EOT
    echo "lab: wrote predictions.txt. Fill it in, run ./lab.sh guess seal, then start."
    ;;

  bq)
    need_ledger; need_guesses
    $RUN bq.py render
    ;;

  bq-record)
    need_ledger
    # shellcheck disable=SC2086
    $HPC --note "L4 bq group=$(sed -n 's/.*"group": "\([^"]*\)".*/\1/p' "$DATA/seed.json" | tr ' ' '_') sig=$(sig)" -- $RUN bq.py record
    ;;

  duckdb)
    need_ledger; need_guesses
    # shellcheck disable=SC2086
    $HPC --watch --time-limit 240 --note "L4 duckdb rows=$ROWS sig=$(sig)" -- env L3_DATA="$DATA" uv run --python "$PYV" --quiet ../l3/job.py run duckdb
    ;;

  spark)
    need_ledger; need_guesses; need_docker
    FORM=${2:-}; shift 2 2>/dev/null || true
    case "$FORM" in df|sql) ;; *) die "usage: ./lab.sh spark df|sql [--cores N] [--parts P] [--aqe on|off] [--runs R] [--hold S]";; esac
    CORES=0; PARTS=200; AQE=off; RUNS=2; HOLD=0
    while [ $# -gt 0 ]; do
      case "$1" in
        --cores) CORES=${2:-}; shift 2;; --parts) PARTS=${2:-}; shift 2;; --aqe) AQE=${2:-}; shift 2;;
        --runs) RUNS=${2:-}; shift 2;; --hold) HOLD=${2:-}; shift 2;;
        *) die "unknown option $1";;
      esac
    done
    [ -f "$DATA/.volume-ready" ] || { init_volume; touch "$DATA/.volume-ready"; }
    PORTS=""; [ "$HOLD" -gt 0 ] 2>/dev/null && PORTS="--service-ports"
    if [ -n "$PORTS" ] && (ss -ltn 2>/dev/null || netstat -an 2>/dev/null) | grep -q '[:.]4040 '; then
      die "port 4040 is busy (another Spark?). Stop it first, or run without --hold."
    fi
    # shellcheck disable=SC2086
    $HPC --watch --time-limit $((240 + HOLD)) --note "L4 spark form=$FORM cores=$CORES parts=$PARTS aqe=$AQE runs=$RUNS hold=$HOLD sig=$(sig)" -- \
      $COMPOSE run --rm -T $PORTS spark --form "$FORM" --cores "$CORES" --parts "$PARTS" --aqe "$AQE" --runs "$RUNS" --hold "$HOLD"
    ;;

  ui)
    need_docker
    if [ "${2:-}" = stop ]; then $COMPOSE stop history >/dev/null 2>&1; $COMPOSE rm -f history >/dev/null 2>&1; echo "lab: history server stopped."; exit 0; fi
    if (ss -ltn 2>/dev/null || netstat -an 2>/dev/null) | grep -q '[:.]18080 '; then die "port 18080 is busy."; fi
    $COMPOSE up -d history >/dev/null && echo "lab: open http://localhost:18080 (each run is an application; click its id). ./lab.sh ui stop when done."
    ;;

  table)
    [ -f "$LOGFILE" ] || die "no bse-hpc-run log yet at $LOGFILE"
    $RUN table.py "$LOGFILE"
    ;;

  verdict)
    case "${2:-}" in
      new) $RUN verdict.py new ;;
      stamp)
        need_ledger
        # shellcheck disable=SC2086
        $HPC --note "L4 verdict sig=$(sig)" -- $RUN verdict.py stamp ;;
      *) die "usage: ./lab.sh verdict new|stamp" ;;
    esac
    ;;

  clean)
    printf 'lab: remove %s, bq-queries/, the Spark containers and the event-log volume? Your hpc-runs.jsonl, predictions.txt, bq_*.txt and VERDICT.md stay. Type yes: ' "$DATA"
    read -r A
    if [ "$A" = yes ]; then
      $COMPOSE down -v --remove-orphans >/dev/null 2>&1
      rm -rf "$DATA" "$HERE/bq-queries"
      echo "lab: removed."
      if [ "${2:-}" = "--image" ]; then docker image rm "$IMAGE_REF" && echo "lab: image removed (./lab.sh pull gets it back)."; \
      else echo "lab: the Spark image (about 2.2 GB on disk) is still there: ./lab.sh clean --image removes it."; fi
    fi
    ;;

  *)
    sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 1
    ;;
esac
