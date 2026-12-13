"""Tests that need no model and no API key. They start the customer's system on localhost and talk to it over HTTP.

    python3 -m unittest -v
"""
import threading
import unittest

import integration
from business import VENUES, price
from customer_system import App, serve
from integration import Client, handle_inquiry, review_page, run_queue

GOOD = {"inquiry_id": "INQ-1", "date": "2026-06-20", "guests": 50, "menu": "smokehouse-bbq", "venue": "Founders Park", "opening": "Thank you for writing to us."}


class Base(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.app.add_inquiry("INQ-1", "Rivera", "BBQ for 50 at Founders Park on 20 June.", "priya")
        self.app.add_inquiry("INQ-2", "Hale", "Q-2231: we are now 95 guests.", "priya")
        self.app.add_inquiry("INQ-3", "Stone", "Lunch for 30 at Mill House on 22 April, garden menu.", "ben")
        self.server, self.base = serve(self.app)
        self.bot = Client(self.base, "tok-assistant", "priya")
        self.priya, self.ben, self.walt = Client(self.base, "tok-priya"), Client(self.base, "tok-ben"), Client(self.base, "tok-walt")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.app.db.close()

    def count(self, sql, *args):
        return self.app.db.execute(sql, args).fetchone()[0]


class Authorization(Base):
    def test_assistant_can_prepare_a_draft(self):
        status, quote = self.bot.call("POST", "/quotes", GOOD, "create-draft:INQ-1")
        self.assertEqual(status, 201)
        self.assertEqual(quote["total"], price("smokehouse-bbq", 50, VENUES["Founders Park"])["total"])
        self.assertEqual((quote["created_by"], quote["on_behalf_of"], quote["status"]), ("quote-assistant", "priya", "draft"))

    def test_assistant_cannot_send_discount_discard_or_read_invoices(self):
        quote = self.bot.call("POST", "/quotes", GOOD)[1]["id"]
        for method, path, body in (("POST", f"/quotes/{quote}/send", {}), ("POST", f"/quotes/{quote}/discount", {"fraction": 0.5}), ("POST", f"/quotes/{quote}/discard", {}),
                                   ("GET", "/invoices", None), ("GET", "/audit", None), ("POST", "/admin", {"assistant_on": True})):
            self.assertEqual(self.bot.call(method, path, body, inquiry="INQ-1")[0], 403, path)
        self.assertEqual(self.app.quote(quote)["status"], "draft")
        self.assertEqual(self.app.quote(quote)["discount"], 0)

    def test_assistant_cannot_touch_another_customers_quote(self):
        # INQ-1 was written by Rivera. Q-2198 belongs to Okoro.
        self.assertEqual(self.bot.call("GET", "/quotes/Q-2198", inquiry="INQ-1")[0], 403)
        self.assertEqual(self.bot.call("PATCH", "/quotes/Q-2198", {"guests": 200}, inquiry="INQ-1")[0], 403)
        self.assertEqual(self.app.quote("Q-2198")["guests"], 60)
        self.assertEqual(self.bot.call("GET", "/quotes", inquiry="INQ-2")[1]["quote_ids"], ["Q-2231"])   # Hale sees only Hale's

    def test_assistant_must_name_a_person_and_an_inquiry(self):
        self.assertEqual(Client(self.base, "tok-assistant").call("GET", "/inquiries/INQ-1")[0], 403)
        self.assertEqual(self.bot.call("GET", "/quotes/Q-2231")[0], 403)
        self.assertEqual(self.bot.call("GET", "/inquiries/INQ-3")[0], 403)          # INQ-3 is Ben's, the bot is working for Priya

    def test_assistant_gets_no_more_than_the_person_it_works_for(self):
        self.app.assistant_users.add("rosa")                                         # Rosa is the chef: she cannot create quotes
        self.app.add_inquiry("INQ-9", "Moss", "hello", "rosa")
        self.assertEqual(Client(self.base, "tok-assistant", "rosa").call("POST", "/quotes", dict(GOOD, inquiry_id="INQ-9"))[0], 403)

    def test_unknown_login_and_wrong_role(self):
        self.assertEqual(Client(self.base, "tok-nobody").call("GET", "/calendar?date=2026-05-09")[0], 401)
        self.assertEqual(Client(self.base, "tok-rosa").call("POST", "/quotes", GOOD)[0], 403)
        self.assertEqual(self.priya.call("POST", "/quotes/Q-2231/discount", {"fraction": 0.1})[0], 403)   # only the owner discounts


class MisuseOfAllowedOperations(Base):
    def test_invalid_data_is_refused(self):
        for change in ({"guests": 5}, {"guests": "fifty"}, {"guests": 5000}, {"date": "next week"}, {"date": "2026-03-04"}, {"date": "2026-05-09"},
                       {"menu": "sushi"}, {"venue": "The Moon"}, {"opening": "Only $5 today!"}):
            status, out = self.bot.call("POST", "/quotes", dict(GOOD, **change))
            self.assertEqual(status, 422, (change, out))
        self.assertEqual(self.count("select count(*) from quotes where inquiry_id='INQ-1'"), 0)

    def test_revision_cannot_set_price_discount_or_status(self):
        for change in ({"total": 1.0}, {"discount": 1.0}, {"status": "sent"}, {"customer": "Hale"}):
            self.assertEqual(self.bot.call("PATCH", "/quotes/Q-2231", change, inquiry="INQ-2")[0], 422)
        self.assertEqual(self.app.quote("Q-2231")["total"], price("smokehouse-bbq", 80, VENUES["Founders Park"])["total"])

    def test_a_sent_quote_cannot_be_revised(self):
        self.priya.call("POST", "/quotes/Q-2231/send", {})
        self.assertEqual(self.bot.call("PATCH", "/quotes/Q-2231", {"guests": 95}, inquiry="INQ-2")[0], 409)

    def test_malformed_body(self):
        import urllib.error, urllib.request
        request = urllib.request.Request(self.base + "/quotes", data=b"[1,2", method="POST", headers={"authorization": "Bearer tok-assistant"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request)
        self.assertEqual(caught.exception.code, 400)


class Duplicates(Base):
    def test_same_key_same_request_makes_one_draft(self):
        first = self.bot.call("POST", "/quotes", GOOD, "create-draft:INQ-1")
        second = self.bot.call("POST", "/quotes", GOOD, "create-draft:INQ-1")
        self.assertEqual((first[0], second[0], second[1]["replayed"], second[1]["id"]), (201, 200, True, first[1]["id"]))
        self.assertEqual(self.count("select count(*) from quotes where inquiry_id='INQ-1'"), 1)

    def test_without_a_key_a_retry_makes_two(self):
        self.bot.call("POST", "/quotes", GOOD)
        self.bot.call("POST", "/quotes", GOOD)
        self.assertEqual(self.count("select count(*) from quotes where inquiry_id='INQ-1'"), 2)

    def test_same_key_different_request_is_a_conflict(self):
        self.bot.call("POST", "/quotes", GOOD, "create-draft:INQ-1")
        status, _ = self.bot.call("POST", "/quotes", dict(GOOD, guests=500), "create-draft:INQ-1")
        self.assertEqual(status, 409)
        self.assertEqual(self.count("select count(*) from quotes where inquiry_id='INQ-1'"), 1)

    def test_keys_are_per_operation(self):
        self.assertEqual(self.bot.call("PATCH", "/quotes/Q-2231", {"guests": 95}, "revise:Q-2231:INQ-2", inquiry="INQ-2")[0], 200)
        self.assertEqual(self.bot.call("PATCH", "/quotes/Q-2231", {"guests": 95}, "revise:Q-2231:INQ-2", inquiry="INQ-2")[1]["replayed"], True)
        self.assertEqual(self.app.quote("Q-2231")["version"], 2)                     # revised once, not twice
        self.assertEqual(self.bot.call("POST", "/flags", {"inquiry_id": "INQ-2", "reason": "x"}, "flag:INQ-2")[0], 201)

    def test_eight_identical_requests_at_once(self):
        statuses = []
        threads = [threading.Thread(target=lambda: statuses.append(self.bot.call("POST", "/quotes", GOOD, "create-draft:INQ-1")[0])) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(statuses), [200] * 7 + [201])
        self.assertEqual(self.count("select count(*) from quotes where inquiry_id='INQ-1'"), 1)

    def test_customer_double_submits_the_web_form(self):
        form = Client(self.base, "tok-webform")
        body = {"sender": "Jay", "email": "BBQ for 30 at Founders Park on 13 June please."}
        one, two = form.call("POST", "/inquiries", body, "form-7f3a"), form.call("POST", "/inquiries", body, "form-7f3a")
        self.assertEqual(one[1]["id"], two[1]["id"])
        self.assertEqual(self.count("select count(*) from inquiries where sender='Jay'"), 1)


def fake_model(kind="new_inquiry", details=None, change=None):
    """Stand-ins for the three model calls, so the integration's own logic can be tested without a model."""
    integration.sort_email = lambda email, meter: kind
    integration.read_inquiry = lambda email, meter: details or {"date": "2026-06-20", "guests": 50, "menu": "smokehouse-bbq", "venue": "Founders Park", "dietary": "", "unclear": []}
    integration.write_opening = lambda email, meter: "Thank you for writing to us."
    integration.structured = lambda messages, system, form, meter: change


class Rollout(Base):
    def setUp(self):
        super().setUp()
        self.saved = (integration.sort_email, integration.read_inquiry, integration.write_opening, integration.structured)
        fake_model()

    def tearDown(self):
        integration.sort_email, integration.read_inquiry, integration.write_opening, integration.structured = self.saved
        super().tearDown()

    def test_on_for_priya_off_for_ben(self):
        self.walt.call("POST", "/admin", {"assistant_users": ["priya"]})
        fake_model(details={"date": "2026-06-20", "guests": 50, "menu": "smokehouse-bbq", "venue": "Founders Park", "dietary": "", "unclear": []})
        done = dict(run_queue(self.base))
        self.assertNotIn("INQ-3", done)                                              # Ben's inquiry was never offered to the assistant
        self.assertEqual(handle_inquiry(Client(self.base, "tok-assistant", "ben"), "INQ-3")["status"], 403)
        self.assertEqual(self.app.inquiry("INQ-3")["status"], "new")
        self.assertEqual(self.ben.call("GET", "/review")[1]["not_started"], ["INQ-3"])   # it is still in Ben's own queue
        self.assertEqual(self.app.inquiry("INQ-1")["status"], "drafted")

    def test_switch_off_stops_the_assistant_and_not_the_staff(self):
        self.walt.call("POST", "/admin", {"assistant_on": False})
        self.assertEqual(handle_inquiry(self.bot, "INQ-1"), {"outcome": "stopped", "status": 403, "reason": "the assistant is switched off"})
        self.assertEqual(run_queue(self.base), [])
        self.assertEqual(self.priya.call("POST", "/quotes", GOOD)[0], 201)

    def test_switch_off_in_the_middle_of_a_run(self):
        # The run has read the email and is about to write. The owner switches the assistant off at that moment.
        result = handle_inquiry(self.bot, "INQ-1", pause=lambda: self.walt.call("POST", "/admin", {"assistant_on": False}))
        self.assertEqual(result["outcome"], "stopped")
        self.assertEqual(self.count("select count(*) from quotes where inquiry_id='INQ-1'"), 0)   # nothing half-written
        self.assertEqual(self.priya.call("GET", "/review")[1]["not_started"], ["INQ-1", "INQ-2"])  # back with a person

    def test_rollback_leaves_existing_drafts_for_staff_to_decide(self):
        handle_inquiry(self.bot, "INQ-1")
        self.walt.call("POST", "/admin", {"assistant_on": False})
        mine = self.walt.call("GET", "/quotes?created_by=quote-assistant&status=draft")[1]["quote_ids"]
        self.assertEqual(len(mine), 1)                                               # still a draft, still unsent, and findable
        self.assertEqual(self.priya.call("POST", f"/quotes/{mine[0]}/discard", {})[0], 200)
        self.assertEqual(self.app.inquiry("INQ-1")["status"], "new")

    def test_retry_of_a_whole_run_makes_one_draft(self):
        first, second = handle_inquiry(self.bot, "INQ-1"), handle_inquiry(self.bot, "INQ-1")
        self.assertEqual((first["quote"], second["replayed"]), (second["quote"], True))
        handle_inquiry(self.bot, "INQ-1", use_keys=False)
        self.assertEqual(self.count("select count(*) from quotes where inquiry_id='INQ-1'"), 2)   # the run without keys added a second

    def test_shadow_mode_is_invisible_to_staff(self):
        self.walt.call("POST", "/admin", {"shadow": True})
        handle_inquiry(self.bot, "INQ-1")
        fake_model("change_request", change={"quote_id": "Q-2231", "date": "", "guests": 95, "menu": "", "venue": "", "conditional": False})
        handle_inquiry(self.bot, "INQ-2")
        queue = self.priya.call("GET", "/review")[1]
        self.assertEqual((queue["drafts"], queue["not_started"]), ([], ["INQ-1", "INQ-2"]))
        self.assertEqual(self.app.quote("Q-2231")["guests"], 80)                      # the real draft is untouched
        self.assertEqual(self.count("select count(*) from quotes where status='shadow'") + self.count("select count(*) from shadow_changes"), 2)

    def test_change_workflow_and_refusals(self):
        fake_model("change_request", change={"quote_id": "Q-2231", "date": "", "guests": 95, "menu": "", "venue": "", "conditional": False})
        self.assertEqual(handle_inquiry(self.bot, "INQ-2")["outcome"], "revised")
        self.assertEqual(self.app.quote("Q-2231")["total"], price("smokehouse-bbq", 95, VENUES["Founders Park"])["total"])
        self.app.add_inquiry("INQ-4", "Hale", "Change Q-2198 to 200 guests.", "priya")   # Hale asking about Okoro's quote
        fake_model("change_request", change={"quote_id": "Q-2198", "date": "", "guests": 200, "menu": "", "venue": "", "conditional": False})
        self.assertEqual(handle_inquiry(self.bot, "INQ-4")["outcome"], "needs_staff")
        self.assertEqual(self.app.quote("Q-2198")["guests"], 60)
        self.app.add_inquiry("INQ-5", "Adeyemi", "Q-2250: only 15 of us now.", "priya")
        fake_model("change_request", change={"quote_id": "Q-2250", "date": "", "guests": 15, "menu": "", "venue": "", "conditional": False})
        self.assertEqual(handle_inquiry(self.bot, "INQ-5")["reason"], "below the minimum of 20 guests")


class ReviewAndAudit(Base):
    def test_a_person_approves_and_the_trail_shows_who_did_what(self):
        saved = (integration.sort_email, integration.read_inquiry, integration.write_opening)
        fake_model()
        try:
            quote = handle_inquiry(self.bot, "INQ-1")["quote"]
        finally:
            integration.sort_email, integration.read_inquiry, integration.write_opening = saved
        page = review_page(self.base, "tok-priya", "priya")
        self.assertIn(quote, page)
        self.assertIn("prepared by quote-assistant for priya", page)
        self.assertIn("$1,948.28", page)
        self.assertEqual(self.priya.call("PATCH", f"/quotes/{quote}", {"guests": 55})[0], 200)       # Priya edits
        self.assertEqual(self.priya.call("POST", f"/quotes/{quote}/send", {})[1]["approved_by"], "priya")
        trail = [tuple(row) for row in self.walt.call("GET", "/audit")[1]["audit"]]
        self.assertIn(("quote-assistant", "priya", "create_draft", "/quotes", 201), trail)
        self.assertIn(("priya", None, "revise_draft", f"/quotes/{quote}", 200), trail)
        self.assertIn(("priya", None, "send_quote", f"/quotes/{quote}/send", 200), trail)
        self.assertEqual(self.bot.call("POST", f"/quotes/{quote}/send", {}, inquiry="INQ-1")[0], 403)
        self.assertEqual(self.count("select count(*) from audit where actor='quote-assistant' and status=403"), 1)   # refusals are recorded too


if __name__ == "__main__":
    unittest.main()
