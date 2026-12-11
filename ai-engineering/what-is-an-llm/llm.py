"""What is an LLM? A real model, opened up.

Loads Llama 3.2 1B (instruction-tuned) and exposes the steps the video shows:
text -> tokens -> scores (logits) -> probabilities (softmax) -> pick one -> repeat.

Set LLM_MODEL to a local folder or a Hugging Face id. The default id is gated: accept
Meta's licence on its model page first. Needs about 5 GB of memory. No GPU required."""
import os, time
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL = os.environ.get("LLM_MODEL", "meta-llama/Llama-3.2-1B-Instruct")
_tok = _model = None


def load():
    global _tok, _model
    if _model is None:
        _tok = AutoTokenizer.from_pretrained(MODEL)
        # "eager" attention is slower but lets us read the attention weights
        _model = AutoModelForCausalLM.from_pretrained(MODEL, dtype=torch.float32, attn_implementation="eager", low_cpu_mem_usage=True)
        _model.eval()
    return _tok, _model


def facts():
    tok, model = load(); c = model.config
    return {"parameters": sum(p.numel() for p in model.parameters()), "layers": c.num_hidden_layers, "heads_per_layer": c.num_attention_heads,
            "numbers_per_token": c.hidden_size, "vocabulary": c.vocab_size}


# ---- 1. text -> tokens ---------------------------------------------------------------------
def tokens(text):
    """The pieces the model reads, and the number each one stands for."""
    tok, _ = load(); ids = tok(text, add_special_tokens=False).input_ids
    return [(tok.decode([i]), i) for i in ids]


def encode(text):
    tok, _ = load()
    return tok(text, return_tensors="pt").input_ids          # adds the begin-of-text token


# ---- 2. tokens -> a score for every token in the vocabulary ----------------------------------
@torch.no_grad()
def next_token(ids, top=6, temperature=1.0):
    """Logits are the raw scores. Softmax turns them into probabilities that add up to 1."""
    tok, model = load()
    logits = model(ids).logits[0, -1]                         # one score per vocabulary entry
    probs = torch.softmax(logits / temperature, dim=-1)
    best = torch.topk(probs, top)
    return {"logits": logits, "probs": probs,
            "top": [{"token": tok.decode([int(i)]), "logit": round(float(logits[i]), 2), "p": round(float(p), 4)} for p, i in zip(best.values, best.indices)]}


def p_of(probs, piece):
    tok, _ = load()
    return round(float(probs[tok(piece, add_special_tokens=False).input_ids[0]]), 4)


# ---- 3. the loop: pick one, add it, go again -------------------------------------------------
@torch.no_grad()
def generate(ids, n=20, temperature=0.0, seed=0, use_cache=True, stop_at_end=True):
    """Autoregressive generation written out by hand.

    use_cache=False runs the whole text through the model for every new token.
    use_cache=True keeps the attention keys and values already computed (the KV cache)
    and feeds in only the newest token. Same output, less work."""
    tok, model = load(); g = torch.Generator().manual_seed(seed)
    out, past, feed, full = [], None, ids, ids
    for _ in range(n):
        if use_cache:
            r = model(feed, past_key_values=past, use_cache=True); past = r.past_key_values
        else:
            r = model(full, use_cache=False)
        logits = r.logits[0, -1]
        if temperature == 0:
            i = int(logits.argmax())                          # greedy: always the top score
        else:
            i = int(torch.multinomial(torch.softmax(logits / temperature, -1), 1, generator=g))
        if stop_at_end and i in (tok.eos_token_id, tok.convert_tokens_to_ids("<|eot_id|>")):
            break
        out.append(i); feed = torch.tensor([[i]]); full = torch.cat([full, feed], 1)
    return {"ids": out, "pieces": [tok.decode([i]) for i in out], "text": tok.decode(out)}


def chat_ids(user_message, system=None):
    """The chat format the instruction-tuned model was post-trained on."""
    tok, _ = load(); msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user_message}]
    return tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True).input_ids


# ---- 4. attention ----------------------------------------------------------------------------
@torch.no_grad()
def attention(text):
    """For the last token: how much each head, in each layer, looks at every earlier token."""
    tok, model = load(); ids = encode(text)
    r = model(ids, output_attentions=True)
    pieces = [tok.decode([int(i)]) for i in ids[0]]
    last = torch.stack([a[0, :, -1, :] for a in r.attentions])   # layers x heads x tokens
    return pieces, last, torch.softmax(r.logits[0, -1], -1)
