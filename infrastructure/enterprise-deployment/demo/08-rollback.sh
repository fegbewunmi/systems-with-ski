#!/usr/bin/env bash
# Go back to the last release that worked.
source "$(dirname "$0")/lib.sh"
guard
main() {
  say "1. Roll back"
  run helm rollback deskhand -n "$NS" --wait --timeout 5m
  run helm history deskhand -n "$NS"

  say "2. Everything is on one version again"
  kubectl -n "$NS" get pods -o 'custom-columns=POD:.metadata.name,IMAGE:.spec.containers[0].image,READY:.status.containerStatuses[0].ready'
  client version

  say "3. And the product still works"
  customer_reset
  id=$(client submit "Monitor is flickering. maria.santos@harbormutual.example")
  client wait "$id" --timeout 300
}
main 2>&1 | tee results/08-rollback.txt
