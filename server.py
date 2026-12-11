"""AI-Hangover MCP server: gives coding agents persistent memory through remember / recall / forget tools.

Runs over stdio: the agent starts this script and talks MCP through stdin/stdout.
So NOTHING else may be printed to stdout; all logs go to stderr.
"""

import contextlib
import os
import sys
from pathlib import Path

# The agent may start us from any folder. Move into the project folder so .env and data/ are found.
os.chdir(Path(__file__).resolve().parent)

# Libraries print progress/warnings while loading (e.g. the embedding model).
# Send anything printed during imports to stderr so it can't corrupt the MCP messages on stdout.
with contextlib.redirect_stdout(sys.stderr):
    from mcp.server.mcpserver import MCPServer  # mcp 2.x renamed FastMCP to MCPServer

    import memory

mcp = MCPServer(
    name="ai-hangover",
    instructions=(
        "Persistent memory across coding sessions. Call recall at the start of a session and before "
        "decisions; call remember after decisions, preferences, fixes and project facts."
    ),
)


@mcp.tool()
def remember(text: str, project: str | None = None) -> str:
    """Save one important fact to long-term memory so future sessions know it.

    Use AFTER: a decision is made (e.g. "We chose Postgres over MongoDB for X"), the user states a
    preference (e.g. "User prefers short explanations"), a bug is fixed (what broke and why), or you
    learn a project fact (stack, deadlines, conventions, where things live).
    Write one clear, self-contained sentence or two; name the project and things explicitly
    (say "Ahead uses Postgres", not "it uses that"). Never store secrets: keys/passwords are refused.

    Args:
        text: The fact to remember.
        project: Optional project name to tag the memory with.
    """
    result = memory.remember(text, project)
    if not result["stored"]:
        return f"Not stored: {result['reason']}"
    return f"Stored memory {result['id']} with {len(result['facts'])} facts."


@mcp.tool()
def recall(query: str, limit: int = 5) -> str:
    """Search long-term memory for what past sessions learned.

    Use at the START of every session (e.g. query "project overview, decisions and user preferences"),
    and BEFORE making decisions or changes, to check for earlier choices, preferences or known fixes.
    Ask in plain language, e.g. "What database does Ahead use?".
    Returns matching memories (each with its [id] and date) and related facts from the knowledge graph.

    Args:
        query: What you want to know.
        limit: Maximum number of memories to return (default 5).
    """
    return memory.recall(query, limit)


@mcp.tool()
def forget(memory_id: str) -> str:
    """Delete one memory permanently (from both the vector DB and the knowledge graph).

    Use when the user asks to forget something, or when a memory is wrong or outdated.
    Get the id from recall output: it is the value in [brackets] at the start of each memory line.

    Args:
        memory_id: The memory's id, e.g. "966dcb44-708a-436d-a1ce-c0a7c6cef869".
    """
    return memory.forget(memory_id)


@mcp.tool()
def improve(project: str | None = None) -> str:
    """Clean up long-term memory: remove near-duplicate memories (keeping the newest) and resolve
    contradicting facts (e.g. two different deadlines for the same project: the newest one is kept).

    Use occasionally, e.g. at the end of a long session, after many remember calls, or when recall
    shows duplicates or conflicting facts. Returns a short report of what changed.

    Args:
        project: Optional project name; if given, only that project's memories are checked for duplicates.
    """
    return memory.improve(project)


if __name__ == "__main__":
    mcp.run(transport="stdio")
