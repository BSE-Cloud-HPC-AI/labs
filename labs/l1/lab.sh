#!/usr/bin/env bash
# Lab 1, the native way: the workload runs on your own laptop, under bse-hpc-run's watchdog, in three sizes
# worked out from YOUR machine's memory. Works in bash on Linux, macOS (bash 3.2) and WSL2. Needs uv.
#
#   ./lab.sh word WORD      save the class word from the board (once)
#   ./lab.sh plan           show your machine's memory and your three sizes (saved, so they stay put)
#   ./lab.sh run SIZE       small | medium | large, or a number of rows; logged by bse-hpc-run, watched by the watchdog
#   L1_CORES=1 ./lab.sh run small      the same, limited to one core
#   ./lab.sh table          your L1 runs from the bse-hpc-run log
#   ./lab.sh warm           download the libraries now (about 300 MB), with a tiny run
#   ./lab.sh forget         delete the saved plan, to work the sizes out again
# The fallback, for Codespaces and for any laptop that misbehaves: ./box.sh (same word, same table).
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE"
PYV=${L1_PYTHON:-3.12}          # the same Python for everyone, so seconds compare between neighbours
WORDFILE=$HERE/.l1-word
PLANFILE=$HERE/.l1-plan.json
LIMIT=${L1_TIME_LIMIT:-240}     # seconds a single run may take before the watchdog stops it
# Test hooks (instructor): L1_RUN replaces "uv run --python 3.12 --quiet", L1_HPC replaces the bse-hpc-run command.
RUN=${L1_RUN:-uv run --python $PYV --quiet}
if [ -n "${L1_HPC:-}" ]; then HPC=$L1_HPC
elif command -v bse-hpc-run >/dev/null; then HPC="bse-hpc-run"
elif command -v hpc-run >/dev/null; then HPC="hpc-run"
else HPC='uvx bse-hpc-run>=0.3.0'; fi

die() { echo "lab: $*" >&2; exit 1; }
[ -n "${L1_RUN:-}" ] || command -v uv >/dev/null || die "uv is not installed (setup guide, part A, B or C)"

hpc_ok() {  # the watchdog needs bse-hpc-run 0.3 or newer
  v=$($HPC --version 2>/dev/null | sed -n 's/.* \([0-9][0-9]*\.[0-9][0-9]*\).*/\1/p')
  [ -n "$v" ] || return 1
  [ "${v%%.*}" -gt 0 ] || [ "${v#*.}" -ge 3 ]
}
need_hpc() {
  hpc_ok || die "your bse-hpc-run is too old for this lab (it needs 0.3 or newer). Run: uv tool upgrade bse-hpc-run   (or use: uvx bse-hpc-run@latest ...)"
}
need_word() {
  [ -f "$WORDFILE" ] || die "no class word yet. It is on the board: ./lab.sh word WORD"
  WORD=$(cat "$WORDFILE")
}

case "${1:-}" in
  word)
    W=${2:-}
    [ -n "$W" ] || die "usage: ./lab.sh word WORD   (the word the instructor wrote on the board)"
    printf '%s' "$W" | tr 'A-Z' 'a-z' | tr -d ' ' > "$WORDFILE"
    echo "lab: class word saved: $(cat "$WORDFILE"). It seeds the data, so your results depend on it."
    ;;

  plan)
    need_hpc
    if [ -f "$PLANFILE" ]; then
      echo "lab: showing the plan saved earlier (./lab.sh forget to work it out again)."
      $RUN plan.py --show "$PLANFILE"
      exit 0
    fi
    $HPC memory --json | $RUN plan.py --out "$PLANFILE" || exit 1
    echo
    echo "lab: sizes saved to .l1-plan.json. Run them in order: ./lab.sh run small, then medium, then large."
    ;;

  run)
    SIZE=${2:-}
    [ -n "$SIZE" ] || die "usage: ./lab.sh run small|medium|large   (or a number of rows, for example ./lab.sh run 4000000)"
    need_hpc; need_word
    case "$SIZE" in
      small|medium|large)
        [ -f "$PLANFILE" ] || die "no plan yet. Run ./lab.sh plan first"
        ROWS=$($RUN plan.py --get "$PLANFILE" "$SIZE" rows) || die "could not read the plan"
        PAIR=$($RUN plan.py --get "$PLANFILE" "$SIZE" pair_n)
        LABEL=$SIZE ;;
      *[!0-9_,]*|"") die "size must be small, medium, large, or a number of rows" ;;
      *) ROWS=$(echo "$SIZE" | tr -d '_,'); PAIR=$(( ROWS / 250 )); LABEL=custom ;;
    esac
    THREADS=${L1_CORES:-0}
    echo "lab: $LABEL = $ROWS rows, on this machine, word '$WORD'. The watchdog stops the run if memory gets short or after ${LIMIT} s."
    # shellcheck disable=SC2086
    $HPC --watch --time-limit "$LIMIT" --note "L1 native rows=$ROWS size=$LABEL cores=${L1_CORES:-all} word=$WORD" -- \
      $RUN ml_pipeline.py --rows "$ROWS" --pair-n "$PAIR" --trees 100 --force --word "$WORD" --threads "$THREADS"
    ;;

  table)
    LOG=${HPC_LOG:-$( (git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || echo "$HERE") )/hpc-runs.jsonl}
    [ -f "$LOG" ] || die "no bse-hpc-run log yet at $LOG. Do a run first."
    $RUN --no-project summary.py "$LOG"
    ;;

  warm)
    WORD=practice   # not logged, not the class word: this run only fetches the libraries
    echo "lab: downloading the libraries with a tiny run. The first time takes a minute or two."
    $RUN ml_pipeline.py --rows 20000 --pair-n 80 --trees 5 --force --word "$WORD" | tail -3
    ;;

  forget)
    rm -f "$PLANFILE" && echo "lab: saved plan removed. ./lab.sh plan works the sizes out again."
    ;;

  *)
    sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 1
    ;;
esac
