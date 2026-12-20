#!/usr/bin/env bash
# Twelve slow jobs with one worker, then with three.
source "$(dirname "$0")/lib.sh"
guard
main() {
  say "1. One worker pod (each pod runs 2 activities at a time)"
  run kubectl -n "$NS" get pods -l app.kubernetes.io/component=worker
  client busy 12 5

  say "2. Scale to three worker pods by changing one value"
  upgrade --set worker.replicas=3
  run kubectl -n "$NS" get pods -l app.kubernetes.io/component=worker

  say "3. The same twelve jobs"
  client busy 12 5
}
main 2>&1 | tee results/05-scale.txt
