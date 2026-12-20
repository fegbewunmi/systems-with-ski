#!/usr/bin/env bash
# The enterprise deployment lesson: a fictional vendor product installed with Helm into a local cluster this script creates.
# About 20 minutes.
#
# THESE STEPS DEPEND ON EACH OTHER. Each one starts from the state the one before left behind (step 6 upgrades what
# step 1 installed; step 8 rolls back what step 7 broke). So, unlike the other lessons:
#   - if a step does not pass, the later ones are not attempted (they are recorded as SKIPPED);
#   - if a step is run again, every later step is run again too;
#   - there is no ONLY= switch.
#   bash demo/run-enterprise.sh             carry on from the first step that has not passed
#   FORCE=1 bash demo/run-enterprise.sh     start again from a fresh cluster
source "$(dirname "$0")/common.sh"
STEPS="e00-check e01-install e02-request e03-kill-worker e04-crash-after-side-effect e05-scale e06-rolling-update e07-bad-version e08-rollback e09-network"
plan $STEPS
begin_module enterprise
need docker kind kubectl helm python3 zip; guard_docker
kv=$(kind version | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1); version_ge "${kv:-0}" "$MIN_KIND" || abort "kind $kv is older than $MIN_KIND, which is needed for the network step. Run: brew upgrade kind"
[ -z "${ONLY:-}" ] || abort "ONLY= is not supported for this lesson: its steps depend on each other. Run it without ONLY."
E_DIR="$ROOT/enterprise-deployment"
script() { ( cd "$E_DIR" && SWS_KUBECONFIG="$KUBECONFIG" SWS_STATE="$STATE" bash "demo/$1" ) | tee "$OUT/.last.txt"; return "${PIPESTATUS[0]}"; }
# the Nth (1-based, negative from the end) {"lookups": .., "ticket_posts": .., "tickets": ..} line printed by the step
stat() { python3 -c "
import json, re, sys
found = [json.loads(m) for m in re.findall(r'\{[^{}]*\"lookups\"[^{}]*\}', open(sys.argv[1]).read())]
n = int(sys.argv[3]); print(found[n - 1 if n > 0 else n][sys.argv[2]] if found and abs(n) <= len(found) else 'none')" "$OUT/.last.txt" "$1" "$2"; }
finished() { check "no request was left still running" bash -c "! grep -q 'STILL RUNNING' '$OUT/.last.txt'"; }

e00() { script 00-check.sh; }
e01() {
  if cluster_exists "$ENT_CLUSTER"; then
    cluster_owned "$ENT_CLUSTER" || { echo "REFUSED: a kind cluster named '$ENT_CLUSTER' already exists and was not created by this project. It has been left alone. Delete or rename it yourself, then run again."; return 1; }
    echo "removing this project's old '$ENT_CLUSTER' cluster to start clean"; delete_cluster "$ENT_CLUSTER"
  fi
  for i in deskhand:1.0.0 deskhand:1.1.0 deskhand:1.2.0; do claim image "$i"; done
  create_cluster "$ENT_CLUSTER" "$E_DIR/kind-config.yaml"
  guard_context "$ENT_CONTEXT" "$ENT_CLUSTER"
  script 01-install.sh
  check "the API answered from this Mac after the install" bash -c "grep -q '1.0.0' '$OUT/.last.txt'"
}
e02() { script 02-request.sh; finished; expect "the customer's system saw one lookup" "$(stat lookups -1)" 1; expect "and one ticket" "$(stat tickets -1)" 1; }
e03() { script 03-kill-worker.sh; finished; expect "after the worker was killed: still one lookup" "$(stat lookups -1)" 1; expect "one ticket" "$(stat tickets -1)" 1; expect "and the ticket step was sent once" "$(stat ticket_posts -1)" 1; }
e04() { script 04-crash-after-side-effect.sh; finished
  expect "without a key, the retried step made a second ticket" "$(stat tickets 1)" 2
  expect "with a key, the step was sent twice" "$(stat ticket_posts 2)" 2
  expect "with a key, there is still one ticket" "$(stat tickets 2)" 1; }
e05() { script 05-scale.sh; expect "three worker pods are running" "$(command kubectl --kubeconfig "$KUBECONFIG" --context "$ENT_CONTEXT" -n deskhand get pods -l app.kubernetes.io/component=worker --field-selector=status.phase=Running -o name | wc -l | tr -d ' ')" 3; }
e06() { script 06-rolling-update.sh; finished
  check "the prober saw both versions during the upgrade" bash -c "grep -q '1.0.0' '$E_DIR/results/06-probe-lines.txt' && grep -q '1.1.0' '$E_DIR/results/06-probe-lines.txt'"
  echo "failed calls during the upgrade: $(grep -c FAIL "$E_DIR/results/06-probe-lines.txt" || true)   (reported as measured; not asserted to be zero)"; }
e07() { script 07-bad-version.sh
  check "helm reported that the broken release did not become ready" grep -q "helm gave up waiting" "$OUT/.last.txt"
  expect "the API still answered all five calls on the old version" "$(sed -n '/Are customers affected/,/Which version/p' "$OUT/.last.txt" | grep -c '1\.1\.0')" 5; }
e08() { script 08-rollback.sh; finished; expect "one ticket was created after the rollback" "$(command kubectl --kubeconfig "$KUBECONFIG" --context "$ENT_CONTEXT" -n customer-systems exec deploy/customer-sim -- python -m deskhand.tools get http://localhost:8000/stats | python3 -c "import json,sys; print(json.load(sys.stdin)['tickets'])")" 1; }
e09() { script 09-network.sh; finished
  check "NetworkPolicy was enforced by this cluster" bash -c "! grep -q 'NOT ENFORCED' '$OUT/.last.txt'"
  expect "after the policy went on, the outside model received nothing" "$(python3 -c "
import re, sys
found = re.findall(r'\"calls\": *(\d+)', open(sys.argv[1]).read()); print(found[-1] if found else 'none')" "$OUT/.last.txt")" 0; }

on_exit() {
  rm -f "$OUT/.last.txt"
  if guard_context "$ENT_CONTEXT" "$ENT_CLUSTER" >/dev/null 2>&1; then          # diagnostics only from a cluster proven to be ours
    kc() { command kubectl --kubeconfig "$KUBECONFIG" --context "$ENT_CONTEXT" "$@"; }
    { kc get nodes -o wide; kc -n deskhand get deploy,rs,pods,svc,pvc -o wide; command helm --kubeconfig "$KUBECONFIG" --kube-context "$ENT_CONTEXT" history deskhand -n deskhand; kc -n deskhand get events --sort-by=.lastTimestamp | tail -60; } > "$OUT/diagnostics.txt" 2>&1
    for d in deskhand-api deskhand-worker deskhand-temporal; do kc -n deskhand logs "deploy/$d" --tail=200 > "$OUT/logs-$d.txt" 2>&1; done
    { kind version; command helm version --short; kc version 2>/dev/null; docker inspect -f 'node image: {{.Config.Image}}' "$ENT_CLUSTER-control-plane"
      kc -n deskhand get pods -o jsonpath='{range .items[*]}{range .status.containerStatuses[*]}{.image}{"  "}{.imageID}{"\n"}{end}{end}' | sort -u; } >> "$OUT/environment.txt" 2>&1
  else echo "no diagnostics collected: the cluster does not exist or is not this project's" > "$OUT/diagnostics.txt"; fi
  return 0
}

[ "${FORCE:-0}" != "1" ] || rm -f "$OUT"/.done-*
rerun=0
for id in $STEPS; do
  fn="${id%%-*}"
  # once any step runs again, every later step's earlier pass is stale: clear it so it runs again too
  if [ "$rerun" = "1" ]; then rm -f "$OUT/.done-$id"; fi
  if [ "$(cat "$OUT/.done-$id" 2>/dev/null)" != "$CODE" ] || [ "$(status_of "$id")" != "PASS" ]; then rerun=1; rm -f "$OUT/.done-$id"; fi
  step "$id" "$fn"
  if [ "$(status_of "$id")" != "PASS" ]; then
    echo "Stopping the enterprise lesson at $id: the later steps depend on it. The other lessons are not affected."
    seen=0; for later in $STEPS; do [ "$seen" = "1" ] && { status_set "$later" SKIPPED "depends on $id, which did not pass"; rm -f "$OUT/.done-$later"; }; [ "$later" = "$id" ] && seen=1; done
    break
  fi
done
