# Shared by every enterprise demo script. Works with the bash that ships on macOS.
# These scripts are run by demo/run-enterprise.sh in the project root, which creates the cluster, proves it is this
# project's own, and passes in a kubeconfig file that holds that one cluster and nothing else.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p results
NS=deskhand
KCTX=kind-deskhand
: "${SWS_KUBECONFIG:?Run this through: bash demo/run-enterprise.sh (from the project root). It sets up the cluster safely first.}"
export KUBECONFIG="$SWS_KUBECONFIG"
# Every kubectl and helm call goes to this project's own local cluster, by kubeconfig file AND by context name.
kubectl() { command kubectl --kubeconfig "$SWS_KUBECONFIG" --context "$KCTX" "$@"; }
helm() { command helm --kubeconfig "$SWS_KUBECONFIG" --kube-context "$KCTX" "$@"; }
# Refuse to continue unless the cluster is the one this project recorded creating, and its address is on this Mac.
guard() {
  local id; id=$(docker inspect -f '{{.Id}}' deskhand-control-plane 2>/dev/null) || { echo "The kind cluster 'deskhand' does not exist. Run: bash demo/run-enterprise.sh"; exit 1; }
  grep -qx "deskhand $id" "${SWS_STATE:?}/clusters" 2>/dev/null || { echo "REFUSED: the cluster 'deskhand' was not created by this project."; exit 1; }
  local server; server=$(command kubectl --kubeconfig "$SWS_KUBECONFIG" config view -o jsonpath="{.clusters[?(@.name=='$KCTX')].cluster.server}")
  case "$server" in https://127.0.0.1:*|https://localhost:*) ;; *) echo "REFUSED: context $KCTX points at '$server', not at this Mac."; exit 1;; esac
}
CHART=chart/deskhand

say() { printf '\n=== %s ===\n' "$*"; }
run() { printf '$ %s\n' "$*"; "$@"; }                     # print the command, then run it
client() { python3 demo/client.py "$@"; }
upgrade() { run helm upgrade deskhand "$CHART" -n "$NS" --reuse-values --wait --timeout 5m "$@"; }
in_pod() { kubectl -n "$1" exec "deploy/$2" -- python -m deskhand.tools "${@:3}"; }
customer_stats() { in_pod customer-systems customer-sim get http://localhost:8000/stats; }
customer_reset() { in_pod customer-systems customer-sim post http://localhost:8000/reset >/dev/null; }
outside_stats() { in_pod outside-world hosted-model get http://localhost:8000/stats; }
netcheck() { in_pod "$NS" deskhand-worker netcheck "$1" || true; }
history() { kubectl -n "$NS" exec deploy/deskhand-temporal -- temporal workflow show --workflow-id "$1" 2>&1 || echo "(could not read the event history from the Temporal pod)"; }
pods() { run kubectl -n "$NS" get pods -o wide; }
wait_api() {
  for _ in $(seq 1 60); do
    if client version >/dev/null 2>&1; then return 0; fi
    sleep 2
  done
  echo "The API did not answer on http://127.0.0.1:18080"; return 1
}
