# RAG: how AI answers from your own documents

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [What is an LLM?](../what-is-an-llm/)

## What you will learn

- Why a language model doesn't know what's in your documents.
- What retrieval-augmented generation (RAG) is, and its two phases.
- What chunks, embeddings and an index are.
- Why searching by meaning finds passages that use different words.
- Where RAG goes wrong, what it costs, and when not to use it.

## The idea

A language model's built-in knowledge comes from its training. It can also use whatever is put
in front of it as context. Your own documents are in neither, unless you put them there.

RAG puts the right part there. Before the model answers, the system **retrieves** the few
passages that matter, **augments** the prompt with them, and then the model **generates** the
answer from those passages.

There is more than one way to do the retrieving. This lesson shows the most common one, built
on embeddings (often called vector-based RAG). It has two phases.

**Phase 1: prepare the documents** (before any question)

1. **Chunk.** Cut the documents into smaller passages. A good chunk holds one complete piece
   of information, with enough around it to make sense on its own.
2. **Embed.** An embedding model turns each chunk into a long list of numbers, called an
   embedding. Chunks with similar meaning get similar numbers.
3. **Index.** Store each chunk with its embedding somewhere you can search. A vector database
   is one popular way to do that.

**Phase 2: answer a question** (every time)

1. Embed the question with the same embedding model.
2. Retrieve the chunks whose embeddings are closest to it.
3. Put those chunks in the prompt, with the question and an instruction to use only them.
4. The model generates the answer.

The model doesn't get smarter. It gets the right page.

## The example

`rag.py` is the whole pipeline in one file, with no framework, so every step is visible.
`care_binder/` holds six short care sheets for a made-up plant shop (19 chunks in total).

| Step | In the code |
|---|---|
| Chunk | `chunk()`: one chunk per paragraph, with the document title kept on each |
| Embed | `SentenceEmbedder`: the `all-MiniLM-L6-v2` model, 384 numbers per text |
| Index | `Index`: chunks stored next to their embeddings in a NumPy array |
| Retrieve | `Index.search()`: cosine similarity, nearest `k` |
| Add to the prompt | `build_prompt()` |
| Generate | `answer()`, which calls any model you pass in |

```bash
python3 -m venv .venv && source .venv/bin/activate    # a clean environment avoids version clashes
pip install -r requirements.txt

python -m unittest test_rag -v          # the pipeline's own logic, no downloads needed
python run_demo.py                       # retrieval on five questions, no API key needed
python -m unittest -v                    # everything, including retrieval by meaning

export MODEL_NAME=<a model you have access to>
export ANTHROPIC_API_KEY=...             # or OPENAI_API_KEY
python run_demo.py                       # also asks the model, with and without retrieval
```

The first run downloads the embedding model (about 90 MB).

What the tests cover:

- **Chunking:** one chunk per paragraph, title kept, the whole binder indexed.
- **Retrieval:** the right chunk is in the top three, results come back in order, and a
  similar-but-wrong chunk (the Christmas cactus) is retrieved alongside the right one.
- **Missing information:** a question the binder doesn't cover scores low everywhere, and
  the system says it can't find it without asking the model to guess.
- **Prompt:** it holds the retrieved notes, the question and the instruction, and leaves
  unrelated chunks out.
- **Meaning:** with the real embedding model, "My plant hasn't gotten any bigger in months"
  finds the note about stunted growth.

## Trade-offs

- **It can retrieve the wrong thing.** A chunk can look similar to the question and still be
  the wrong one. An index that isn't updated when the documents change returns old answers.
- **The model can misuse the right thing.** Even with the right chunks it can ignore one,
  misread one, or blend two.
- **It costs an extra step.** Every question needs a search first, and the index has to be
  kept up to date.
- **Meaning search isn't always the best search.** For exact things, like a product code or a
  Latin name, matching words often works better. Many systems use both.

RAG lowers the chance of a made-up answer. It doesn't remove it.

## When to use it

- **Use RAG** when the answers live in your own documents, and those documents are too big to
  paste into a prompt or change often.
- **Skip it** when the document is short enough to hand over whole, or the model's built-in
  knowledge is enough for the job.
- **Use a tool instead** when the answer is a live value, such as a stock count. See
  [Tool calling](../tool-calling/).
- **Fine-tuning** changes how a model behaves. It isn't a reliable way to keep facts current.

## Try it

1. Add a new care sheet to `care_binder/`, run `run_demo.py` again, and ask a question about
   it. What did you have to rebuild?
2. Change `k` from 3 to 1 in `answer()`. Does any answer change? Why might one chunk not be enough?
3. Lower `MIN_SCORE` to 0. What happens to the question about France?
4. Change `chunk()` to split on sentences instead of paragraphs. Which answers lose the
   context they needed?
