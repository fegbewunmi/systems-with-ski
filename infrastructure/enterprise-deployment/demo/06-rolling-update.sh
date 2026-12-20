#!/usr/bin/env bash
# Upgrade from 1.0.0 to 1.1.0 while requests keep arriving and one agent run is in flight.
source "$(dirname "$0")/lib.sh"
guard
main() {
  kubectl -n "$NS" delete pod probe --ignore-not-found >/dev/null 2>&1

  say "1. Start a prober inside the cluster: one call to the API every half second for a minute"
  run kubectl -n "$NS" run probe --image=deskhand:1.0.0 --image-pull-policy=IfNotPresent --restart=Never --command -- python -m deskhand.tools probe http://deskhand-api/version 120

  say "2. Start an agent run that will still be going when the upgrade happens"
  customer_reset
  id=$(client submit "Need access to the claims archive. dev.patel@harbormutual.example" --pause 50)
  echo "request id: $id"
  sleep 6

  say "3. Upgrade"
  upgrade --set image.tag=1.1.0
  run kubectl -n "$NS" rollout status deploy/deskhand-api --timeout=180s
  pods

  say "4. What the prober saw during the upgrade"
  kubectl -n "$NS" wait --for=jsonpath='{.status.phase}'=Succeeded pod/probe --timeout=180s || true
  kubectl -n "$NS" logs probe > results/06-probe-lines.txt
  echo "calls by result and version:"
  awk '{print $2, $3}' results/06-probe-lines.txt | sort | uniq -c
  echo "failed calls: $(grep -c FAIL results/06-probe-lines.txt || true)"
  kubectl -n "$NS" delete pod probe --ignore-not-found >/dev/null 2>&1

  say "5. The run that was in flight"
  client wait "$id" --timeout 300
  customer_stats

  say "6. Helm's record of what was installed"
  run helm history deskhand -n "$NS"
}
main 2>&1 | tee results/06-rolling-update.txt
