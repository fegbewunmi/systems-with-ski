# Embeddings: how AI turns meaning into numbers

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

## What you will learn

- What an embedding is: a list of numbers that stands for the meaning of a piece of text.
- Where the numbers come from, and why no single number has a meaning you can name.
- How comparing two embeddings gives a similarity score, and how that becomes search by meaning.
- Why "similar" is not the same as "correct".
- When embeddings are the right tool, when they need help, and what they cost.

## The idea

Jay wants something to put on his toast. The supermarket is in alphabetical order, so jam is in
aisle J, honey is in H, peanut butter is in P and fruit spread is in F. The shop is organized
by spelling. Jay is shopping by meaning.

Now arrange the shop the other way: put things that mean similar things close together. Every
product gets a position, and a position can be written as numbers. That list of numbers is an
**embedding**. Text goes in, numbers come out, and similar meanings land close together.

An embedding model produces the numbers. It was trained on a large amount of text until it
became good at placing related text close together. Models are trained in different ways and
produce different numbers, so embeddings from two different models can't be compared with
each other.

## The example

`embeddings.py` embeds fourteen supermarket products with a small open model
(all-MiniLM-L6-v2, 384 numbers per product) and searches them by meaning.

```bash
pip install -r requirements.txt
python3 embeddings.py        # prints the run below (downloads the model the first time)
python3 -m unittest -v       # 12 tests
```

Output from a real run:

```
"Strawberry jam, made with fruit and sugar" becomes 384 numbers, starting [-0.054, 0.002, -0.023, 0.028, -0.063, 0.06]

How alike are two products?
  0.917  Strawberry jam, made with fruit and sugar  <->  Raspberry jam, made with fruit and sugar
  0.505  Strawberry jam, made with fruit and sugar  <->  Honey, a jar of clear runny honey
  0.338  Strawberry jam, made with fruit and sugar  <->  Sliced white bread
  -0.001  Strawberry jam, made with fruit and sugar  <->  Motor oil for car engines

search: "something sweet to spread on toast"
  0.555  Salted butter, a block for spreading
  0.459  Strawberry jam, made with fruit and sugar
  0.446  Sliced white bread

search: "something to clean the dishes"
  0.499  Dish soap, lemon scented
  0.477  Laundry detergent
  0.305  Salted butter, a block for spreading

search: "sugar-free jam"
  0.772  Strawberry jam, made with fruit and sugar
  0.756  Raspberry jam, made with fruit and sugar
  0.539  Sugar-free strawberry fruit spread
```

What to notice:

- **The numbers themselves say nothing.** `-0.054` isn't sweetness or fruitiness. The model
  worked out its own features during training, and none of the 384 has a label. Meaning shows
  up only when you compare one list with another.
- **Similarity is one number.** `similarity()` is cosine similarity: close to 1 means the two
  vectors point the same way, close to 0 means unrelated. Two jams score 0.917. Jam and motor
  oil score about zero.
- **Search needs no shared words.** No product description contains "clean", and dish soap
  still comes first. The question is embedded the same way as the products, and the nearest
  products win. This is semantic search.
- **Results are ranked, not judged.** "Something sweet to spread on toast" puts salted butter
  first. It is about spreading things on toast, so it is close. It isn't sweet.
- **Similar is not correct.** For "sugar-free jam" the two jams made with sugar come first and
  the only sugar-free product is third. To the model all three are nearly the same thing. An
  embedding finds what a question is about. It does not check that a result meets a
  requirement.

## When to use embeddings, and when not to

Use them when people describe what they want in their own words: search, recommendations,
grouping similar items, and picking the right passages for a language model to read
(see the [RAG lesson](../rag/)).

Don't rely on them alone when the answer has to be exact: a product code, a name, or a rule
such as "sugar-free". Add a plain filter or a keyword match for those, and use the embedding
search for the rest.

## Trade-offs

- **Work up front.** Every item has to be embedded and stored before anyone can search.
  `Shelf.__init__` does it once for fourteen products. A real catalogue needs somewhere to
  keep millions of vectors.
- **Tied to one model.** The stored vectors only make sense with the model that made them.
  Switching models means embedding everything again.
- **Close, not right.** A search always returns its nearest items, whether or not any of them
  is a good answer. Something else has to decide what is good enough.

## Try it

1. Add `"Orange marmalade"` to `PRODUCTS` and search for `"jam"`. Where does it rank?
2. Search for `"a hot drink to wake me up"`. Is coffee first? What does that tell you about
   short product descriptions?
3. Add a keyword check so that a search containing "sugar-free" only returns products whose
   description contains it, then run the third search again.

## Later topics

Vector databases, chunking long documents, combining keyword and embedding search, and
reranking results.
