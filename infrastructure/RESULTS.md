# Measured results

One laptop: an Apple Silicon Mac, Docker Desktop, kind 0.33 with Kubernetes 1.37, 18 and 19 December 2026. These are measurements from that machine, not benchmarks. Yours will differ. The videos use a few of them as illustrations and do not depend on them.

## Docker

| What | Measured |
|---|---|
| Build from nothing | 6.8 s |
| Rebuild, nothing changed | 0.2 s |
| Rebuild, one line of code changed | 0.5 s (dependency install reused) |
| Rebuild, dependency list changed | 16.7 s (dependency install ran again) |
| Start a container, run one line, exit | 0.3 s |
| Kernel seen from a Python image and a PostgreSQL image | both 6.10.14-linuxkit (the Mac itself is Darwin) |
| Visit counter: stop and start | carried on |
| Visit counter: remove, new container | back to 1 |
| Visit counter: remove, new container, same volume | carried on |
| Compose up with PostgreSQL | 5.6 s; data kept across down and up, gone after `down -v` |
| Image size: full base one stage / multi-stage / slim base one stage | 415 MB / 52 MB / 55 MB |
| Restart policy after the app exited | restart count 0 to 1 |

Two notes. Multi-stage barely beat the slim base here because nothing in this app is compiled. And `docker image ls` reported the slim image as 248MB while `docker image inspect` reported 55 MB; I have not established why they differ on this Docker version, so the three sizes above all come from the same command.

## Temporal

The payment system in these experiments is simulated (a SQLite file).

| Experiment | Measured |
|---|---|
| Plain script, crashed after charging and restarted | 2 deposits |
| One booking | confirmed in 3.1 s, 34 events |
| Worker killed while the booking waited | status RUNNING with no worker; finished 14.8 s after the kill; 1 deposit, 1 kitchen reservation |
| Workflow code changed mid-flight | non-determinism error; booking blocked, not failed; finished after the original code was restored |
| Provider down three times | 4 attempts, waits of 1, 2 and 4 s, 1 deposit |
| Declined card | 1 attempt, no retry |
| Worker killed mid-activity | retried after 2.3 s with a 2 s heartbeat timeout; 13.3 s with only a 14 s time limit |
| Charged, then crashed before reporting | 2 deposits without an idempotency key; 1 with (the step ran twice both times) |
| 20 s timer with no workers | reminder at 19.8 s when workers returned early; at 28.3 s when they returned at 28 s |
| Signal and query | 60 guests before, 70 after; charged for 70 |
| Kitchen full | refunded and cancelled; one refund even when the worker died after refunding; "needs reconciliation" when refunds were down |

## Kubernetes

| Experiment | Measured |
|---|---|
| Three pods ready after the first apply | 4.5 s |
| Deleted pod replaced | 4.7 s, by a new pod |
| Readiness failing on one pod | off the Service's list in 0.7 s; 0 of 30 requests; not restarted |
| Liveness failing on one pod | container restarted after about 11 s; same pod |
| Scale 3 to 6 | 4.8 s, two per node |
| Rolling update under load | 13.2 s; 0 of 660 requests failed; both versions answered |
| Broken release under load | 0 of 518 failed; old pods kept serving; no automatic rollback; manual rollback 0.1 s |

### Node failure, six runs

The pods tolerate an unreachable node for 30 seconds here (the default is 300), and the "nodes" are containers on one machine. Two of the three pods were on the stopped node in every run.

| | Range |
|---|---|
| Node marked NotReady | 39 to 46 s after it stopped |
| Pods marked for removal | 73 to 80 s |
| Three ready pods on other nodes | 78 to 85 s |
| Failed requests before traffic recovered | 20 to 24 (each waited out a 2 s timeout, so few were even attempted) |
| Traffic back to its normal rate | about 45 to 55 s |
| Failures before the stop | 0 in every run |

Traffic recovered about half a minute before the replacement pods were ready. The timing matches the node being marked NotReady, which takes its pods off the Service's list; the list itself was not logged during the runs, so that link is inferred.

**Unexplained:** in four of the six runs, one or two further requests timed out in the half minute after traffic had returned to normal, twice after the replacements were ready. Nothing in the cluster's events accounts for them. The script reports this number and does not assert that it is zero.

## Deployment (the fictional Deskhand product)

| Step | Measured |
|---|---|
| Worker killed mid-request | request finished; 1 lookup, 1 ticket |
| Crash after a side effect | 2 tickets without an idempotency key; 1 with |
| Rolling upgrade under load | 0 failed calls; both versions answered |
| Broken release | Helm gave up waiting; all 5 calls still answered by the old version |
| Rollback | back to the previous revision; a new request completed |
| Network policy | the outside model received 3 calls before the policy and 0 after |
