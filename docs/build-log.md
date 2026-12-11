# AI-Hangover Build Log

## Step 0: Project skeleton
- Added `requirements.txt` with the core libraries: MCP SDK, Qdrant, sentence-transformers, NetworkX, Groq, Gemini, and python-dotenv.
- Added `.env.example` as a template for API keys and model names, so secrets stay out of the public repo. It also has Qdrant settings (`QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION`); leaving the URL empty runs Qdrant locally in `DATA_DIR`.
- Added `config.py`, which loads `.env` and exposes each setting in one place; it also creates the `data/` folder if it's missing.
- Decision: model names come from `.env` rather than code, so models can be swapped without code changes. No memory logic yet.
- Windows Smart App Control blocked pip.exe and a brand-new regex DLL; fixed by using `python -m pip` and pinning regex<2026.12.
