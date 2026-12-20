"""Amara's Burgers menu service: the one small web app used in the Docker and Kubernetes lessons.

Standard library only, apart from the optional PostgreSQL driver. It answers:

  GET  /            who answered (version, host name), the menu, a greeting from configuration, a visit counter
  GET  /healthz     liveness: "is the process working?"
  GET  /readyz      readiness: "should customers be sent here?"
  GET  /startupz    startup: "has it finished starting?"
  POST /admin/unready, /admin/ready, /admin/hang    switches used by the demos to fail a check on purpose
"""
import json
import os
import signal
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = os.environ.get("APP_VERSION", "dev")
GREETING = os.environ.get("GREETING", "Welcome to Amara's Burgers")
DATA_DIR = os.environ.get("DATA_DIR", "/data")
DATABASE_URL = os.environ.get("DATABASE_URL", "")
MENU_FILE = os.environ.get("MENU_FILE", "")
STARTUP_SECONDS = float(os.environ.get("STARTUP_SECONDS", "0"))
SHUTDOWN_SECONDS = float(os.environ.get("SHUTDOWN_SECONDS", "3"))
HOST = socket.gethostname()
STARTED = time.time()
MENU = ["Classic burger", "Fries"] + (["Veggie burger"] if VERSION.startswith("2") else [])

state = {"ready": True, "live": True, "memory_visits": 0}
lock = threading.Lock()


def count_visit():
    """Add one to the visit counter and say where it is kept: postgres, a file, or only in memory."""
    with lock:
        if DATABASE_URL:
            import psycopg
            with psycopg.connect(DATABASE_URL, connect_timeout=3) as db:
                db.execute("create table if not exists visits(id int primary key, n int not null)")
                db.execute("insert into visits values(1, 1) on conflict (id) do update set n = visits.n + 1")
                return db.execute("select n from visits where id = 1").fetchone()[0], "postgres"
        path = os.path.join(DATA_DIR, "visits.txt")
        try:
            n = int(open(path).read()) + 1 if os.path.exists(path) else 1
            with open(path, "w") as handle:
                handle.write(str(n))
            return n, f"file {path}"
        except OSError:
            state["memory_visits"] += 1
            return state["memory_visits"], "memory only"


def started():
    return time.time() - STARTED >= STARTUP_SECONDS


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/healthz":
            return self.reply(200 if state["live"] else 500, {"live": state["live"]})
        if self.path == "/startupz":
            return self.reply(200 if started() else 503, {"started": started()})
        if self.path == "/readyz":
            ready = state["ready"] and started()
            return self.reply(200 if ready else 503, {"ready": ready})
        if self.path == "/":
            try:
                visits, kept_in = count_visit()
            except Exception as error:                      # the database is down: say so, do not crash
                return self.reply(503, {"error": f"cannot count the visit: {type(error).__name__}"})
            specials = open(MENU_FILE).read().split("\n") if MENU_FILE and os.path.exists(MENU_FILE) else []
            return self.reply(200, {"version": VERSION, "host": HOST, "greeting": GREETING, "menu": MENU, "specials": [s for s in specials if s.strip()],
                                    "visits": visits, "visits_kept_in": kept_in, "runs_as_uid": os.getuid(),
                                    "payment_key_set": bool(os.environ.get("PAYMENT_KEY"))})     # never the value itself
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/admin/unready":
            state["ready"] = False
        elif self.path == "/admin/ready":
            state["ready"] = True
        elif self.path == "/admin/hang":
            state["live"] = False
        else:
            return self.reply(404, {"error": "not found"})
        self.reply(200, {"ready": state["ready"], "live": state["live"]})


def main():
    if os.environ.get("BROKEN", "0") == "1":
        print("This release is broken on purpose: it exits as soon as it starts.", flush=True)
        sys.exit(1)
    server = ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8000"))), Handler)

    def stop(*_):
        # Stop taking new customers first, give the ones being served a moment, then close.
        state["ready"] = False
        print(f"SIGTERM: no longer ready, closing in {SHUTDOWN_SECONDS}s", flush=True)
        threading.Thread(target=lambda: (time.sleep(SHUTDOWN_SECONDS), server.shutdown()), daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    print(f"menu service {VERSION} on {HOST}, uid {os.getuid()}, listening on {server.server_address[1]}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
