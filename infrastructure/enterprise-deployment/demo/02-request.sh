#!/usr/bin/env bash
# Send one request and follow it: API -> Temporal workflow -> worker -> customer systems.
source "$(dirname "$0")/lib.sh"
guard
main() {
  customer_reset
  say "1. Submit a request to the API"
  id=$(client submit "My laptop will not boot and I have a client call at 3. Urgent. maria.santos@harbormutual.example")
  echo "request id: $id"

  say "2. Wait for the agent to finish"
  client wait "$id"

  say "3. What the customer's systems saw (counted on their side)"
  customer_stats

  say "4. The workflow's event history, as recorded by Temporal"
  history "$id"

  say "5. The same request in the logs of two different pods"
  kubectl -n "$NS" logs -l app.kubernetes.io/component=api --tail=200 --prefix 2>/dev/null | grep "$id" || true
  kubectl -n "$NS" logs -l app.kubernetes.io/component=worker --tail=200 --prefix 2>/dev/null | grep "$id" || true
}
main 2>&1 | tee results/02-request.txt
