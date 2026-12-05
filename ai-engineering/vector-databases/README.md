# Vector databases: how similarity search works at scale

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [Embeddings](../embeddings/), [Database indexes](../../system-design/indexes/)

## What you will learn

- What a vector database is.
- Why comparing a question with every vector gets expensive, and what an index does about it.
- What approximate nearest neighbor (ANN) search trades away, and how recall measures that.
- The difference between a vector index and a vector database.

## The idea

The city library has ten million books and Jay wants one about growing tomatoes on a
balcony. The librarian compares his question with every book. That is **exact search**: it
always finds the true closest books, and it gets expensive as the shelves grow.

A **vector database** is a system built to store, manage and search vectors, along with the
details that belong to each one. Storing is the easy part. Searching quickly needs an index.

One way to build a vector index: split the library into neighborhoods of similar books, put a
signpost in the middle of each, and for every question check only the neighborhoods whose
signposts are closest. That is the idea behind IVF indexes. There are other kinds. Graph
indexes such as HNSW link each vector to its neighbors and walk the links.

What they share is the trade. **Approximate nearest neighbor search** checks a small part of
the data and gets most of the right answers, much faster. "Most" has a name: **recall**, the
share of the true best matches that the faster search also found.

## The example

Three files:

- `library.py` builds 50,000 book titles and embeds them (a minute or two the first time).
- `vector_search.py` has exact search and a small neighborhood index written in NumPy, and
  measures both on 250 plain-English questions.
- `real_database.py` does the same job with a real vector database, Chroma.

```bash
pip install -r requirements.txt
python3 vector_search.py
python3 real_database.py
python3 -m unittest -v          # 7 tests, no model needed
```

Output of `vector_search.py` from a real run (timings depend on your machine):

```
50,000 books, 384 numbers each. Index built in 5.2 s (1000 neighborhoods).

search                       books checked  ms per query  recall@10
1 neighborhood                          70         0.061      0.714
5 neighborhoods                        301         0.142      0.992
20 neighborhoods                     1,032         0.396      1.000
every book (exact)                  50,000         4.540      1.000

"tips for rock climbing when you have no time"  (1 neighborhood found 0% of the true top 10)
  every book:      The complete handbook of rock climbing for retirees: what nobody tells you
  1 neighborhood:  A field guide to rock climbing on a tight budget: step by step
```

What to notice:

- **It is a dial.** One neighborhood is about 70 times faster than checking everything and
  finds 71% of the true top ten. Five finds 99%. Twenty finds all of them and is still more
  than ten times faster. You choose where to sit.
- **A miss is a real miss.** For the rock climbing question, the single nearest neighborhood
  held none of the true top ten. The results still look reasonable, which is why you measure
  recall and don't judge by eye.
- **The index costs something before any search.** Building it took 5.2 seconds here, and it
  has to be rebuilt or updated when books change.

Output of `real_database.py`:

```
5,000 books stored. Question: 'how can I get better at growing tomatoes'

nearest three:
  0.754  A beginner's guide to growing tomatoes for retirees
  0.745  Advanced growing tomatoes in a small apartment: step by step
  0.745  Advanced growing tomatoes in the city: step by step

nearest three, illustrated editions only (a metadata filter):
  0.670  A field guide to growing tomatoes in cold climates, illustrated
  0.667  A field guide to growing tomatoes for busy parents, illustrated
  0.665  Mastering growing tomatoes in the city, illustrated

after adding one new book, 5,001 stored. Nearest now:
  0.754  A beginner's guide to growing tomatoes for retirees
```

That is what the database adds on top of an index: the vectors are saved to disk, each one
carries details you can filter by, and a new book is added without rebuilding anything by
hand. A search library gives you the index. A database gives you the rest.

## When you need one, and when you don't

You need one when you have a lot of vectors and people waiting for answers.

With a small collection, checking everything is simple and exact, and that is fine. The RAG
lesson does exactly that. And the database you already run may have vector search built in.

## Trade-offs

- **Speed for recall.** Approximate search sometimes skips the right answer.
- **Memory and build time.** The index is extra data and takes time to build.
- **Upkeep.** Adding, changing and deleting vectors means keeping the index up to date.
- **One more system.** A separate database is something else to run, back up and secure.

## Try it

1. In `vector_search.py`, change `groups=1000` to 100. What happens to speed and recall with
   one neighborhood?
2. Add a setting that visits 2 neighborhoods. Where does recall land?
3. In `real_database.py`, filter on `{"words": {"$lt": 8}}` instead of `illustrated`.

## Later topics

How graph indexes work, compressing vectors, and running a vector database as a service.
