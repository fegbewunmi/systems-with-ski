"""One JSON object per line, so `kubectl logs` output can be searched by request id."""
import json
import sys
import time

from . import VERSION, config


def log(event: str, **fields) -> None:
    record = {"ts": round(time.time(), 3), "pod": config.POD, "version": VERSION, "event": event, **fields}
    print(json.dumps(record, default=str), file=sys.stdout, flush=True)
