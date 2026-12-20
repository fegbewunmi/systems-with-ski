#!/usr/bin/env bash
# Ship a broken release (its readiness check never passes) and see what Kubernetes does with it.
source "$(dirname "$0")/lib.sh"
guard
main() {
  say "1. Upgrade to 1.2.0, which is broken"
  run helm upgrade deskhand "$CHART" -n "$NS" --reuse-values --set image.tag=1.2.0 --wait --timeout 90s || echo ">>> helm gave up waiting. That is the expected result."

  say "2. Pods: look at READY and at which pods are new"
  pods
  run kubectl -n "$NS" rollout status deploy/deskhand-api --timeout=10s || true

  say "3. Diagnose: why is the new API pod not ready?"
  new=$(kubectl -n "$NS" get pods -l app.kubernetes.io/component=api --sort-by=.metadata.creationTimestamp -o name | tail -1)
  echo "newest API pod: $new"
  kubectl -n "$NS" describe "$new" | sed -n '/^Events:/,$p'
  echo "--- its readiness answer, asked from inside the pod:"
  kubectl -n "$NS" exec "$new" -- python -m deskhand.tools get http://localhost:8000/readyz || true

  say "4. Are customers affected? Ask the API five times."
  for _ in 1 2 3 4 5; do client version; done

  say "5. Which version is each part of the product running?"
  kubectl -n "$NS" get pods -o 'custom-columns=POD:.metadata.name,IMAGE:.spec.containers[0].image,READY:.status.containerStatuses[0].ready'
  run helm history deskhand -n "$NS"
}
main 2>&1 | tee results/07-bad-version.txt
