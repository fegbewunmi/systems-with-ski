#!/usr/bin/env bash
# Create a cluster, build the product, and install it the way a customer would: one helm command.
source "$(dirname "$0")/lib.sh"
main() {
  say "1. The Kubernetes cluster (this stands in for the customer's cluster; run-enterprise.sh created it just now)"
  guard
  run kubectl get nodes

  say "2. The vendor builds three versions of the product image"
  run docker build -q --label sws.project=systems-with-ski -t deskhand:1.0.0 --build-arg APP_VERSION=1.0.0 .
  run docker build -q --label sws.project=systems-with-ski -t deskhand:1.1.0 --build-arg APP_VERSION=1.1.0 .
  run docker build -q --label sws.project=systems-with-ski -t deskhand:1.2.0 --build-arg APP_VERSION=1.2.0 --build-arg BROKEN=1 .
  run docker images deskhand

  say "3. Put the images where the cluster can pull them (a real vendor pushes to a registry)"
  run kind load docker-image deskhand:1.0.0 deskhand:1.1.0 deskhand:1.2.0 --name deskhand

  say "4. The customer's own systems are already there before we arrive"
  run kubectl apply -f customer/customer-systems.yaml
  run kubectl -n customer-systems rollout status deploy/customer-sim --timeout=300s
  run kubectl -n outside-world rollout status deploy/hosted-model --timeout=300s

  say "5. Install the product with Helm"
  SECONDS=0
  run helm install deskhand "$CHART" -n "$NS" --create-namespace --wait --timeout 10m
  echo "helm install took ${SECONDS}s"

  say "6. What is running now"
  pods
  run kubectl -n "$NS" get deployments,services,pvc,configmap,secret,serviceaccount
  run helm list -n "$NS"

  say "7. Is the API answering from outside the cluster?"
  wait_api
  run python3 demo/client.py version
}
main 2>&1 | tee results/01-install.txt
