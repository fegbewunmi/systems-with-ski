#!/usr/bin/env bash
# Kill the worker halfway through a run. Does the run finish, and is any finished step done twice?
source "$(dirname "$0")/lib.sh"
guard
main() {
  customer_reset
  say "1. Submit a request that waits 45 seconds before its ticket step (think: waiting for an approval)"
  id=$(client submit "Please reset my VPN access. dev.patel@harbormutual.example" --pause 45)
  echo "request id: $id"

  say "2. Wait until the employee lookup has happened"
  for _ in $(seq 1 30); do
    if customer_stats | grep -q '"lookups": 1'; then break; fi
    sleep 1
  done
  customer_stats
  pods

  say "3. Kill the worker pod, hard, with no time to clean up"
  run kubectl -n "$NS" delete pod -l app.kubernetes.io/component=worker --grace-period=0 --force
  sleep 5
  pods

  say "4. Wait for the run to finish on the replacement worker"
  client wait "$id" --timeout 300

  say "5. What the customer's systems saw. One lookup and one ticket means nothing finished was repeated."
  customer_stats

  say "6. The event history: one continuous record across both workers"
  history "$id"
}
main 2>&1 | tee results/03-kill-worker.txt
