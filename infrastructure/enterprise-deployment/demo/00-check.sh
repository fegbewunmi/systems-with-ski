#!/usr/bin/env bash
# Are the tools this lesson needs installed, and is Docker running?
SWS_KUBECONFIG="${SWS_KUBECONFIG:-/dev/null}"; SWS_STATE="${SWS_STATE:-/dev/null}"
source "$(dirname "$0")/lib.sh"
main() {
  say "Tools"
  for tool in docker kind kubectl helm python3; do
    if command -v "$tool" >/dev/null 2>&1; then echo "found    $tool"; else echo "MISSING  $tool"; fi
  done
  say "Versions"
  docker --version || true
  kind version || true
  kubectl version --client 2>/dev/null || true
  helm version --short || true
  python3 --version || true
  say "Is Docker running?"
  if docker info >/dev/null 2>&1; then echo "yes"; else echo "NO: start Docker Desktop, wait for it to finish starting, and run this again"; fi
  say "Is anything already using the ports this lesson needs?"
  for port in 18080 18233; do
    if lsof -i ":$port" >/dev/null 2>&1; then echo "port $port is IN USE"; else echo "port $port is free"; fi
  done
}
main 2>&1 | tee results/00-check.txt
