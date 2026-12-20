#!/usr/bin/env bash
# The dangerous moment: the worker creates the ticket, then dies before it can tell Temporal.
# Temporal cannot know the ticket exists, so it runs the step again.
source "$(dirname "$0")/lib.sh"
guard
main() {
  say "A. Without an idempotency key"
  customer_reset
  id=$(client submit "My badge stopped working at the Leeds office. maria.santos@harbormutual.example" --crash --no-key)
  echo "request id: $id"
  client wait "$id" --timeout 300
  echo "--- tickets in the customer's system for this ONE request:"
  customer_stats
  in_pod customer-systems customer-sim get "http://localhost:8000/tickets?request_id=$id"
  pods

  say "B. The same failure, with an idempotency key"
  customer_reset
  id=$(client submit "My badge stopped working at the Leeds office. maria.santos@harbormutual.example" --crash)
  echo "request id: $id"
  client wait "$id" --timeout 300
  echo "--- tickets in the customer's system for this ONE request:"
  customer_stats
  in_pod customer-systems customer-sim get "http://localhost:8000/tickets?request_id=$id"
  pods

  say "The event history of run B: look for the retried activity"
  history "$id"
}
main 2>&1 | tee results/04-crash-after-side-effect.txt
