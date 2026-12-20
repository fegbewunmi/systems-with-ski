# Kubernetes explained: clusters, Pods, Deployments and Services

Video: Kubernetes Explained: Clusters, Pods, Deployments and Services, on [Systems with Ski](https://www.youtube.com/@SystemsWithSki).

The video uses a food festival. This folder is the real thing behind it: the same small web app as the [Docker lesson](../docker/README.md), deployed to a local four-node cluster. You do not need to run any of it to follow the video.

## The idea in one paragraph

You do not tell Kubernetes what to do. You tell it what you want ("three copies of this, always") and it runs a loop: look at what exists, compare it with what you asked for, fix the difference, look again. What you asked for is the desired state. The loop is reconciliation. Almost everything else is a detail of that loop.

## The mapping the video uses

| In the story | In Kubernetes |
|---|---|
| The festival ground | Cluster |
| A pitch | Node |
| A truck | Pod |
| The sealed kitchen box inside it | Container |
| "Three trucks, always", on the board | Deployment (desired state) |
| Keeping the count right | ReplicaSet |
| The dispatcher's loop | Reconciliation, run by controllers |
| The cabin on the hill | Control plane: API server, scheduler, controllers, etcd |
| The site hand on each pitch | kubelet |
| The one sign that says "burgers" | Service |
| The dispatcher's three questions | Startup, readiness and liveness probes |
| The front gate | Ingress or Gateway |

## Run it

From the folder above this one (needs Docker Desktop, kind 0.24 or newer, and kubectl):

```
bash demo/preflight.sh
bash demo/run-kubernetes.sh
```

About 14 minutes. It creates its own cluster with its own kubeconfig file, so your `~/.kube/config` and current context are never touched. It runs eleven experiments (k00 to k10) and checks its own claims. `bash demo/cleanup.sh` removes everything it made.

The files: `kind-config.yaml` (one control-plane node, three workers), `config.yaml` (namespace, ConfigMap, Secret), `deployment.yaml`, `service.yaml`.

## What to look for

- **k02:** delete a pod. A new one appears with a new name. Nothing was "restarted".
- **k04 and k05:** readiness failing takes a pod off the Service's list without restarting it. Liveness failing restarts the container inside the same pod.
- **k07:** a rolling update with requests flowing. Both versions answer for a while.
- **k08:** a release that crashes on start. The old pods keep serving, and Kubernetes does not roll back by itself.
- **k10:** stop a whole node. Watch three separate things: when the node is marked NotReady, when its pods are marked for removal, and when replacements are ready. Then look at when requests start succeeding again.

Numbers from one laptop, including six runs of k10, are in [../RESULTS.md](../RESULTS.md).

## Things the video left out, or simplified

- **Sending 30 requests to the Service** split 10, 11 and 9 across three pods. The split need not be even, and a client that keeps one connection open stays on one pod.
- **maxSurge and maxUnavailable** both default to 25%, rounded up for surge and down for unavailable. With three replicas that comes to 1 and 0, which is also what the lesson sets explicitly.
- **Node failure timing.** On the laptop: about 40 to 46 seconds to mark the node NotReady, and about 80 seconds until replacements were ready, with the wait (`tolerationSeconds`) cut from the default 300 to 30. Traffic recovered at about the moment the node was marked NotReady, half a minute before the replacements existed.
- **How traffic recovers.** Kubernetes tracks which pods a Service may send traffic to in EndpointSlices. Once the failed pods are removed from that list, traffic can recover even before replacement pods are ready. That change has to reach every node, so it is not instant, and these runs did not record the EndpointSlices directly: the link is inferred from timing.
- **Something I could not explain.** In four of six runs, one or two more requests timed out in the half minute after traffic had recovered. It is in the results file.
- **The nodes here are containers on one machine.** This shows how Kubernetes reacts. It does not show how real hardware fails.

## Things that are easy to get wrong

- A Deployment does not manage pods directly. It manages ReplicaSets, and a rolling update is a move from one ReplicaSet to another.
- A failed liveness probe restarts the container, not the pod. Same pod, same name, higher restart count.
- Readiness and liveness are different questions. Readiness: "should traffic come to me?" Liveness: "am I broken beyond recovery?" Pointing liveness at a dependency (a database, say) makes pods restart when the database is slow.
- Reaching the CPU limit slows a container down. Going over the memory limit gets it killed.
- A stuck rollout is not rolled back for you.
- A rollback changes which version runs. It does not undo what the bad version did to your data.
- A Secret is base64-encoded, which is not encryption. Encryption at rest and access control are things you configure.
- A namespace is not a security boundary. RBAC and network policies are what restrict access.
- Pods are spread across nodes when possible, not guaranteed one per node, unless you require it.
- An Ingress or Gateway does nothing until a controller for it is installed.

## Check yourself

1. What is desired state, and what does reconciliation do with it?
2. What is the difference between a node and a pod?
3. What does a ReplicaSet do, and why does a Deployment need one?
4. You delete a pod. What notices, and what does it do?
5. Why does a Service exist, if every pod already has an address?
6. A pod fails its readiness probe. What happens to it? What if it fails liveness?
7. During a rolling update with maxSurge 1 and maxUnavailable 0, what is the order of events for each pod?
8. A node stops responding. Name the stages between that moment and replacement pods serving traffic.
9. Why is "it is in a Secret" not the same as "it is encrypted"?

## Interview questions

- Walk through what happens, component by component, when you run `kubectl apply` on a new Deployment.
- A rollout is stuck at one new pod that never becomes ready. How do you find out why, and what are your options?
- Users saw errors for 45 seconds when a node died, even though you run three replicas. Why, and what would you change?
- How would you make sure three replicas never land on the same node? What is the cost of requiring that?
- When would you choose not to use Kubernetes?
- What is the difference between a request and a limit, and what goes wrong if you set neither?

## Exercises

1. Change `replicas` to 5 and apply. Then delete two pods at once and watch the ReplicaSet.
2. Set `maxUnavailable: 1` and `maxSurge: 0`, roll out a new version, and compare what you see.
3. Remove the readiness probe and run the rolling update under load again. Count the failed requests.
4. Add a `topologySpreadConstraints` rule that requires one pod per node, then stop a node. What happens to the replacement?
5. Mount the ConfigMap as a file, change it, and time how long the file takes to update inside a running pod.
6. Set the memory limit below what the app needs and find out what `kubectl describe pod` reports.
