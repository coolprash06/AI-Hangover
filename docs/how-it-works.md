# How AI-Hangover works

## The problem
Coding agents like Claude Code, Cursor and Codex forget everything when a session ends. Every new session "wakes up hungover": it doesn't remember which database you picked, what the deadline is, or that you prefer short explanations.

AI-Hangover is an **MCP server** that gives agents a long-term memory. The agent calls four tools: `remember`, `recall`, `forget` and `improve`. Behind them, memory is kept in two complementary stores:

| Store | What it holds | Good at |
|---|---|---|
| **Vector DB** (Qdrant) | Each memory's full text plus an *embedding*, a list of 384 numbers that captures its meaning | Finding memories by *meaning*, even with different words ("What DB do we use?" finds "Ahead uses Postgres") |
| **Knowledge graph** (NetworkX) | Facts as `subject —relation→ object` links, e.g. `Ahead —uses→ Postgres` | Following *connections*: everything known about "Ahead", even facts from other memories |

Together this is a small **RAG** (Retrieval-Augmented Generation) system: we retrieve the relevant memories and hand them to the agent's LLM as context.

## The files

| File | Role |
|---|---|
| `config.py` | Reads settings and API keys from `.env` (never hardcoded; the repo is public). |
| `llm.py` | Every LLM call. `extract_facts` turns a sentence into (subject, relation, object) triples. `facts_conflict` decides whether two facts contradict each other. Groq answers first; on rate limits (429) it waits and retries, then falls back to Gemini. JSON mode guarantees a parseable reply. |
| `vector_store.py` | Every vector DB call. It embeds text locally with `all-MiniLM-L6-v2` and stores, searches, lists and deletes memories in Qdrant (cloud, or a local folder if `QDRANT_URL` is empty). |
| `graph_store.py` | Every graph call. Entities are nodes and facts are edges. Each edge records which memory it came from and when. The graph is saved to `data/graph.json`. This is the only file that changes when we move to Neo4j. |
| `memory.py` | The brain. It connects the three files above into `remember`, `recall`, `forget` and `improve`, and holds the secret guardrail. |
| `server.py` | The MCP server. It exposes the four functions as tools over stdio, and the tool descriptions tell the agent *when* to use each one. |

## The `remember` flow
Example: `remember("Ahead uses Postgres as its database.", project="ahead")`

1. **Guardrail.** If the text looks like a secret (an `sk-`/`gsk_` key, a long random string, or "password: …"), it is refused, so it never reaches the LLM or the cloud.
2. **Vector DB.** The text is embedded into 384 numbers and stored in Qdrant with a new id, the time and the project.
3. **LLM.** The LLM extracts facts: `(Ahead, uses, Postgres)`.
4. **Graph.** Each fact becomes an edge `ahead —uses→ postgres`, tagged with the memory's id. Names are lowercased, so "Ahead" and "ahead" are the same node (basic *entity resolution*).

## The `recall` flow
Example: `recall("What database does Ahead use?")`

1. **Vector search.** The question is embedded and Qdrant returns the memories closest in meaning. Weak matches (score below 0.3) are dropped.
2. **Find entities.** We collect entities named in the question ("ahead") plus the subjects and objects of facts from the memories just found.
3. **Graph hop.** For each entity, we fetch every fact touching it, one step away in the graph. This can surface related facts the vector search missed.
4. **Answer.** The result is a compact text with two sections, capped at about 1,500 characters to save the agent's tokens:
   ```
   Memories:
   [966dcb44-…] Ahead uses Postgres as its database. (2026-12-11)

   Related facts:
   Ahead —uses→ Postgres
   Ahead —has_deadline→ December 20
   ```

## `forget` and `improve`
- **forget(id)** deletes a memory from both stores: the vector point, and every graph edge tagged with that id. Entities left with no facts are removed too. Ids appear in [brackets] in recall output.
- **improve()** keeps memory clean:
  - **Duplicates.** Memories whose embeddings have a cosine similarity of 0.95 or more are near-identical, so the newest is kept.
  - **Contradictions.** Facts with the same subject and relation but different objects (deadline Jan 5 vs Jan 9) go to the LLM, which judges whether they really conflict. Two `built_with` values can both be true; two deadlines can't. On a conflict, the newest fact is kept.

## Course topics covered
- **LLM:** fact extraction and contradiction checks (Groq, with Gemini as fallback, in JSON mode)
- **RAG:** recall retrieves relevant memories to put into the agent's context
- **Vector DB:** Qdrant with local sentence-transformer embeddings, cosine similarity
- **Knowledge graph:** NetworkX entities and relations, one-hop traversal
- **MCP:** a standard tool interface any agent can plug into
- **Guardrails:** secrets are refused before they are stored
