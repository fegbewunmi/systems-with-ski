# Deploying an enterprise AI agent: Kubernetes, Temporal and customer infrastructure

A small but complete agent product, packaged the way a vendor ships software to an enterprise customer,
and installed into a Kubernetes cluster that stands in for the customer's own environment.

Video: Deploying Enterprise AI Agents: Kubernetes, Temporal and Customer Infrastructure, on [Systems with Ski](https://www.youtube.com/@SystemsWithSki). It builds on the Docker, Kubernetes and Temporal lessons in the folders next to this one.

**Status: run on a real local cluster.** All ten demos passed on a Mac (kind, Kubernetes 1.37, Helm 4) on 18 December 2026. The numbers are in [../RESULTS.md](../RESULTS.md). The model and the customer's systems are simulated, so this tests how a deployment behaves, not how good a model is.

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

## How the video maps to this

| In the video | Here |
|---|---|
| The customer's building | The kind cluster, standing in for the customer's environment |
| Ruth and Dev | The customer's IT lead, who sets the conditions, and the employee whose request is followed. Both are invented |
| The green line on the map | The same cluster boundary, drawn as a diagram |
| The crate that goes through the hatch | The `deskhand` image (`Dockerfile`) |
| The chart with blanks, and the values | `chart/deskhand/` and its `values.yaml` |
| The front desk | The API Deployment, two replicas (`deskhand/api.py`) |
| The cooks | The worker Deployment (`deskhand/worker.py`, `activities.py`) |
| The keeper and the logbook | Temporal and the event history (`deskhand/workflows.py`) |
| The dispatcher | Kubernetes |
| The requests board | PostgreSQL (`deskhand/db.py`) |
| The model hatch, and the tower outside | `deskhand/model_sim.py`, once in the product's namespace and once in `outside-world` |
| HR and tickets | `deskhand/customer_sim.py` in `customer-systems` |
| The list on the outer door | `chart/deskhand/templates/networkpolicy.yaml` |

## What the run showed, and how to read it

- **Install:** `helm install` took 25 s and gave six pods.
- **Kill a worker mid-run:** one lookup and one ticket. The lookup was done by the old pod and the ticket by its replacement.
- **Worker dies after the write:** two tickets without an idempotency key; two requests and one ticket with it. The ticket system has to enforce the key. Sending one is not enough.
- **Scaling:** twelve 5-second jobs took 30.6 s on one worker and 10.8 s on three. One run on one laptop. The jobs were shared 4, 4 and 4 across the batch, with each pod running two at a time.
- **Rolling update:** 120 calls to `/version` during the upgrade all returned, 16 from 1.0.0 and 104 from 1.1.0. Those are probes of one cheap endpoint, not 120 agent runs. One real request was in flight and completed. The workflow code is identical in 1.0.0 and 1.1.0, so this does not test a workflow change under a running workflow.
- **Bad release:** Helm reported the upgrade as failed; the two old API pods kept serving (5 of 5 calls answered by 1.1.0) while all three workers had already moved to 1.2.0. Helm is not a transaction across the product's services.
- **Rollback:** everything back on 1.1.0. It restores images and settings. It does not undo database changes or anything the bad version did outside the cluster.
- **Network policy:** before it, the simulated outside model received 3 calls and counted 1,007 bytes of customer text and tool results. That number is the simulator's own counter, not a measurement of all traffic. With the policy on, a worker could reach the customer's systems and the inside model and not the outside one, a request pointed outside was still running at 30 s with nothing received outside, and it completed once the product was pointed back inside. This needs a network plugin that enforces NetworkPolicy, and it is one control, not a guarantee against every leak.

## Limits in this design that the video names

- **The submit path can orphan a request.** `POST /requests` writes a row and then starts the workflow. A crash between the two leaves a row that says running with no workflow behind it, and a client that never got its answer may submit again. Production needs an idempotent submit plus a job that finds and repairs orphans, or an outbox.
- **Data at rest.** Workflow inputs and activity results are stored in Temporal's history. Logs and backups hold data too. A customer needs to decide who can read them, how they are encrypted and how long they are kept. Workflow IDs here are random request numbers, because IDs show up in many places and should carry nothing personal.
- **Secrets in Helm values.** The demo's token and database password are fake values in `values.yaml`. Real ones should be references to secrets the customer already holds, because values can be kept in Helm's release records.
- **A model inside the cluster is one control.** It does not by itself make the product secure. Outbound network rules and telemetry still need deciding.

## Check yourself

1. Name the four deployment models. Why is it wrong to read them as a ladder from unsafe to safe?
2. What two things does the vendor ship, and what does the customer supply?
3. Why does the API answer 202 with an ID instead of waiting for the result?
4. A worker pod is deleted while a request waits. What does Kubernetes do, what does Temporal do, and what does the customer's system see?
5. Why were there two tickets for one request, and whose job is it to prevent that?
6. During the bad release, which parts were on which version, and why?
7. What does `helm rollback` restore, and what does it leave alone?
8. The product runs entirely inside the customer's cluster. How can customer text still leave it?
9. Where does customer data rest in this system?

## Interview questions

- Design the delivery of an agent product into a customer's own Kubernetes cluster. What do you ship, and what do you need from them?
- Your API writes a database row and then starts a workflow. What can go wrong, and how would you fix it?
- A customer asks whether their data ever leaves their environment. What do you need to know before you answer?
- An upgrade failed halfway and you rolled back. What might still be wrong?
- Which parts of this system are Kubernetes' job, which are Temporal's, and which are yours?
- How would you support this product when you cannot see its logs or traces?

## Exercises

1. Run `ONLY=e09 FORCE=1 bash demo/run-enterprise.sh` and read the network policy template. Add a rule and predict what becomes reachable.
2. Make the submit path idempotent: accept a client-supplied key and return the same request ID for a repeat.
3. Write the repair job: find rows that say running with no workflow, and start or fail them.
4. Add a readiness check to the worker so a broken worker release also stops rolling.
5. Move the token out of `values.yaml` and into a Secret created outside the chart, and change the chart to reference it by name.

## Reading for the parts the video only draws

Four things in the video are labelled as an illustration or as "for production". None of them is implemented in this demo. These are the places to read about them.

- **Transactional outbox** (not implemented in this demo). The video draws it as the fix for the orphaned request: the API saves the request and a "hand this over" note in one database transaction, and a separate small program reads the notes and starts the workflow, retrying with the same workflow ID. AWS Prescriptive Guidance has a clear write-up of the pattern and the dual-write problem behind it: https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html
- **Secrets** (not implemented in this demo beyond a plain Secret with fake values). A Secret keeps a credential out of the image and the code. Who can read it, and whether it is encrypted where it is stored, are still the customer's decisions. Kubernetes' own good-practice page: https://kubernetes.io/docs/concepts/security/secrets-good-practices
- **NetworkPolicy scope** (implemented here for the product's pods and the destinations listed in the template, and tested only for those). A policy applies to the pods it selects, and it does nothing unless the cluster's network plugin enforces it. https://kubernetes.io/docs/concepts/services-networking/network-policies
- **Temporal workflow versioning** (not implemented in this demo; 1.0.0 and 1.1.0 have the same workflow code). If a release changes workflow code in a way that does not match recorded history, replay can fail. Temporal's answers are Worker Versioning and patching: https://docs.temporal.io/production-deployment/worker-deployments/worker-versioning and https://docs.temporal.io/develop/python/workflows/versioning

- **What the shared request ID does and does not do.** In the video one request ID appears in the API log, the worker log and Temporal, and that is what lets you follow this one request across the services. It does not by itself connect metrics or traces. Metrics are normally totals across many requests, and a tracing system carries its own trace context between services. The demo has the shared ID in its logs and nothing more.
- **"The API accepts quickly" has a condition.** The API answers fast because it only writes the request down and hands it over. That still depends on its own dependencies, the database and Temporal, being healthy and having capacity. If they are slow or down, accepting is slow or fails too.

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
