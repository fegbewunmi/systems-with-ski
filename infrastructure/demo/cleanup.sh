#!/usr/bin/env bash
# Remove what these lessons created, and nothing else. Your results folder is kept.
# "Created by these lessons" is proven, not guessed from a name:
#   - Docker containers, volumes, networks and images must carry the label sws.project=systems-with-ski
#   - kind clusters must be in this project's own record (state/clusters), matched by container id
# Anything that merely has one of our names is reported and left alone.
source "$(dirname "$0")/common.sh"
OUT="$ROOT/results/cleanup"; mkdir -p "$OUT"
command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1 || { echo "Docker is not running, so there is nothing to check. Start it and run this again."; exit 1; }
case "${DOCKER_HOST:-}" in ""|unix://*) ;; *) echo "REFUSED: DOCKER_HOST is '${DOCKER_HOST}', not this Mac."; exit 1;; esac
endpoint=$(docker context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null || true)
case "$endpoint" in unix://*) ;; *) echo "REFUSED: Docker's current context points at '${endpoint:-unknown}', not this Mac."; exit 1;; esac

say "Kubernetes clusters recorded as made by this project"
for cluster in "$K8S_CLUSTER" "$ENT_CLUSTER"; do delete_cluster "$cluster" || true; done

say "Containers with this project's label"
for c in $(docker ps -aq --filter "label=$LABEL"); do run docker rm -f "$c"; done
say "Volumes with this project's label"
for v in $(docker volume ls -q --filter "label=$LABEL"); do run docker volume rm "$v"; done
say "Networks with this project's label"
for n in $(docker network ls -q --filter "label=$LABEL"); do run docker network rm "$n"; done
say "Images with this project's label"
for i in $(docker image ls -q --filter "label=$LABEL" | sort -u); do run docker rmi -f "$i"; done

say "Left alone"
for c in $(docker ps -a --format '{{.Names}}' | grep -E '^(sws-|deskhand)' || true); do echo "container '$c' has a similar name but not this project's label: not touched"; done
note "Images pulled from Docker Hub (python, postgres, registry, temporalio/temporal, kindest/node) are not removed: other projects may use them."

say "The Temporal lesson's private Python environment, and the record of finished experiments"
if [ -d temporal/.venv ]; then python3 -c "import shutil; shutil.rmtree('temporal/.venv')" && echo "removed temporal/.venv"; fi
find results -name '.done-*' -type f -exec rm -f {} + 2>/dev/null; echo "cleared the 'already passed' markers, so the next run starts from the beginning"
rm -f "$STATE/kubeconfig" "$STATE/kubeconfig.lock"
if lsof -nP -iTCP:7233 -sTCP:LISTEN >/dev/null 2>&1; then note "Something is listening on port 7233. If it is the Temporal server from a KEEP=1 run, stop it with the kill command that run printed. This script does not stop processes it cannot prove it started."; fi
echo; echo "Done. results/ (your evidence) was kept. Your own kubeconfig was never touched."
