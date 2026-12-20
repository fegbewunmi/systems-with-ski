"""Send requests to the menu service, one new connection each, and count who answered.

    python loadgen.py http://burgers:8000/ 30            30 requests
    python loadgen.py http://burgers:8000/ 0 45 0.05     keep going for 45 seconds, one every 0.05 s
    python loadgen.py http://burgers:8000/ 0 900 0.1 /tmp/stop    keep going until the file /tmp/stop appears (900 s at most)
"""
import collections
import json
import os
import sys
import time
import urllib.request

url, count = sys.argv[1], int(sys.argv[2])
seconds = float(sys.argv[3]) if len(sys.argv) > 3 else 0
gap = float(sys.argv[4]) if len(sys.argv) > 4 else 0.05
stop_file = sys.argv[5] if len(sys.argv) > 5 else ""
failure_times = []                                    # when each failed request was sent, in this machine's clock
by_host, by_version, failures, sent, first_failure = collections.Counter(), collections.Counter(), collections.Counter(), 0, None
buckets, slowest, last_failure = collections.defaultdict(lambda: [0, 0]), 0.0, None      # per 5 seconds: [answered, failed]
start = time.time()
while (count and sent < count) or (not count and time.time() - start < seconds and not (stop_file and os.path.exists(stop_file))):
    sent += 1
    began = time.time()
    bucket = buckets[int((began - start) // 5) * 5]
    try:
        with urllib.request.urlopen(url, timeout=2) as response:      # urllib closes the connection after each request
            body = json.loads(response.read())
        by_host[body["host"]] += 1
        by_version[body["version"]] += 1
        bucket[0] += 1
    except Exception as error:
        failures[type(error).__name__] += 1
        first_failure = first_failure or round(began - start, 2)
        last_failure = round(time.time() - start, 2)
        bucket[1] += 1
        if len(failure_times) < 5000: failure_times.append(round(began, 2))
    slowest = max(slowest, time.time() - began)
    time.sleep(gap)
print(json.dumps({"sent": sent, "ok": sum(by_host.values()), "failed": sum(failures.values()), "failures": dict(failures), "first_failure_at_s": first_failure, "last_failure_at_s": last_failure, "slowest_request_s": round(slowest, 2),
                  "started_at": round(start, 2), "ended_at": round(time.time(), 2), "stopped_by_file": bool(stop_file and os.path.exists(stop_file)), "failure_times": failure_times, "every_5s_answered_failed": {str(k): v for k, v in sorted(buckets.items())},
                  "by_version": dict(by_version), "by_host": dict(by_host), "seconds": round(time.time() - start, 1)}))
