#!/usr/bin/env bash
# Lab 3 helper. Works in bash on Linux, macOS (bash 3.2) and WSL2. Needs uv (and bse-hpc-run, which it fetches itself).
#
#   ./lab.sh setup WORD NAME        make your ledger (WORD is on the board, NAME is your GitHub username)
#   ./lab.sh guess                  create predictions.txt, the sheet you fill in BEFORE the first run
#   ./lab.sh guess seal             once it is filled in: seal it in your bse-hpc-run log (no git); runs need the seal
#   ./lab.sh run METHOD             python | pandas | numpy | polars | duckdb, logged by bse-hpc-run
#   ./lab.sh run parallel W [numpy] the parallel variant with W worker processes (default kernel: a Python loop)
#   ./lab.sh table                  your L3 runs from the bse-hpc-run log
#   ./lab.sh clean                  remove the ledger (asks first)
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE"
ROWS=${L3_ROWS:-10000000}
PYV=${L3_PYTHON:-3.12}     # the same Python for everyone, so your seconds compare with your neighbour's
DATA=${L3_DATA:-$HERE/l3-data}
export L3_DATA="$DATA"
if ROOT=$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null); then LOGDIR=$ROOT; else LOGDIR=$HERE; fi
LOGFILE=${HPC_LOG:-$LOGDIR/hpc-runs.jsonl}

die() { echo "lab: $*" >&2; exit 1; }
command -v uv >/dev/null || die "uv is not installed (setup guide, session 1)"
if command -v bse-hpc-run >/dev/null; then HPC="bse-hpc-run"
elif command -v hpc-run >/dev/null; then HPC="hpc-run"
else HPC="uvx bse-hpc-run"; fi
SEALTAG=L3-guess-seal

# The guesses must be sealed in the log, and the file must still match the seal, before any measured run.
need_seal() {
  if [ ! -f predictions.txt ] || grep -v '^#' predictions.txt | grep -q '___'; then
    die "write your guesses first: ./lab.sh guess, fill in every ___, then ./lab.sh guess seal. The point is to be wrong on paper before the machine tells you."
  fi
  MSG=$(uv run --python "$PYV" --quiet --no-project seal.py check predictions.txt "$LOGFILE" "$SEALTAG") || \
    die "your guesses are not sealed (${MSG:-no answer}). Run ./lab.sh guess seal. If you changed predictions.txt after sealing, put back the sealed text, or tell the instructor."
}

case "${1:-}" in
  setup)
    WORD=${2:-}; NAME=${3:-}
    [ -n "$WORD" ] && [ -n "$NAME" ] || die "usage: ./lab.sh setup WORD NAME   (WORD is on the board, NAME is your GitHub username)"
    echo "lab: first run downloads the libraries (about 200 MB) and can take a minute."
    uv run --python "$PYV" --quiet job.py setup "$WORD" "$NAME" --rows "$ROWS" || die "setup failed"
    ;;

  guess)
    if [ "${2:-}" = seal ]; then
      [ -f predictions.txt ] || die "no predictions.txt yet. Run ./lab.sh guess first."
      grep -v '^#' predictions.txt | grep -q '___' && die "predictions.txt still has ___ in it. Fill in every one, then seal."
      if uv run --python "$PYV" --quiet --no-project seal.py check predictions.txt "$LOGFILE" "$SEALTAG" >/dev/null 2>&1; then
        echo "lab: these guesses are already sealed in your log. Start running."; exit 0
      fi
      # a tiny command that prints the file and its SHA-256; bse-hpc-run logs the hash of that output and its tail
      $HPC --note "$SEALTAG" -- uv run --python "$PYV" --quiet --no-project seal.py show predictions.txt || die "the seal failed"
      echo "lab: sealed. Your guesses are now fixed in $LOGFILE. Do not edit predictions.txt again."
      exit 0
    fi
    [ -f predictions.txt ] && { echo "lab: predictions.txt exists already:"; cat predictions.txt; exit 0; }
    cat > predictions.txt <<EOT
# L3 predictions. Written $(date -u +%Y-%m-%dT%H:%MZ) BEFORE the first run. Replace every ___ with a number of seconds
# (whole-job wall time, the number bse-hpc-run prints), then seal it:  ./lab.sh guess seal
python   ___ s
pandas   ___ s
numpy    ___ s
polars   ___ s
duckdb   ___ s
parallel, 1 worker   ___ s
parallel, all cores  ___ s
Fastest of the five: ___     Slowest: ___
EOT
    echo "lab: wrote predictions.txt. Fill it in, run ./lab.sh guess seal, then start running."
    ;;

  run)
    METHOD=${2:-}
    case "$METHOD" in python|pandas|numpy|polars|duckdb|parallel) ;; *) die "usage: ./lab.sh run METHOD   (python pandas numpy polars duckdb | parallel W [numpy])";; esac
    [ -f "$DATA/state.json" ] || die "no ledger yet. Run ./lab.sh setup WORD NAME first"
    need_seal
    SIG=$(sed -n 's/.*"sig": "\([0-9a-f]*\)".*/\1/p' "$DATA/state.json")
    RN=$(sed -n 's/.*"rows": \([0-9]*\).*/\1/p' "$DATA/state.json")
    ARGS="run $METHOD"; NOTE="L3 $METHOD"
    if [ "$METHOD" = parallel ]; then
      W=${3:-}; KERNEL=${4:-python}
      [ -n "$W" ] || die "usage: ./lab.sh run parallel W [numpy]    (W = number of worker processes)"
      ARGS="$ARGS --workers $W --kernel $KERNEL"; NOTE="$NOTE w=$W kernel=$KERNEL"
    fi
    NOTE="$NOTE rows=$RN sig=$SIG"
    # shellcheck disable=SC2086
    $HPC --note "$NOTE" -- uv run --python "$PYV" --quiet job.py $ARGS
    ;;

  table)
    [ -f "$LOGFILE" ] || die "no bse-hpc-run log yet at $LOGFILE"
    uv run --python "$PYV" --quiet --no-project table.py "$LOGFILE"
    ;;

  clean)
    [ -d "$DATA" ] || { echo "lab: nothing to clean"; exit 0; }
    printf 'lab: delete %s (about %s)? Type yes: ' "$DATA" "$(du -sh "$DATA" | cut -f1)"
    read -r A
    [ "$A" = yes ] && rm -r "$DATA" && echo "lab: removed. Your hpc-runs.jsonl and predictions.txt are untouched."
    ;;

  *)
    sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 1
    ;;
esac
