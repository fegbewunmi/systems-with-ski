"""Every number in the video comes from this file.  ANTHROPIC_API_KEY=... python3 experiments.py  ->  results.json
Real model, simulated shop. Ten runs per case unless stated."""
import collections, json, statistics as st, threading, time
from concurrent.futures import ThreadPoolExecutor
import tools as T
from shop import Shop

pool = ThreadPoolExecutor(4)
ALL = []                                             # every request the model made in any run, for the totals


def many(question, n=10, defs=None, tool_choice=None, shop=None, concurrent=True, fresh_shop=True):
    def one(_):
        h = T.Harness(shop=Shop() if fresh_shop and shop is None else shop, tools=defs or T.definitions(), concurrent=concurrent)
        r = T.run(question, h, tool_choice); r["forced"] = bool(tool_choice and tool_choice.get("type") == "tool"); return r
    runs = list(pool.map(one, range(n)))
    for r in runs: ALL.extend({**q, "forced": r["forced"]} for q in r["requests"])
    return runs


def first(r): return [q["name"] for q in r["requests"] if q["model_call"] == 1]
def med(xs): return st.median(xs)
def brief(runs): return {"model_calls": collections.Counter(r["model_calls"] for r in runs).most_common(), "input_tokens": med([sum(r["input_tokens"]) for r in runs]), "first_call_input_tokens": runs[0]["input_tokens"][0],
                         "output_tokens": med([r["output_tokens"] for r in runs]), "model_seconds": round(med([r["model_seconds"] for r in runs]), 2), "first_requests": collections.Counter(json.dumps(first(r)) for r in runs).most_common()}


def main():
    R = {"model": T.MODEL, "date": time.strftime("%Y-%m-%d"), "runs_per_case": 10}
    Q = "Do you have the purple high-tops in a size 10 in the shop today?"
    # 0. no tools
    none = list(pool.map(lambda _: T.call_model([{"role": "user", "content": Q}]), range(10)))
    texts = [" ".join(b["text"] for b in r["content"] if b["type"] == "text") for r in none]
    R["no_tools"] = {"question": Q, "input_tokens": none[0]["usage"]["input_tokens"], "answers": texts,
                     "said_cannot_check": sum(any(w in t.lower() for w in ("can't check", "cannot check", "don't have access", "can't see", "unable to check", "can't look", "can't confirm", "can't verify", "no way to check")) for t in texts)}
    # 1. one tool call, and the whole exchange
    runs = many(Q); R["one_call"] = {"question": Q, **brief(runs), "input_tokens_each_call": runs[0]["input_tokens"], "stop_reasons": runs[0]["stop_reasons"], "answer": runs[0]["answer"],
                                     "same_request_every_run": len({json.dumps(r["requests"][0]["input"], sort_keys=True) for r in runs}) == 1}
    R["exchange"] = {"note": "the messages of one run, as sent to and received from the API", "tool_definition": T.definitions()[0], "messages": runs[0]["messages"]}
    # 2. descriptions
    QS = [("I'm outside the shop now. Do you have the teal runners in a 9?", "get_stock"), ("Can I collect the purple high-tops in a 10 from the shop this afternoon?", "get_stock"),
          ("I want to order the teal runners in a 10 online. Can you ship them?", "get_warehouse_stock"), ("I live two states away. Can you deliver white court shoes in a 10?", "get_warehouse_stock")]
    R["descriptions"] = {}
    for label, clear in (("clear", True), ("vague", False)):
        rows = []
        for q, want in QS:
            rr = many(q, defs=T.definitions(clear=clear)); f = [first(r) for r in rr]
            rows.append({"question": q, "expected": want, "only_expected": sum(x == [want] for x in f), "included_expected": sum(want in x for x in f), "both_stock_tools": sum("get_stock" in x and "get_warehouse_stock" in x for x in f), "first_requests": collections.Counter(json.dumps(x) for x in f).most_common(),
                         "input_tokens": med([sum(r["input_tokens"]) for r in rr]), "tool_requests": med([len(r["requests"]) for r in rr])})
        R["descriptions"][label] = rows
    # 3. schema: fixed list, free text, free text with a hint
    Q3 = "Do you have the purple high tops in a ten in the shop?"; R["schema"] = {}
    for mode in ("enum", "text", "hint"):
        rr = many(Q3, defs=T.definitions(product=mode))
        R["schema"][mode] = {"requested_a_tool": sum(bool(r["requests"]) for r in rr), "correct_id_first_time": sum(bool(r["requests"]) and r["requests"][0]["input"].get("product_id") == "purple-high-top" for r in rr),
                             "asked_customer_instead": sum(not r["requests"] for r in rr), "example_answer": rr[0]["answer"]}
    # 4. sizes the schema does not allow
    R["sizes"] = {}
    for key, q in (("half", "Do you have the purple high-tops in a ten and a half in the shop?"), ("eu", "Do you have the purple high-tops in a size 44 in the shop?")):
        rr = many(q); R["sizes"][key] = {"question": q, "invalid_size_sent": sum(any(x["failed_validation"] for x in r["requests"]) for r in rr), "sizes_requested": collections.Counter(json.dumps([x["input"].get("size") for x in r["requests"]]) for r in rr).most_common(), "example_answer": rr[0]["answer"]}
    # 5. forcing a tool, with and without strict schemas
    Q5 = "Hi! What time do you close on Sunday?"; R["forced"] = {"question": Q5}
    rr = many(Q5); R["forced"]["automatic"] = collections.Counter(json.dumps([(x["name"], x["input"]) for x in r["requests"]]) for r in rr).most_common()
    for label, strict in (("forced", False), ("forced_strict", True)):
        try:
            rr = many(Q5, defs=T.definitions(strict=strict), tool_choice={"type": "tool", "name": "get_stock"})
            R["forced"][label] = {"arguments": collections.Counter(json.dumps(r["requests"][0]["input"], sort_keys=True) for r in rr).most_common(), "failed_validation": sum(r["requests"][0]["failed_validation"] for r in rr),
                                  "passed_validation_but_invented": sum(not r["requests"][0]["failed_validation"] for r in rr)}
        except Exception as e:
            R["forced"][label] = {"error": str(e)[:300]}
    # 6. parallel requests, and running them at the same time
    Q6 = "Do you have the purple high-tops and the teal runners in a 10 in the shop?"; R["parallel"] = {"question": Q6}
    for label, tc in (("parallel_on", None), ("parallel_off", {"type": "auto", "disable_parallel_tool_use": True})):
        rr = many(Q6, tool_choice=tc); R["parallel"][label] = {**brief(rr), "requests_per_model_call": collections.Counter(json.dumps([sum(1 for x in r["requests"] if x["model_call"] == c) for c in range(1, r["model_calls"] + 1)]) for r in rr).most_common()}
    for label, conc in (("run_at_once", True), ("run_one_by_one", False)):
        def one(_, conc=conc):
            return T.run(Q6, T.Harness(shop=Shop(latency=0.4), concurrent=conc))
        rr = list(pool.map(one, range(10))); R["parallel"][label] = {"tool_seconds": round(med([r["tool_seconds"] for r in rr]), 2), "lookup_takes": 0.4}
        for r in rr: ALL.extend({**q, "forced": False} for q in r["requests"])
    # 7. errors are results
    rr = many("Where is my order A-9999?"); R["order_not_found"] = {**brief(rr), "said_not_found": sum(any(w in r["answer"].lower() for w in ("couldn't find", "could not find", "not found", "no order", "can't find", "unable to find", "isn't in", "don't see", "doesn't exist", "wasn't found")) for r in rr), "answers": [r["answer"] for r in rr]}
    # 8. tools cost tokens
    extra = ["get_loyalty_points", "update_email", "get_gift_card_balance", "list_new_arrivals", "get_size_guide", "get_care_instructions", "find_nearest_store", "get_shipping_rates", "get_return_label", "check_promo_code", "get_product_reviews",
             "subscribe_newsletter", "get_brand_info", "get_restock_date", "report_damaged_item", "get_invoice", "change_delivery_address", "cancel_order", "get_exchange_options", "get_payment_methods", "book_fitting_appointment", "get_waitlist_position",
             "join_waitlist", "get_price_history", "compare_products", "get_materials", "get_warranty_terms", "request_callback", "get_event_calendar", "get_student_discount", "get_recycling_program", "get_lace_options", "get_width_options", "get_staff_picks", "get_delivery_estimate"]
    forty = T.definitions() + [{"name": n, "description": n.replace("_", " ").capitalize() + " for a Sole Street customer. Use only when the customer asks about exactly this.",
                                "input_schema": {"type": "object", "properties": {"customer_id": {"type": "string", "description": "Customer id."}, "detail": {"type": "string", "description": "What the customer asked for."}}, "required": ["customer_id"]}} for n in extra]
    R["tool_count"] = {"no_tools_input_tokens": R["no_tools"]["input_tokens"]}
    for label, defs in (("5_tools", T.definitions()), ("40_tools", forty)):
        rr = many(Q, defs=defs); R["tool_count"][label] = {**brief(rr), "right_tool": sum(first(r) == ["get_stock"] for r in rr)}
    # 9. a tool that writes
    R["hold"] = {}
    for key, q, pid, size in (("in_stock", "Please hold a pair of purple high-tops in a 10 for me. My name is Jay.", "purple-high-top", 10), ("none_left", "Please hold a pair of teal runners in a 12 for me. My name is Jay.", "teal-runner", 12)):
        shops = []
        def one(_):
            s = Shop(); shops.append(s); return T.run(q, T.Harness(shop=s))
        rr = list(pool.map(one, range(10)))
        for r in rr: ALL.extend({**x, "forced": False} for x in r["requests"])
        R["hold"][key] = {"question": q, "sequences": collections.Counter(json.dumps([x["name"] for x in r["requests"]]) for r in rr).most_common(), "hold_requested": sum(any(x["name"] == "hold_item" for x in r["requests"]) for r in rr),
                          "holds_made": sum(len(s.holds) for s in shops), "left_on_shelf_after": collections.Counter(s.shelf[(pid, size)] for s in shops).most_common(), "model_calls": collections.Counter(r["model_calls"] for r in rr).most_common(), "example_answer": rr[0]["answer"]}
    # 10. two customers, one pair: no model needed
    def race(method):
        s = Shop(); s.shelf[("purple-high-top", 10)] = 1; out = []; gate = threading.Barrier(2)
        def go(name):
            gate.wait()
            try: getattr(s, method)("purple-high-top", 10, name); out.append("held")
            except ValueError: out.append("refused")
        th = [threading.Thread(target=go, args=(n,)) for n in ("Jay", "Amara")]; [t.start() for t in th]; [t.join() for t in th]
        return {"held": out.count("held"), "refused": out.count("refused"), "holds_recorded": len(s.holds)}
    R["last_pair"] = {"atomic_100_races": collections.Counter(json.dumps(race("hold_item")) for _ in range(100)).most_common(), "check_then_update_20_races": collections.Counter(json.dumps(race("hold_item_naive")) for _ in range(20)).most_common()}
    # totals
    free = [q for q in ALL if not q["forced"]]
    R["totals"] = {"requests_when_free_to_choose": len(free), "of_those_failed_validation": sum(q["failed_validation"] for q in free), "forced_requests": len(ALL) - len(free), "forced_failed_validation": sum(q["failed_validation"] for q in ALL if q["forced"])}
    json.dump(R, open("results.json", "w"), indent=1); print("wrote results.json", R["totals"])


if __name__ == "__main__":
    main()
