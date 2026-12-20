# Deploying an enterprise AI agent: Kubernetes, Temporal and customer infrastructure

A small but complete agent product, packaged the way a vendor ships software to an enterprise customer,
and installed into a Kubernetes cluster that stands in for the customer's own environment.

**Status: written and unit-tested, not yet run on a cluster.** The Python code, the workflow replay, the
database code and the chart's YAML have been checked (21 tests, see "What has been checked"). The cluster
demos below have not been run yet. The first real run is the one in this runbook.

Everything here is made up: the product ("Deskhand"), the customer ("Harbor Mutual"), the employees, the
tickets and the tokens.

## What gets installed

```
                 vendor: container image + Helm chart
                                |
                        helm install / upgrade
                                v
+-- customer environment (a kind cluster on your Mac) -----------------------------+
|                                                                                  |
|  namespace: deskhand  (the product)                                              |
|                                                                                  |
|    you --> API (2 pods) ----start workflow----> Temporal (dev server, 1 pod)     |
|              |                                        ^                          |
|              v                                        | poll for tasks           |
|          PostgreSQL <------save result------- Workers (1 to 3 pods)              |
|          (product data)                          |          |                    |
|                                                  v          |                    |
|                                    Model endpoint (inside)  |                    |
|                                                             v                    |
|  namespace: customer-systems  (theirs, already there)   HR API + ticket API      |
|                                                                                  |
+----------------------------------------------------------------------------------+
   namespace: outside-world  (stands in for a model hosted outside their environment)
```

| Piece | What it is here | What it would be in production |
|---|---|---|
| API | FastAPI, 2 pods | The same, behind the customer's ingress and login |
| Workers | Temporal Python SDK | The same, more of them |
| Temporal | `temporal server start-dev`, SQLite on a volume | A Temporal cluster with its own database, or Temporal Cloud |
| PostgreSQL | One pod with a volume | A database the customer runs and backs up |
| Model endpoint | A scripted stand-in, not a model | A hosted model, a customer-managed endpoint, or a model in the cluster |
| Customer systems | A simulated HR and ticket API | Their real internal APIs |

## Before you start

You need Docker Desktop running, plus three command-line tools:

```
brew install kind kubectl helm
```

Give Docker Desktop at least 4 GB of memory (Settings, Resources). The lesson uses ports 18080 and 18233
on your Mac, published on 127.0.0.1 only. To remove everything afterwards: `bash demo/cleanup.sh` from the top folder.

## Run it

From the project's top folder (one level up), not from this one:

```
bash demo/preflight.sh
bash demo/run-enterprise.sh
```

That creates the cluster, checks it is this project's own, and runs every step in order. It takes about
15 to 25 minutes, most of it waiting. Each step prints what it is doing. At the end it writes
`results/enterprise-results.zip` in the top folder. **Send that file back.**

The steps depend on each other, so they are not meant to be run one at a time: if a step does not pass,
the later ones are skipped, and the zip is still written. The step scripts refuse to run on their own,
because the top-level script is what sets up the cluster safely (its own kubeconfig file, and a record
that proves the cluster is this project's).

The steps:

| Script | What it does | What to look for |
|---|---|---|
| `demo/00-check.sh` | Checks the tools and ports | Nothing MISSING, Docker running |
| `demo/01-install.sh` | Builds three image versions, installs with Helm | All pods READY, API answers with version 1.0.0 |
| `demo/02-request.sh` | Sends one request and follows it | A ticket id, 1 lookup and 1 ticket on the customer side, the event history |
| `demo/03-kill-worker.sh` | Kills the worker in the middle of a run | The run finishes on a new pod; still 1 lookup and 1 ticket |
| `demo/04-crash-after-side-effect.sh` | Worker dies after creating a ticket, before reporting | Without a key: 2 tickets. With a key: 2 posts, 1 ticket |
| `demo/05-scale.sh` | 12 slow jobs on 1 worker, then on 3 | The elapsed time drops; jobs spread across pods |
| `demo/06-rolling-update.sh` | Upgrades 1.0.0 to 1.1.0 under load | Both versions answer; failed calls are counted and reported; the in-flight run still finishes |
| `demo/07-bad-version.sh` | Ships a broken 1.2.0 | Helm gives up; the old API pods keep serving; the new one is not ready |
| `demo/08-rollback.sh` | `helm rollback` | Everything back on 1.1.0 and working |
| `demo/09-network.sh` | Lets the agent use an outside model, then blocks it | Bytes received outside before the policy; BLOCKED after |

While it runs you can open:

- the product's API docs: http://127.0.0.1:18080/docs
- the Temporal web UI: http://127.0.0.1:18233 (click a workflow to see its event history)

The "What to look for" column is what I expect, not what has been measured. If your output differs, that
is a result too, and the video will say what actually happened.

## The files

```
deskhand/            the product (one image, several processes)
  api.py               accepts requests, starts workflows
  workflows.py         the agent loop, as a Temporal workflow (deterministic, no I/O)
  activities.py        model calls, customer API calls, database writes (retried by Temporal)
  worker.py            the worker process
  db.py                the product's PostgreSQL table
  customer_sim.py      the customer's HR and ticket APIs (simulated; counts every call)
  model_sim.py         a scripted stand-in for a model endpoint (counts bytes received)
  tools.py             helpers the demos run inside pods
Dockerfile           how the image is built
chart/deskhand/      the Helm chart: what the customer installs
  values.yaml          everything a customer can change
  templates/           Deployments, Services, ConfigMap, Secret, ServiceAccount, volumes, NetworkPolicies
customer/            the customer's side, applied with kubectl (not part of the product)
kind-config.yaml     the local cluster
demo/                the runbook scripts
tests/               21 tests that run without a cluster
```

## What has been checked, and what has not

Checked, in the workspace where this was written (`python3 -m unittest discover tests`):

- The workflow loads in Temporal's sandbox and replays cleanly against hand-built event histories, using
  the Temporal SDK's own replayer. A history that disagrees with the code is rejected as nondeterministic.
- The crash-after-side-effect logic, without Temporal: do the work, die, run again. 2 tickets without an
  idempotency key, 1 with it.
- The API against a real PostgreSQL, with Temporal replaced by a fake.
- The simulated customer systems and model.
- The chart's templates are valid YAML and refer to each other correctly, using a small stand-in for
  Helm's templating.

Not checked until you run it:

- Anything involving a real Temporal server, Docker, kind or Helm. No image has been built and the chart
  has not been through `helm lint`.
- Whether your kind version enforces NetworkPolicy. Recent kind versions do through the default network
  plugin; step 9 tells you if yours does not.

## Not production

This is a teaching deployment. Before anything like it ran for a real customer:

- **Temporal**: the development server is one process with SQLite. Production means a Temporal cluster
  with a real database and its own upgrade process, or Temporal Cloud.
- **Secrets**: the tokens and the database password are demo values sitting in `values.yaml`. Production
  means the customer's secret manager, short-lived credentials, and rotation.
- **Identity**: a single shared bearer token stands in for the customer's identity system.
- **Images**: loaded straight into the cluster. Production means a registry the customer trusts, signed
  images, and vulnerability scanning.
- **Ingress and TLS**: the API is exposed on a NodePort over plain HTTP. Production means the customer's
  ingress, TLS everywhere, and their login in front.
- **Database**: one PostgreSQL pod. Production means backups, failover, and schema migrations that are
  safe to run during an upgrade.
- **Workflow versioning**: 1.0.0 and 1.1.0 have identical workflow code, so the in-flight run survives
  the upgrade trivially. Changing workflow code under running workflows needs Temporal's versioning.
- **Observability**: JSON logs with a request id, and the Temporal UI. Production adds metrics, traces
  and alerts, sent only where the customer allows.
- **Resources and availability**: one node, small limits, no autoscaling, no disruption budgets.
