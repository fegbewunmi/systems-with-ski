# Chunking: how RAG splits documents for better retrieval

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [RAG](../rag/), [Embeddings](../embeddings/)

## What you will learn

- What chunking is and why documents are cut up before they are searched.
- How a careless cut makes a model answer confidently from the wrong text.
- Three ways to chunk: fixed size, fixed size with overlap, and by the document's own structure.
- What each one costs, and when you shouldn't chunk at all.

## The idea

Jay bakes his grandmother's birthday cake using her cookbook and a kitchen assistant. The
assistant gives him the ingredients. The cake comes out flat. Grandma takes one bite:
"This is a pancake."

The assistant didn't invent the recipe. Before the book could be searched it was cut into
pieces called **chunks**. Each chunk gets its own embedding, and a search hands the model a
couple of chunks, never the whole book. This app started a new chunk every 280 characters,
wherever that landed. One chunk got the heading "Birthday Cake" and nothing else. The cake's
ingredients fell into the next chunk with no name on them. Elsewhere, the pancake ingredients
sat in a chunk with no name either. The search returned the cake heading and the pancake
list, and the model put them together.

## The example

`chunking.py` splits `cookbook.md` three ways, embeds every chunk, and asks the same three
questions of each version. It prints the two chunks each version would hand to a model. If
`ANTHROPIC_API_KEY` is set, it also asks a real model to answer from those two chunks.

```bash
pip install -r requirements.txt
python3 chunking.py             # retrieval only
export ANTHROPIC_API_KEY=...    # optional: adds the model's answers
python3 -m unittest -v          # 12 tests
```

Results from a real run (all-MiniLM-L6-v2 for embeddings, claude-haiku-5-5 for answers):

| | Chunks | Characters stored | Cake ingredients? | Baking time? | Salt in the soup? |
| --- | --- | --- | --- | --- | --- |
| Fixed size, 280 characters | 8 | 2,030 | wrong: gave the pancake recipe | "the excerpts don't say" | right |
| Fixed size with 100 overlap | 12 | 3,080 | right | right | right |
| One chunk per recipe | 5 | 1,995 | right | right | right |

What the fixed-size version handed the model for "What are the ingredients for the birthday cake?":

```
chunk (score 0.568):
  | ...cover, and keep it cold for twelve hours. Rinse well before roasting.
  |
  | ## Birthday Cake
  |
  | I have made this cake for every birthday in this family since 1974. Do
chunk (score 0.43):
  | eat eight.
  |
  | Ingredients: 2 cups of flour, 2 tablespoons of sugar, 1 tablespoon of baking powder, a pinch of salt, ...
model answer: The birthday cake needs 2 cups of flour, 2 tablespoons of sugar, 1 tablespoon of
baking powder, a pinch of salt, 2 eggs, 1 and a half cups of milk, and 3 tablespoons of melted butter.
```

What to notice:

- **The model did nothing strange.** It was given a heading that said Birthday Cake and a list
  of baking ingredients, and it joined them. The mistake was made earlier, by the cut.
- **A chunk with no name is a risk.** The pancake list starts "eat eight. Ingredients: ...".
  Nothing in it says which recipe it belongs to.
- **Overlap fixed it here.** With 100 characters repeated between chunks, one chunk holds the
  cake heading and the start of its ingredients. Overlap makes a bad split less likely. It
  does not rule one out, and it stored about half as much text again (3,080 against 2,030).
- **Structure fixed it for less.** One chunk per recipe keeps each name with its ingredients
  and method, and stored the least text.
- **A model can catch a bad chunk, sometimes.** While building this I tried a neighbouring
  recipe for salt dough ornaments. Given the cake heading and the salt dough list, the model
  refused: it said the list looked like salt dough, not cake. The pancake list fooled it
  because pancake ingredients look like cake ingredients.

## How big should a chunk be?

There is no single right size. Bigger chunks carry more context. Smaller chunks are more
focused. Which matters more depends on the document and on the questions people ask, so the
size is something you test.

## When to chunk, and when not to

Chunk when documents are longer than what you would hand the model in one go. If a document
fits comfortably, don't chunk it. Send the whole thing.

## Trade-offs

- **Overlap stores the same text more than once.** More storage, more embeddings to compute.
- **Structure-aware splitting needs code for each kind of document.** Recipes split on
  headings. Contracts, chat logs and tables each need their own rules.
- **No setting suits everything.** A size that works for a cookbook may be wrong for a manual.
- **Good chunks don't guarantee a good answer.** A model can still misread the right passage.

## Try it

1. Change `size` to 400 in `fixed_size` and run it again. Does the cake question still fail?
2. Set `TOP = 1`. Which answers change, and why?
3. Change `with_overlap` to an overlap of 20. Is that enough to keep the heading with the
   ingredients?

## Later topics

Vector databases, hybrid search and reranking.
