#!/usr/bin/env bash
# The L1 box: runs ml_pipeline.py inside a Docker container with a hard memory wall,
# wrapped by bse-hpc-run so the run is logged. Works in bash on Linux, macOS and WSL2.
# This is the FALLBACK of lab 1 (Codespaces, a laptop that misbehaves, the instructor's demo).
# On your own laptop the lab uses ./lab.sh instead.
#
#   ./box.sh word WORD        save the class word from the board (same file as lab.sh)
#   ./box.sh build            build the image (once, a few minutes)
#   ./box.sh run ROWS         run the workload with ROWS rows, logged
#   ./box.sh table            show your runs as a table
#   ./box.sh htop             second terminal: watch a run from inside the box
#   ./box.sh shell            open a shell inside the box
#   BOX_CORES=1 ./box.sh run ROWS     same, but only 1 core
set -eu

IMAGE=hpc-l1
BOX_MEM=${BOX_MEM:-1g}            # the wall
BOX_SWAP_EXTRA=${BOX_SWAP_EXTRA:-1g}  # swap allowed on top of the wall (the cliff, bounded)
BOX_LIMIT=${BOX_LIMIT:-90}       # seconds before the workload stops itself
HERE=$(cd "$(dirname "$0")" && pwd)

WORDFILE="$HERE/.l1-word"
WORD=""; [ -f "$WORDFILE" ] && WORD=$(cat "$WORDFILE")

# mount the whole git checkout if there is one, so the log lands at its root
if ROOT=$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null); then
  REL=${HERE#"$ROOT"}
  MOUNT="$ROOT:/repo"; WD="/repo$REL"; LOGENV=""
else
  MOUNT="$HERE:/repo"; WD="/repo"; LOGENV="-e HPC_LOG=/repo/hpc-runs.jsonl"
fi

# memory-swap = wall + extra swap; computed in MiB so it works with any Docker
to_mib() { case "$1" in *g) echo $(( ${1%g} * 1024 ));; *m) echo "${1%m}";; esac; }
SWAP_TOTAL="$(( $(to_mib "$BOX_MEM") + $(to_mib "$BOX_SWAP_EXTRA") ))m"

CPUSET=""
if [ -n "${BOX_CORES:-}" ]; then CPUSET="--cpuset-cpus 0-$(( BOX_CORES - 1 ))"; fi

case "${1:-}" in
  word)
    W=${2:?usage: ./box.sh word WORD   (the word the instructor wrote on the board)}
    printf '%s' "$W" | tr 'A-Z' 'a-z' | tr -d ' ' > "$WORDFILE"
    echo "box: class word saved: $(cat "$WORDFILE")"
    ;;
  build)
    # bse-hpc-run comes from this checkout's harness/ folder unless you set HPC_RUN_SPEC yourself
    HARNESS="$HERE/../../harness"
    CTX=""
    if [ -z "${HPC_RUN_SPEC:-}" ] && [ -f "$HARNESS/pyproject.toml" ]; then
      CTX="--build-context harness=$(cd "$HARNESS" && pwd)"
    fi
    # shellcheck disable=SC2086
    docker build $CTX --build-arg "HPC_RUN_SPEC=${HPC_RUN_SPEC:-bse-hpc-run}" -t "$IMAGE" "$HERE"
    ;;
  run)
    ROWS=${2:?usage: ./box.sh run ROWS   (for example ./box.sh run 1000000)}
    PAIR=$(( ROWS / 250 ))
    docker image inspect "$IMAGE" >/dev/null 2>&1 || { echo "box: no image yet. Run ./box.sh build first."; exit 1; }
    [ -n "$WORD" ] || echo "box: no class word saved. Run ./box.sh word WORD first, or this run will not count at the checkpoint."
    echo "box: wall $BOX_MEM of RAM, +$BOX_SWAP_EXTRA of swap, ${BOX_CORES:-all} core(s), stops itself after ${BOX_LIMIT} s"
    # shellcheck disable=SC2086
    docker run --rm --name hpc-l1-run --memory "$BOX_MEM" --memory-swap "$SWAP_TOTAL" $CPUSET \
      --user "$(id -u):$(id -g)" -e HOME=/tmp $LOGENV \
      -v "$MOUNT" -w "$WD" "$IMAGE" \
      bse-hpc-run --note "L1 box rows=$ROWS cores=${BOX_CORES:-all} word=${WORD:--}" -- \
      python ml_pipeline.py --rows "$ROWS" --pair-n "$PAIR" --trees 100 --force --time-limit "$BOX_LIMIT" --word "$WORD"
    ;;
  table)
    docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$MOUNT" -w "$WD" "$IMAGE" \
      python summary.py /repo/hpc-runs.jsonl
    ;;
  htop)
    # watch the box from a second terminal while a run is going
    docker exec -it hpc-l1-run htop
    ;;
  shell)
    # shellcheck disable=SC2086
    docker run --rm -it --memory "$BOX_MEM" --memory-swap "$SWAP_TOTAL" $CPUSET \
      --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$MOUNT" -w "$WD" "$IMAGE" bash
    ;;
  *)
    sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 1
    ;;
esac
