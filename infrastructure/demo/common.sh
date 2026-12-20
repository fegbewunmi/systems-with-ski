# Shared by every run script. Works with the bash that ships on macOS (3.2).
#
# Three rules this file enforces:
#   1. Ownership is proven, never assumed from a name. Docker resources carry a label; kind clusters are recorded by container id.
#      Anything with one of our names that we cannot prove we made is left alone, and the lesson stops.
#   2. Kubernetes work uses a kubeconfig file inside this project (state/kubeconfig). Your own ~/.kube/config is never read or written.
#   3. Results are always packaged, even when a lesson stops early, and every experiment ends as PASS, FAIL, ERROR or SKIPPED.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
STATE="$ROOT/state"; mkdir -p "$STATE"
export KUBECONFIG="$STATE/kubeconfig"

IMAGE=sws-burger
V1=1.0.0; V2=2.0.0; VBAD=3.0.0-broken
K8S_CLUSTER=sws-k8s;  K8S_CONTEXT=kind-sws-k8s;  K8S_NS=festival
ENT_CLUSTER=deskhand; ENT_CONTEXT=kind-deskhand
LABEL_KEY=sws.project; LABEL_VALUE=systems-with-ski; LABEL="$LABEL_KEY=$LABEL_VALUE"
DUMMY_SECRETS="demo-only-not-a-real-key demo-only-not-a-real-password demo-password-not-a-real-secret demo-service-token-not-a-real-secret"     # every made-up credential in this project
MIN_KIND="0.24.0"                                                          # the first kind release that enforces NetworkPolicy

say()  { printf '\n=== %s ===\n' "$*"; }
note() { printf '    %s\n' "$*"; }
run()  { printf '$ %s\n' "$*"; "$@"; }
now()  { python3 -c 'import time; print(f"{time.time():.2f}")'; }
since(){ python3 -c "import time,sys; print(f'{time.time()-float(sys.argv[1]):.1f}')" "$1"; }
stamp(){ date -u +%Y-%m-%dT%H:%M:%SZ; }
version_ge() { python3 -c "import sys,re; f=lambda v:[int(x) for x in re.findall(r'\d+', v)[:3]]; sys.exit(0 if f(sys.argv[1])>=f(sys.argv[2]) else 1)" "$1" "$2"; }
# A fingerprint of the code ONE lesson depends on. A finished experiment is only skipped if it finished on this exact code,
# and a fix to one lesson does not throw away another lesson's results.
code_version() {   # code_version <module>
  local paths
  case "${1:-}" in
    docker)     paths="demo/common.sh demo/run-docker.sh app docker";;
    temporal)   paths="demo/common.sh demo/run-temporal.sh temporal/booking temporal/requirements.txt";;
    kubernetes) paths="demo/common.sh demo/run-kubernetes.sh demo/k10_report.py app kubernetes";;
    enterprise) paths="demo/common.sh demo/run-enterprise.sh enterprise-deployment";;
    *)          paths="demo app docker kubernetes temporal/booking temporal/requirements.txt enterprise-deployment";;
  esac
  find $paths -type f \( -name '*.sh' -o -name '*.py' -o -name '*.yaml' -o -name '*.txt' -o -name 'Dockerfile*' -o -name '*.tpl' \) -not -path '*/results/*' -not -path '*/.venv/*' -not -path '*/tests/*' -not -path '*__pycache__*' -print0 2>/dev/null | LC_ALL=C sort -z | xargs -0 cat 2>/dev/null | python3 -c "import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest()[:12])"
}

# ---------------------------------------------------------------- results: PASS / FAIL / ERROR / SKIPPED
status_set() {   # status_set <id> <STATUS> [note]
  grep -v "^$1	" "$OUT/status.tsv" 2>/dev/null > "$OUT/status.tmp" || true; mv "$OUT/status.tmp" "$OUT/status.tsv"
  printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$(stamp)" "${3:--}" "$RUN" >> "$OUT/status.tsv"
}
status_of() { awk -F '\t' -v id="$1" '$1==id{print $2}' "$OUT/status.tsv" 2>/dev/null | tail -1; }
plan() { PLANNED="$*"; }

# check "<what should be true>" <command...>   An assertion. A false one makes the experiment FAIL, but does not stop it.
check() {
  local what="$1"; shift
  if "$@" >/dev/null 2>&1; then echo "ASSERT ok:     $what"; else echo "ASSERT FAILED: $what"; ASSERT_FAILS=$((ASSERT_FAILS + 1)); fi
}
expect() { check "$1 (got '$2', expected '$3')" test "$2" = "$3"; }      # expect "<what>" <actual> <expected>

# step <id> <function>   Run one experiment. PASS: it ran and its assertions held. FAIL: an assertion did not hold. ERROR: it could not run.
step() {
  local id="$1" fn="$2" out="$OUT/$1.txt" rc
  if [ -n "${ONLY:-}" ]; then case "$id" in "$ONLY"*) ;; *) return 0;; esac; fi
  if [ "${FORCE:-0}" != "1" ] && [ "$(cat "$OUT/.done-$id" 2>/dev/null)" = "$CODE" ] && [ "$(status_of "$id")" = "PASS" ]; then echo "skip $id: already passed on this code (FORCE=1 to repeat)"; return 0; fi
  rm -f "$OUT/.done-$id"
  printf '\n################ %s ################\n' "$id"
  ( set -e; ASSERT_FAILS=0; echo "started $(stamp)"; "$fn"; echo "finished $(stamp)"; [ "$ASSERT_FAILS" -eq 0 ] || { echo "$ASSERT_FAILS assertion(s) failed"; exit 3; } ) 2>&1 | tee "$out"
  rc=${PIPESTATUS[0]}
  case "$rc" in
    0) echo "$CODE" > "$OUT/.done-$id"; status_set "$id" PASS;;
    3) status_set "$id" FAIL "an assertion did not hold; see $id.txt"; echo "!!! $id FAILED an assertion. Carrying on.";;
    *) status_set "$id" ERROR "exit code $rc; see $id.txt"; echo "!!! $id could not run (exit $rc). Carrying on.";;
  esac
  return 0
}

begin_module() {
  MODULE="$1"; OUT="$ROOT/results/$1"; mkdir -p "$OUT"; PLANNED="${PLANNED:-}"; PACKAGED=0
  CODE="$(code_version "$1")"; RUN="$(date -u +%Y%m%dT%H%M%SZ)-$$"
  # Results measured on DIFFERENT code are not this code's results. Move them aside, out of the summary and the zip.
  local old; old=$(cat "$OUT/.code" 2>/dev/null || true)
  if [ -n "$old" ] && [ "$old" != "$CODE" ]; then
    mkdir -p "$OUT/previous-code-$old"
    find "$OUT" -maxdepth 1 -type f ! -name '.code' -exec mv {} "$OUT/previous-code-$old/" \;
    echo "The code has changed since the last run. Earlier results were moved to results/$MODULE/previous-code-$old and are not counted."
  fi
  echo "$CODE" > "$OUT/.code"; touch "$OUT/status.tsv"
  # A setup problem belongs to the run it happened in. Start each run without one.
  grep -v "^setup	" "$OUT/status.tsv" > "$OUT/status.tmp" || true; mv "$OUT/status.tmp" "$OUT/status.tsv"
  { echo "module $MODULE"; echo "run $RUN"; echo "run at $(stamp)"; echo "code $CODE"; uname -sm; sw_vers 2>/dev/null | tr '\n' ' '; echo; } > "$OUT/environment.txt"
  trap finish EXIT      # whatever happens from here on, the results get packaged
}

# Stop the lesson because it cannot even start. The results are still packaged.
abort() { echo "ERROR: $*"; status_set setup ERROR "$*"; exit 2; }

finish() {
  local code=$?
  [ "${PACKAGED:-1}" = "1" ] && return 0
  PACKAGED=1; trap - EXIT
  if declare -F on_exit >/dev/null; then on_exit || true; fi        # the lesson's own shutdown, e.g. stopping the Temporal server
  for id in $PLANNED; do [ -n "$(status_of "$id")" ] || status_set "$id" SKIPPED "not attempted"; done
  redact
  python3 - "$OUT" "$MODULE" "$CODE" "$RUN" <<'PY' || true
import json, sys, os
out, module, code, run = sys.argv[1:5]
rows = [line.rstrip("\n").split("\t") for line in open(os.path.join(out, "status.tsv")) if line.strip()]
exps = [{"id": r[0], "status": r[1], "at": r[2], "note": "" if r[3] == "-" else r[3], "run": r[4], "measured_in_this_run": r[4] == run} for r in rows]
summary = {"module": module, "code": code, "this_run": run, "experiments": exps,
           "counts": {s: sum(e["status"] == s for e in exps) for s in ("PASS", "FAIL", "ERROR", "SKIPPED")},
           "measured_in_this_run": {s: sum(e["status"] == s and e["measured_in_this_run"] for e in exps) for s in ("PASS", "FAIL", "ERROR", "SKIPPED")},
           "carried_over_from_earlier_runs_on_the_same_code": [e["id"] for e in exps if not e["measured_in_this_run"]]}
json.dump(summary, open(os.path.join(out, "summary.json"), "w"), indent=1)
print()
print(f"=== {module}: results of run {run} ===")
for e in exps:
    when = "this run" if e["measured_in_this_run"] else f"EARLIER RUN, {e['at']}, same code"
    print(f"  {e['status']:<8} {e['id']:<30} {when}  {e['note']}")
old = summary["carried_over_from_earlier_runs_on_the_same_code"]
if old: print(f"  {len(old)} result(s) above were NOT measured in this run. They are from an earlier run on this exact code. FORCE=1 measures them again.")
PY
  # Only plain-text evidence goes in the zip. No databases, no binaries, and nothing measured on other code.
  ( cd "$ROOT/results" && rm -f "$MODULE-results.zip" && find "$MODULE" -type f -not -path '*/previous-code-*' \( -name '*.txt' -o -name '*.json' -o -name '*.log' -o -name '*.tsv' \) -print | zip -q "$MODULE-results.zip" -@ ) || true
  echo; echo "Packaged: results/$MODULE-results.zip   (send this file back, whatever the statuses say)"
  if grep -Eq '	(FAIL|ERROR)	' "$OUT/status.tsv"; then exit 1; fi
  exit "$code"
}

# Stop a lesson whose first step everything else depends on: mark the rest SKIPPED and exit (results are still packaged).
stop_after() {   # stop_after <failed id> <ids that depend on it...>
  local failed="$1" id; shift
  echo "Stopping: $failed did not pass, and every later experiment depends on it."
  for id in "$@"; do status_set "$id" SKIPPED "depends on $failed, which did not pass"; rm -f "$OUT/.done-$id"; done
  exit 1
}

# Replace every made-up credential in the text results: as written, and inside anything base64-encoded
# (a Kubernetes Secret stores "user:password@host" as one base64 string, so the encoded text is decoded and checked).
redact() {
  python3 - "$OUT" $DUMMY_SECRETS <<'PY' || true
import base64, os, re, sys
out, secrets = sys.argv[1], sys.argv[2:]
def hidden(match):
    token = match.group(0)
    try: plain = base64.b64decode(token + "=" * (-len(token) % 4)).decode("utf-8", "ignore")
    except Exception: return token
    return "[redacted-base64]" if any(s in plain for s in secrets) else token
for folder, _, files in os.walk(out):
    for name in files:
        if not name.endswith((".txt", ".json", ".log", ".tsv")): continue
        path = os.path.join(folder, name)
        text = open(path, errors="replace").read()
        clean = text
        for s in secrets: clean = clean.replace(s, "[redacted]")
        clean = re.sub(r"[A-Za-z0-9+/]{16,}={0,2}", hidden, clean)
        if clean != text: open(path, "w").write(clean)
PY
  return 0
}

need() { local tool; for tool in "$@"; do command -v "$tool" >/dev/null 2>&1 || abort "missing tool: $tool. Run: bash demo/preflight.sh"; done; }

# ---------------------------------------------------------------- Docker: local only, and only what we labelled
guard_docker() {
  case "${DOCKER_HOST:-}" in ""|unix://*) ;; *) abort "DOCKER_HOST is '${DOCKER_HOST}'. These lessons only run against Docker on this Mac.";; esac
  local endpoint; endpoint=$(docker context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null || true)
  case "$endpoint" in unix://*|npipe://*) ;; *) abort "Docker's current context points at '${endpoint:-unknown}', not a local socket. Refusing to continue.";; esac
  docker info >/dev/null 2>&1 || abort "Docker is not running. Start Docker Desktop, wait until it says it is running, and try again."
  echo "docker check passed: local daemon at $endpoint" >> "$OUT/environment.txt"
}
label_of() {   # prints the value of our label on a container, volume, network or image; fails if the thing does not exist
  case "$1" in
    container|image) docker "$1" inspect "$2" --format "{{ index .Config.Labels \"$LABEL_KEY\" }}" 2>/dev/null;;
    volume|network)  docker "$1" inspect "$2" --format "{{ index .Labels \"$LABEL_KEY\" }}" 2>/dev/null;;
  esac
}
# claim <kind> <name>: fine if the name is free or ours. If something else already has that name, stop: it is not ours to touch.
claim() {
  local value
  value=$(label_of "$1" "$2") || return 0
  [ "$value" = "$LABEL_VALUE" ] && return 0
  echo "REFUSED: a Docker $1 named '$2' already exists and was not created by this project. Rename or remove it yourself, then run again."; return 1
}
# Remove one of OUR containers before reusing its name. Never removes a container without our label.
fresh() { local c; for c in "$@"; do claim container "$c" || return 1; docker rm -f "$c" >/dev/null 2>&1 || true; done; }
drop()  { claim "$1" "$2" || return 1; docker "$1" rm "$2" >/dev/null 2>&1 || true; }       # drop volume|network <name>
build() {   # build <tag> [docker build args...]   always labels the image as ours
  local tag="$1"; shift
  claim image "$tag" || return 1
  docker build --label "$LABEL" -t "$tag" "$@"
}
# An image that already exists is only used if it carries our label. One that does not is refused, never used and never replaced.
build_images() {
  local tag
  for tag in "$IMAGE:$V1" "$IMAGE:$V2" "$IMAGE:$VBAD"; do claim image "$tag" || return 1; done
  docker image inspect "$IMAGE:$V1" >/dev/null 2>&1 || build "$IMAGE:$V1" -q --build-arg APP_VERSION=$V1 app || return 1
  docker image inspect "$IMAGE:$V2" >/dev/null 2>&1 || build "$IMAGE:$V2" -q --build-arg APP_VERSION=$V2 app || return 1
  docker image inspect "$IMAGE:$VBAD" >/dev/null 2>&1 || build "$IMAGE:$VBAD" -q --build-arg APP_VERSION=$VBAD --build-arg BROKEN=1 app || return 1
}
# tag_owned <source> <new tag>: attach another tag to one of our images, unless that tag already names something that is not ours.
tag_owned() { claim image "$1" && claim image "$2" && docker tag "$1" "$2"; }
# Before any "docker compose up" or "down -v": every container, volume and network already in that compose project must be ours.
# ("down -v" deletes the project's named volumes, so a volume we did not create must stop us.)
compose_owned() {   # compose_owned <compose project name>
  local kind name bad=0
  for kind in container volume network; do
    for name in $( { if [ "$kind" = container ]; then docker ps -a --filter "label=com.docker.compose.project=$1" --format '{{.Names}}'; else docker "$kind" ls --filter "label=com.docker.compose.project=$1" --format '{{.Name}}'; fi; docker "$kind" ls --filter "name=^$1_" --format '{{.Name}}' 2>/dev/null; } | sort -u ); do
      [ "$(label_of "$kind" "$name")" = "$LABEL_VALUE" ] || { echo "REFUSED: $kind '$name' belongs to a compose project named '$1' but was not created by this project. Nothing was started or removed."; bad=1; }
    done
  done
  return "$bad"
}

# ---------------------------------------------------------------- kind clusters: ours only if we recorded creating them
cluster_id() { docker inspect -f '{{.Id}}' "$1-control-plane" 2>/dev/null; }
cluster_exists() { kind get clusters 2>/dev/null | grep -qx "$1"; }
cluster_owned() { local id; id=$(cluster_id "$1") || return 1; [ -n "$id" ] && grep -qx "$1 $id" "$STATE/clusters" 2>/dev/null; }
create_cluster() {   # create_cluster <name> <config file>
  if cluster_exists "$1"; then
    cluster_owned "$1" && { echo "cluster $1 already exists and was created by this project: reusing it"; return 0; }
    echo "REFUSED: a kind cluster named '$1' already exists and was not created by this project. Delete it yourself (kind delete cluster --name $1) or rename it, then run again."; return 1
  fi
  if [ -n "${KIND_NODE_IMAGE:-}" ]; then run kind create cluster --name "$1" --config "$2" --kubeconfig "$KUBECONFIG" --image "$KIND_NODE_IMAGE" --wait 180s
  else run kind create cluster --name "$1" --config "$2" --kubeconfig "$KUBECONFIG" --wait 180s; fi
  grep -v "^$1 " "$STATE/clusters" 2>/dev/null > "$STATE/clusters.tmp" || true; mv "$STATE/clusters.tmp" "$STATE/clusters"
  echo "$1 $(cluster_id "$1")" >> "$STATE/clusters"
  echo "node image: $(docker inspect -f '{{.Config.Image}}' "$1-control-plane")"
}
delete_cluster() {   # only ever deletes a cluster this project recorded creating
  cluster_exists "$1" || { echo "no cluster named $1"; return 0; }
  cluster_owned "$1" || { echo "REFUSED: cluster '$1' exists but was not created by this project. Left alone."; return 1; }
  run kind delete cluster --name "$1" --kubeconfig "$KUBECONFIG"
  grep -v "^$1 " "$STATE/clusters" > "$STATE/clusters.tmp" 2>/dev/null || true; mv "$STATE/clusters.tmp" "$STATE/clusters"
}
# Before ANY kubectl or helm call, reads included: the cluster must be ours, and its address must be on this Mac.
guard_context() {   # guard_context <context> <cluster>
  cluster_exists "$2" || { echo "The kind cluster '$2' does not exist."; return 1; }
  cluster_owned "$2" || { echo "REFUSED: cluster '$2' was not created by this project."; return 1; }
  local server; server=$(command kubectl --kubeconfig "$KUBECONFIG" config view -o jsonpath="{.clusters[?(@.name=='$1')].cluster.server}" 2>/dev/null)
  case "$server" in https://127.0.0.1:*|https://localhost:*) ;; *) echo "REFUSED: context '$1' in the project kubeconfig points at '${server:-nothing}', not this Mac."; return 1;; esac
  echo "cluster check passed: $1 -> $server, created by this project, kubeconfig $KUBECONFIG"
}
