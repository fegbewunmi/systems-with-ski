#!/usr/bin/env bash
# Check the Mac before running anything. Changes nothing. Safe to run as often as you like.
# Exits 0 when everything needed is there, and 1 when something is missing.
source "$(dirname "$0")/common.sh"
plan tools versions docker ports names
begin_module preflight
exec > >(tee "$OUT/preflight.txt") 2>&1
bad=0
problem() { echo "PROBLEM  $*"; bad=1; }

say "This Mac"
uname -sm; sw_vers 2>/dev/null || true
note "Apple Silicon (arm64) and Intel (x86_64) are both supported. Images are built on this Mac for this Mac."

say "Tools"
missing=""
for tool in docker kind kubectl helm python3 zip curl lsof; do
  if command -v "$tool" >/dev/null 2>&1; then echo "found    $tool"; else problem "missing tool: $tool"; missing="$missing $tool"; fi
done
if command -v temporal >/dev/null 2>&1; then echo "found    temporal"; else problem "missing tool: temporal (the Temporal lesson needs it)"; missing="$missing temporal"; fi
[ -z "$missing" ] && status_set tools PASS || { status_set tools ERROR "missing:$missing"; note "Install with:  brew install kind kubectl helm temporal"; }

say "Versions (recorded so the lesson can say exactly what it ran on)"
{ docker --version; kind version; kubectl version --client 2>&1 | head -2; helm version --short; temporal --version; python3 --version; } 2>&1 | tee -a "$OUT/environment.txt" || true
vproblem=""
if command -v kind >/dev/null 2>&1; then
  kv=$(kind version | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)
  if version_ge "${kv:-0}" "$MIN_KIND"; then echo "kind $kv is new enough (needs $MIN_KIND or newer, the first release that enforces NetworkPolicy)"; else problem "kind $kv is older than $MIN_KIND. Run: brew upgrade kind"; vproblem="kind too old"; fi
fi
if python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then echo "python3 is 3.10 or newer"; else problem "python3 is older than 3.10 (the Temporal lesson needs 3.10+). Run: brew install python@3.12"; vproblem="$vproblem python too old"; fi
[ -z "$vproblem" ] && status_set versions PASS || status_set versions ERROR "$vproblem"

say "Is Docker running, on this Mac, and how much can it use?"
dproblem=""
case "${DOCKER_HOST:-}" in ""|unix://*) ;; *) problem "DOCKER_HOST points at '${DOCKER_HOST}'. These lessons only run against Docker on this Mac."; dproblem="remote DOCKER_HOST";; esac
if command -v docker >/dev/null 2>&1; then
  endpoint=$(docker context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null || true)
  case "$endpoint" in unix://*) echo "Docker's context is a local socket: $endpoint";; *) problem "Docker's current context points at '${endpoint:-unknown}', not a local socket."; dproblem="remote docker context";; esac
  if [ -z "$dproblem" ] && docker info >/dev/null 2>&1; then
    docker info --format 'Docker {{.ServerVersion}} · {{.NCPU}} CPUs · {{.MemTotal}} bytes of memory · {{.Architecture}}'
    mem=$(docker info --format '{{.MemTotal}}'); if [ "$mem" -lt 3800000000 ]; then problem "Docker has under 4 GB of memory. In Docker Desktop: Settings > Resources."; dproblem="under 4 GB"; fi
  elif [ -z "$dproblem" ]; then problem "Docker is not running. Start Docker Desktop and wait until it says it is running."; dproblem="not running"; fi
else dproblem="docker missing"; fi
[ -z "$dproblem" ] && status_set docker PASS || status_set docker ERROR "$dproblem"

say "Ports these lessons use (all on 127.0.0.1 only)"
taken=""
for port in 5001 7233 8233 18080 18081 18082 18083 18233; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    # a port held by this project's own cluster or container is fine
    if docker ps --filter "label=$LABEL" --format '{{.Ports}}' 2>/dev/null | grep -q ":$port->" || { cluster_owned "$ENT_CLUSTER" 2>/dev/null && docker port "$ENT_CLUSTER-control-plane" 2>/dev/null | grep -q ":$port\$"; }; then echo "port $port is in use by this project (fine)"
    else problem "port $port is in use by something else"; taken="$taken $port"; fi
  else echo "port $port is free"; fi
done
[ -z "$taken" ] && status_set ports PASS || status_set ports ERROR "in use:$taken"

say "Names these lessons use"
clash=""
if command -v kind >/dev/null 2>&1 && [ -z "$dproblem" ]; then
  for c in "$K8S_CLUSTER" "$ENT_CLUSTER"; do
    if cluster_exists "$c"; then
      if cluster_owned "$c"; then echo "kind cluster '$c' exists and was created by this project (it will be reused)"; else problem "a kind cluster named '$c' already exists and was NOT created by this project. The lessons will refuse to touch it. Rename or delete it yourself first."; clash="$clash cluster:$c"; fi
    else echo "kind cluster name '$c' is free"; fi
  done
  for c in sws-web sws-web-b sws-registry sws-multi; do
    if v=$(label_of container "$c"); then [ "$v" = "$LABEL_VALUE" ] && echo "container '$c' is this project's" || { problem "a container named '$c' exists and is not this project's"; clash="$clash container:$c"; }; fi
  done
  for i in "$IMAGE:$V1" deskhand:1.0.0; do
    if v=$(label_of image "$i"); then [ "$v" = "$LABEL_VALUE" ] && echo "image '$i' is this project's" || { problem "an image named '$i' exists and is not this project's"; clash="$clash image:$i"; }; fi
  done
  [ -z "$clash" ] && echo "nothing on this Mac clashes with the names these lessons use"
fi
[ -z "$clash" ] && status_set names PASS || status_set names ERROR "clashes:$clash"

say "Kubernetes"
note "These lessons use their own kubeconfig file: $KUBECONFIG"
note "Your ~/.kube/config, your contexts and your current context are not read, listed or changed."

say "Credentials"
note "No real credentials are needed or read. Every password and key in this project is made up."
note "Results are scanned for those made-up values (plain and base64) and redacted before they are zipped. Environment variables are never printed."

say "Disk"
df -h "$ROOT" | tail -1
note "The lessons download about 2.5 GB of images the first time."

say "Result"
if [ "$bad" -eq 0 ]; then echo "READY. Run one lesson at a time: bash demo/run-docker.sh, run-temporal.sh, run-kubernetes.sh, run-enterprise.sh"
else echo "NOT READY. Fix every line marked PROBLEM above and run this again."; fi
