#!/usr/bin/env python3
"""Talks to the Deskhand API from your Mac. Standard library only.

  client.py version
  client.py submit "text" [--pause N] [--crash] [--no-key]     prints the request id
  client.py status ID
  client.py wait ID [--timeout N]                              waits until the request is finished
  client.py busy COUNT SECONDS                                 starts COUNT slow jobs and times them
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import Counter

API = os.environ.get("DESKHAND_API", "http://127.0.0.1:18080")


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(API + path, data=data, method=method, headers={"content-type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())


def retrying(method: str, path: str, body: dict | None = None, tries: int = 15) -> dict:
    """The API pods restart during some demos. Try again for a little while before giving up."""
    for attempt in range(tries):
        try:
            return call(method, path, body)
        except (urllib.error.URLError, ConnectionError, TimeoutError) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code < 500:
                raise
            if attempt == tries - 1:
                raise
            time.sleep(2)
    raise RuntimeError("unreachable")


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    command, args = argv[0], argv[1:]
    if command == "version":
        print(json.dumps(retrying("GET", "/version")))
    elif command == "submit":
        body = {"text": args[0], "crash_after_ticket": "--crash" in args, "use_idempotency_key": "--no-key" not in args,
                "pause_seconds": int(args[args.index("--pause") + 1]) if "--pause" in args else 0}
        print(retrying("POST", "/requests", body)["id"])
    elif command == "status":
        print(json.dumps(retrying("GET", f"/requests/{args[0]}"), indent=2))
    elif command == "wait":
        timeout = int(args[args.index("--timeout") + 1]) if "--timeout" in args else 180
        started = time.time()
        while time.time() - started < timeout:
            body = retrying("GET", f"/requests/{args[0]}")
            if body["status"] != "running":
                print(json.dumps(body, indent=2))
                print(f"finished in {time.time() - started:.1f}s of waiting")
                return 0
            time.sleep(2)
        print(json.dumps(body, indent=2))
        print(f"STILL RUNNING after {timeout}s")
        return 1
    elif command == "busy":
        count, seconds = int(args[0]), int(args[1])
        started = time.time()
        batch = retrying("POST", "/busy", {"count": count, "seconds": seconds})["batch"]
        while True:
            body = retrying("GET", f"/busy/{batch}?count={count}")
            if body["done"] == count:
                break
            if time.time() - started > 600:
                print(f"gave up with {body['done']} of {count} done")
                return 1
            time.sleep(1)
        elapsed = time.time() - started
        print(f"{count} jobs of {seconds}s each finished in {elapsed:.1f}s")
        for worker, jobs in sorted(Counter(body["workers"]).items()):
            print(f"  {worker}: {jobs} jobs")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
