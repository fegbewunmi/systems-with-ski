"""Every number in the video comes from this file.  ANTHROPIC_API_KEY=... python3 experiments.py  ->  results.json"""
import collections, json, statistics as st, time
from concurrent.futures import ThreadPoolExecutor
import rag, evaluate as ev

pool = ThreadPoolExecutor(4)
PLAIN = "You are the support assistant for Sole Street, a sneaker store. Keep answers to two or three sentences."
def many(fn, n=10): return list(pool.map(lambda _: fn(), range(n)))
def med(xs): return st.median(xs)


def main():
    R = {"date": time.strftime("%Y-%m-%d"), "model": rag.MODEL, "embedding_model": "all-MiniLM-L6-v2", "vector_database": "Chroma (in memory)", "note": "The handbook and the test questions are synthetic, written for this lesson."}
    t = time.time(); chunks = rag.chunk_folder("handbook", status="current", audience="public", version="2026", effective_from="2026-01-01"); rag.embed(["warm up"]); load = time.time() - t
    t = time.time(); index = rag.Index(); index.add(chunks); R["index"] = {"files": len({c["source"] for c in chunks}), "passages": len(chunks), "numbers_per_passage": len(rag.embed(["x"])[0]), "words": sum(len(c["text"].split()) for c in chunks), "seconds_to_embed_and_store": round(time.time() - t, 2)}
    # one question, end to end
    Q = "How long do I have to send shoes back?"
    te, ts = [], []
    for _ in range(30):                              # median of 30, with the embedding model already loaded
        t = time.time(); v = rag.embed([Q]); te.append(time.time() - t)
        t = time.time(); index.db.query(query_embeddings=v, n_results=3); ts.append(time.time() - t)
    te, ts, hits = med(te), med(ts), index.search(Q, 3)
    with_rag = many(lambda: rag.answer(Q, index)); without = many(lambda: rag.call_model(PLAIN, Q))
    whole = many(lambda: rag.call_model(rag.INSTRUCTIONS, rag.build_prompt(Q, [{"source": c["source"], "text": c["text"]} for c in chunks])), 5)
    R["one_question"] = {"question": Q, "passages": hits, "embed_question_ms": round(te * 1000, 1), "search_ms": round(max(ts, 0) * 1000, 1), "prompt": rag.build_prompt(Q, hits),
        "with_retrieval": {"answers": [a["text"] for a in with_rag], "said_14_days": sum("14" in a["text"] for a in with_rag), "input_tokens": with_rag[0]["input_tokens"], "seconds": round(med([a["seconds"] for a in with_rag]), 2)},
        "without_retrieval": {"answers": [a["text"] for a in without], "gave_a_number_of_days": sum(any(ch.isdigit() for ch in a["text"]) for a in without), "input_tokens": without[0]["input_tokens"]},
        "whole_handbook_in_prompt": {"input_tokens": whole[0]["input_tokens"], "seconds": round(med([a["seconds"] for a in whole]), 2), "said_14_days": sum("14" in a["text"] for a in whole)}}
    R["one_question"]["input_token_reduction"] = round(1 - R["one_question"]["with_retrieval"]["input_tokens"] / R["one_question"]["whole_handbook_in_prompt"]["input_tokens"], 3)
    R["toronto"] = {"question": "Do you deliver to Toronto?", "passages": index.search("Do you deliver to Toronto?", 3)}
    # retrieval, measured five ways
    rv = ev.Retrievers(index); R["retrieval"] = {}
    for name in ("dense", "keyword", "hybrid", "rerank", "rewrite"):
        R["retrieval"][name] = ev.score(getattr(rv, name))
    R["retrieval"]["single_passage_questions_dense"] = ev.score(rv.dense, ev.TEST_SET[:20])
    MISS = "The sole is peeling off after three months."
    R["the_miss"] = {"question": MISS, "relevant": "warranty.md#1", "top_5_dense": [(p["id"], p["score"]) for p in index.search(MISS, 5)], "rank_of_warranty_passage": {n: R["retrieval"][n]["first_relevant_rank"][MISS] for n in ("dense", "keyword", "hybrid", "rerank", "rewrite")},
                     "rewritten_query": rag.call_model("Rewrite the customer's message as a short search query for a shoe shop's policy handbook. Use the words a policy document would use. Reply with the query only.", MISS, 600)["text"].strip()}
    fixed_passages = [p for p in index.all() if p["id"] in rv.rerank(MISS, 3)]; order = rv.rerank(MISS, 3); fixed_passages.sort(key=lambda p: order.index(p["id"]))
    fa = many(lambda: rag.call_model(rag.INSTRUCTIONS, rag.build_prompt(MISS, fixed_passages)), 5); ba = many(lambda: rag.answer(MISS, index), 5)
    R["the_miss"]["answers_before"] = [a["text"] for a in ba]; R["the_miss"]["answers_with_reranking"] = [a["text"] for a in fa]; R["the_miss"]["reranked_top_3"] = order
    # answers for the whole test set, from the top three passages (read and labelled by hand in answer_review.json)
    def one(row):
        q, rel = row; a = rag.answer(q, index); return {"question": q, "relevant": rel, "retrieved": [p["id"] for p in a["passages"]], "answer": a["text"], "input_tokens": a["input_tokens"], "seconds": round(a["seconds"], 2)}
    R["answers"] = list(pool.map(one, ev.TEST_SET)); R["answers_median_input_tokens"] = med([a["input_tokens"] for a in R["answers"]]); R["answers_median_seconds"] = med([a["seconds"] for a in R["answers"]])
    # how many passages to retrieve
    QC = ev.TEST_SET[20][0]; R["top_k"] = {"question": QC, "relevant": ev.TEST_SET[20][1]}
    for k in (1, 3, 5):
        rr = many(lambda: rag.answer(QC, index, k), 5); ids = [p["id"] for p in rr[0]["passages"]]
        R["top_k"][str(k)] = {"retrieved": ids, "hit": ev.hit_at(ids, ev.TEST_SET[20][1], k), "recall": ev.recall_at(ids, ev.TEST_SET[20][1], k), "input_tokens": rr[0]["input_tokens"], "answers": [a["text"] for a in rr],
                              "answered_return_shipping": sum("label" in a["text"].lower() or "$6" in a["text"] or "6 dollars" in a["text"] for a in rr)}
    # a question the handbook cannot answer
    QN = "Do you price match other shops?"; rr = many(lambda: rag.answer(QN, index))
    R["not_in_handbook"] = {"question": QN, "passages": [(p["id"], p["score"]) for p in rr[0]["passages"]], "said_dont_know": sum(any(w in a["text"].lower() for w in ("don't know", "do not know", "don't have", "doesn't cover", "don't cover", "not covered", "doesn't mention", "don't mention")) for a in rr), "answers": [a["text"] for a in rr],
                            "a_question_with_an_answer_scores": {"question": ev.TEST_SET[19][0], "top_score": index.search(ev.TEST_SET[19][0], 1)[0]["score"]}}
    # an out-of-date document in the index
    stale = rag.Index(); stale.add(chunks); stale.add(rag.chunk_folder("archive", status="archived", audience="public", version="2025", effective_from="2025-01-01"))
    QS = "How long do I have to return shoes, and is return shipping free?"
    a = many(lambda: rag.answer(QS, stale)); b = many(lambda: rag.answer(QS, stale, where={"status": "current"}))
    conflict = lambda t: "30" in t and "14" in t
    R["stale"] = {"question": QS, "passages": [(p["id"], p["score"], p["status"], p["version"]) for p in a[0]["passages"]], "reported_both_windows": sum(conflict(x["text"]) for x in a), "said_only_30": sum("30" in x["text"] and "14" not in x["text"] for x in a), "answers": [x["text"] for x in a],
                  "filtered_passages": [(p["id"], p["score"]) for p in b[0]["passages"]], "filtered_said_14_only": sum("14" in x["text"] and "30 days" not in x["text"] for x in b), "filtered_answers": [x["text"] for x in b]}
    stale.remove_document("returns-2025.md"); R["stale"]["after_removing_the_old_document"] = {"passages_in_index": stale.count(), "top_passage": stale.search(QS, 1)[0]["id"]}
    # a document that changed: replace its passages
    upd = rag.Index(); upd.add(chunks); new = [dict(c, text=c["text"].replace("within 14 days of delivery. The shoes", "within 21 days of delivery. The shoes"), version="2027") for c in chunks if c["source"] == "returns.md"]
    before = upd.count(); upd.replace_document("returns.md", new); R["reindex"] = {"passages_before": before, "passages_after": upd.count(), "top_passage_now": upd.search(Q, 1)[0]["text"]}
    # documents not everyone may see
    perm = rag.Index(); perm.add(chunks); perm.add(rag.chunk_folder("staff", status="current", audience="staff", version="2026", effective_from="2026-01-01")); QP = "What discount do staff get?"
    R["permissions"] = {"question": QP, "no_filter": [(p["id"], p["audience"]) for p in perm.search(QP, 3)], "customers_only_filter": [(p["id"], p["audience"]) for p in perm.search(QP, 3, where={"audience": "public"})]}
    json.dump(R, open("results.json", "w"), indent=1); print("wrote results.json")


if __name__ == "__main__":
    main()
