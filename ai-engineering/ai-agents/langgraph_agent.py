"""The same agent as a LangGraph graph, with saved state, a pause for approval and a resume after a crash.

    python langgraph_agent.py run        # the missing-parcel question, same loop as agent.py
    python langgraph_agent.py approve    # a refund that pauses for a person, then continues
    python langgraph_agent.py crash      # the process dies mid-run; a new process picks the run up

LangGraph does not need LangChain. The nodes below call the same call_model() and Harness as agent.py.
Checkpointing is something you switch on: compile the graph with a checkpointer and pass a thread id.
"""
import json
import os
import sqlite3
import subprocess
import sys
from typing import Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

import agent
from agent import FALLBACK, Harness

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "checkpoints.sqlite")
MAX_STEPS = 6
harness = Harness()
calls_in_this_process = [0]


class State(TypedDict):
    messages: list
    model_calls: int
    answer: Optional[str]


def model_node(state: State):
    """DECIDE. One model call."""
    calls_in_this_process[0] += 1
    reply = agent.call_model(state["messages"])
    wants_tools = any(b["type"] == "tool_use" for b in reply["content"])
    text = "".join(b["text"] for b in reply["content"] if b["type"] == "text").strip()
    return {"messages": state["messages"] + [{"role": "assistant", "content": reply["content"]}],
            "model_calls": state["model_calls"] + 1, "answer": None if wants_tools else text}


def tools_node(state: State):
    """ACT and OBSERVE. Runs every tool the model asked for and adds the results to the messages."""
    results = []
    for r in [b for b in state["messages"][-1]["content"] if b["type"] == "tool_use"]:
        if r["name"] == "refund_order" and r["input"].get("amount", 0) > Harness.APPROVAL_OVER:
            decision = interrupt({"needs_approval": "refund", **r["input"]})     # the run stops here until a person answers
            harness.approver = lambda order_id, amount: decision == "approve"
        if os.environ.get("CRASH_IN_TOOLS") and state["model_calls"] == 1:
            os._exit(1)                                                          # the process dies before this step is saved
        out, is_error, _ = harness.run_tool(r["name"], r["input"])
        results.append({"type": "tool_result", "tool_use_id": r["id"], "content": json.dumps(out), "is_error": is_error})
    return {"messages": state["messages"] + [{"role": "user", "content": results}]}


def fallback_node(state: State):
    return {"answer": FALLBACK.format(ticket=harness.escalate({"reason": "step limit"})["ticket"])}


def after_model(state: State):
    if state["answer"] is not None:
        return END
    return "fallback" if state["model_calls"] >= MAX_STEPS else "tools"


def build(checkpointer):
    g = StateGraph(State)
    g.add_node("model", model_node)
    g.add_node("tools", tools_node)
    g.add_node("fallback", fallback_node)
    g.add_edge(START, "model")
    g.add_conditional_edges("model", after_model, ["tools", "fallback", END])
    g.add_edge("tools", "model")
    g.add_edge("fallback", END)
    return g.compile(checkpointer=checkpointer)


def open_graph():
    return build(SqliteSaver(sqlite3.connect(DB, check_same_thread=False)))


def start(question):
    return {"messages": [{"role": "user", "content": question}], "model_calls": 0, "answer": None}


def demo_run():
    graph, cfg = open_graph(), {"configurable": {"thread_id": "run-demo"}}
    out = graph.invoke(start(agent.QUESTION), cfg)
    print(f"model calls: {out['model_calls']}\nanswer: {out['answer']}")
    return {"model_calls": out["model_calls"], "answer": out["answer"], "checkpoints_saved": len(list(graph.get_state_history(cfg)))}


def demo_approve():
    graph, cfg = open_graph(), {"configurable": {"thread_id": "approve-demo"}}
    q = "My return for order A-0990 reached your warehouse two days ago. Can I have my refund now?"
    out = graph.invoke(start(q), cfg)
    paused = out.get("__interrupt__")
    snapshot = graph.get_state(cfg)
    print(f"paused: {bool(paused)} | waiting at: {snapshot.next} | asked: {paused[0].value if paused else None}")
    print(f"refunds paid while paused: {len(harness.payments.refunds)}")
    result = {"paused_for_approval": bool(paused), "waiting_at": list(snapshot.next), "request": paused[0].value if paused else None,
              "refunds_paid_while_paused": len(harness.payments.refunds), "model_calls_before_pause": snapshot.values["model_calls"]}
    if paused:
        out = graph.invoke(Command(resume="approve"), cfg)                        # a person said yes
        print(f"after approval: refunds paid {len(harness.payments.refunds)} | answer: {out['answer']}")
        result.update({"refunds_paid_after_approval": len(harness.payments.refunds), "model_calls_total": out["model_calls"], "answer": out["answer"]})
    return result


def demo_crash():
    cfg = {"configurable": {"thread_id": "crash-demo"}}
    code = subprocess.run([sys.executable, __file__, "_crash_child"], env={**os.environ, "CRASH_IN_TOOLS": "1"}).returncode
    graph = open_graph()
    saved = graph.get_state(cfg)
    print(f"first process exited with code {code} | saved state: {saved.values['model_calls']} model call done, next step: {saved.next}")
    out = graph.invoke(None, cfg)                                                 # None = carry on from the last checkpoint
    print(f"resumed: model calls in total {out['model_calls']}, made after the restart {calls_in_this_process[0]}\nanswer: {out['answer']}")
    return {"first_process_exit_code": code, "model_calls_saved_before_crash": saved.values["model_calls"], "next_step_at_restart": list(saved.next),
            "model_calls_total": out["model_calls"], "model_calls_after_restart": calls_in_this_process[0], "answer": out["answer"]}


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "run"
    if what == "_crash_child":
        # durability="sync": each step is written to disk before the next one starts
        open_graph().invoke(start(agent.QUESTION), {"configurable": {"thread_id": "crash-demo"}}, durability="sync")
    else:
        if os.path.exists(DB) and what != "_crash_child":
            os.remove(DB)
        res = {"run": demo_run, "approve": demo_approve, "crash": demo_crash}[what]()
        path = os.path.join(HERE, "langgraph_results.json")
        allr = json.load(open(path)) if os.path.exists(path) else {}
        allr[what] = res
        json.dump(allr, open(path, "w"), indent=2)
