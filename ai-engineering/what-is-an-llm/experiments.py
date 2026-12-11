"""Every number in the video comes from this file.  python3 experiments.py  ->  results.json"""
import collections, json, time
import torch
import llm

SENTENCE = "Sole Street's return policy: unworn sneakers can be returned within"
HANDBOOK = "Sole Street policy handbook, 2026. Returns: unworn items can be returned within 14 days. Customers pay return shipping.\n\n"
WRONG = HANDBOOK.replace("14 days", "45 days")
BOX = "Jay put the sneakers in the box. Amara put the hat in the bag. The sneakers are in the"
HAT = BOX.replace("The sneakers are in the", "The hat is in the")
QUESTION = "What is Sole Street's return policy for unworn sneakers? Answer in one sentence."


def number_after(prefix):
    """Numbers are two tokens here: a space, then the digits. Score the digits token."""
    tok, _ = llm.load(); ids = llm.encode(prefix)
    space = llm.next_token(ids)
    ids2 = torch.cat([ids, torch.tensor([[tok(" 14", add_special_tokens=False).input_ids[0]]])], 1)
    r = llm.next_token(ids2, top=6)
    return {"p_space_first": llm.p_of(space["probs"], " 14"), "top": r["top"], "p_14": llm.p_of(r["probs"], "14"), "p_30": llm.p_of(r["probs"], "30"), "p_45": llm.p_of(r["probs"], "45")}


def heads(text, words):
    pieces, last, probs = llm.attention(text); idx = {w: pieces.index(w) for w in words}
    out = {"tokens": pieces, "p": {w: llm.p_of(probs, w) for w in words}, "heads_total": last.shape[0] * last.shape[1],
           "heads_over_half": {w: int((last[:, :, i] > 0.5).sum()) for w, i in idx.items()}}
    w0 = words[0]; flat = last[:, :, idx[w0]]; L, H = divmod(int(flat.argmax()), flat.shape[1])
    out["clearest_head"] = {"layer": L + 1, "head": H + 1, "row": [(p, round(float(v), 3)) for p, v in zip(pieces, last[L, H])]}
    return out, last, idx


def main():
    t = time.time(); llm.load(); R = {"date": time.strftime("%Y-%m-%d"), "model": "Llama 3.2 1B Instruct (meta-llama/Llama-3.2-1B-Instruct), float32, CPU", "load_s": round(time.time() - t, 1), "facts": llm.facts()}
    R["tokens"] = {"sentence": SENTENCE, "pieces": llm.tokens(SENTENCE), "count": len(llm.tokens(SENTENCE))}
    ids = llm.encode(SENTENCE)
    R["first_step"] = llm.next_token(ids, top=6)["top"]
    R["no_context"] = number_after(SENTENCE)
    g = llm.generate(ids, 14); R["greedy"] = {"pieces": g["pieces"], "text": g["text"]}
    R["greedy_repeat_same"] = all(llm.generate(ids, 14)["text"] == g["text"] for _ in range(2))
    # KV cache: same output, less work
    R["kv_cache"] = {}
    for n in (20, 60):
        t = time.time(); a = llm.generate(ids, n, use_cache=False, stop_at_end=False); ta = time.time() - t
        t = time.time(); b = llm.generate(ids, n, use_cache=True, stop_at_end=False); tb = time.time() - t
        R["kv_cache"][str(n)] = {"without_s": round(ta, 2), "with_s": round(tb, 2), "same_text": a["text"] == b["text"], "prompt_tokens": int(ids.shape[1])}
    # temperature
    step2 = torch.cat([ids, torch.tensor([[llm.load()[0](" 14", add_special_tokens=False).input_ids[0]]])], 1)
    R["temperature_scores"] = {str(T): llm.next_token(step2, top=6, temperature=T)["top"] for T in (0.5, 0.7, 1.0, 1.3, 1.5)}
    r14 = llm.next_token(step2); i14 = llm.load()[0]("14", add_special_tokens=False).input_ids[0]
    R["no_context"]["logit_14"] = round(float(r14["logits"][i14]), 2)
    tok, model = llm.load(); wid = tok(" within", add_special_tokens=False).input_ids[0]; vec = model.get_input_embeddings().weight[wid]
    R["embedding_sample"] = {"token": " within", "id": wid, "length": int(vec.shape[0]), "first_8": [round(float(v), 4) for v in vec[:8]]}
    R["temperature_runs"] = {}
    for T in (0.0, 0.7, 1.3):
        outs = [llm.generate(ids, 6, temperature=T, seed=s)["text"] for s in range(20)]
        firsts = collections.Counter(o.split()[0] if o.split() else "" for o in outs)
        R["temperature_runs"][str(T)] = {"distinct": len(set(outs)), "first_number": firsts.most_common(), "outputs": outs}
    # attention
    a, last_a, idx = heads(BOX, [" box", " bag"]); b, last_b, idx_b = heads(HAT, [" bag", " box"])
    L, H = a["clearest_head"]["layer"] - 1, a["clearest_head"]["head"] - 1
    b["same_head_as_first"] = {"layer": L + 1, "head": H + 1, " box": round(float(last_b[L, H, idx_b[" box"]]), 3), " bag": round(float(last_b[L, H, idx_b[" bag"]]), 3)}
    R["attention"] = {"sneakers": {"prompt": BOX, **a}, "hat": {"prompt": HAT, **b}}
    # context
    R["with_context"] = number_after(HANDBOOK + SENTENCE); R["with_context"]["continuation"] = llm.generate(llm.encode(HANDBOOK + SENTENCE), 40)["text"]
    R["with_wrong_context"] = number_after(WRONG + SENTENCE); R["with_wrong_context"]["continuation"] = llm.generate(llm.encode(WRONG + SENTENCE), 20)["text"]
    # post-training: the same weights, with and without the chat format
    R["raw_vs_chat"] = {"question": QUESTION,
        "raw_completion": llm.generate(llm.encode(QUESTION), 50)["text"],
        "chat_format": llm.generate(llm.chat_ids(QUESTION), 70)["text"],
        "chat_format_with_handbook": llm.generate(llm.chat_ids(QUESTION, system="You are the Sole Street support assistant. " + HANDBOOK.strip()), 70)["text"],
        "chat_prompt_as_text": llm.load()[0].decode(llm.chat_ids(QUESTION)[0])}
    R["raw_vs_chat"]["pairs"] = {q: {"raw_completion": llm.generate(llm.encode(q), 40)["text"], "chat_format": llm.generate(llm.chat_ids(q), 60)["text"]} for q in ["Hi", "Can I return my sneakers?", "What is Sole Street's return policy?"]}
    R["sanity"] = llm.next_token(llm.encode("The capital of France is"), top=3)["top"]
    R["seconds_per_token_cached"] = round(R["kv_cache"]["60"]["with_s"] / 60, 3)
    json.dump(R, open("results.json", "w"), indent=1, ensure_ascii=False); print("wrote results.json")


if __name__ == "__main__":
    main()
