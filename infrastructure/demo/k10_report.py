"""Judge the node-failure run from timestamps. All three times come from the load generator's own clock.

    python3 k10_report.py '<loadgen json>' <stopped_at> <recovered_at or TIMEOUT>

Prints the timeline, then one line per fact as name=value for the run script to assert on.
"""
import json
import sys

r, stopped = json.loads(sys.argv[1]), float(sys.argv[2])
recovered = None if sys.argv[3] == "TIMEOUT" else float(sys.argv[3])
start, end, fails = r["started_at"], r["ended_at"], r["failure_times"]
before = [t for t in fails if t < stopped]
print(f"requests sent {r['sent']}, answered {r['ok']}, failed {r['failed']}  ({100 * r['failed'] / max(r['sent'], 1):.1f}% failed)")
print(f"baseline before the stop: {stopped - start:.0f}s    load ran for {end - start:.0f}s in total")
if fails:
    print(f"first failure {fails[0] - stopped:+.1f}s relative to the stop, last failure {fails[-1] - stopped:+.1f}s; slowest request {r['slowest_request_s']}s")
print("every 5 seconds, relative to the stop: answered, failed")
for second, (ok, bad) in sorted((int(k), v) for k, v in r["every_5s_answered_failed"].items()):
    at = start + second - stopped
    mark = "   <- node stopped" if -5 < at <= 0 else "   <- recovery seen" if recovered is not None and at <= recovered - stopped < at + 5 else ""
    print(f"  {at:+6.0f}s  answered {ok:3d}  failed {bad:3d}{mark}")
print(f"baseline_seconds={stopped - start:.1f}")
print(f"failures_before_stop={len(before)}")
if recovered is None:
    print("recovery_seconds=not-measured")
    print("post_recovery_seconds=not-measured")
    print("failures_after_recovery=not-measured")
    print("failures_between=" + str(len(fails) - len(before)))
else:
    after = [t for t in fails if t >= recovered]
    print(f"recovery_seconds={recovered - stopped:.1f}")
    print(f"post_recovery_seconds={max(0.0, end - recovered):.1f}")
    print(f"failures_after_recovery={len(after)}")
    print(f"failures_between={len(fails) - len(before) - len(after)}")
