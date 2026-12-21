# Temporal explained: durable execution, workflows and activities

Video: Temporal Explained: Durable Execution, Workflows and Activities, on [Systems with Ski](https://www.youtube.com/@SystemsWithSki).

The video uses a catering company, Kettle & Crumb, whose booking script loses its place when the server restarts. This folder is the real thing behind it: the same booking written as a Temporal workflow in Python, plus ten experiments that crash it on purpose. You do not need to run any of it to follow the video.

## The idea in one paragraph

A booking is a month of steps: take the deposit, reserve the kitchen, wait, send a reminder, charge the balance. If the progress through those steps lives only in the memory of one running program, a restart loses it. Durable execution means the progress is recorded somewhere that outlives the machine. Temporal does this by keeping an event history for each workflow. After a crash, a new worker runs the workflow code again from the first line, and every step whose completion is already in the history gets its recorded result back instead of being done again. That is replay.

## The mapping the video uses

| In the story | In Temporal |
|---|---|
| The plan for a booking | Workflow |
| A step done at one of the three hatches (payments, kitchen calendar, email) | Activity |
| A cook | Worker: a program you run, holding your workflow and activity code |
| The ticket rail at the pass | Task queue |
| The keeper and the logbook | Temporal Service and the event history |
| Reading the book and skipping what is already written | Replay |
| The gap between the hatch and the book | An activity that finished before its completion was recorded |

## Run it

From the folder above this one (needs the `temporal` CLI and Python 3.10 or newer; no Docker):

```
bash demo/preflight.sh
bash demo/run-temporal.sh
```

About 8 minutes. It starts its own Temporal development server on 127.0.0.1 and stops it at the end. It refuses to use a server that is already running. `KEEP=1` leaves the server up so you can look at the histories at http://127.0.0.1:8233.

The files: `booking/workflows.py` (the workflow), `booking/activities.py`, `booking/worker.py`, `booking/ledger.py` (the simulated payment system: a SQLite file, no real provider, no real money), `booking/plain_script.py` (Walt's script, with no Temporal), `booking/experiments.py` (t0 to t9).

## What to look for

- **t0:** the plain script, stopped after the deposit and started again. Two deposits.
- **t2:** kill the worker after the deposit, the kitchen and the timer are in the history. The booking stays RUNNING, and a new worker finishes it with one deposit.
- **t3:** swap two steps with a booking in flight. The workflow task fails with a non-determinism error and the booking is stuck, not lost. Put the code back and it finishes.
- **t5:** kill a worker mid-activity, with and without a heartbeat.
- **t6:** the important one. The charge succeeds and the worker dies before reporting. Temporal retries, correctly, and without an idempotency key the customer is charged twice.
- **t9:** the kitchen is full. Refund and tell staff; then the same with a crash after the refund; then with refunds unavailable.

Numbers from one laptop are in [../RESULTS.md](../RESULTS.md).

## Things the video left out, or simplified

- **The history on screen is shortened.** A real history for one booking had 34 events: every activity has a scheduled, a started and a completed event, and every piece of workflow progress has its own task events.
- **The demo's waits are seconds, not weeks.** The three-week wait is a timer of a few seconds so the experiments finish.
- **History size.** A workflow's history has limits (tens of thousands of events, tens of megabytes). Very long-running or looping workflows use continue-as-new to start a fresh history. The video does not cover it.
- **Versioning.** The video says changing a workflow with executions in flight takes care and stops there. The tools are patching and worker versioning.
- **Queries need a worker.** The answer comes from replaying the workflow code, so with no worker running, a query waits or fails.
- **A timer frees the worker, not everything.** The Temporal Service still stores and fires it.
- **Scheduled, started, completed.** When an activity is handed to a worker, the history at first shows only that it was scheduled. The started event is normally written together with the completion (or the final failure), so a worker that dies mid-activity leaves a history that says "scheduled" and nothing after it. That is what crash two looks like.
- **Schedule-to-close** counts the total elapsed time for an activity: waiting in the queue, every attempt, and the backoff waits between retries.
- **Exactly once.** Temporal does not promise an activity runs exactly once. It promises at least once (with retries on), and records one completion. Making the effect happen once is the activity's job.
- **Production setup.** The development server is one process with an in-memory or file store. A real deployment has several services and a database, or you use Temporal Cloud.

## Things that are easy to get wrong

- The Temporal Service never runs your code. Workers do, and workers call the service, not the other way round.
- Replay re-runs workflow code, not activities. Only activities whose completion is recorded are skipped.
- Workflow code must be deterministic: no system clock, no ordinary random numbers, no network calls. Use the workflow's own time and randomness, and put everything else in an activity.
- "The activity completed" and "Temporal recorded that it completed" are two moments. A crash between them means the activity runs again.
- A retry policy with no maximum attempts retries forever unless a timeout or cancellation ends it.
- Start-to-close limits one attempt. Schedule-to-close limits all attempts together. Without a heartbeat timeout, a dead worker is only noticed when start-to-close runs out.
- Compensation is ordinary workflow code. Temporal does not know what "undo" means for your business.
- A saga is not a transaction. Between the charge and the refund, the money was gone.
- Temporal gives you recovery, not a guarantee that every workflow finishes.

## Check yourself

1. What is durable execution, and what problem does it solve?
2. What do a workflow, an activity, a worker, a task queue and the Temporal Service each do? Which one runs your code?
3. A worker dies while a booking is waiting on a timer. What happens to the booking, and what does the next worker do first?
4. Why must workflow code be deterministic? Name three things it must not do directly.
5. What is the difference between an activity that completed and an activity whose completion was recorded?
6. Why does an activity need to be idempotent even though Temporal "handles retries"?
7. Name the four activity timeouts and what each one limits.
8. What is the difference between a signal and a query?
9. Why is a saga not a transaction?

## Interview questions

- Walk through what happens, event by event, when a worker crashes after an activity succeeds but before the completion reaches the server.
- You deployed a change to a workflow and existing executions are stuck with non-determinism errors. What happened, and what are your options?
- A payment activity is retried and the customer is charged twice. Whose bug is it, and how do you fix it?
- Design an order workflow with three steps that each need a compensating action. What happens if a compensation fails?
- When would you choose a plain queue and a cron job over Temporal?
- An activity takes twenty minutes. How do you make sure a dead worker is noticed quickly?

## Exercises

1. Run `ONLY=t6 FORCE=1 bash demo/run-temporal.sh` and read the two histories in the web UI with `KEEP=1`. Find the attempt number on the retried activity.
2. Add a "release the kitchen" compensation, so that a failed balance charge releases the reservation and refunds the deposit.
3. Change the heartbeat timeout in t5 and predict the recovery time before you run it.
4. Add a second signal, `cancel`, and decide what the workflow should do if it arrives after the deposit but before the reminder.
5. Remove the idempotency key from the refund and work out which experiment should now fail. Then check.
