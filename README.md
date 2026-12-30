# AI-Hangover

**Persistent memory for coding agents, built from scratch.**

Coding agents like Claude Code, Cursor and Codex forget everything when a session ends. Each new session "wakes up hungover": it doesn't know which database you picked, when the deadline is, or that you prefer short explanations.

AI-Hangover is an [MCP](https://modelcontextprotocol.io) server that fixes this. It stores memories in two places: a **vector database** that finds them by meaning, and a **knowledge graph** that records how facts connect. It doesn't use a memory framework such as Mem0 or Cognee, and it doesn't use LangChain.

This is a course project for *Introduction to LLMs*.

## Example

In one session, the agent saves a decision:

```
remember("Ahead uses Postgres as its database.", project="ahead")
```

In a later session, it asks about it:

```
recall("What database does Ahead use?")

Memories:
[966dcb44-…] Ahead uses Postgres as its database. (2026-12-11)

Related facts:
Ahead —uses→ Postgres
Ahead —has_deadline→ December 20
```

The deadline came from a different memory. The knowledge graph found it because both facts are about Ahead.

## Tools

| Tool | What it does |
|---|---|
| `remember(text, project?)` | Saves the text to the vector DB, then has an LLM extract facts for the graph. |
| `recall(query, limit=5)` | Combines vector search with a one-hop graph lookup. Output is capped at about 1,500 characters to save tokens. |
| `improve(project?)` | Removes near-duplicate memories and resolves contradicting facts, keeping the newest. |
| `forget(memory_id)` | Deletes a memory and its facts from both stores. Ids are shown in `recall` output. |

## How it works

```mermaid
flowchart LR
    A[Coding agent] <-->|MCP over stdio| S[server.py]
    S --> M[memory.py]
    M --> V[vector_store.py] --> Q[(Qdrant)]
    M --> G[graph_store.py] --> N[(NetworkX graph)]
    M --> L[llm.py] --> P[Groq, then Gemini as fallback]
```

- **Embeddings** are computed on your machine with `all-MiniLM-L6-v2` (384 dimensions).
- **Facts** are `subject —relation→ object` triples. Each one records the memory it came from, so forgetting a memory also removes its facts.
- **If the LLM is unavailable**, the text is still saved and searchable, but no facts are added to the graph.
- **A guardrail** refuses text that looks like an API key, token or password before it is stored or sent anywhere.

For a full walkthrough, see [docs/how-it-works.md](docs/how-it-works.md).

## Setup

You need Python 3.10+ and a [Groq API key](https://console.groq.com/keys). A Gemini key and a Qdrant Cloud cluster are optional. Commands are for Windows PowerShell.

**1. Install**

```powershell
git clone https://github.com/coolprash06/AI-Hangover.git
cd AI-Hangover
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**2. Configure**

```powershell
Copy-Item .env.example .env
```

Then edit `.env`:

| Setting | Purpose |
|---|---|
| `GROQ_API_KEY`, `GROQ_MODEL` | Main LLM, used for fact extraction and contradiction checks |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional fallback for when Groq fails. Leave both empty to skip it. |
| `QDRANT_URL`, `QDRANT_API_KEY` | Qdrant Cloud. Leave both empty to store vectors in a local folder. |
| `QDRANT_COLLECTION` | Collection name (default `ai_hangover`) |
| `DATA_DIR` | Folder for local data (default `data`) |

**3. Check that it works**

```powershell
.\.venv\Scripts\python.exe memory.py
```

This runs all four operations on sample memories and deletes them afterwards. The first run also downloads the embedding model, so do this before connecting an agent.

## Connect your agent

Replace `C:\path\to\AI-Hangover` with your own folder.

**Claude Code** (available in all your projects):

```powershell
claude mcp add --scope user ai-hangover -- "C:\path\to\AI-Hangover\.venv\Scripts\python.exe" "C:\path\to\AI-Hangover\server.py"
```

**Cursor** (`.cursor/mcp.json` in a project, or `~/.cursor/mcp.json` for all projects):

```json
{
  "mcpServers": {
    "ai-hangover": {
      "command": "C:\\path\\to\\AI-Hangover\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\AI-Hangover\\server.py"]
    }
  }
}
```

**Codex** (`~/.codex/config.toml`):

```toml
[mcp_servers.ai-hangover]
command = 'C:\path\to\AI-Hangover\.venv\Scripts\python.exe'
args = ['C:\path\to\AI-Hangover\server.py']
startup_timeout_sec = 60  # loading the embedding model takes a moment
```

Finally, paste the snippet from [docs/agent-instructions.md](docs/agent-instructions.md) into your project's `CLAUDE.md` or equivalent rules file. It tells the agent when to use each tool.

## See the knowledge graph

```powershell
.\.venv\Scripts\python.exe visualize.py
Invoke-Item data\graph.html
```

This opens an interactive view of the graph. Drag nodes to move them, and hover over an arrow to see which memory a fact came from. The page loads its graph library from the internet.

## Privacy

- Text you `remember` is sent to Groq, or to Gemini as the fallback, for fact extraction. This happens **even when Qdrant runs locally**.
- With Qdrant Cloud, memory text and embeddings are stored in your cluster. In local mode they stay in `data/`.
- The knowledge graph is always a local file, `data/graph.json`. `improve` sends facts that may conflict to the LLM.
- The secret guardrail matches common patterns and can miss some, so don't rely on it alone.
- `.env` and `data/` are ignored by git.

## Known limitations

- **One session at a time in local mode.** Local Qdrant locks its folder. Use Qdrant Cloud to run several agent sessions at once.
- **Old text outlives resolved contradictions.** `improve` removes the outdated fact from the graph, but the original memory text stays in the vector DB. `recall` shows dates so the agent can tell which is newer.
- **`improve(project)` only limits the duplicate check.** Contradictions are checked across the whole graph.
- **Simple entity matching.** "Ahead" and "ahead" are treated as the same entity, but "Postgres" and "PostgreSQL" are not.

## Project structure

| Path | Role |
|---|---|
| `server.py` | MCP server that exposes the four tools |
| `memory.py` | `remember`, `recall`, `improve` and `forget`, plus the secret guardrail |
| `vector_store.py` | All Qdrant and embedding code |
| `graph_store.py` | All knowledge graph code (NetworkX, with a move to Neo4j planned) |
| `llm.py` | All LLM calls, with retries and fallback |
| `config.py` | Loads settings from `.env` |
| `visualize.py` | Creates the interactive graph page |
| `docs/` | [Walkthrough](docs/how-it-works.md), [agent instructions](docs/agent-instructions.md), [build log](docs/build-log.md) and presentation |
