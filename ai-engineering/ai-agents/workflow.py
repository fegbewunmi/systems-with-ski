"""The same job with no agent. Code decides the steps; the model only writes the reply.

    python workflow.py
"""
import json
import time

import services
from agent import QUESTION, call_model


def missing_parcel_workflow(order_id, question=QUESTION, carrier=None):
    t = time.time()
    order = services.get_order(order_id)                                   # step 1, always
    delivery = (carrier or services.Carrier()).lookup(order["tracking_no"])  # step 2, always
    reply = call_model([{"role": "user", "content": f"Customer question: {question}\nOrder record: {json.dumps(order)}\nCarrier record: {json.dumps(delivery)}\n"
                                                    "Write a short reply to the customer using only these records."}],
                       system="You write short, accurate customer support replies for Sole Street.", tools=None)   # step 3: the wording
    text = "".join(b["text"] for b in reply["content"] if b["type"] == "text").strip()
    return {"answer": text, "model_calls": 1, "service_attempts": 2, "input_tokens": reply["usage"]["input_tokens"],
            "output_tokens": reply["usage"]["output_tokens"], "seconds": round(time.time() - t, 2)}


if __name__ == "__main__":
    print(json.dumps(missing_parcel_workflow("A-1042"), indent=2))
