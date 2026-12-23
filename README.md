# Systems with Ski

Code from the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) videos. Each video
explains one system design or AI idea, and the code here is the working version of what's on
screen, so you can run it, break it, and change it yourself.

The topics stand on their own. Start with whichever one you need.

## System design

| Topic | What it covers | Code | Needs |
| --- | --- | --- | --- |
| Race conditions | Two buyers, one ticket, and the atomic conditional update that fixes it | [`system-design/race-conditions/`](system-design/race-conditions/) | Python 3 |
| Idempotency | Why retrying a payment can charge you twice, and idempotency keys | [`system-design/idempotency/`](system-design/idempotency/) | Python 3.11+, PostgreSQL (Docker or local) |
| Atomicity | Database transactions as all or nothing: begin, commit, rollback | [`system-design/transactions/`](system-design/transactions/) | Python 3 |
| Isolation | Two transactions at once: lost updates, dirty reads, and taking turns | [`system-design/isolation/`](system-design/isolation/) | Python 3 |
| Consistency and durability | Declared rules are never broken, and a commit survives a crash | [`system-design/consistency-durability/`](system-design/consistency-durability/) | Python 3 |
| Caching | Cache-aside, hits and misses, stale data, TTL, invalidation and LRU | [`system-design/caching/`](system-design/caching/) | Python 3 |
| Caching with Redis | Hit rate maths, local and shared caches, cache-aside, TTL and invalidation, LRU and LFU, stampedes, penetration, avalanches and a cache outage, on a real Redis server | [`system-design/caching-with-redis/`](system-design/caching-with-redis/) | Python 3, Redis (Docker) |
| Cache strategies | Cache-aside and read-through, write-through, write-around and write-behind, a partial failure and lost writes, on Redis and SQLite | [`system-design/cache-strategies/`](system-design/cache-strategies/) | Python 3, Redis (Docker) |
| Database indexes | Full table scans, B-tree indexes, query plans, and what indexes cost on writes | [`system-design/indexes/`](system-design/indexes/) | Python 3 |
| Message queues | Producers, brokers and consumers, acknowledgements, delivery guarantees, dead-letter queues and backlog maths, on a real RabbitMQ broker | [`system-design/message-queues/`](system-design/message-queues/) | Python 3, RabbitMQ (Docker), pika |

## AI engineering

| Topic | What it covers | Code | Needs |
| --- | --- | --- | --- |
| What is an LLM? | Tokens, logits, attention, the three training stages and temperature, measured on a real 1B-parameter model running locally | [`ai-engineering/what-is-an-llm/`](ai-engineering/what-is-an-llm/) | Python 3, PyTorch, Transformers |
| What is an AI agent? | Fixed software vs a chatbot vs an agent on the same customer message | [`ai-engineering/what-is-an-ai-agent/`](ai-engineering/what-is-an-ai-agent/) | Python 3 |
| AI agents: build one, break it, and know when not to | A complete agent in plain Python with a real model: the loop, the harness, state, limits and fallbacks, model retries vs code retries, tool safety, agent vs workflow, and a LangGraph version with checkpointing and approval | [`ai-engineering/ai-agents/`](ai-engineering/ai-agents/) | Python 3, an Anthropic API key, LangGraph (optional) |
| Tool calling | Definitions, requests and results, with experiments on descriptions, schemas, forced and strict tools, parallel requests, token cost and atomic writes | [`ai-engineering/tool-calling/`](ai-engineering/tool-calling/) | Python 3 |
| AI workflows vs AI agents | The same support desk built as a workflow, an extended workflow, an agent and a router, graded on 30 emails including a held-out set, with calls, tokens and latency measured | [`ai-engineering/workflows-vs-agents/`](ai-engineering/workflows-vs-agents/) | Python 3, an Anthropic API key |
| Designing an AI solution for a customer | A five-person catering company: requirements, the task split into code, model, documents and person, each step tested on a real model, a workflow against an agent on change requests, and a review page | [`ai-system-design/customer-solution-design/`](ai-system-design/customer-solution-design/) | Python 3, an Anthropic API key |
| Integrating an AI agent into an existing system | The quote assistant put into the customer's real HTTP API: service identity, user-level and object-level authorization, idempotency keys, release gates, hostile emails, offline replay, shadow mode, per-user rollout and rollback | [`ai-system-design/customer-integration/`](ai-system-design/customer-integration/) | Python 3, an Anthropic API key |
| RAG | The ingestion and query pipelines end to end, retrieval and answer metrics on a test set, and four failures with measured fixes | [`ai-engineering/rag/`](ai-engineering/rag/) | Python 3, sentence-transformers, Chroma |
| Embeddings | How text becomes numbers, similarity scores, semantic search, and why similar is not correct | [`ai-engineering/embeddings/`](ai-engineering/embeddings/) | Python 3, sentence-transformers |
| Context windows | Why a model "forgets": what the app sends, removed vs overlooked, and trimming strategies | [`ai-engineering/context-windows/`](ai-engineering/context-windows/) | Python 3, an API key |
| MCP | The Model Context Protocol: host, client, server, and tools, resources and prompts | [`ai-engineering/mcp/`](ai-engineering/mcp/) | Python 3.10+, mcp |
| Chunking | Splitting documents for retrieval: fixed size, overlap, and by structure | [`ai-engineering/chunking/`](ai-engineering/chunking/) | Python 3, sentence-transformers |
| Vector databases | Exact vs approximate search, recall, a small index in NumPy, and a real vector database | [`ai-engineering/vector-databases/`](ai-engineering/vector-databases/) | Python 3, sentence-transformers, chromadb |
| AI evaluations | What an evaluation is: one case from input to result, references and rubrics, working and held-out sets, three kinds of grader, baselines, and why a total can rise while the important part falls. A concept lesson with invented numbers | [`ai-engineering/evaluations/`](ai-engineering/evaluations/) | Python 3 |
| Hybrid search and reranking | Keyword plus vector search, rank fusion, and a cross-encoder reranker | [`ai-engineering/hybrid-search-reranking/`](ai-engineering/hybrid-search-reranking/) | Python 3, sentence-transformers |
| AI hallucinations | Next-token probabilities, temperature, abstention, and five ways to reduce wrong answers measured on a small open model | [`ai-engineering/hallucinations/`](ai-engineering/hallucinations/) | Python 3, transformers |
| Grounded generation | Structured claims with sources and quotes, and three checks: citation validity, quote verification, claim support | [`ai-engineering/grounded-generation/`](ai-engineering/grounded-generation/) | Python 3, Anthropic API key |
| RAG vs fine-tuning | Prompting, RAG, a LoRA fine-tune and both together, compared on held-out questions with one small model | [`ai-engineering/rag-vs-fine-tuning/`](ai-engineering/rag-vs-fine-tuning/) | Python 3, transformers, peft |

## Infrastructure

| Topic | What it covers | Code | Needs |
| --- | --- | --- | --- |
| Docker | Images and containers, containers vs virtual machines, Dockerfiles, layers and build caching, multi-stage builds, ports, volumes, bind mounts, networks, Compose with PostgreSQL, registries, tags and digests, and three safety habits | [`infrastructure/docker/`](infrastructure/docker/) | Docker Desktop |
| Kubernetes | Desired state and reconciliation, clusters, nodes, Pods, Deployments and ReplicaSets, the control plane, Services, the three probes, scaling, rolling updates and rollback, ConfigMaps and Secrets, and what happens when a pod or a whole node fails | [`infrastructure/kubernetes/`](infrastructure/kubernetes/) | Docker Desktop, kind, kubectl |
| Temporal | Durable execution, workflows, activities, workers, task queues and the Temporal Service, replay and determinism, retry policies, the four activity timeouts and heartbeats, idempotent activities, compensation and sagas, timers, signals and queries | [`infrastructure/temporal/`](infrastructure/temporal/) | `temporal` CLI, Python 3.10+ |
| Deploying enterprise AI agents | Deployment models, shipping an image and a Helm chart, the product as services, the asynchronous request pattern, worker replacement, at-least-once writes and idempotency, scaling, rolling updates, a failed release and rollback, service tokens and Secrets, where data goes and where it rests, what production adds | [`infrastructure/enterprise-deployment/`](infrastructure/enterprise-deployment/) | Docker Desktop, kind, kubectl, Helm |

The AI examples run without an API key. Each also has a short script for trying a real model with your own key.

## Quick start

```bash
git clone https://github.com/fegbewunmi/systems-with-ski.git
cd systems-with-ski/system-design/race-conditions
python3 ticket_race.py
python3 -m unittest -v
```

Every folder has its own README with how the code works, what to look for when you run it,
and a few exercises.

## Found a bug or have a question?

Open an issue, or leave a comment on the video.

## License

MIT. See [LICENSE](LICENSE).
