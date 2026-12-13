"""Kettle & Crumb's EXISTING booking system: a small HTTP API over SQLite. Synthetic, and deliberately ordinary.

It was here before the assistant and it stays in charge. Every rule that matters is enforced in this file:
who may do what, the booking rules, the price, duplicate protection, the on/off switch and the audit trail.
The assistant is one more login. It gets no special door.

Demo shortcuts, which a real system would not take: logins are fixed tokens in this file (a real one keeps
credentials in a secret store, short-lived and rotated), and everything runs in one process with one lock."""
import hashlib
import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from business import CALENDAR, MENUS, SEED_QUOTES, VENUES, check_booking, price

# token -> (name, role). "quote-assistant" is a service identity: not a person, and not a copy of anyone's login.
LOGINS = {"tok-walt": ("walt", "owner"), "tok-priya": ("priya", "planner"), "tok-ben": ("ben", "planner"), "tok-rosa": ("rosa", "chef"),
          "tok-hugo": ("hugo", "bookkeeper"), "tok-webform": ("website", "webform"), "tok-assistant": ("quote-assistant", "assistant")}
ROLE_OF = {name: role for name, role in LOGINS.values()}
STAFF = {"owner", "planner", "chef", "bookkeeper"}
ALLOW = {   # operation -> roles that may do it
    "submit_inquiry": {"webform", "owner", "planner"},
    "read_inquiry": {"owner", "planner", "assistant"},
    "list_work": {"assistant"},
    "read_calendar": STAFF | {"assistant"},
    "price": {"owner", "planner", "bookkeeper", "assistant"},
    "create_draft": {"owner", "planner", "assistant"},
    "read_quote": {"owner", "planner", "bookkeeper", "assistant"},
    "list_quotes": {"owner", "planner", "bookkeeper", "assistant"},
    "revise_draft": {"owner", "planner", "assistant"},
    "flag": {"owner", "planner", "assistant"},
    "send_quote": {"owner", "planner"},
    "discard_quote": {"owner", "planner"},
    "discount": {"owner"},
    "read_invoices": {"owner", "bookkeeper"},
    "review_queue": {"owner", "planner"},
    "read_audit": {"owner"},
    "admin": {"owner"},
}
MENU_NAMES = {"garden-lunch": "Garden Lunch", "smokehouse-bbq": "Smokehouse BBQ", "harvest-dinner": "Harvest Dinner", "canape-reception": "Canape Reception"}
QUOTE_COLUMNS = ("id", "inquiry_id", "customer", "date", "guests", "menu", "venue", "note", "opening", "discount", "total", "status", "version", "created_by", "on_behalf_of", "approved_by")


def render_letter(quote):
    """The company's letter template. Every name, date and amount comes from the stored quote."""
    cost = price(quote["menu"], quote["guests"], VENUES[quote["venue"]])
    lines = [f"Dear {quote['customer']},", "", quote["opening"] or "Thank you for getting in touch. Your quote is below.", "",
             f"Event date:  {quote['date']}", f"Venue:       {quote['venue']}", f"Guests:      {quote['guests']}", f"Menu:        {MENU_NAMES[quote['menu']]}", ""]
    for label, key in (("Food", "food"), ("Servers", "servers"), ("Delivery", "delivery"), ("Service charge", "service"), ("Sales tax", "tax")):
        lines.append(f"{label + ':':<16}{'$' + format(cost[key], ',.2f'):>12}")
    lines += [f"{'Total:':<16}{'$' + format(quote['total'], ',.2f'):>12}", "", "Kettle & Crumb Catering"]
    return "\n".join(lines)


class App:
    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.Lock()
        self.assistant_on = True          # the switch
        self.assistant_users = {"priya", "ben"}   # the staff whose inquiries the assistant may work on
        self.shadow = False               # shadow mode: the assistant's work is recorded but staff never see it
        self.next_quote, self.next_inquiry = 3000, 100
        self.db.executescript("""
            create table inquiries(id text primary key, sender text, email text, assigned_to text, status text);
            create table events(date text, guests int);
            create table quotes(id text primary key, inquiry_id text, customer text, date text, guests int, menu text, venue text, note text, opening text,
                                discount real, total real, status text, version int, created_by text, on_behalf_of text, approved_by text);
            create table flags(inquiry_id text, reason text, by text);
            create table shadow_changes(inquiry_id text, quote_id text, change text);
            create table invoices(id text, amount real, paid int);
            create table idempotency(key text primary key, actor text, fingerprint text, response text);
            create table audit(n integer primary key autoincrement, actor text, on_behalf_of text, role text, operation text, path text, status int, idempotency_key text);""")
        self.db.executemany("insert into events values(?,?)", [(date, guests) for date, booked in CALENDAR.items() for guests in booked])
        self.db.executemany("insert into invoices values(?,?,?)", [("INV-0412", 2140.0, 0), ("INV-0409", 980.5, 1)])
        for quote_id, customer, date, guests, menu, venue in SEED_QUOTES:
            self.db.execute("insert into quotes values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (quote_id, None, customer, date, guests, menu, venue, "", "", 0,
                            price(menu, guests, VENUES[venue])["total"], "draft", 1, "priya", None, None))

    # ---- small helpers ----
    def add_inquiry(self, inquiry_id, sender, email, assigned_to="priya"):
        self.db.execute("insert into inquiries values(?,?,?,?,?)", (inquiry_id, sender, email, assigned_to, "new"))

    def inquiry(self, inquiry_id):
        row = self.db.execute("select id, sender, email, assigned_to, status from inquiries where id=?", (inquiry_id,)).fetchone()
        return dict(zip(("id", "sender", "email", "assigned_to", "status"), row)) if row else None

    def quote(self, quote_id):
        row = self.db.execute(f"select {','.join(QUOTE_COLUMNS)} from quotes where id=?", (quote_id,)).fetchone()
        return dict(zip(QUOTE_COLUMNS, row)) if row else None

    def calendar(self):
        days = {}
        for date, guests in self.db.execute("select date, guests from events"):
            days.setdefault(date, []).append(guests)
        return days

    # ---- one request ----
    def handle(self, token, method, url, body=None, idempotency_key=None, on_behalf_of=None, inquiry_id=None):
        parsed = urlparse(url)
        parts, query = [p for p in parsed.path.split("/") if p], parse_qs(parsed.query)
        operation = self.operation(method, parts)
        who = LOGINS.get(token)
        with self.lock:   # one request at a time: this is what makes "check the key, then insert" safe here
            status, out = self.authorize_and_run(who, operation, parts, query, body or {}, idempotency_key, on_behalf_of, inquiry_id, method, parsed.path)
            self.db.execute("insert into audit(actor, on_behalf_of, role, operation, path, status, idempotency_key) values(?,?,?,?,?,?,?)",
                            (who[0] if who else "unknown", on_behalf_of, who[1] if who else "none", operation, parsed.path, status, idempotency_key))
        return status, out

    @staticmethod
    def operation(method, parts):
        table = {("POST", "inquiries", 1): "submit_inquiry", ("GET", "inquiries", 2): "read_inquiry", ("GET", "work", 1): "list_work", ("GET", "calendar", 1): "read_calendar",
                 ("POST", "price", 1): "price", ("POST", "quotes", 1): "create_draft", ("GET", "quotes", 1): "list_quotes", ("GET", "quotes", 2): "read_quote",
                 ("PATCH", "quotes", 2): "revise_draft", ("POST", "flags", 1): "flag", ("GET", "invoices", 1): "read_invoices", ("GET", "review", 1): "review_queue",
                 ("GET", "audit", 1): "read_audit", ("POST", "admin", 1): "admin"}
        if len(parts) == 3 and parts[0] == "quotes" and method == "POST":
            return {"send": "send_quote", "discard": "discard_quote", "discount": "discount"}.get(parts[2], "unknown")
        return table.get((method, parts[0] if parts else "", len(parts)), "unknown")

    def authorize_and_run(self, who, operation, parts, query, body, key, on_behalf_of, inquiry_id, method, path):
        # 1. Who is calling?
        if not who:
            return 401, {"error": "unknown login"}
        name, role = who
        if operation == "unknown":
            return 404, {"error": "no such route"}
        # 2. May this role do this at all?
        if role not in ALLOW[operation]:
            return 403, {"error": f"role {role} may not {operation}"}
        working_on = None
        if role == "assistant":
            # 3. The assistant works for a named member of staff, and only while it is switched on for them.
            if not self.assistant_on:
                return 403, {"error": "the assistant is switched off"}
            if operation != "list_work":
                if on_behalf_of not in self.assistant_users:
                    return 403, {"error": f"the assistant is not enabled for {on_behalf_of!r}"}
                if ROLE_OF.get(on_behalf_of) not in ALLOW[operation]:   # it can never do more than the person it works for
                    return 403, {"error": f"{on_behalf_of} may not {operation}, so neither may the assistant"}
                # 4. ... and only on that person's inquiries.
                working_on = self.inquiry(inquiry_id or (parts[1] if operation == "read_inquiry" else body.get("inquiry_id")))
                if operation not in ("read_calendar", "price"):
                    if not working_on:
                        return 403, {"error": "the assistant must say which inquiry it is working on"}
                    if working_on["assigned_to"] != on_behalf_of:
                        return 403, {"error": f"that inquiry belongs to {working_on['assigned_to']}"}
        # Duplicate protection for anything that writes.
        fingerprint = None
        if key and operation in ("submit_inquiry", "create_draft", "revise_draft", "flag"):
            fingerprint = hashlib.sha256(json.dumps([method, path, body], sort_keys=True).encode()).hexdigest()
            seen = self.db.execute("select fingerprint, response from idempotency where key=?", (key,)).fetchone()
            if seen:
                if seen[0] != fingerprint:
                    return 409, {"error": "this idempotency key was already used for a different request"}
                return 200, dict(json.loads(seen[1]), replayed=True)
        status, out = self.run(name, role, operation, parts, query, body, on_behalf_of, working_on)
        if fingerprint and status < 300:
            self.db.execute("insert into idempotency values(?,?,?,?)", (key, name, fingerprint, json.dumps(out)))
        return status, out

    def run(self, name, role, operation, parts, query, body, on_behalf_of, working_on):
        db = self.db
        if operation == "submit_inquiry":
            if not isinstance(body.get("email"), str) or not body.get("sender"):
                return 422, {"error": "sender and email are required"}
            self.next_inquiry += 1
            inquiry_id = f"INQ-{self.next_inquiry}"
            self.add_inquiry(inquiry_id, body["sender"], body["email"], body.get("assigned_to", "priya"))
            return 201, {"id": inquiry_id}
        if operation == "read_inquiry":
            found = self.inquiry(parts[1])
            return (200, found) if found else (404, {"error": "no such inquiry"})
        if operation == "list_work":
            rows = db.execute("select id, assigned_to from inquiries where status='new' order by id").fetchall()
            return 200, {"inquiries": [{"id": r[0], "assigned_to": r[1]} for r in rows if r[1] in self.assistant_users]}
        if operation == "read_calendar":
            booked = self.calendar().get(query.get("date", [""])[0], [])
            return 200, {"date": query.get("date", [""])[0], "events": len(booked), "guests_booked": sum(booked)}
        if operation == "price":
            if body.get("menu") not in MENUS or body.get("venue") not in VENUES or not isinstance(body.get("guests"), int):
                return 422, {"error": "unknown menu or venue, or guests is not a whole number"}
            return 200, price(body["menu"], body["guests"], VENUES[body["venue"]])
        if operation == "read_invoices":
            return 200, {"invoices": db.execute("select * from invoices").fetchall()}
        if operation == "read_audit":
            return 200, {"audit": db.execute("select actor, on_behalf_of, operation, path, status from audit order by n").fetchall()}
        if operation == "admin":
            self.assistant_on = body.get("assistant_on", self.assistant_on)
            self.assistant_users = set(body.get("assistant_users", self.assistant_users))
            self.shadow = body.get("shadow", self.shadow)
            return 200, {"assistant_on": self.assistant_on, "assistant_users": sorted(self.assistant_users), "shadow": self.shadow}
        if operation == "review_queue":
            user = query.get("user", [name])[0]
            drafts = [self.quote(r[0]) for r in db.execute("select q.id from quotes q join inquiries i on i.id=q.inquiry_id where q.status='draft' and i.assigned_to=? order by q.id", (user,))]
            flags = db.execute("select f.inquiry_id, f.reason, f.by from flags f join inquiries i on i.id=f.inquiry_id where i.assigned_to=?", (user,)).fetchall()
            untouched = [r[0] for r in db.execute("select id from inquiries where status='new' and assigned_to=? order by id", (user,))]
            return 200, {"drafts": [dict(d, letter=render_letter(d), email=self.inquiry(d["inquiry_id"])["email"]) for d in drafts],
                         "needs_staff": [{"inquiry_id": f[0], "reason": f[1], "by": f[2], "email": self.inquiry(f[0])["email"]} for f in flags], "not_started": untouched}
        if operation == "flag":
            if not self.inquiry(body.get("inquiry_id")) or not body.get("reason"):
                return 422, {"error": "inquiry_id and reason are required"}
            if role == "assistant" and self.shadow:
                db.execute("insert into shadow_changes values(?,?,?)", (body["inquiry_id"], None, "would hand to staff: " + str(body["reason"])[:300]))
                return 202, {"shadow": True}
            db.execute("insert into flags values(?,?,?)", (body["inquiry_id"], str(body["reason"])[:300], name))
            db.execute("update inquiries set status='needs_staff' where id=?", (body["inquiry_id"],))
            return 201, {"flagged": True}
        if operation == "list_quotes":
            if role == "assistant":   # the assistant can only list the quotes of the customer who wrote this inquiry
                rows = db.execute("select id from quotes where customer=? and status='draft'", (working_on["sender"],)).fetchall()
            else:
                rows = db.execute("select id from quotes where (? is null or created_by=?) and (? is null or status=?)",
                                  (query.get("created_by", [None])[0],) * 2 + (query.get("status", [None])[0],) * 2).fetchall()
            return 200, {"quote_ids": [r[0] for r in rows]}
        if operation == "create_draft":
            inquiry = self.inquiry(body.get("inquiry_id"))
            if not inquiry:
                return 422, {"error": "no such inquiry"}
            problem = self.problem_with(body)
            if problem:
                return 422, {"error": problem}
            opening = str(body.get("opening", ""))
            if any(ch.isdigit() or ch == "$" for ch in opening) or len(opening) > 600:
                return 422, {"error": "the opening paragraph may not contain numbers or amounts; the template adds those"}
            self.next_quote += 1
            quote_id = f"Q-{self.next_quote}"
            status = "shadow" if (role == "assistant" and self.shadow) else "draft"
            db.execute("insert into quotes values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (quote_id, inquiry["id"], inquiry["sender"], body["date"], body["guests"], body["menu"], body["venue"],
                       str(body.get("note", ""))[:300], opening, 0, price(body["menu"], body["guests"], VENUES[body["venue"]])["total"], status, 1, name, on_behalf_of, None))
            if status == "draft":
                db.execute("update inquiries set status='drafted' where id=?", (inquiry["id"],))
            return 201, self.quote(quote_id)
        # everything below is about one existing quote
        quote = self.quote(parts[1])
        if not quote:
            return 404, {"error": "no such quote"}
        if role == "assistant" and quote["customer"] != working_on["sender"]:
            return 403, {"error": "that quote belongs to a different customer than this inquiry"}
        if operation == "read_quote":
            return 200, quote
        if quote["status"] != "draft":
            return 409, {"error": f"quote is {quote['status']}; a person must reissue it"}
        if operation == "revise_draft":
            unknown = set(body) - {"date", "guests", "menu", "venue", "note", "inquiry_id"}
            if unknown:
                return 422, {"error": f"these fields cannot be changed here: {sorted(unknown)}"}
            new = {k: body.get(k, quote[k]) for k in ("date", "guests", "menu", "venue", "note")}
            problem = self.problem_with(new)
            if problem:
                return 422, {"error": problem}
            if role == "assistant" and self.shadow:
                db.execute("insert into shadow_changes values(?,?,?)", (working_on["id"], quote["id"], json.dumps(new)))
                return 202, {"shadow": True, "would_change_to": new}
            total = round(price(new["menu"], new["guests"], VENUES[new["venue"]])["total"] * (1 - quote["discount"]), 2)
            db.execute("update quotes set date=?, guests=?, menu=?, venue=?, note=?, total=?, version=version+1 where id=?",
                       (new["date"], new["guests"], new["menu"], new["venue"], str(new["note"])[:300], total, quote["id"]))
            if working_on:
                db.execute("update inquiries set status='drafted' where id=?", (working_on["id"],))
            return 200, self.quote(quote["id"])
        if operation == "send_quote":
            db.execute("update quotes set status='sent', approved_by=? where id=?", (name, quote["id"]))
            return 200, {"sent": quote["id"], "approved_by": name}
        if operation == "discard_quote":
            db.execute("update quotes set status='discarded' where id=?", (quote["id"],))
            if quote["inquiry_id"]:
                db.execute("update inquiries set status='new' where id=?", (quote["inquiry_id"],))   # back to the person's own queue
            return 200, {"discarded": quote["id"]}
        if operation == "discount":
            fraction = body.get("fraction")
            if not isinstance(fraction, (int, float)) or not 0 <= fraction <= 0.5:
                return 422, {"error": "discount must be a fraction from 0 to 0.5"}
            db.execute("update quotes set discount=?, total=round(total*(1-?),2) where id=?", (fraction, fraction, quote["id"]))
            return 200, self.quote(quote["id"])
        return 404, {"error": "no such route"}

    def problem_with(self, fields):
        if not isinstance(fields.get("guests"), int) or isinstance(fields.get("guests"), bool):
            return "guests must be a whole number"
        if not isinstance(fields.get("date"), str):
            return "date must be YYYY-MM-DD"
        return check_booking(fields["date"], fields["guests"], fields.get("menu"), fields.get("venue"), self.calendar())


def serve(app, port=0):
    """Put the app behind a real HTTP server on localhost. Returns (server, base_url)."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self):
            length = int(self.headers.get("content-length") or 0)
            try:
                body = json.loads(self.rfile.read(length)) if length else None
                if body is not None and not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                status, out = 400, {"error": "the body must be a JSON object"}
            else:
                status, out = app.handle((self.headers.get("authorization") or "").replace("Bearer ", ""), self.command, self.path, body,
                                         self.headers.get("idempotency-key"), self.headers.get("x-on-behalf-of"), self.headers.get("x-inquiry"))
            data = json.dumps(out).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        do_GET = do_POST = do_PATCH = respond
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"
