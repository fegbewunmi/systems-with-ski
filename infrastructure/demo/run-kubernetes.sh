#!/usr/bin/env bash
# The Kubernetes lesson's experiments, on a local cluster this script creates (kind, four nodes). About 14 minutes.
#   bash demo/run-kubernetes.sh              run everything that has not already passed
#   ONLY=k07 bash demo/run-kubernetes.sh     run one experiment        FORCE=1 ...   repeat ones that passed
# It uses its own kubeconfig file (state/kubeconfig). Your ~/.kube/config and your current context are never read or changed.
source "$(dirname "$0")/common.sh"
plan k00-cluster k01-objects k02-delete-pod k03-service k04-readiness k05-liveness k06-scale k07-rolling-update k08-bad-version-rollback k09-config-secret k10-node-failure
begin_module kubernetes
need docker kind kubectl python3 zip; guard_docker
kv=$(kind version | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1); version_ge "${kv:-0}" "$MIN_KIND" || abort "kind $kv is older than $MIN_KIND. Run: brew upgrade kind"
k()  { command kubectl --kubeconfig "$KUBECONFIG" --context "$K8S_CONTEXT" "$@"; }
kn() { k -n "$K8S_NS" "$@"; }
field() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }

# "name ready restarts node" for every pod that is not on its way out
pods_now() { kn get pods -l app=burgers -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[0].ready}{" "}{.status.containerStatuses[0].restartCount}{" "}{.spec.nodeName}{" "}{.metadata.deletionTimestamp}{"\n"}{end}' 2>/dev/null | awk 'NF==4'; }
ready_count() { pods_now | awk -v skip="${1:-}" '$2=="true" && $1!=skip' | wc -l | tr -d ' '; }
# wait_until <seconds> <command...>: prints how long it took and succeeds, or prints TIMEOUT and fails. Never reports success it did not see.
wait_until() {
  local limit="$1" t i; shift; t=$(now)
  for i in $(seq 1 $(( limit * 2 ))); do if "$@" >/dev/null 2>&1; then since "$t"; return 0; fi; sleep 0.5; done
  echo "TIMEOUT"; return 1
}
ready_is() { [ "$(ready_count "${2:-}")" -ge "$1" ]; }
one_pod() { pods_now | awk '$2=="true"{print $1; exit}'; }
load() { kn run "load-$RANDOM" --rm -i --quiet --restart=Never --image="$IMAGE:$V1" --image-pull-policy=IfNotPresent -- python loadgen.py http://burgers/ "$@"; }   # from INSIDE the cluster, through the Service
load_start() { local url="$1" secs="$2"; shift 2; kn delete pod sws-load --ignore-not-found >/dev/null 2>&1; kn run sws-load --restart=Never --image="$IMAGE:$V1" --image-pull-policy=IfNotPresent ${1+"$@"} -- python loadgen.py "$url" 0 "$secs" 0.1 /tmp/stop >/dev/null; }
load_result() { kn wait --for=jsonpath='{.status.phase}'=Succeeded pod/sws-load --timeout=300s >/dev/null 2>&1 || echo "(the load generator did not finish in time)"; kn logs sws-load; kn delete pod sws-load --ignore-not-found >/dev/null 2>&1; }
poke() { kn exec "$1" -- python -c "import urllib.request; print(urllib.request.urlopen(urllib.request.Request('http://localhost:8000/admin/$2', method='POST')).read().decode())"; }
endpoints() { kn get endpointslices -l kubernetes.io/service-name=burgers -o jsonpath='{range .items[*].endpoints[*]}{.targetRef.name}{" ready="}{.conditions.ready}{"\n"}{end}'; }
# Put the app back to three ready pods of version 1, so each experiment starts from the same place.
gone() { ! pods_now | grep -q "^$1 "; }
endpoint_is() { endpoints | grep -q "$1 ready=$2"; }
restarts() { kn get pod "$1" -o jsonpath='{.status.containerStatuses[0].restartCount}'; }
restarted_since() { [ "$(restarts "$1")" != "$2" ]; }
pod_total_is() { [ "$(pods_now | wc -l | tr -d ' ')" -eq "$1" ]; }
node_ready_is() { [ "$(k get node "$1" -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}')" = "$2" ]; }
node_not_ready() { ! node_ready_is "$1" True; }
none_left_on() { [ "$(pods_now | awk -v n="$1" '$4==n' | wc -l | tr -d ' ')" -eq 0 ]; }
three_ready_off() { [ "$(pods_now | awk -v n="$1" '$2=="true" && $4!=n' | wc -l | tr -d ' ')" -ge 3 ]; }
exactly_three_exist() { [ "$(kn get pods -l app=burgers --no-headers 2>/dev/null | wc -l | tr -d ' ')" -eq 3 ]; }
reset_app() {
  k apply -f kubernetes/config.yaml -f kubernetes/deployment.yaml -f kubernetes/service.yaml >/dev/null
  kn rollout status deploy/burgers --timeout=180s >/dev/null
  wait_until 120 ready_is 3 >/dev/null
  # Also wait for pods left over from the experiment before (other versions, still shutting down) to be completely gone.
  # Without this, one of them can answer a request in the first second of the next experiment.
  wait_until 120 exactly_three_exist >/dev/null || { echo "pods from the previous experiment were still shutting down after 120 s"; return 1; }
}

k00_cluster() {
  say "Create the cluster (reused if this project already made it)"
  create_cluster "$K8S_CLUSTER" kubernetes/kind-config.yaml
  guard_context "$K8S_CONTEXT" "$K8S_CLUSTER"
  run k get nodes -o wide
  note "Each node above is a Docker container on this Mac, not a separate machine:"; docker ps --filter "label=io.x-k8s.kind.cluster=$K8S_CLUSTER" --format '  {{.Names}}  {{.Image}}'
  say "The control plane's parts, running as pods"
  run k -n kube-system get pods -o wide
  say "Build the images and load them into the cluster (a real team pushes to a registry; kind can load them directly)"
  build_images
  run kind load docker-image "$IMAGE:$V1" "$IMAGE:$V2" "$IMAGE:$VBAD" --name "$K8S_CLUSTER"
  say "What we are about to ask for"
  cat kubernetes/deployment.yaml; echo; cat kubernetes/service.yaml
  say "Ask for it"
  t=$(now); run k apply -f kubernetes/config.yaml -f kubernetes/deployment.yaml -f kubernetes/service.yaml
  run kn rollout status deploy/burgers --timeout=180s; echo "three pods ready $(since "$t")s after kubectl apply"
  expect "three pods are ready" "$(ready_count)" 3
}

k01_objects() {
  reset_app
  say "Deployment -> ReplicaSet -> Pods"
  run kn get deployment,replicaset,pods -o wide
  expect "the Deployment has exactly one ReplicaSet with pods" "$(kn get rs -o jsonpath='{range .items[*]}{.status.replicas}{"\n"}{end}' | awk '$1>0' | wc -l | tr -d ' ')" 1
  say "The Service finds its pods by label, and keeps a list of the ones that are ready"
  run kn get service burgers -o wide
  endpoints
  expect "the Service lists three ready pods" "$(endpoints | grep -c 'ready=true')" 3
  say "What the scheduler reserved for each pod, and the most each may use"
  kn get pods -l app=burgers -o jsonpath='{range .items[*]}{.metadata.name}{"  requests="}{.spec.containers[0].resources.requests}{"  limits="}{.spec.containers[0].resources.limits}{"\n"}{end}'
}

k02_delete_pod() {
  reset_app
  victim=$(one_pod); say "Delete one pod: $victim"
  pods_now
  run kn delete pod "$victim" --wait=false
  took=$(wait_until 90 ready_is 3 "$victim") || true
  echo "three ready pods again, not counting the deleted one: ${took}s"
  check "a replacement became ready within 90 s" test "$took" != "TIMEOUT"
  run kn get pods -l app=burgers -o wide
  check "the deleted pod's name is gone, so the replacement is a NEW pod" gone "$victim"
  say "Who made the new one? The events say"
  kn get events --sort-by=.lastTimestamp 2>/dev/null | grep -E "SuccessfulCreate|Killing|Scheduled" | tail -6 || true
}

k03_service() {
  reset_app
  say "Thirty requests to http://burgers/ from another pod in the cluster"
  out=$(load 30); echo "$out"
  expect "all thirty were answered" "$(echo "$out" | field "['ok']")" 30
  check "more than one pod answered" test "$(echo "$out" | field "['by_host'].__len__()")" -ge 2
  note "The split need not be even. Each request here opened a new connection; a client that keeps one connection open stays on one pod."
  endpoints
}

k04_readiness() {
  reset_app
  pod=$(one_pod); say "Make one pod say it is not ready: $pod"
  before=$(pods_now | awk -v p="$pod" '$1==p{print $3}')
  poke "$pod" unready
  took=$(wait_until 30 endpoint_is "$pod" false) || true
  echo "taken off the Service's list after ${took}s"
  check "it was taken off the list within 30 s" test "$took" != TIMEOUT
  run kn get pods -l app=burgers
  endpoints
  out=$(load 30); echo "$out"
  expect "the unready pod received no requests" "$(echo "$out" | python3 -c "import json,sys; print(json.load(sys.stdin)['by_host'].get('$pod', 0))")" 0
  expect "all thirty requests were still answered" "$(echo "$out" | field "['ok']")" 30
  expect "it was not restarted" "$(kn get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}')" "$before"
  say "It says it is ready again"
  poke "$pod" ready
  check "it is back on the Service's list" wait_until 30 endpoint_is "$pod" true
}

k05_liveness() {
  reset_app
  pod=$(one_pod); say "Make one pod fail its liveness check: $pod"
  before=$(kn get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}'); uid=$(kn get pod "$pod" -o jsonpath='{.metadata.uid}')
  echo "restart count before: $before"
  poke "$pod" hang
  took=$(wait_until 60 restarted_since "$pod" "$before") || true
  after=$(kn get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}')
  echo "restart count after: $after   (${took}s after the check started failing)"
  check "the container was restarted" test "$after" -gt "$before"
  expect "it is the SAME pod (same uid), not a replacement" "$(kn get pod "$pod" -o jsonpath='{.metadata.uid}')" "$uid"
  run kn get pod "$pod" -o wide
  say "What Kubernetes recorded"
  kn describe pod "$pod" | sed -n '/^Events:/,$p' | tail -12
}

k06_scale() {
  reset_app
  say "Change one number: 3 becomes 6"
  run kn scale deploy/burgers --replicas=6
  took=$(wait_until 120 ready_is 6) || true; echo "six ready after ${took}s"
  check "six pods became ready within 120 s" test "$took" != "TIMEOUT"
  run kn get pods -l app=burgers -o wide
  echo "pods per node:"; pods_now | awk '{n[$4]++} END{for (x in n) print "  " x ": " n[x]}'
  say "And back to 3"
  run kn scale deploy/burgers --replicas=3
  check "back to three" wait_until 60 pod_total_is 3
  note "This was scaling by hand. Automatic scaling needs a HorizontalPodAutoscaler and a metrics server, which this cluster does not have."
}

k07_rolling_update() {
  reset_app
  say "The update settings"; sed -n '/strategy:/,/maxUnavailable/p' kubernetes/deployment.yaml
  say "Send requests for 70 seconds, and update from $V1 to $V2 while they are flowing"
  load_start http://burgers/ 70; sleep 8
  t=$(now); run kn set image deploy/burgers burgers="$IMAGE:$V2"
  run kn rollout status deploy/burgers --timeout=180s; echo "rollout took $(since "$t")s"
  run kn get replicaset -o wide
  say "The requests sent during the update"
  out=$(load_result); echo "$out"
  json=$(echo "$out" | tail -1)
  check "both versions answered requests during the update" test "$(echo "$json" | field "['by_version'].__len__()")" -eq 2
  echo "requests that failed during the update: $(echo "$json" | field "['failed']") of $(echo "$json" | field "['sent']")   (reported as measured; not asserted to be zero)"
  expect "afterwards every pod runs $V2" "$(load 10 | field "['by_version']")" "{'$V2': 10}"
  run kn rollout history deploy/burgers
}

k08_bad_version() {
  reset_app
  say "Ship a version that exits as soon as it starts, with requests flowing"
  load_start http://burgers/ 55; sleep 6
  run kn set image deploy/burgers burgers="$IMAGE:$VBAD"
  kn rollout status deploy/burgers --timeout=35s || echo "(the rollout did not finish, which is the point)"
  run kn get pods -l app=burgers -o wide
  run kn get replicaset -o wide
  kn get deploy burgers -o jsonpath='{range .status.conditions[*]}{.type}{"="}{.status}{"  "}{.reason}{"\n"}{end}'
  expect "the three old pods are still ready" "$(ready_count)" 3
  say "The requests sent while the bad version was rolling out"
  out=$(load_result); echo "$out"; json=$(echo "$out" | tail -1)
  expect "only the old version answered" "$(echo "$json" | field "['by_version']" | sed "s/: [0-9]*/: N/")" "{'$V1': N}"
  echo "requests that failed: $(echo "$json" | field "['failed']") of $(echo "$json" | field "['sent']")"
  expect "the image is still the bad one: Kubernetes did not roll back by itself" "$(kn get deploy burgers -o jsonpath='{.spec.template.spec.containers[0].image}')" "$IMAGE:$VBAD"
  say "Roll back"
  t=$(now); run kn rollout undo deploy/burgers
  run kn rollout status deploy/burgers --timeout=120s; echo "rollback took $(since "$t")s"
  expect "after the rollback the image is $V1 again" "$(kn get deploy burgers -o jsonpath='{.spec.template.spec.containers[0].image}')" "$IMAGE:$V1"
  run kn get pods -l app=burgers
}

k09_config() {
  reset_app
  say "Change a setting in the ConfigMap. This app reads it into an environment variable when it starts."
  run kn patch configmap burgers-config --type merge -p '{"data":{"GREETING":"Festival special: two for one"}}'
  sleep 5
  old=$(kn exec "$(one_pod)" -- python -c "import os; print(os.environ['GREETING'])"); echo "a running pod still has: $old"
  expect "running pods kept the old value" "$old" "Welcome to Amara's Burgers"
  run kn rollout restart deploy/burgers; run kn rollout status deploy/burgers --timeout=180s
  new=$(kn exec "$(one_pod)" -- python -c "import os; print(os.environ['GREETING'])"); echo "after a restart: $new"
  expect "restarted pods have the new value" "$new" "Festival special: two for one"
  note "This is how environment variables behave. A ConfigMap mounted as files is updated in place after a delay, and the app has to re-read it."
  say "A Secret is stored base64-encoded. That is an encoding, not encryption."
  kn create secret generic sws-demo-note --from-literal=note=hello --dry-run=client -o yaml | k apply -f - >/dev/null
  enc=$(kn get secret sws-demo-note -o jsonpath='{.data.note}'); dec=$(echo "$enc" | base64 --decode); echo "stored as: $enc     decoded by anyone allowed to read it: $dec"
  expect "base64 decodes straight back" "$dec" hello
  kn delete secret sws-demo-note >/dev/null
  expect "the app has its key without ever printing it" "$(load 1 | field "['ok']")" 1
  kn patch configmap burgers-config --type merge -p '{"data":{"GREETING":"Welcome to Amara'"'"'s Burgers"}}' >/dev/null
}

k10_node_failure() {
  reset_app
  say "Where the pods are"
  pods_now
  spread=$(pods_now | awk '{print $4}' | sort -u | wc -l | tr -d ' ')
  check "the three pods are on at least two different nodes (otherwise this test would prove little)" test "$spread" -ge 2
  node=$(pods_now | awk '{print $4; exit}')
  case "$node" in "$K8S_CLUSTER"-worker*) ;; *) echo "expected a worker node of this cluster, got '$node'"; return 1;; esac
  [ "$(docker inspect -f '{{ index .Config.Labels "io.x-k8s.kind.cluster" }}' "$node" 2>/dev/null)" = "$K8S_CLUSTER" ] || { echo "REFUSED: container $node is not a node of this project's cluster"; return 1; }
  trap 'docker start "$node" >/dev/null 2>&1; echo "(node $node started again)"' EXIT        # bring the node back whatever happens below
  onnode=$(pods_now | awk -v n="$node" '$4==n' | wc -l | tr -d ' '); echo "node to stop: $node, which has $onnode of the 3 pods"
  note "Disclosed: these pods tolerate an unreachable node for 30 seconds. The Kubernetes default is 300."
  note "Disclosed: the nodes are containers on one Mac. This shows how Kubernetes reacts, not how real hardware fails."

  say "Start a load generator FIRST, on the control-plane node, calling the Service's address directly"
  ip=$(kn get service burgers -o jsonpath='{.spec.clusterIP}')
  # It runs until it is told to stop (a file appears), 900 s at most: long enough for a slow recovery, never a fixed guess.
  load_start "http://$ip/" 900 --overrides="{\"spec\":{\"nodeName\":\"$K8S_CLUSTER-control-plane\"}}"
  kn wait --for=condition=Ready pod/sws-load --timeout=60s >/dev/null
  expect "the load generator is not on the node being stopped" "$(kn get pod sws-load -o jsonpath='{.spec.nodeName}')" "$K8S_CLUSTER-control-plane"
  load_clock() { kn exec sws-load -- python -c "import time; print(f'{time.time():.2f}')"; }     # every timestamp comes from the load generator's own clock
  sleep 15                                                               # a baseline before anything breaks

  say "Stop the node"
  stopped=$(load_clock); t0=$(now); run docker stop "$node"
  s1=$(wait_until 120 node_not_ready "$node") || true
  echo "stage 1  node marked NotReady:                   ${s1}s after it stopped"
  s2=$(wait_until 300 none_left_on "$node") || true
  echo "stage 2  its pods marked for removal:            $( [ "$s2" = TIMEOUT ] && echo TIMEOUT || since "$t0")s after it stopped"
  s3=$(wait_until 300 three_ready_off "$node") || true
  if [ "$s3" = TIMEOUT ]; then recovered=TIMEOUT; else recovered=$(load_clock); fi
  echo "stage 3  three ready pods on the other nodes:    $( [ "$s3" = TIMEOUT ] && echo TIMEOUT || since "$t0")s after it stopped"
  check "stage 1 was observed (node NotReady within 120 s)" test "$s1" != TIMEOUT
  check "stage 2 was observed (pods marked for removal)" test "$s2" != TIMEOUT
  check "stage 3 was observed (three ready pods elsewhere)" test "$s3" != TIMEOUT
  run k get nodes
  run kn get pods -l app=burgers -o wide
  if [ "$recovered" != TIMEOUT ]; then echo "recovery seen; sending requests for 20 more seconds so the time AFTER recovery is measured"; sleep 20; fi
  kn exec sws-load -- touch /tmp/stop                                    # now, and only now, the load generator stops

  say "The requests sent before, during and after the failure"
  out=$(load_result); json=$(echo "$out" | tail -1); echo "$json"
  python3 demo/k10_report.py "$json" "$stopped" "$recovered" | tee "$OUT/k10-report.txt"
  fact() { sed -n "s/^$1=//p" "$OUT/k10-report.txt"; }
  check "the load generator was stopped by this script, not by its own time limit" bash -c "echo '$json' | grep -q '\"stopped_by_file\": true'"
  check "there were at least 10 seconds of traffic before the stop" python3 -c "import sys; sys.exit(0 if float('$(fact baseline_seconds)') >= 10 else 1)"
  expect "no request failed BEFORE the node was stopped" "$(fact failures_before_stop)" 0
  if [ "$recovered" = TIMEOUT ]; then
    echo "ASSERT FAILED: recovery was never seen, so nothing after recovery was measured and nothing is claimed about it"; ASSERT_FAILS=$((ASSERT_FAILS + 1))
  else
    check "at least 15 seconds of traffic were measured AFTER recovery (measured: $(fact post_recovery_seconds)s)" python3 -c "import sys; sys.exit(0 if float('$(fact post_recovery_seconds)') >= 15 else 1)"
    # Reported, not asserted: on the first Mac runs, 2 of 5 had one or two timeouts shortly after recovery, cause not established.
    echo "requests that failed after recovery: $(fact failures_after_recovery)   (reported as measured; zero is not claimed)"
  fi
  echo "requests that failed between the stop and recovery: $(fact failures_between)   (reported as measured; part of the result, not a problem with the test)"

  say "Bring the node back"
  run docker start "$node"
  check "the node is Ready again" wait_until 120 node_ready_is "$node" True
  trap - EXIT
  run k get nodes
}

ONLY="" FORCE=1 step k00-cluster k00_cluster       # always runs: it is safe to repeat, and everything below needs it
REST="k01-objects k02-delete-pod k03-service k04-readiness k05-liveness k06-scale k07-rolling-update k08-bad-version-rollback k09-config-secret k10-node-failure"
# k00 creates the cluster, loads the images and installs the app. If it did not PASS, nothing below can be trusted, even if a cluster exists.
[ "$(status_of k00-cluster)" = "PASS" ] || stop_after k00-cluster $REST
if ! guard_context "$K8S_CONTEXT" "$K8S_CLUSTER" > "$OUT/context-check.txt" 2>&1; then cat "$OUT/context-check.txt"; stop_after k00-cluster $REST; fi
step k01-objects k01_objects
step k02-delete-pod k02_delete_pod
step k03-service k03_service
step k04-readiness k04_readiness
step k05-liveness k05_liveness
step k06-scale k06_scale
step k07-rolling-update k07_rolling_update
step k08-bad-version-rollback k08_bad_version
step k09-config-secret k09_config
step k10-node-failure k10_node_failure
on_exit() {
  if guard_context "$K8S_CONTEXT" "$K8S_CLUSTER" >/dev/null 2>&1; then      # diagnostics are guarded like everything else
    { kind version; k version 2>/dev/null; docker inspect -f 'node image: {{.Config.Image}}' "$K8S_CLUSTER-control-plane"; } >> "$OUT/environment.txt" 2>&1
    kn get events --sort-by=.lastTimestamp > "$OUT/festival-events.txt" 2>&1
  fi
  return 0
}
