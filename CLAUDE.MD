# AI-Hangover

## What this is
A self-built MCP server that gives coding agents (Claude Code, Cursor, Codex) persistent memory across sessions — so a new session doesn't "wake up hungover" with no context.
Memory = vector DB (meaning-based search) + knowledge graph (how facts connect). Built from scratch, no Cognee/Mem0 — every part must be explainable.
Course project for "Introduction to LLMs" — should touch LLM, RAG, Vector DB, Knowledge Graphs, MCP (Guardrails optional).

## Core operations (MCP tools)
Our own version of the memory lifecycle (inspired by Cognee's API, built from scratch):
- `remember` — store a memory: text → vector DB, extracted facts → graph
- `recall` — retrieve: vector search + graph traversal, combined
- `improve` — maintain: merge duplicates, resolve contradictions, prune stale memories
- `forget` — delete memories on request
Details of each are decided step by step — don't implement beyond what's asked.

## Stack
- Python 3.10+, virtual env in `.venv`
- MCP: official Python SDK (FastMCP)
- Vector DB: Qdrant. Main setup = Qdrant Cloud (collection `ai_hangover`). Alternative = local mode (folder in `data/`, memory never leaves the laptop). Chosen by `.env`: `QDRANT_URL` set → cloud, empty → local. Keep ALL vector code in `vector_store.py`.
- Graph store: NetworkX for now (saved to a file in `data/`), planned switch to Neo4j later. Keep ALL graph code in `graph_store.py` so only that file changes when we switch.
- No LangChain.
- Embeddings: `all-MiniLM-L6-v2` via sentence-transformers, run locally (384 dimensions)
- LLM (fact extraction in remember/improve): Groq primary, Gemini fallback. Model names come from `.env`, never hardcoded. Keep ALL LLM code in `llm.py`. On 429: wait using the rate-limit reset header, retry with backoff, then fall back to Gemini.

## Environment
- Windows 11, PowerShell. Give PowerShell commands, not bash.
- Project folder is inside OneDrive.

## Build log
After finishing each step, append a short entry (3-5 lines) to `docs/build-log.md`: what was built, why, and any key decision. Plain language, no code dumps.

## Rules
- Do NOT commit, push, or deploy. I do that myself.
- Do NOT take screenshots or run visual checks.
- Keep responses and changes focused; don't refactor or add features I didn't ask for.
- Ask before adding a new dependency.
- Keep code simple and commented enough that I can explain every line.
- Repo is public: never hardcode secrets; read keys from `.env`. Never commit `data/` (local memory stores live there).