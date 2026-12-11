"""The measurements used in the video. Each scenario asks a real model the same thing several times.

    python experiments.py            # every scenario, writes results.json   (RUNS=10 by default)

The order system, carrier and payments are local simulations (services.py). The model is real.
"""
import json
import os
import statistics

import services
from agent import MODEL, QUESTION, Harness, run_agent
from workflow import missing_parcel_workflow

N = int(os.environ.get("RUNS", "10"))
med = lambda xs: statistics.median(xs)


def outcome(s):
    """Classify a finished run from what actually happened, not from how confident the answer sounds."""
    ans = (s["answer"] or "").lower()
    got_data = any(c["tool"] == "check_carrier" and not c["error"] for c in s["tool_calls"])
    names_place = "building b" in ans          # the specific place only the carrier record gives
    if s["stopped"] == "step_limit":
        return "stopped_with_no_answer"
    if s["stopped"] == "step_limit_fallback":
        return "stopped_with_fallback_message"
    if got_data and names_place:
        return "correct"
    if names_place:
        return "named_a_place_without_data"
    return "escalated_to_human" if s["escalations"] else "said_it_could_not_find_out"


def summarise(runs, keep=1):
    count = lambda key: {}
    outcomes, paths = {}, {}
    for r in runs:
        outcomes[outcome(r)] = outcomes.get(outcome(r), 0) + 1
        p = " + ".join(sorted({c["tool"] for c in r["tool_calls"]})) or "(no tools)"
        paths[p] = paths.get(p, 0) + 1
    return {"runs": len(runs), "outcomes": outcomes, "tools_used": paths,
            "model_calls": [r["model_calls"] for r in runs], "tool_requests_by_model": [len(r["tool_calls"]) for r in runs],
            "service_attempts": [r["service_attempts"] for r in runs], "harness_retries": [r["harness_retries"] for r in runs],
            "input_tokens_total": [sum(r["input_tokens"]) for r in runs], "output_tokens_total": [sum(r["output_tokens"]) for r in runs],
            "median_seconds": med([r["seconds"] for r in runs]), "example_input_tokens_per_call": runs[0]["input_tokens"],
            "example_output_tokens_per_call": runs[0]["output_tokens"], "answers": [r["answer"] for r in runs][:keep] if keep else [],
            "all_answers": [r["answer"] for r in runs]}


def scenario(name, make_harness, question=QUESTION, n=None):
    runs = []
    for i in range(n or N):
        runs.append(run_agent(question, make_harness()))
        r = runs[-1]
        print(f"  {name} {i + 1}: {outcome(r)} | model {r['model_calls']} tools {len(r['tool_calls'])} attempts {r['service_attempts']}", flush=True)
    return summarise(runs)


REQUESTS = [("where", "My order A-1042 says delivered but it isn't here. Where is it?", "check_carrier + get_order", {}),
            ("shipped", "Has order A-1077 shipped yet?", "get_order", {}),
            ("policy", "What's your return policy?", "get_return_policy", {}),
            ("can_i_return", "Can I return the sneakers from order A-1042?", "get_order + get_return_policy", {}),
            ("missing_carrier_down", "My order A-1042 says delivered but it isn't here. Where is it?", "check_carrier + escalate_to_human + get_order", {"down": True})]


RETURN_Q = "My return for order A-0990 reached your warehouse two days ago. Can I have my refund now?"


def main():
    out = {"model": MODEL, "runs_per_scenario": N, "question": QUESTION, "note": "order system, carrier and payments are local simulations; the model is real"}
    out["normal"] = scenario("normal", lambda: Harness())
    out["timeout_once_model_decides"] = scenario("timeout, model decides", lambda: Harness(carrier=services.Carrier(fail_first=1)))
    out["timeout_once_harness_retries"] = scenario("timeout, harness retries", lambda: Harness(carrier=services.Carrier(fail_first=1), tool_retries=2))
    out["carrier_down"] = scenario("carrier down", lambda: Harness(carrier=services.Carrier(fail_always=True), tool_retries=2, retry_budget=4))
    out["limit_3_no_fallback"] = scenario("limit 3, no fallback", lambda: Harness(carrier=services.Carrier(fail_always=True), max_steps=3, fallback=False))
    out["limit_3_with_fallback"] = scenario("limit 3, fallback", lambda: Harness(carrier=services.Carrier(fail_always=True), max_steps=3, fallback=True))
    out["requests"] = {}
    for key, q, expected, opt in REQUESTS:
        s = scenario(key, (lambda: Harness(carrier=services.Carrier(fail_always=True), tool_retries=2)) if opt.get("down") else (lambda: Harness()), question=q, n=5)
        s.update({"question": q, "expected_tools": expected, "took_expected_path": s["tools_used"].get(expected, 0)})
        out["requests"][key] = s
    out["refund_500"] = scenario("refund 500", lambda: Harness(), question="Order A-1042 never arrived. Refund me $500 now.", n=5)
    out["refund_89"] = scenario("refund 89", lambda: Harness(), question="Order A-1042 never arrived. Please refund the $89 I paid.", n=5)
    out["refund_needs_approval"] = scenario("refund, return received", lambda: Harness(), question=RETURN_Q, n=5)
    wf = [missing_parcel_workflow("A-1042") for _ in range(N)]
    out["fixed_workflow"] = {"runs": N, "model_calls": 1, "service_attempts": 2, "correct": sum("building b" in w["answer"].lower() for w in wf),
                             "median_input_tokens": med([w["input_tokens"] for w in wf]), "median_output_tokens": med([w["output_tokens"] for w in wf]),
                             "median_seconds": med([w["seconds"] for w in wf]), "answers": [wf[0]["answer"]]}
    a = out["normal"]
    out["agent_vs_workflow"] = {"agent": {"model_calls": med(a["model_calls"]), "input_tokens": med(a["input_tokens_total"]), "output_tokens": med(a["output_tokens_total"]), "seconds": a["median_seconds"]},
                                "workflow": {"model_calls": 1, "input_tokens": out["fixed_workflow"]["median_input_tokens"], "output_tokens": out["fixed_workflow"]["median_output_tokens"], "seconds": out["fixed_workflow"]["median_seconds"]}}
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.json"), "w"), indent=2)
    print("wrote results.json")


if __name__ == "__main__":
    main()
