# Infrastructure lessons: Docker, Kubernetes, Temporal, and a deployment

The runnable side of four [Systems with Ski](https://www.youtube.com/@SystemsWithSki) videos. The videos explain the ideas and stand on their own. This is for when you want to see the same things happen on your own machine.

Lesson notes, with questions and exercises: [Docker](docker/README.md), [Kubernetes](kubernetes/README.md). Measured results from one laptop: [RESULTS.md](RESULTS.md).

Four lessons, four run scripts. Each lesson is independent of the other three: it creates what it needs, keeps its own results, and can be run again by itself.

| Lesson | Run | Needs | About |
|---|---|---|---|
| Docker | `bash demo/run-docker.sh` | Docker Desktop | 6 min |
| Temporal | `bash demo/run-temporal.sh` | `temporal` CLI, Python 3.10+ (no Docker) | 8 min |
| Kubernetes | `bash demo/run-kubernetes.sh` | Docker Desktop, kind 0.24+, kubectl | 14 min |
| Enterprise deployment | `bash demo/run-enterprise.sh` | Docker Desktop, kind 0.24+, kubectl, helm | 20 min |

Everything in here is synthetic. No real credentials, customer data or model keys are needed or read.

## Before you run anything

1. Install the tools: `brew install kind kubectl helm temporal`
2. Start Docker Desktop and wait until it says it is running. Give it at least 4 GB of memory (Settings > Resources).
3. Run the check. It changes nothing: `bash demo/preflight.sh`

Read the check's output. It should end with READY, and it exits with an error code if it does not. `run-all.sh` will not start anything unless the check passes.

## What these scripts will and will not touch

The rule throughout: **ownership is proven, never assumed from a name.**

- **Docker, this Mac only.** Every script first checks that Docker is the local daemon. If `DOCKER_HOST` or the current Docker context points at another machine, it stops before creating or removing anything.
- **Compose.** Before any `docker compose up` or `down -v`, every container, volume and network in the compose project is checked for the label, because `down -v` deletes the project's named volumes.
- **Docker resources carry a label.** Every container, volume, network and image these lessons create is labelled `sws.project=systems-with-ski`. Before reusing a name, a script checks the label. If something with that name exists without the label, the experiment stops and leaves it alone.
- **kind clusters are recorded.** When a script creates a cluster (`sws-k8s`, `deskhand`) it writes the cluster's name and container id to `state/clusters`. A cluster is only reused, changed or deleted if it matches that record. A cluster with the same name that this project did not create is refused, including by the enterprise lesson, which used to delete any cluster called `deskhand`.
- **Its own kubeconfig.** All Kubernetes work uses `state/kubeconfig`, a file inside this project that holds only these two clusters. Your `~/.kube/config`, your contexts and your current context are never read, listed or changed. Every `kubectl` and `helm` call also names the context, and before any call (including read-only diagnostics) the script checks that the cluster is recorded as ours and that its address is on this Mac.
- **Ports are published on 127.0.0.1 only**, so nothing is reachable from your network: 5001 (registry), 7233 and 8233 (Temporal), 18080 to 18083 and 18233.
- **Temporal.** The Temporal lesson starts its own development server on 127.0.0.1, checks that the process it started is the one holding port 7233, and stops it before packaging results. It refuses to use a server that is already running.
- **Deliberate damage.** Some experiments kill workers, stop a cluster node, and ship a broken release on purpose. All of it happens inside the two recorded clusters and the local Temporal server. The node-failure experiment checks that the container it stops is a node of this project's cluster, and starts it again even if the experiment fails part-way.

## Running

Run one lesson at a time the first time. The four lessons can be run in any order.

```
bash demo/run-docker.sh
bash demo/run-temporal.sh
bash demo/run-kubernetes.sh
bash demo/run-enterprise.sh
```

Each prints what it is doing. Inside the Docker, Temporal and Kubernetes lessons, the experiments are independent: if one fails, the script says so and carries on with the next.

**The enterprise lesson is different: its ten steps depend on each other.** Step 6 upgrades what step 1 installed; step 8 rolls back what step 7 broke. If a step does not pass, the later steps are not attempted and are recorded as SKIPPED. If a step has to run again, every later step runs again too. `ONLY=` is refused for this lesson.

Switches:

```
ONLY=k07 bash demo/run-kubernetes.sh     # one experiment (matches the start of its name); not for the enterprise lesson
FORCE=1 bash demo/run-temporal.sh        # repeat experiments that already passed
KEEP=1 bash demo/run-temporal.sh         # leave Temporal running, to look at http://127.0.0.1:8233
KIND_NODE_IMAGE=kindest/node:v1.33.1 bash demo/run-kubernetes.sh    # choose the Kubernetes version
```

Run a script again with no switches and it skips experiments that already passed **on this exact code**. The results table and `summary.json` mark each of those as from an EARLIER RUN, so a carried-over pass cannot be read as a fresh one. Change any file and the old results are moved aside (`results/<lesson>/previous-code-.../`), left out of the summary and the zip, and everything runs again.

In the Docker lesson, if the lesson's images cannot be built or a same-named image is not this project's, the lesson stops and the rest are SKIPPED. In the Kubernetes lesson, if the setup step k00 does not pass, the lesson stops and k01 to k10 are SKIPPED.

## How results are judged

Every experiment ends in one of four states, shown in a table at the end of the run and written to `results/<lesson>/summary.json`:

| Status | Meaning |
|---|---|
| PASS | it ran, and every assertion held |
| FAIL | it ran, and an assertion did not hold (each one is printed as `ASSERT FAILED: ...`) |
| ERROR | it could not run: a command failed, a tool was missing, a name was taken |
| SKIPPED | it was not attempted |

The assertions are the claims the videos will make. For example, the Temporal "done but not recorded" experiment asserts two deposits without an idempotency key and one with; the Kubernetes rolling update asserts that both versions answered during the rollout. Where a number is a measurement rather than a claim (failed requests during a rollout or a node failure, image sizes, timings), it is reported as measured and not asserted.

A script exits with an error code if anything is FAIL or ERROR.

## Where the results go

Each lesson writes its output under `results/<lesson>/` and a `results/<lesson>-results.zip`, even if it stops in its first few seconds.

- Only text evidence goes in the zip (`.txt`, `.json`, `.log`, `.tsv`). No database files.
- Before zipping, the results are scanned for this project's made-up credentials, in plain form and inside base64, and those are redacted.
- No environment variables are dumped and no kubectl contexts are listed.

## Cleaning up

```
bash demo/cleanup.sh
```

Removes the clusters this project recorded creating, every Docker container, volume, network and image carrying its label, the Temporal lesson's Python environment, and the "already passed" markers. Anything that only shares a name is reported and left. It keeps `results/`, and it does not remove base images pulled from Docker Hub, since other projects may use them. It never runs a prune command.

## The four lessons' experiments

- **Docker (d01 to d12):** build and layers; run, ports, isolation; data lost on remove, kept by a volume (and kept across stop/start); bind mount; user-defined network and name lookup; Compose with PostgreSQL; build cache; tags, a local registry and digests; shared kernel; secrets at build time (BuildKit secret mount) and at run time; multi-stage build with measured sizes; restart policy.
- **Temporal (t0 to t9):** plain script crash; one booking; worker killed while waiting; changed workflow code; retries; kill mid-activity with and without heartbeats; done but not recorded, with and without an idempotency key; durable timer; signal and query; compensation. The payment system is simulated (a SQLite file).
- **Kubernetes (k00 to k10):** cluster and objects; delete a pod; Service; readiness; liveness; scale; rolling update under load; bad version and rollback; ConfigMap and Secret; node failure.
- **Enterprise (e00 to e09):** install with Helm; one request end to end; kill the worker; crash after a side effect; scale workers; rolling upgrade; bad release; rollback; network policy.

### The node-failure experiment (k10)

A load generator pod is started first, pinned to the control-plane node (so it is never on the node being stopped) and calling the Service's cluster IP directly (so it does not depend on DNS pods that might be on the failed node). It keeps running until the script tells it to stop, which is 20 seconds after recovery has actually been seen (900 seconds at most), so the time after recovery is measured and never assumed. Every timestamp (the stop, the recovery, each failed request) comes from the load generator's own clock. The result is a timeline in 5-second buckets, and failures counted in three windows: before the stop (asserted zero), between the stop and recovery (reported), and after recovery (asserted zero, with at least 15 seconds of coverage asserted). There are three separately timed stages (node NotReady, pods marked for removal, three ready pods elsewhere). Each stage is asserted to have been seen; a stage that times out is a FAIL, not a quiet success. Failed requests during the gap are reported, not hidden: no claim of uninterrupted traffic is made.

Two things are disclosed in the output: the pods tolerate an unreachable node for 30 seconds (the Kubernetes default is 300), and the "nodes" are containers on one Mac.

## Tests of the safeguards

```
bash demo/tests/run-tests.sh
```

149 checks that use pretend versions of docker, kind, kubectl, helm, lsof and temporal, so they touch nothing real. They cover: a remote Docker host or context is refused; same-named resources that are not ours are refused and not removed; cleanup removes only labelled or recorded things; the four statuses; packaging after an early failure (missing tool, server that will not start, failed assertion); redaction including base64; the check's exit code; the enterprise steps' dependence on each other; Compose volumes and networks; existing images and registry tags; a failed Kubernetes setup step; the node-failure timestamps; a failed secret-mount build; and earlier results not passing as fresh ones.

## What has been tested

- The safeguards and the results framework: 149 checks against pretend tools (above).
- Every experiment has run on a real machine: an Apple Silicon Mac with Docker Desktop, kind 0.33 (Kubernetes 1.37), Helm 4 and the Temporal CLI. Docker 12 of 12, Temporal 10 of 10, Kubernetes k00 to k09, and the deployment lesson 10 of 10 passed their assertions. The node-failure experiment (k10) ran six times; see [RESULTS.md](RESULTS.md) for what it showed, including something I could not explain.
- It has not been run on Linux or on an Intel Mac.

## Versions: what is pinned and what is not

Pinned:

- Python packages, by exact version: `temporalio==1.38.0`, `psycopg[binary]==3.3.9`, and the enterprise project's `requirements.txt`.
- Images, by tag: `python:3.12-slim`, `python:3.12`, `postgres:16-alpine`, `registry:2`, `temporalio/temporal:1.10.2` (this was `latest` before).

Not pinned:

- Image tags can be re-pointed by their publishers, and these are not pinned by digest, because a digest for one chip type would break the other. Instead every run records the digest it actually used in `environment.txt`. (On 8 December 2026, `temporalio/temporal:1.10.2` was `sha256:ab03d4a3...`.)
- The Kubernetes version is whatever your kind release defaults to, unless you set `KIND_NODE_IMAGE`. The node image used is recorded.
- docker, kind, kubectl, helm and the temporal CLI come from Homebrew at whatever version it installs. kind must be 0.24 or newer (checked). Every run records the versions it used.

Apple Silicon and Intel Macs are both fine. Images are built on your Mac for your Mac.
