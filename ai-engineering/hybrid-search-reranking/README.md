# Hybrid search and reranking: improving RAG retrieval

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [Embeddings](../embeddings/), [RAG](../rag/)

## What you will learn

- Where meaning (vector) search goes wrong, and where keyword search goes wrong.
- Hybrid search: running both and merging the results with Reciprocal Rank Fusion.
- Reranking: what a cross-encoder does differently from an embedding model.
- When an exact lookup beats any search.
- What these stages cost, and a case where reranking made a result worse.

## The idea

Jay's lawnmower needs belt KX-450. The store's search runs on meaning and hands him a belt.
It doesn't fit. The new one says KX-540. To an embedding, those two part numbers are almost
the same thing.

**Keyword search** scores results by the words they share with the question, and rare words
count for more. Type KX-450 and that part comes first. But ask for "the rubber loop that
spins the cutter" and it offers a leather tool belt with a hammer loop and a rubber belt for
a 3D printer. Right words, wrong parts.

Each search fails where the other works, so run both. That is **hybrid search**.

The two lists score in different ways, so the numbers can't be added. A common way to merge
them is **Reciprocal Rank Fusion (RRF)**: ignore the scores and use the positions. Every list
gives each item 1 / (60 + its position), and the points are summed.

**Reranking** is a separate, later stage. An embedding model reads the question and each part
separately and compares the two results. A reranker, usually a **cross-encoder**, reads the
question and one candidate together and scores that pair directly. That is too slow to run
over a whole catalog and fine for the top ten.

And when the question is a part number and nothing else, don't search. Look it up.

## The example

`search.py` has each stage as a small class or function: `KeywordSearch` (BM25),
`VectorSearch`, `fuse` (RRF), `Reranker`, and `exact_part`. `catalog.py` holds 24 parts.

```bash
pip install -r requirements.txt
python3 search.py            # downloads two small models the first time
python3 -m unittest -v       # 14 tests
```

Output from a real run (all-MiniLM-L6-v2 and the ms-marco-MiniLM-L-6-v2 cross-encoder):

```
search: "KX-450"   (the right part is KX-450)
  keyword            KX-450 (2.29)    -> KX-450 is number 1
  vector             KX-540 (0.456), KX-450 (0.435), KX-405 (0.358)    -> KX-450 is number 2
  hybrid (fused)     KX-450 (0.0325), KX-540 (0.0164), KX-405 (0.0159)    -> KX-450 is number 1
  hybrid + rerank    KX-450 (8.503), KS-450 (6.268), KX-540 (2.776)    -> KX-450 is number 1
  exact lookup       KX-450    (the part number is in the query, so no searching is needed)

search: "rubber loop that spins my push mower's cutter"   (the right part is KX-450)
  keyword            LB-640 (2.975), TB-095 (2.807)    -> KX-450 is not in the list
  vector             KX-450 (0.46), LB-640 (0.431), KX-540 (0.425)    -> KX-450 is number 1
  hybrid (fused)     LB-640 (0.0325), TB-095 (0.0318), KX-450 (0.0164)    -> KX-450 is number 3
  hybrid + rerank    KX-450 (-3.244), KX-540 (-3.643), LB-640 (-6.365)    -> KX-450 is number 1

search: "something to stop my mower stalling from dirty fuel"   (the right part is FF-077)
  keyword            FF-077 (2.975)    -> FF-077 is number 1
  vector             AF-300 (0.422), CB-150 (0.4), FF-077 (0.387)    -> FF-077 is number 3
  hybrid (fused)     FF-077 (0.0323), AF-300 (0.0164), CB-150 (0.0161)    -> FF-077 is number 1
  hybrid + rerank    OL-530 (-8.244), AF-300 (-8.664), CB-150 (-9.069)    -> FF-077 is number 9
```

What to notice:

- **Search 1.** Vector search puts KX-540 above KX-450. Keyword search and the hybrid get it
  right. The exact lookup doesn't need to rank anything.
- **Search 2.** Keyword search never finds the belt. Vector search does. The hybrid keeps it
  in the list at number three, behind two parts that matched on words. The reranker reads
  each candidate against the question and moves the belt to first.
- **Search 3.** The hybrid had the fuel filter first, and the reranker pushed it to ninth.
  This reranker was trained on web search questions, and this catalog entry is five words
  long. Adding a stage is not automatically an improvement. Test it on your own questions.
- **The scores are not comparable.** 2.29, 0.456, 0.0325 and 8.503 come from four different
  scales. That is why fusion uses positions.

## Keyword search is not exact matching

Keyword search ranks by shared words, and real keyword engines also handle word endings and
synonyms. For an identifier that must match exactly, such as a part number or an order ID, an
exact lookup or a filter is the right tool. `exact_part` is that lookup.

## When to use them

Use hybrid search when people mix exact things, such as codes, names and error messages, with
plain descriptions.

Add a reranker when the right answer keeps landing in the list but not at the top.

Skip both when the collection is small and plain search already works.

## Trade-offs

- **Every stage adds delay and cost.** Two searches, a merge, then a model run per candidate.
- **More to test.** Each stage has settings, and as search 3 shows, each can make things worse.
- **A reranker can reorder. It can't invent.** If the right item never reached the candidate
  list, no reranker will find it. Getting it into the list is the first job.

## Try it

1. Search for `"KX450"` with no hyphen. What does each stage do, and what would you change?
2. Rerank the top 3 of the fused list where the code now reranks all ten. Does search 2 still
   work?
3. Lengthen the FF-077 description to say what the filter is for, and run search 3 again.

## Later topics

Query rewriting, tuning keyword search, and measuring retrieval quality (RAG evaluation).
