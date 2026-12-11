# RAG: how retrieval-augmented generation works

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [What is an LLM?](../what-is-an-llm/)

## What you will learn

- Why a model cannot answer from documents it was never given, and why pasting in everything stops working as the documents grow.
- The two pipelines of a RAG system: ingestion (chunk, embed, store) and query (embed, retrieve, build the prompt, generate).
- Why search by meaning finds a passage that shares no words with the question.
- How to measure retrieval and answers separately: hit rate@K, recall@K, MRR, answer correctness, faithfulness.
- Four ways it fails, and a measured fix or mitigation for each.
- What RAG saves in input tokens, what it adds, and when it is the wrong tool.

## The idea

A language model knows what it learned in training and what you put in front of it. Your own
documents are in neither, unless you put them there. Retrieval-augmented generation (RAG) finds the
few passages that matter for a question, adds them to the prompt, and has the model answer from them.

```
INGESTION (ahead of time, and again when a document changes)

  documents  ->  chunking  ->  embedding  ->  vector database
  handbook       passages      vectors        Chroma

QUERY (for every question)

  question  ->  embedding  ->  retrieval  ->  augment  ->  LLM  ->  answer
  user input    query vector   top-k          build the    generate  with sources
                               passages       prompt
```

More advanced pipelines add steps around retrieval: query rewriting before it, hybrid (keyword
plus embedding) search inside it, reranking after it, and metadata filters for status, dates and
access. This lesson measures three of those.

## The code

`rag.py` is the whole pipeline, about 100 lines. The core of each stage:

```python
# chunk: one passage per paragraph, with the file's title kept on each
def chunk_file(path, **metadata):
    paragraphs = [p.strip() for p in open(path).read().split("\n\n") if p.strip()]
    title, name = paragraphs[0].lstrip("# "), os.path.basename(path)
    return [{"id": f"{name}#{i}", "text": f"{title}: {p}", "source": name, **metadata}
            for i, p in enumerate(paragraphs[1:], 1)]

# embed and store
index.db.add(ids=..., documents=..., embeddings=embed(texts), metadatas=...)

# retrieve
index.db.query(query_embeddings=embed([question]), n_results=k, where={"status": "current"})

# build the prompt
f"Handbook passages:\n\n{passages}\n\nCustomer question: {question}"
```

## Run it

```bash
pip install -r requirements.txt
python3 -m unittest -v                          # 19 tests. No model, download or key needed
ANTHROPIC_API_KEY=... python3 rag.py            # one question, end to end
ANTHROPIC_API_KEY=... python3 experiments.py    # every number in the video, written to results.json
```

- `handbook/` is a nine-file Sole Street handbook (44 passages). `archive/` holds an out-of-date
  policy and `staff/` an internal document, both used in the failure cases. **All of it is synthetic,
  written for this lesson.**
- `evaluate.py` has the 24 test questions (also synthetic), the metrics, and four other retrievers
  to compare with plain embedding search.
- `answer_review.json` is my hand review of the 24 generated answers.
- `map_2d.json` is the two-dimensional picture of the 44 embeddings drawn on the wall map in the video (the first two principal components, which keep 23% of the variation).

Embedding model: `all-MiniLM-L6-v2` (384 numbers per passage), run locally. Vector database: Chroma,
in memory. Language model: `claude-haiku-5-5`. Reranker: `ms-marco-MiniLM-L-6-v2`, run locally.

## What I measured

Run on 2026-12-11. Ten runs per case unless stated.

### One question, end to end

| | Result |
|---|---|
| No retrieval: "How long do I have to send shoes back?" | 10 of 10 said they did not have the return window. None gave a number |
| With retrieval (top 3) | Top passage `returns.md#1` at 0.740, then 0.540 and 0.523. 10 of 10 answered 14 days. 283 input tokens |
| Whole handbook in the prompt | 2,428 input tokens. Correct in 5 of 5 |
| Input tokens saved by retrieval | 88% |
| "Do you deliver to Toronto?" | The "United States and Canada" passage ranked first |

The 88% is input tokens only. RAG also adds an embedding model, a vector database, an indexing job
and a search step that can miss.

### Retrieval

| Metric | What it measures |
|---|---|
| Hit rate@K | Whether at least one relevant passage is in the top K |
| Recall@K | The share of the relevant passages that are in the top K |
| MRR | How high the first relevant passage is ranked: 1 for first, 0.5 for second, and so on, averaged |

With one labelled passage per question, hit rate and recall are the same number. They differ when a
question needs several passages.

On the 20 single-passage questions, embedding search scored hit rate@1 0.60, @3 0.95, @5 1.00, MRR 0.78.

On all 24 questions (20 single-passage, 4 that need two passages):

| Retriever | Hit rate@1 | Hit rate@3 | Recall@3 | MRR |
|---|---|---|---|---|
| Embedding search | 0.67 | 0.96 | 0.90 | 0.81 |
| Keyword search (BM25) | 0.46 | 0.63 | 0.54 | 0.55 |
| Hybrid (the two fused) | 0.63 | 0.83 | 0.77 | 0.72 |
| Embedding search, then reranking the top 10 | 0.79 | 0.92 | 0.90 | 0.87 |
| Query rewriting, then embedding search | 0.79 | 1.00 | 1.00 | 0.90 |

Hybrid search did not help on this test set. The customers' wording rarely matches the handbook's,
so the keyword half added noise. That is a result for this small handbook and these questions, not a
verdict on hybrid search. The [hybrid search lesson](../hybrid-search-reranking/) shows where it earns
its place.

### Answers (top 3 passages, read by hand)

- **Correct:** is the answer right?
- **Faithful:** is everything it says supported by the passages it was given?

Of the 20 single-passage answers: 18 correct and complete, 1 correct but incomplete, 1 "I don't
know", 0 invented. All 20 faithful. Of the 4 two-passage questions: 2 complete, 2 half answered.

### Four failures

| Failure | What happened | What helped |
|---|---|---|
| A miss: "The sole is peeling off after three months." | The warranty passage ranked 5th, behind four passages on shoe care. The model said it did not know | Reranking and query rewriting each moved it to 1st, and the answer became correct. Hybrid search did not find it |
| Too few passages: a question about Canada delivery and return shipping | With 1 or 3 passages: hit rate 1, recall 0.5, half an answer. With 5: recall 1, full answer in 5 of 5. Input tokens 191, 313, 433 | Choose K by testing. Rewriting or splitting the question also helps |
| Nothing to find: "Do you price match other shops?" | Search still returned three passages, top score 0.371. A question that does have an answer scored 0.361 | A score cutoff is unreliable. The instruction to answer only from the passages worked: 10 of 10 said they did not know |
| A stale document in the index | The 2025 policy (30 days) outranked the current one, 0.726 to 0.714. 10 of 10 answers reported two conflicting windows | A `status: current` filter: 14 days in 10 of 10 |

### Keeping the index correct

Every passage carries labels: `source`, `version`, `effective_from`, `status`, `audience`.

- **A document changes:** `Index.replace_document` deletes its old passages and adds the new ones. The count stays at 44 and the next search returns the new text.
- **A document is retired:** `Index.remove_document`, or mark it archived and filter on `status`.
- **Not everyone may see everything:** with no filter, "What discount do staff get?" returns the staff document. With `where={"audience": "public"}` it does not. Apply the filter in the search, from the user's real permissions, never from the prompt.

## Limits of this demonstration

- The handbook is small and I wrote it. Real document sets are larger, messier and repetitive, and retrieval numbers there will be lower.
- I also wrote the test questions and labelled the relevant passages. They are not real customer data.
- I judged correctness and faithfulness by reading. On a larger set you would need a rubric, a second reader or an automated judge that you have checked against people.
- One embedding model, one language model, one reranker.
- The similarity scores are specific to this embedding model. The point that a fixed cutoff is unreliable is general.
- Query rewriting is not deterministic. The rewritten query for the peeling-sole question differed slightly between runs.
- Times depend on the machine and are not the point of the lesson.

## When not to use RAG

- The documents are small and stable enough to put in the prompt whole.
- The answer is live data (where an order is right now). Use a [tool](../tool-calling/).
- You want to change how the model writes or behaves. That is instructions or [fine-tuning](../rag-vs-fine-tuning/).

## Check yourself

1. What do the three words in retrieval-augmented generation each refer to?
2. Which steps happen before any question is asked, and when do they have to be repeated?
3. Why must the question be embedded with the same model as the passages?
4. Hit rate@3 was 0.95 and hit rate@1 was 0.60. Which matters more if you send three passages?
5. For the Canada question, hit rate@3 was 1 and recall@3 was 0.5. What does each number tell you?
6. The warranty question failed. Was that a retrieval problem or a generation problem? How can you tell?
7. What is the difference between a correct answer and a faithful one? Can an answer be faithful and wrong?
8. Why is a score cutoff an unreliable way to detect a question the documents can't answer?
9. What fixed the stale policy problem, and where did the fix live?

## Interview questions

1. Walk me through what happens between a user's question and the answer in a RAG system.
2. Your RAG assistant gives a wrong answer. What do you check, in what order?
3. How would you evaluate retrieval separately from generation? Which metrics, and what do you need to compute them?
4. How do you choose how many passages to retrieve?
5. Where do query rewriting, hybrid search and reranking each sit in the pipeline, and what does each cost?
6. A policy changed last week and the assistant is still quoting the old one. What went wrong, and how do you prevent it?
7. How do you stop a user from retrieving documents they are not allowed to see?
8. When would you put the whole document in the prompt and skip retrieval?

## Exercises

1. Add five questions of your own to `TEST_SET` and rerun. Which ones miss?
2. Rewrite the warranty passage so the peeling-sole question finds it with plain embedding search, without lowering the other scores.
3. Change the chunking to whole files and rerun. What happens to the metrics and the token count?
4. Add an `effective_to` date to the archived policy and filter on dates in place of `status`.
5. Write an automated faithfulness check with a second model call, and compare it with `answer_review.json`.

## Related lessons

[Chunking](../chunking/) · [Embeddings](../embeddings/) · [Vector databases](../vector-databases/) · [Hybrid search and reranking](../hybrid-search-reranking/) · [Grounded generation](../grounded-generation/) · [RAG vs fine-tuning](../rag-vs-fine-tuning/)

## Legacy

`legacy/` holds the first version of this lesson: the plant-shop care binder and its code and tests.
