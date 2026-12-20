#!/usr/bin/env bash
# Runs the four lessons one after another. Each keeps its own results, and one failing does not stop the next.
# You can equally run them one at a time; that is what I would do the first time.
cd "$(dirname "$0")/.."
bash demo/preflight.sh || { echo; echo "The check did not pass, so nothing was run. Fix what it lists and try again."; exit 1; }
failed=""
for lesson in docker temporal kubernetes enterprise; do
  printf '\n\n==================== %s ====================\n' "$lesson"
  bash "demo/run-$lesson.sh" || failed="$failed $lesson"
done
echo; echo "Send back every zip in the results folder:"; ls -1 results/*.zip 2>/dev/null
[ -z "$failed" ] || { echo "Lessons with a FAIL or ERROR:$failed"; exit 1; }
