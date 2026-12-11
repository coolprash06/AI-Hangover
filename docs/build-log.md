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
