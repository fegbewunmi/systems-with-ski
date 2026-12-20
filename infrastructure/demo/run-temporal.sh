#!/usr/bin/env bash
# The Temporal lesson's experiments. About 8 minutes. Needs: brew install temporal, and Python 3.10 or newer. No Docker.
# It starts its own Temporal development server on 127.0.0.1 and stops it at the end. It will not use a server that is already running.
#   bash demo/run-temporal.sh            run everything that has not already passed
#   ONLY=t6 bash demo/run-temporal.sh    run one experiment        FORCE=1 ...   repeat ones that passed
#   KEEP=1 bash demo/run-temporal.sh     leave the server running afterwards, to look at http://127.0.0.1:8233
# The payment system in these experiments is simulated: a SQLite file. No real provider, no real money.
source "$(dirname "$0")/common.sh"
plan t0-plain-script t1-one-booking t2-kill-while-waiting t3-changed-code t4-retries t5-kill-mid-activity t6-done-but-not-recorded t7-timer t8-signal-query t9-compensation
begin_module temporal
PY="${PYTHON:-python3}"
need temporal zip "$PY"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || abort "Python 3.10 or newer is needed; this one is $("$PY" --version 2>&1). Try: brew install python@3.12, then PYTHON=python3.12 bash demo/run-temporal.sh"
cd temporal
SERVER_PID=""
on_exit() {   # stop the server we started, and wait for it, BEFORE the results are packaged
  if [ -n "$SERVER_PID" ] && [ "${KEEP:-0}" != "1" ]; then kill "$SERVER_PID" 2>/dev/null; wait "$SERVER_PID" 2>/dev/null; echo "Temporal server (pid $SERVER_PID) stopped"; fi
  if [ -n "$SERVER_PID" ] && [ "${KEEP:-0}" = "1" ]; then echo "The Temporal server is still running (pid $SERVER_PID). Open http://127.0.0.1:8233. Stop it with: kill $SERVER_PID"; fi
  return 0
}

setup() {
  say "A private Python environment for this lesson (temporal/.venv)"
  [ -d .venv ] || run "$PY" -m venv .venv
  run .venv/bin/pip install -q -r requirements.txt
  .venv/bin/python -c "import temporalio, sys; print('temporalio', temporalio.__version__, '· python', sys.version.split()[0])"
  temporal --version
  say "Checks that need no server"
  .venv/bin/python -m unittest discover -s tests 2>&1 | tail -4
  .venv/bin/python -m unittest discover -s tests >/dev/null 2>&1
}

start_server() {
  if lsof -nP -iTCP:7233 -sTCP:LISTEN >/dev/null 2>&1; then
    abort "something is already listening on port 7233. This script only uses a Temporal server it started itself. Stop that one and run again."
  fi
  say "Start Temporal's development server (one process, on 127.0.0.1 only, web UI on http://127.0.0.1:8233)"
  rm -f "$OUT/dev.db"
  temporal server start-dev --ip 127.0.0.1 --port 7233 --ui-ip 127.0.0.1 --ui-port 8233 --db-filename "$OUT/dev.db" --log-level warn > "$OUT/server.log" 2>&1 &
  SERVER_PID=$!
  local i
  for i in $(seq 1 60); do
    kill -0 "$SERVER_PID" 2>/dev/null || abort "the Temporal server exited while starting. See results/temporal/server.log"
    # the port must be open AND held by the process we just started
    if lsof -nP -iTCP:7233 -sTCP:LISTEN -t 2>/dev/null | grep -qx "$SERVER_PID"; then sleep 2; echo "server is up: pid $SERVER_PID owns port 7233"; return 0; fi
    sleep 1
  done
  abort "the Temporal server did not open port 7233 within 60 s. See results/temporal/server.log"
}

experiment() { OUT="$OUT" .venv/bin/python -m booking.experiments "$1"; }
t0() { experiment t0; }; t1() { experiment t1; }; t2() { experiment t2; }; t3() { experiment t3; }; t4() { experiment t4; }
t5() { experiment t5; }; t6() { experiment t6; }; t7() { experiment t7; }; t8() { experiment t8; }; t9() { experiment t9; }

( set -e; setup ) 2>&1 | tee "$OUT/setup.txt"; [ "${PIPESTATUS[0]}" -eq 0 ] || abort "setup failed (Python environment or the no-server checks). See results/temporal/setup.txt"
status_set setup PASS
start_server
step t0-plain-script t0
step t1-one-booking t1
step t2-kill-while-waiting t2
step t3-changed-code t3
step t4-retries t4
step t5-kill-mid-activity t5
step t6-done-but-not-recorded t6
step t7-timer t7
step t8-signal-query t8
step t9-compensation t9
