# AI-Hangover Build Log

## Step 0: Project skeleton
- Added `requirements.txt` with the core libraries: MCP SDK, Qdrant, sentence-transformers, NetworkX, Groq, Gemini, and python-dotenv.
- Added `.env.example` as a template for API keys and model names, so secrets stay out of the public repo. It also has Qdrant settings (`QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION`); leaving the URL empty runs Qdrant locally in `DATA_DIR`.
- Added `config.py`, which loads `.env` and exposes each setting in one place; it also creates the `data/` folder if it's missing.
- Decision: model names come from `.env` rather than code, so models can be swapped without code changes. No memory logic yet.
- Windows Smart App Control blocked pip.exe and a brand-new regex DLL; fixed by using `python -m pip` and pinning regex<2026.12.

## Step 1: LLM fact extraction (`llm.py`)
- Added `extract_facts(text)`, which asks the LLM to turn text into (subject, relation, object) triples, using only facts stated in the text and short snake_case relations. These triples will feed the knowledge graph.
- JSON mode is on for both providers, so the reply always parses. Values are trimmed, and any triple with a missing field is dropped.
- Groq answers first. On a 429 it waits (using the retry-after header, or else 2s then 4s) and retries up to 2 times, then falls back to Gemini. If Gemini isn't set up, it raises a clear error.
- Decision: the Groq SDK's built-in retries are turned off so our own retry rules are the only ones that run. Which provider answered is printed to stderr for the demo.

## Step 2: Vector store (`vector_store.py`)
- Added the vector DB layer: each memory's text is turned into a 384-number embedding with `all-MiniLM-L6-v2` (run locally) and stored in Qdrant with its text, a UTC `created_at` time and any extra metadata such as the project.
- Functions: `add_memory`, `search` (closest meaning first, with a similarity score), `get_all` (pages through every memory, optionally with vectors for `improve`) and `delete_memories`.
- Qdrant Cloud is used when `QDRANT_URL` is set, otherwise a local folder in `data/qdrant`. The `ai_hangover` collection is created only if missing; no other collection is touched.
- Decision: the installed qdrant-client (1.20) searches with `query_points` (the old `search` call is gone). Test: "What database does Ahead use?" ranked the Postgres memory first (0.863), then the test points were deleted.

## Step 3: Knowledge graph (`graph_store.py`)
- Added a `GraphStore` class on a NetworkX MultiDiGraph: entities are nodes, facts are directed edges (several facts may link the same two entities). It is saved to `data/graph.json` after every change and loaded at startup; tests pass a temp file instead.
- Basic entity resolution: node keys are lowercased and trimmed, so "Ahead" and "ahead" are one node; the original spelling is kept as a label.
- Each edge stores its relation, the `memory_id` it came from and `created_at`, so forgetting a memory removes exactly its facts, and nodes left with no edges are dropped.
- Decision: `find_entities` matches whole words only, so a short entity like "go" doesn't match inside "good". All graph code stays in this one file for the later Neo4j switch.

## Step 4: Memory lifecycle (`memory.py`)
- `remember` stores the text in the vector DB (tagged with the project), asks the LLM for facts and adds them to the graph under the same memory id. If the LLM is down, the text is still stored, with no facts.
- Guardrail: text that looks like a secret is refused before it reaches the LLM or the cloud DB. That covers known key prefixes (sk-, gsk_, ghp_, AKIA...), long random letter+digit strings, and words like password/api_key followed by a value.
- `recall` combines vector search (score >= 0.3) with a one-hop graph lookup on entities from the query and from the found memories. It returns a compact "Memories:" + "Related facts:" text, capped at 1500 characters to save the agent's tokens.
- `forget` deletes a memory from both stores and checks the id is a valid UUID first. Test on a fake "Zephyr" project: recall found all 3 memories and 5 facts, the guardrail blocked a fake Groq key, and cleanup removed everything.

## Step 5: MCP server (`server.py`)
- Added the MCP server with `remember`, `recall` and `forget` tools over stdio. Their docstrings tell the agent WHEN to use each one: recall at session start and before decisions, remember after decisions, preferences, fixes and project facts.
- Decision: mcp 2.x renamed `FastMCP` to `MCPServer` (`mcp.server.mcpserver`), so that is what we import.
- stdout must carry only MCP messages, so anything printed while importing (e.g. the embedding model's loading bar) is redirected to stderr. The server also moves into its own folder at startup, because the agent may launch it from anywhere and `.env`/`data/` are relative paths.
- Checked by importing the server (without running it): nothing went to stdout and all tools were registered. Added `docs/agent-instructions.md`, a snippet to paste into any project's CLAUDE.md.

## Step 6: Forget tool
- The `forget` tool takes a memory id (the value in [brackets] in recall output) and deletes it from both the vector DB and the graph. An id that isn't a valid UUID gets a clear message instead of a database error.

## Step 7: Improve (`memory.improve` + `llm.facts_conflict`)
- Duplicates: every pair of memories is compared by cosine similarity of their embeddings. Pairs at 0.95 or above count as the same memory, so the newest is kept and the others are forgotten.
- Contradictions: graph facts with the same subject and relation but different objects (e.g. two deadlines) are sent to the LLM in JSON mode, which decides whether they truly conflict ("built_with Svelte" and "built_with Go" don't). If they do, the newest fact is kept and the older ones are removed.
- Decision: `improve` takes an optional project, so it can be limited to one project's memories; the test uses this so it never touches real memories. `improve` is also an MCP tool now.
- The first test run missed the deadline conflict because the LLM extracted "deadline_moved_to" instead of "has_deadline". Fixed by adding a rule to the extraction prompt: always describe the current state with the plain relation. On rerun, the duplicate was removed and Jan 9 replaced Jan 5.
- Known gap: improve removes the old graph fact, but the old memory text ("deadline is Jan 5") stays in the vector DB. recall still shows its date, so the agent can tell which is newer.
- Fix (graph_store): every Claude Code session runs its own server process sharing `graph.json`, so each public graph operation now first reloads the file if its modified time changed since we last loaded or saved it. This stops stale reads and stops one process overwriting another's changes.

## Step 8: Graph visualisation (`visualize.py`)
- `python visualize.py` reads every fact through `GraphStore.all_facts()` and writes `data/graph.html`, an interactive picture of the knowledge graph.
- Nodes are entities (original labels), arrows are facts labelled with the relation; hovering an arrow shows the memory_id it came from and the date it was added. Blue nodes are the subject of at least one fact, orange nodes only ever appear as objects (tools, dates, etc.).
- Decision: the page loads the vis-network JavaScript library from a CDN, so no new Python package was needed. It uses a physics layout so nodes spread out and can be dragged. The file lives in `data/`, so it is never committed.

## Step 9: PowerPoint version of the class presentation
- Built `docs/presentation/AI-Hangover.pptx` (10 slides, 16:9) from the Claude Slides deck: same text, same four screenshots, each slide's `<aside>` as speaker notes, same colour palette, fade transitions.
- The saved `AI-Hangover - Claude.html` only holds the claude.ai page around the deck (the iframe's files weren't saved), so the slides, notes and images were read from the Slides artifact itself.
- Decision: python-pptx installed into `.venv` for this one-off build (not added to `requirements.txt`). Fonts swapped to Windows-native Segoe UI and Consolas, because Inter, Space Grotesk and JetBrains Mono aren't installed here.

## Step 10: README
- Added `README.md` for the public repo: what the project does, an example, setup, connecting Claude Code/Cursor/Codex, privacy and known limitations.
- Decision: the privacy section says plainly that remembered text goes to the LLM provider even when Qdrant runs locally, because "local mode" only covers the vector DB.
