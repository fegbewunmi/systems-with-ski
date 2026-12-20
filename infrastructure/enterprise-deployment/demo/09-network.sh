#!/usr/bin/env bash
# Where does customer data travel? First let the agent use a model outside the environment,
# then close the network so it cannot.
source "$(dirname "$0")/lib.sh"
guard
INSIDE=http://deskhand-model:8000
OUTSIDE=http://hosted-model.outside-world.svc.cluster.local:8000
CUSTOMER=http://customer-sim.customer-systems.svc.cluster.local:8000
check_all() {
  netcheck "$CUSTOMER/healthz"
  netcheck "$INSIDE/healthz"
  netcheck "$OUTSIDE/healthz"
}
main() {
  say "1. With no network policy, what can a worker pod reach?"
  check_all

  say "2. Configure the product to use the model hosted OUTSIDE the customer's environment"
  upgrade --set model.url="$OUTSIDE"
  in_pod outside-world hosted-model post http://localhost:8000/reset >/dev/null
  id=$(client submit "Payroll shows the wrong bank account for me. dev.patel@harbormutual.example")
  client wait "$id" --timeout 300
  echo "--- what the outside model received:"
  outside_stats

  say "3. The customer turns on network policy for the product's namespace"
  upgrade --set networkPolicy.enabled=true
  run kubectl -n "$NS" get networkpolicy
  sleep 8
  result=$(check_all)
  echo "$result"
  if echo "$result" | grep "outside-world" | grep -q REACHABLE; then
    echo ">>> NOT ENFORCED: this cluster's network plugin is not applying NetworkPolicy. Tell Claude; the rest of this script will not show a block."
  fi

  say "4. Submit a request while the product is still pointed at the outside model"
  in_pod outside-world hosted-model post http://localhost:8000/reset >/dev/null
  id=$(client submit "Cannot open the shared claims drive. maria.santos@harbormutual.example")
  echo "request id: $id"
  sleep 30
  client status "$id"
  echo "--- what Temporal says about it:"
  kubectl -n "$NS" exec deploy/deskhand-temporal -- temporal workflow describe --workflow-id "$id" 2>&1 | head -40 || true
  echo "--- what the outside model received since the policy went on:"
  outside_stats

  say "5. Point the product back at the model inside the environment. Nobody resubmits the request."
  upgrade --set model.url="$INSIDE"
  client wait "$id" --timeout 300
  echo "--- what the outside model received in total since the policy went on:"
  outside_stats

  say "6. Final state"
  check_all
  pods
}
main 2>&1 | tee results/09-network.txt
