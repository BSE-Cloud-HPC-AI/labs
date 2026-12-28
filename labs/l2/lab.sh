#!/usr/bin/env bash
# Lab 2 helper. Works in bash on Linux, macOS (bash 3.2) and WSL2.
#
#   ./lab.sh setup GROUP CODE        create your group's broken compose project and the big file
#   ./lab.sh build DIR TAG [--no-cache]   docker build with a plain log saved in logs/
#   ./lab.sh numbers                 image sizes and the build times bse-hpc-run logged
#   ./lab.sh check                   start the compose project and test it (4 checks)
#   ./lab.sh clean                   remove everything this lab created (asks first)
set -u

HERE=$(cd "$(dirname "$0")" && pwd)
PYIMG=python:3.12.16-slim-bookworm
URL=http://127.0.0.1:8080
cd "$HERE"

# where bse-hpc-run keeps its log: the root of the git checkout, else this folder
if ROOT=$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null); then LOGDIR=$ROOT; else LOGDIR=$HERE; fi
LOGFILE=${HPC_LOG:-$LOGDIR/hpc-runs.jsonl}

die() { echo "lab: $*" >&2; exit 1; }

case "${1:-}" in
  setup)
    GROUP=${2:-}; CODE=${3:-}
    [ -n "$GROUP" ] && [ -n "$CODE" ] || die "usage: ./lab.sh setup GROUP CODE   (both are on your group's card)"
    docker run --rm -u "$(id -u):$(id -g)" -v "$HERE":/w -w /w "$PYIMG" \
      python gen.py "$GROUP" "$CODE" --out compose --scratch shrink/scratch || die "setup failed"
    date +%s > compose/.setup_epoch
    echo "lab: the big file is in shrink/scratch/ (it is not committed)"
    ls -lh shrink/scratch | tail -n +2
    ;;

  build)
    DIR=${2:-}; TAG=${3:-}; EXTRA=${4:-}
    [ -n "$DIR" ] && [ -n "$TAG" ] || die "usage: ./lab.sh build DIR TAG [--no-cache]"
    [ -d "$DIR" ] || die "no folder $DIR"
    mkdir -p logs
    LOG=logs/build-$TAG-$(date +%H%M%S).log
    echo "+ docker build --progress=plain $EXTRA -t $TAG $DIR     (log: $LOG)"
    # shellcheck disable=SC2086
    docker build --progress=plain $EXTRA -t "$TAG" "$DIR" 2>&1 | tee "$LOG"
    RC=${PIPESTATUS[0]}
    echo "lab: build exit $RC. Context line from the log:"
    grep -i "transferring context" "$LOG" | tail -n 1
    exit "$RC"
    ;;

  numbers)
    echo "Image sizes (the size docker shows; on the containerd store this is DISK USAGE):"
    printf '  %-10s %-10s %s\n' IMAGE SIZE ID
    for t in l2-fat l2-slim; do
      s=$(docker images --format '{{.Size}}' "$t:latest" 2>/dev/null | head -n 1)
      i=$(docker images --format '{{.ID}}' "$t:latest" 2>/dev/null | head -n 1)
      printf '  %-10s %-10s %s\n' "$t" "${s:-not built}" "${i:--}"
    done
    echo
    if [ -f "$LOGFILE" ]; then
      echo "Runs logged by bse-hpc-run whose note starts with L2 ($LOGFILE):"
      docker run --rm -u "$(id -u):$(id -g)" -v "$HERE/numbers.py":/n.py:ro -v "$LOGFILE":/log.jsonl:ro \
        "$PYIMG" python /n.py /log.jsonl
    else
      echo "No bse-hpc-run log yet at $LOGFILE. Run your builds through bse-hpc-run."
    fi
    ;;

  check)
    [ -f compose/compose.yml ] || die "no compose project yet. Run ./lab.sh setup GROUP CODE first"
    command -v curl >/dev/null || die "curl is not installed"
    cd compose
    GROUP=$(sed -n 's/^GROUP=//p' app.env)
    PROJ=l2-$GROUP
    DC="docker compose"
    sql() { $DC exec -T db psql -U lab -d tally -tAc "$1" 2>/dev/null | tr -d '[:space:]'; }
    waitdb() { n=0; while [ $n -lt 20 ]; do [ "$(sql 'select 1')" = 1 ] && return 0; sleep 2; n=$((n+1)); done; return 1; }

    echo "check: group $GROUP. Building and starting the project (first run pulls and builds: a few minutes)..."
    $DC up -d --build >/tmp/l2-up.$$ 2>&1 || { echo "check: 'docker compose up' reported a problem:"; tail -n 8 /tmp/l2-up.$$; }
    rm -f /tmp/l2-up.$$
    echo "check: waiting up to 40 s for the app to answer..."
    BODY=""; RC=7; n=0
    while [ $n -lt 20 ]; do
      BODY=$(curl -sS --max-time 2 "$URL/stats" 2>/dev/null); RC=$?
      case "$BODY" in *'"rows"'*) break;; esac
      sleep 2; n=$((n+1))
    done
    case "$BODY" in *'"rows"'*) R1=PASS; D1="";; *) R1=FAIL; D1="curl exit $RC";; esac
    # let restart loops show themselves
    sleep 6

    BAD=""
    for s in db api worker; do
      cid=$($DC ps -a -q "$s" 2>/dev/null | head -n 1)
      if [ -z "$cid" ]; then BAD="$BAD $s(missing)"; continue; fi
      st=$(docker inspect -f '{{.State.Status}}' "$cid"); rc=$(docker inspect -f '{{.RestartCount}}' "$cid")
      if [ "$st" != running ] || [ "$rc" != 0 ]; then BAD="$BAD $s($st,restarts=$rc)"; fi
    done
    if [ -z "$BAD" ]; then R2=PASS; D2=""; else R2=FAIL; D2="not stable:$BAD"; fi

    SVC=""
    for s in db api worker; do
      cid=$($DC ps -a -q "$s" 2>/dev/null | head -n 1)
      [ -n "$cid" ] && SVC="$SVC$s: container $(echo "$cid" | cut -c1-12) image $(docker inspect -f '{{.Image}}' "$cid" | cut -c8-19) $(docker inspect -f '{{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}} restarts={{.RestartCount}} started={{.State.StartedAt}}' "$cid")
"
    done

    A=$(sql 'select count(*) from readings'); sleep 7; B=$(sql 'select count(*) from readings')
    A=${A:-0}; B=${B:-0}
    if [ "$B" -gt "$A" ] 2>/dev/null; then R3=PASS; else R3=FAIL; fi
    D3="rows $A -> $B in 7 s"

    # persistence: put a marker row in, take the project down (no -v), bring it up, look for the marker
    if waitdb; then
      sql "create table if not exists readings (id serial primary key, ts timestamptz default now(), value int)" >/dev/null
      sql "insert into readings (value) values (-1)" >/dev/null
      $DC down >/dev/null 2>&1; $DC up -d >/dev/null 2>&1
      if waitdb; then M=$(sql "select count(*) from readings where value = -1"); else M=0; fi
      if [ "${M:-0}" -ge 1 ] 2>/dev/null; then R4=PASS; D4=""; else R4=FAIL; D4="the marker row is gone"; fi
    else
      R4=FAIL; D4="database never came up"
    fi

    line() { printf '  %s  %-44s %s%s\n' "$1" "$2" "$3" "${4:+  ($4)}"; }
    echo
    line 1 "the app answers on $URL" "$R1" "$D1"
    line 2 "db, api and worker stay up, no restarts" "$R2" "$D2"
    line 3 "the worker keeps adding rows" "$R3" "$D3"
    line 4 "data survives docker compose down + up" "$R4" "$D4"
    PASS=0; for r in $R1 $R2 $R3 $R4; do [ "$r" = PASS ] && PASS=$((PASS+1)); done
    echo "RESULT: $PASS of 4 PASS"

    {
      echo "L2 receipt, group $GROUP"
      echo "date_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)   host: $(uname -n)   $(docker version -f 'docker {{.Server.Version}} on {{.Server.Os}}/{{.Server.Arch}}' 2>/dev/null)"
      echo "plan: $(sed -n 's/^PLAN=//p' app.env)"
      echo "engine: $(docker info -f 'id={{.ID}} driver={{.Driver}} arch={{.Architecture}} ncpu={{.NCPU}} mem={{.MemTotal}}' 2>/dev/null)"
      echo "checks: 1=$R1 2=$R2 3=$R3 4=$R4"
      echo "state of each service just before the down + up test:"
      printf '%s\n' "$SVC"
      dbc=$($DC ps -a -q db 2>/dev/null | head -n 1)
      [ -n "$dbc" ] && echo "db data mount: $(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Type}} {{.Name}}{{end}}{{end}}' "$dbc")"
    } > receipt.txt
    echo "check: receipt written to compose/receipt.txt (put it in your evidence folder)"
    [ "$PASS" -eq 4 ] || exit 1
    ;;

  clean)
    echo "Only after the instructor has signed you off: the sign-off looks at these images and this project."
    echo "This removes: the l2 compose project (containers, its volumes), images l2-fat, l2-slim, tally-svc:l2,"
    echo "unused anonymous volumes created since ./lab.sh setup, compose/receipt.txt, and the folders shrink/scratch/ and logs/."
    printf 'Type yes to go on: '; read -r ans; [ "$ans" = yes ] || die "nothing removed"
    if [ -f compose/compose.yml ]; then (cd compose && docker compose down -v --remove-orphans 2>/dev/null); fi
    docker rmi l2-fat:latest l2-slim:latest tally-svc:l2 2>/dev/null
    since=0; [ -f compose/.setup_epoch ] && since=$(cat compose/.setup_epoch)
    for v in $(docker volume ls -q -f dangling=true | grep -E '^[0-9a-f]{64}$'); do
      t=$(docker volume inspect -f '{{.CreatedAt}}' "$v" 2>/dev/null)
      e=$(date -d "$t" +%s 2>/dev/null || date -j -f '%Y-%m-%dT%H:%M:%S' "${t%%+*}" +%s 2>/dev/null || echo 0)
      if [ "$e" -ge "$since" ] 2>/dev/null && [ "$since" -gt 0 ]; then docker volume rm "$v" >/dev/null && echo "removed volume ${v%${v#????????????}}"; fi
    done
    rm -rf shrink/scratch logs compose/.setup_epoch compose/receipt.txt
    echo "lab: clean. (compose.yml, .env and app.env are kept so your fixes stay in the repo.)"
    ;;

  *)
    sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 1
    ;;
esac
