"""Both, with a router in front. The extended workflow takes every email it has a branch for.
Whatever it would have handed to a person goes to the agent first."""
from agent import run_agent
from llm import Meter, structured
from orders import Shop
import workflow as wf


def routed(email, shop: Shop):
    probe = Shop(shop.sender)                       # a scratch copy: let the workflow try without touching the real record
    reply, meter = wf.extended_workflow(email, probe)
    if ("escalate",) not in probe.actions:
        shop.actions.extend(probe.actions)
        return reply, meter, "workflow"
    reply, agent_meter, _ = run_agent(email, shop)
    for field in ("calls", "input_tokens", "output_tokens", "seconds", "tools"):
        setattr(meter, field, getattr(meter, field) + getattr(agent_meter, field))
    return reply, meter, "agent"
