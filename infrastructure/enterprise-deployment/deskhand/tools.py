"""Small helpers the demo scripts run INSIDE pods with `kubectl exec ... -- python -m deskhand.tools ...`.

  get URL            print a JSON GET
  post URL           print a JSON POST with an empty body
  netcheck URL       can this pod reach URL? prints REACHABLE or BLOCKED
  probe URL N        call URL every half second N times and print one line per call
"""
import json
import sys
import time

from .http import HttpError, call


def main(argv: list[str]) -> int:
    command, url = argv[0], argv[1]
    if command in ("get", "post"):
        print(json.dumps(call(command.upper(), url, {} if command == "post" else None)))
    elif command == "netcheck":
        try:
            call("GET", url, timeout=4)
            print(f"REACHABLE  {url}")
        except HttpError as error:
            print(f"REACHABLE  {url}  (HTTP {error.status})")
        except Exception as error:
            print(f"BLOCKED    {url}  ({type(error).__name__})")
    elif command == "probe":
        for index in range(int(argv[2])):
            started = time.time()
            try:
                answer = call("GET", url, timeout=2)
                print(f"{index:03d} ok   version={answer.get('version')} pod={answer.get('pod')} {int((time.time() - started) * 1000)}ms", flush=True)
            except Exception as error:
                print(f"{index:03d} FAIL {type(error).__name__}", flush=True)
            time.sleep(0.5)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
