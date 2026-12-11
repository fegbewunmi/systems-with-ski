# Tool calling: how AI models use functions and APIs

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [What is an LLM?](../what-is-an-llm/)

## What you will learn

- Why a model cannot act by itself, and what a tool call (also called a function call) is.
- How to write a tool definition: name, description, input schema.
- The whole exchange: the request the model writes, the result the application returns, and the id that ties them together.
- Why the description is the interface, with a measured example.
- How a schema teaches the model your system's vocabulary, and why the application still validates every request.
- Tool choice, forced tools and strict schemas. Why a valid request is not always a correct one.
- Parallel tool requests, and the separate matter of running them at the same time.
- Errors as results, the token cost of tools, and what changes when a tool writes data.

## The idea

A language model takes text in and writes text out. It cannot check your stock or hold a pair of
shoes. With tool calling, the model writes a structured request and the application decides whether
to run it.

**A tool call is a request. It is not the action.**

1. The application sends the question and the **tool definitions**.
2. The model replies with a `tool_use` block: an id, a tool name and arguments. The reply's stop reason is `tool_use`.
3. The application **validates** the request and runs the real function.
4. The application sends back a `tool_result` block carrying the same id.
5. The model is called again and writes the answer, or asks for another tool.

The field names here are from Anthropic's Messages API. Other providers use different names
(for example `tool_calls` and a `tool` role), but the shape is the same: definition, request, result.

A tool definition, as the model sees it:

```json
{"name": "get_stock",
 "description": "Pairs on the shelf in the Sole Street shop right now. Use this when the customer wants to buy or collect in the shop today.",
 "input_schema": {"type": "object",
   "properties": {"product_id": {"type": "string", "description": "Product id.", "enum": ["purple-high-top", "teal-runner", "white-court"]},
                  "size": {"type": "integer", "description": "US shoe size, a whole number from 5 to 14."}},
   "required": ["product_id", "size"]}}
```

There is no code in it. The model never sees the function.

## Run it

```bash
python3 -m unittest -v                          # 21 tests, no model or key needed
ANTHROPIC_API_KEY=... python3 tools.py          # one question, the whole exchange printed
ANTHROPIC_API_KEY=... python3 experiments.py    # every number in the video, written to results.json
```

Plain Python and the standard library. No SDK and no framework.

- `shop.py` is the simulated shop: stock, warehouse, orders, and `hold_item`.
- `tools.py` has the definitions, `validate`, the `Harness` that runs requests, and the loop.
- `experiments.py` runs everything below.
- `results.json` has the results, including the full message exchange of one run under `exchange`.

## What I measured

One model (`claude-haiku-5-5`), a simulated shop, ten runs per case unless stated, on 2026-12-11.

| Experiment | Result |
|---|---|
| No tools: "Do you have the purple high-tops in a size 10 in the shop today?" | 10 of 10 said they could not check. 69 input tokens |
| With tools | 10 of 10: `get_stock(purple-high-top, 10)`, then the answer. 2 model calls (1,149 and 1,260 input tokens), about 1.5 s |
| Vague descriptions ("Get stock." / "Get warehouse stock."), delivery questions, 20 runs | 19 requested both stock tools. 1 requested only the shop tool, which was the wrong one |
| Clear descriptions, same questions, 20 runs | 20 requested only the warehouse tool |
| Product id as free text | 10 of 10 asked the customer for a product id and made no request |
| Product id as free text, with the format described | 6 guessed the right id, 4 asked the customer |
| Product id as a fixed list (`enum`) | 10 of 10 sent the right id |
| Half size and EU size asked for | No invalid size sent in 20 runs |
| All requests the model chose to make, across every experiment | 292 requests, 0 failed validation |
| `get_stock` forced on "What time do you close on Sunday?" | 7 invented `white-court, size 5`. 3 sent no arguments and failed validation |
| The same, with `strict: true` | 10 of 10 sent `white-court, size 5`. All valid, all invented |
| The same question with tool choice left on automatic | 10 of 10 called `get_store_hours("sun")` |
| Two products in one question | 2 requests in one reply, 2 model calls, 2,571 input tokens |
| The same, parallel requests off | 3 model calls, 3,790 input tokens (47% more) |
| Running two 0.4 s lookups | Together: 0.4 s. One after the other: 0.8 s |
| Order not found | 10 of 10 told the customer. None invented a status |
| 5 tools and 40 tools | 1,149 and 5,951 input tokens on the first call. Right tool 10 of 10 both times |
| Hold, pair in stock | 10 of 10 checked the stock, then requested the hold. Shelf went from 2 to 1 |
| Hold, none in stock | 10 of 10 checked the stock. No hold was requested |
| Two customers, last pair, check then update as two steps | Sold twice in 20 of 20 races |
| Two customers, last pair, one atomic step | One customer got it in 100 of 100 races |

## Things worth knowing that the video only touches

- **Tool choice.** `auto` lets the model decide. `any` requires some tool. `tool` forces one named
  tool. `none` forbids tools. Forced tool choice is not accepted by every model: at the time of
  writing, Anthropic's documentation says several of its newer models return an error for `any`
  and `tool`, and recommends `auto` with strict tools there. Check your provider's documentation.
- **Strict tools.** `strict: true` on a definition constrains the model's output so the arguments
  always match the schema. It guarantees the shape. It does not check whether the request makes
  sense, whether this customer may do it, or whether the shop's rules allow it.
- **Running requests.** Several requests in one reply are only requests. `Harness.run_all` runs the
  read-only ones at the same time with `asyncio.gather`, then runs anything that writes one at a
  time in the order the model asked.
- **Atomic holds.** `Shop.hold_item` checks the shelf and takes the pair under one lock.
  `Shop.hold_item_naive` is the broken version, kept so the tests can show the bug. In a real
  system the same guarantee usually comes from the database: one conditional update, or a
  transaction. See the race conditions and transactions lessons.

## Limits of this demonstration

- One model, one wording of each question, ten runs per case. Another model can behave differently,
  especially in the description test.
- The shop is a simulation. The 0.4 s lookups are a delay I added to show concurrency.
- The 40-tool test measures cost and one selection question. It is not a general measure of
  accuracy with many tools.
- Validation here is written by hand for five small schemas. In a real project, use a JSON Schema
  validator, and keep the business rules (stock, ownership, approval) in code as well.

## Check yourself

1. What are the three parts of a tool definition? Which one does the model use to decide when to call the tool?
2. A reply comes back with the stop reason `tool_use`. What must the application do next?
3. Why does a tool result carry the id of the request?
4. The model called two stock tools for one question. What would you change first?
5. Why did the model ask the customer for a product id, and what fixed it?
6. What does strict mode guarantee? Give the example where it was not enough.
7. The model sent two requests in one reply. Does that mean they ran at the same time?
8. Where does the rule "you can't hold a size that isn't on the shelf" live, and why not in the prompt?

## Interview questions

1. Walk me through one tool call from the user's message to the final answer. What does each side send?
2. Your assistant has 60 tools and is slow and expensive. What do you look at?
3. When would you force a specific tool, and what is the risk?
4. What is the difference between validating a tool request and authorising it?
5. A tool sometimes fails. How should the application report that to the model?
6. The model asks for three tools at once. How do you decide which can run concurrently?
7. Two users ask an agent to reserve the last item at the same moment. What makes that safe?

## Exercises

1. Add a `get_restock_date` tool. Write the description so the model uses it only when the stock is zero, then measure how often it does.
2. Make the clear descriptions worse, one sentence at a time, and find the point where the model starts calling both stock tools.
3. Add `minimum` and `maximum` to the size schema and repeat the EU-size test.
4. Add an idempotency key to `hold_item` so a repeated request for the same customer does not take a second pair.
5. Replace the hand-written `validate` with the `jsonschema` package.

## Next lessons

- [AI agents](../ai-agents/): the loop around tool calling, with limits, retries and approval.
- [MCP](../mcp/): a standard way to connect tools to AI applications.

## Legacy

`legacy/` holds the code from the first version of this lesson.
